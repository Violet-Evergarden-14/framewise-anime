"""Service layer for the SAKUGA web tool.

The web backend never re-implements pipeline logic: it opens ``Project``
folders, drives the same ``Engine`` / state machine / validators as the CLI,
and exposes their results as JSON. Mutating operations on a project are
serialised with a per-project lock; long-running ``run`` calls execute on a
small background thread pool and are polled via /api/jobs/{id}.
"""

from __future__ import annotations

import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from .. import __version__, assistant, build as build_mod, editing, issues as issues_mod
from ..assistant import AssistantError
from ..config import CHECKLISTS_DIR, REPO_ROOT
from ..engine import Engine
from ..models import (
    Correction,
    CutSpec,
    ProjectSpec,
    ProjectState,
    SourceEntry,
    Storyboard,
    Timesheet,
)
from ..project import (
    Project,
    add_source,
    init_project,
    read_json,
    read_jsonl,
    read_source_preview,
    slugify,
    write_json,
)
from ..providers import ProviderError, get_provider
from ..providers import settings as provider_settings
from ..report import build_report
from ..state import (
    CUT_GATES,
    EPISODE_GATES,
    GATE_LABELS,
    episode_is_complete,
    next_pending_action,
    utc_now,
)
from ..timesheet import frame_context as ts_frame_context
from ..validate import validate_project

ALLOWED_KINDS = {"original", "novel_adaptation", "manga_adaptation", "game_adaptation", "other"}
ALLOWED_SOURCE_KINDS = {"novel", "manga", "script", "notes", "reference", "other"}
EDITABLE_CUT_FIELDS = editing.EDITABLE_CUT_FIELDS
_ALLOWED_PRODUCTION_FIELDS = {"assignee", "due_date", "production_notes"}
_PROVIDERS = {"mock", "openai"}
_MAX_UPLOAD_BYTES = 40 * 1024 * 1024


class WebError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _iso_from_ts(ts: float) -> str:
    return (
        datetime.fromtimestamp(ts, timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _pending_list(state: ProjectState) -> list[dict[str, Any]]:
    ep = state.episode
    items: list[dict[str, Any]] = []
    for g in EPISODE_GATES:
        if ep.gates.get(g) == "awaiting_review":
            items.append(
                {
                    "kind": "episode_gate",
                    "gate": g,
                    "target_type": "episode",
                    "target_id": ep.episode_id,
                    "cut_id": None,
                    "label": GATE_LABELS.get(g, g),
                }
            )
    for cid, cut in ep.cuts.items():
        for g in CUT_GATES:
            if cut.gates.get(g) == "awaiting_review":
                items.append(
                    {
                        "kind": "cut_gate",
                        "gate": g,
                        "target_type": "cut",
                        "target_id": cid,
                        "cut_id": cid,
                        "label": f"{GATE_LABELS.get(g, g)} · {cid}",
                    }
                )
    return items


def _kind_from_suffix(suffix: str) -> str:
    s = suffix.lower()
    if s in (".txt", ".md", ".docx"):
        return "novel"
    if s == ".pdf":
        return "manga"
    if s in (".png", ".jpg", ".jpeg", ".webp"):
        return "reference"
    return "other"


def _first_validation_message(exc: ValidationError) -> str:
    try:
        err = exc.errors()[0]
        loc = ".".join(str(x) for x in err.get("loc", []))
        msg = err.get("msg", "invalid value")
        return f"{loc}: {msg}" if loc else msg
    except Exception:
        return str(exc)[:300]


class Workspace:
    """Discovers project folders under configured roots and exposes operations."""

    def __init__(self, roots: list[str | Path] | None = None, projects_root: str | Path | None = None):
        if roots is None:
            roots = [REPO_ROOT / "examples", REPO_ROOT / "projects"]
        self.roots = [Path(r).resolve() for r in roots]
        self.projects_root = Path(projects_root or (REPO_ROOT / "projects")).resolve()
        self.projects_root.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._jobs_guard = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sakuga-job")

    # ------------------------------------------------------------------ #
    # Discovery / lock / jobs
    # ------------------------------------------------------------------ #

    def discover(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        for root in [*self.roots, self.projects_root]:
            if not root.exists():
                continue
            for child in sorted(root.iterdir()):
                if child.is_dir() and (child / "project.yaml").exists():
                    found.setdefault(child.name, child.resolve())
        return found

    def _lock_for(self, pid: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._locks.get(pid)
            if lock is None:
                lock = threading.Lock()
                self._locks[pid] = lock
            return lock

    def _acquire(self, pid: str) -> threading.Lock:
        lock = self._lock_for(pid)
        if not lock.acquire(blocking=False):
            raise WebError(409, "该项目有任务正在运行，请等待完成后再操作")
        return lock

    @contextmanager
    def _mut(self, pid: str):
        lock = self._acquire(pid)
        try:
            yield
        finally:
            lock.release()

    def _spawn_job(self, pid: str, kind: str, fn, release_lock: threading.Lock | None = None) -> dict[str, Any]:
        jid = uuid.uuid4().hex[:12]
        job: dict[str, Any] = {
            "id": jid,
            "project_id": pid,
            "kind": kind,
            "status": "queued",
            "created_at": utc_now(),
            "started_at": "",
            "finished_at": "",
            "result": None,
            "error": "",
        }
        with self._jobs_guard:
            self._jobs[jid] = job
            if len(self._jobs) > 300:
                for old in list(self._jobs)[:50]:
                    if self._jobs[old]["status"] in ("done", "error"):
                        self._jobs.pop(old, None)

        def runner() -> None:
            job["status"] = "running"
            job["started_at"] = utc_now()
            try:
                job["result"] = fn()
                job["status"] = "done"
            except Exception as exc:  # keep the message for the UI
                job["error"] = f"{type(exc).__name__}: {exc}"
                job["status"] = "error"
            finally:
                job["finished_at"] = utc_now()
                if release_lock is not None:
                    try:
                        release_lock.release()
                    except RuntimeError:
                        pass

        self._executor.submit(runner)
        return dict(job)

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._jobs_guard:
            job = self._jobs.get(job_id)
            if job is None:
                raise WebError(404, "任务不存在")
            return dict(job)

    # ------------------------------------------------------------------ #
    # Projects
    # ------------------------------------------------------------------ #

    def _path_for(self, pid: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", pid or ""):
            raise WebError(404, "项目不存在")
        found = self.discover()
        if pid not in found:
            raise WebError(404, f"项目不存在: {pid}")
        return found[pid]

    def resolve_project(self, pid: str) -> Project:
        return Project(self._path_for(pid))

    def _summary_for(self, pid: str, path: Path) -> dict[str, Any]:
        base: dict[str, Any] = {
            "id": pid,
            "title": pid,
            "kind": "",
            "logline": "",
            "target_audience": "",
            "format": None,
            "complete": False,
            "next": "",
            "updated_at": "",
            "error": "",
        }
        sp = path / "state" / "state.json"
        if sp.exists():
            base["updated_at"] = _iso_from_ts(sp.stat().st_mtime)
        try:
            proj = Project(path)
            spec = proj.spec
            state = proj.load_state()
            base.update(
                {
                    "title": spec.title,
                    "kind": spec.kind,
                    "logline": spec.logline,
                    "target_audience": spec.target_audience,
                    "format": spec.format.model_dump(mode="json"),
                    "complete": episode_is_complete(state),
                    "next": next_pending_action(state),
                    "created_at": spec.created_at,
                    "cuts_total": len(state.episode.cuts),
                    "cuts_approved": sum(1 for c in state.episode.cuts.values() if c.approved),
                    "pending_count": len(_pending_list(state)),
                }
            )
        except Exception as exc:  # broken project still listed, with error surfaced
            base["error"] = str(exc)[:200]
        return base

    def list_projects(self) -> list[dict[str, Any]]:
        found = self.discover()
        items = [self._summary_for(pid, path) for pid, path in found.items()]
        items.sort(key=lambda x: (x["id"] != "demo-short", x["id"]))
        return items

    def create_project(self, payload: dict[str, Any]) -> dict[str, Any]:
        title = str(payload.get("title") or "").strip()
        if not title:
            raise WebError(422, "标题不能为空")
        raw_pid = str(payload.get("project_id") or "").strip()
        pid = raw_pid or slugify(title)
        if pid == "item" or not pid:
            pid = "proj-" + uuid.uuid4().hex[:6]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", pid):
            raise WebError(422, "项目 ID 只能包含字母、数字、点、下划线和连字符")
        kind = str(payload.get("kind") or "original")
        if kind not in ALLOWED_KINDS:
            raise WebError(422, f"不支持的项目类型: {kind}")
        tier = str(payload.get("tier") or payload.get("animation_tier") or "limited")
        if tier not in ("limited", "standard", "full"):
            raise WebError(422, "动画档位必须是 limited / standard / full")
        def _int_field(*names: str, default: int) -> int:
            for n in names:
                if payload.get(n) is not None:
                    return int(payload[n])
            return default

        try:
            fps = _int_field("fps", default=24)
            width = _int_field("width", default=1280)
            height = _int_field("height", default=720)
            runtime = _int_field("target_runtime_sec", "runtime", default=60)
        except (TypeError, ValueError):
            raise WebError(422, "fps / 分辨率 / 时长必须是整数")
        if fps not in (24, 25, 30):
            raise WebError(422, "fps 只支持 24 / 25 / 30")
        if not (64 <= width <= 3840 and 64 <= height <= 2160):
            raise WebError(422, "分辨率超出范围（宽 64–3840，高 64–2160）")
        if not (1 <= runtime <= 3600):
            raise WebError(422, "目标时长需在 1–3600 秒之间")
        if pid in self.discover() or (self.projects_root / pid).exists():
            raise WebError(409, f"项目 ID 已存在: {pid}")
        dest = self.projects_root / pid
        try:
            init_project(
                dest,
                title=title,
                project_id=pid,
                kind=kind,
                logline=str(payload.get("logline") or ""),
                target_audience=str(payload.get("target_audience") or payload.get("audience") or ""),
                fps=fps,
                width=width,
                height=height,
                animation_tier=tier,
                target_runtime_sec=runtime,
                episode_count=1,
            )
        except Exception as exc:
            raise WebError(422, f"创建项目失败: {exc}")
        return self._summary_for(pid, dest)

    def overview(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        try:
            spec = proj.spec
            state = proj.load_state()
        except Exception as exc:
            raise WebError(422, f"项目文件无法解析（project.yaml / state.json）: {exc}")
        ep = state.episode
        sb_path = proj.storyboard_path(ep.episode_id)
        sb_summary = None
        if sb_path.exists():
            try:
                sb = Storyboard.model_validate(read_json(sb_path))
                sb_summary = {
                    "total_duration_frames": sb.total_duration_frames,
                    "cut_count": len(sb.cuts),
                    "cuts": [
                        {
                            "cut_id": c.cut_id,
                            "order": c.order,
                            "duration_frames": c.duration_frames,
                            "shot_size": c.shot_size,
                            "camera_move": c.camera_move,
                            "atmosphere": c.atmosphere,
                            "dialogue_count": len(c.dialogue),
                        }
                        for c in sb.cuts
                    ],
                }
            except Exception:
                sb_summary = None
        editable, edit_reason = self._storyboard_editable(proj, state)
        design_editable, design_edit_reason = editing.design_editable(proj, state)
        val = validate_project(proj)
        failed = [r for r in val if not r["ok"] and not r.get("skipped")]
        sources = [s.model_dump(mode="json") for s in proj.load_source_index().sources]
        return {
            "id": pid,
            "title": spec.title,
            "kind": spec.kind,
            "logline": spec.logline,
            "target_audience": spec.target_audience,
            "language": spec.language,
            "style_refs": spec.style_refs,
            "format": spec.format.model_dump(mode="json"),
            "created_at": spec.created_at,
            "episode_id": ep.episode_id,
            "state": state.model_dump(mode="json"),
            "pending": _pending_list(state),
            "next": next_pending_action(state),
            "complete": episode_is_complete(state),
            "storyboard": sb_summary,
            "storyboard_editable": editable,
            "storyboard_edit_reason": edit_reason,
            "design_editable": design_editable,
            "design_edit_reason": design_edit_reason,
            "sources": sources,
            "validation": {
                "ok": not failed,
                "total": len([r for r in val if not r.get("skipped")]),
                "failed": len(failed),
                "failures": failed[:6],
            },
        }

    # ------------------------------------------------------------------ #
    # Sources & documents
    # ------------------------------------------------------------------ #

    def sources_payload(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        idx = proj.load_source_index()
        return {
            "sources": [s.model_dump(mode="json") for s in idx.sources],
            "preview": read_source_preview(proj, max_chars=5000) if idx.sources else "",
        }

    def add_source_upload(
        self, pid: str, filename: str, data: bytes, kind: str | None = None, notes: str = ""
    ) -> dict[str, Any]:
        if not data:
            raise WebError(422, "文件为空")
        if len(data) > _MAX_UPLOAD_BYTES:
            raise WebError(413, f"文件过大（上限 {_MAX_UPLOAD_BYTES // (1024 * 1024)} MB）")
        safe_name = Path(filename or "source.bin").name
        if not safe_name or safe_name in (".", ".."):
            safe_name = "source.bin"
        k = kind or _kind_from_suffix(Path(safe_name).suffix)
        if k not in ALLOWED_SOURCE_KINDS:
            raise WebError(422, f"不支持的素材类型: {k}")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            tmpdir = proj.root / f".upload_{uuid.uuid4().hex}"
            tmpdir.mkdir(parents=True, exist_ok=True)
            tmp = tmpdir / safe_name
            try:
                tmp.write_bytes(data)
                entry = add_source(proj, tmp, kind=k, notes=notes or "")
                return entry.model_dump(mode="json")
            except WebError:
                raise
            except Exception as exc:
                raise WebError(422, f"导入素材失败: {exc}")
            finally:
                try:
                    import shutil

                    shutil.rmtree(tmpdir, ignore_errors=True)
                except Exception:
                    pass

    def _doc_path(self, proj: Project, ep_id: str, name: str) -> Path | None:
        mapping = {
            "source_analysis": "analysis/source_analysis.json",
            "source_index": "sources/index.json",
            "story_bible": "bible/story_bible.json",
            "series_plan": "bible/series_plan.json",
            "screenplay": f"episodes/{ep_id}/screenplay.json",
            "storyboard": f"episodes/{ep_id}/storyboard.json",
            "asset_registry": "assets/registry.json",
            "registry": "assets/registry.json",
            "art_bible": "assets/art/art_bible.json",
            "edit_list": f"episodes/{ep_id}/edit/edit_list.json",
            "dialogue_timing": f"episodes/{ep_id}/edit/dialogue_timing.json",
            "episode_qc": f"episodes/{ep_id}/episode_qc.json",
        }
        rel = mapping.get(name)
        return (proj.root / rel) if rel else None

    def read_doc(self, pid: str, name: str) -> Any:
        proj = self.resolve_project(pid)
        ep_id = proj.load_state().episode.episode_id
        path = self._doc_path(proj, ep_id, name)
        if path is None:
            raise WebError(404, f"未知文档: {name}")
        if not path.exists():
            raise WebError(404, "该阶段产物尚未生成")
        try:
            return read_json(path)
        except Exception as exc:
            raise WebError(500, f"读取失败: {exc}")

    def design_payload(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        registry = read_json(proj.asset_registry_path) if proj.asset_registry_path.exists() else None
        art_bible = read_json(proj.art_bible_path) if proj.art_bible_path.exists() else None
        characters: list[dict[str, Any]] = []
        if registry:
            for asset in registry.get("assets", []):
                if asset.get("type") == "character":
                    sp = proj.character_dir(asset["asset_id"]) / "sheet.json"
                    if sp.exists():
                        try:
                            characters.append(read_json(sp))
                        except Exception:
                            pass
        return {"registry": registry, "characters": characters, "art_bible": art_bible}

    # ------------------------------------------------------------------ #
    # Storyboard editing / production metadata
    # ------------------------------------------------------------------ #

    def _storyboard_editable(self, proj: Project, state: ProjectState) -> tuple[bool, str]:
        return editing.storyboard_editable(proj, state)

    def submit_storyboard(self, pid: str) -> dict[str, Any]:
        """Send an online-edited storyboard back to Gate A review (no regeneration)."""
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            try:
                return editing.submit_storyboard(proj, state)
            except editing.EditingError as exc:
                raise WebError(exc.status, exc.detail)

    def get_storyboard(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        state = proj.load_state()
        ep = state.episode
        path = proj.storyboard_path(ep.episode_id)
        if not path.exists():
            raise WebError(404, "分镜尚未生成")
        editable, reason = editing.storyboard_editable(proj, state)
        return {
            "storyboard": read_json(path),
            "editable": editable,
            "edit_reason": reason,
            "episode_id": ep.episode_id,
        }

    def update_storyboard_cut(self, pid: str, cut_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict) or not patch:
            raise WebError(422, "没有要修改的字段")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            try:
                res = editing.patch_storyboard_cut(proj, state, cut_id, patch)
            except editing.EditingError as exc:
                raise WebError(exc.status, exc.detail)
            return {"cut": res["cut"], "storyboard": res["storyboard"]}

    def update_storyboard_cuts(self, pid: str, patches: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Patch several cuts atomically (e.g. move duration from one cut to another)."""
        if not isinstance(patches, dict) or not patches:
            raise WebError(422, "没有要修改的字段")
        if not all(isinstance(k, str) and isinstance(v, dict) for k, v in patches.items()):
            raise WebError(422, "patches 必须是 {cut_id: patch} 对象")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            try:
                res = editing.patch_storyboard_cuts(proj, state, patches)
            except editing.EditingError as exc:
                raise WebError(exc.status, exc.detail)
            return {"cuts": res["cuts"], "storyboard": res["storyboard"], "diff": res["diff"]}

    # ------------------------------------------------------------------ #
    # Design (settings) online editing — Gate B window
    # ------------------------------------------------------------------ #

    def get_design(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        state = proj.load_state()
        payload = self.design_payload(pid)
        editable, reason = editing.design_editable(proj, state)
        payload.update({"editable": editable, "edit_reason": reason})
        return payload

    def update_design_character(self, pid: str, character_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict) or not patch:
            raise WebError(422, "没有要修改的字段")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            try:
                return editing.patch_character_sheet(proj, state, character_id, patch)
            except editing.EditingError as exc:
                raise WebError(exc.status, exc.detail)

    def update_design_art(self, pid: str, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict) or not patch:
            raise WebError(422, "没有要修改的字段")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            try:
                return editing.patch_art_bible(proj, state, patch)
            except editing.EditingError as exc:
                raise WebError(exc.status, exc.detail)

    def submit_design(self, pid: str) -> dict[str, Any]:
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            try:
                return editing.submit_design(proj, state)
            except editing.EditingError as exc:
                raise WebError(exc.status, exc.detail)

    # ------------------------------------------------------------------ #
    # AI assistant chat ("对话端口")
    # ------------------------------------------------------------------ #

    def chat_get(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        return assistant.get_chat(proj)

    def chat_post(self, pid: str, message: str, context: dict[str, Any] | None = None, provider: str = "mock") -> dict[str, Any]:
        if not isinstance(message, str) or not message.strip():
            raise WebError(422, "消息不能为空")
        if len(message) > assistant.MAX_MESSAGE_CHARS:
            raise WebError(422, f"消息过长（上限 {assistant.MAX_MESSAGE_CHARS} 字符）")
        ctx = context if isinstance(context, dict) else {}
        prov = str(provider or "mock").lower()
        if prov not in _PROVIDERS:
            raise WebError(422, f"不支持的 provider: {prov}")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            try:
                return assistant.respond(proj, message, ctx, prov)
            except AssistantError as exc:
                raise WebError(exc.status, exc.detail)

    def chat_apply(self, pid: str, proposal_id: str) -> dict[str, Any]:
        with self._mut(pid):
            proj = self.resolve_project(pid)
            try:
                return assistant.apply_proposal(proj, proposal_id)
            except AssistantError as exc:
                raise WebError(exc.status, exc.detail)

    def chat_dismiss(self, pid: str, proposal_id: str) -> dict[str, Any]:
        with self._mut(pid):
            proj = self.resolve_project(pid)
            try:
                return {"chat": assistant.dismiss_proposal(proj, proposal_id)}
            except AssistantError as exc:
                raise WebError(exc.status, exc.detail)

    def chat_clear(self, pid: str) -> dict[str, Any]:
        with self._mut(pid):
            proj = self.resolve_project(pid)
            return assistant.clear_chat(proj)

    # ------------------------------------------------------------------ #
    # Model provider / API access settings (「API 接入」)
    # ------------------------------------------------------------------ #

    def providers(self) -> dict[str, Any]:
        """Provider list + public (masked) config.  Never returns a raw API key."""
        return {
            "providers": [provider_settings.public_provider_info(n) for n in provider_settings.SUPPORTED_PROVIDERS],
            "settings_file": provider_settings.display_settings_path(),
        }

    def update_provider(self, name: str, patch: dict[str, Any]) -> dict[str, Any]:
        try:
            info = provider_settings.update_provider(name, patch)
        except provider_settings.ProviderSettingsError as exc:
            raise WebError(exc.status, str(exc))
        return {"provider": info, "settings_file": provider_settings.display_settings_path()}

    def clear_provider(self, name: str) -> dict[str, Any]:
        try:
            info = provider_settings.clear_provider(name)
        except provider_settings.ProviderSettingsError as exc:
            raise WebError(exc.status, str(exc))
        return {"provider": info, "settings_file": provider_settings.display_settings_path()}

    def test_provider(self, name: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            return provider_settings.ping_provider(name, overrides or {})
        except provider_settings.ProviderSettingsError as exc:
            raise WebError(exc.status, str(exc))

    def update_production(self, pid: str, cut_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise WebError(422, "无效的请求体")
        bad = [k for k in patch if k not in _ALLOWED_PRODUCTION_FIELDS]
        if bad:
            raise WebError(422, "不支持的生产管理字段: " + ", ".join(bad))
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            cut = state.episode.cuts.get(cut_id)
            if cut is None:
                raise WebError(404, f"cut {cut_id} 尚未实例化（需先通过 Gate A 与 Gate B）")
            limits = {"assignee": 80, "due_date": 40, "production_notes": 2000}
            for k, v in patch.items():
                if v is None:
                    v = ""
                if not isinstance(v, str):
                    raise WebError(422, f"{k} 必须是字符串")
                v = v.strip()
                if len(v) > limits[k]:
                    raise WebError(422, f"{k} 过长（上限 {limits[k]} 字符）")
                setattr(cut, k, v)
            proj.save_state(state)
            return cut.model_dump(mode="json")

    # ------------------------------------------------------------------ #
    # Cuts
    # ------------------------------------------------------------------ #

    def cut_list(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        state = proj.load_state()
        ep = state.episode
        ep_id = ep.episode_id
        sb_path = proj.storyboard_path(ep_id)
        if not sb_path.exists():
            return {"episode_id": ep_id, "instantiated": False, "cuts": []}
        sb = Storyboard.model_validate(read_json(sb_path))
        cuts: list[dict[str, Any]] = []
        for spec in sorted(sb.cuts, key=lambda c: c.order):
            cstate = ep.cuts.get(spec.cut_id)
            cdir = proj.cut_dir(spec.cut_id, ep_id)
            thumb = ""
            # Pick a representative composite frame (30% in) — f0000 is often a
            # fade-in from black and makes a poor thumbnail.
            frames_dir = cdir / "composite" / "frames"
            frame_pick = frames_dir / f"f{int(spec.duration_frames * 0.3):04d}.png"
            if frame_pick.exists():
                thumb = proj.rel(frame_pick)
            elif (cdir / "genga" / "genga.json").exists():
                try:
                    g = read_json(cdir / "genga" / "genga.json")
                    if g.get("drawings"):
                        thumb = g["drawings"][0].get("file", "")
                except Exception:
                    pass
            if not thumb and (cdir / "layout" / "layout.json").exists():
                try:
                    la = read_json(cdir / "layout" / "layout.json")
                    if la.get("files"):
                        thumb = la["files"][0]
                except Exception:
                    pass
            cuts.append(
                {
                    "cut": spec.model_dump(mode="json"),
                    "state": cstate.model_dump(mode="json") if cstate else None,
                    "thumb": thumb,
                }
            )
        return {
            "episode_id": ep_id,
            "instantiated": ep.cuts_instantiated,
            "cuts": cuts,
            "storyboard_editable": self._storyboard_editable(proj, state)[0],
            "storyboard_edit_reason": self._storyboard_editable(proj, state)[1],
        }

    def cut_detail(self, pid: str, cut_id: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        state = proj.load_state()
        ep = state.episode
        ep_id = ep.episode_id
        sb_path = proj.storyboard_path(ep_id)
        if not sb_path.exists():
            raise WebError(404, "分镜尚未生成")
        sb = Storyboard.model_validate(read_json(sb_path))
        spec = next((c for c in sb.cuts if c.cut_id == cut_id), None)
        if spec is None:
            raise WebError(404, f"cut 不存在: {cut_id}")
        cstate = ep.cuts.get(cut_id)
        cdir = proj.cut_dir(cut_id, ep_id)

        def _j(sub: str, fname: str) -> Any:
            p = cdir / sub / fname
            if not p.exists():
                return None
            try:
                return read_json(p)
            except Exception:
                return None

        layout = _j("layout", "layout.json")
        layout_qa = _j("layout", "layout_qa.json")
        genga = _j("genga", "genga.json")
        genga_qa = _j("genga", "genga_qa.json")
        timesheet = _j("genga", "timesheet.json")
        douga = _j("douga", "douga.json")
        douga_qa = _j("douga", "douga_qa.json")
        finish = _j("finish", "finish.json")
        finish_qa = _j("finish", "finish_qa.json")
        background = _j("background", "background.json")
        background_qa = _j("background", "background_qa.json")
        composite = _j("composite", "composite.json")
        composite_qa = _j("composite", "composite_qa.json")

        artifacts = {
            "layout": {"artifact": layout, "qa": layout_qa, "files": (layout or {}).get("files", [])},
            "genga": {"artifact": genga, "qa": genga_qa, "timesheet": timesheet},
            "douga": {"artifact": douga, "qa": douga_qa},
            "finish": {"artifact": finish, "qa": finish_qa},
            "background": {"artifact": background, "qa": background_qa},
            "composite": {
                "artifact": composite,
                "qa": composite_qa,
                "frames_dir": ((composite or {}).get("render_plan") or {}).get("frames_dir", ""),
                "duration_frames": ((composite or {}).get("render_plan") or {}).get("duration_frames", 0),
                "output_video": (composite or {}).get("output_video", ""),
            },
        }
        reviews = [
            r
            for r in read_jsonl(proj.reviews_path)
            if r.get("target_type") == "cut" and r.get("target_id") == cut_id
        ]
        return {
            "episode_id": ep_id,
            "cut": spec.model_dump(mode="json"),
            "state": cstate.model_dump(mode="json") if cstate else None,
            "artifacts": artifacts,
            "reviews": reviews,
        }

    def frame_context(self, pid: str, cut_id: str, frame: int) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        state = proj.load_state()
        ep_id = state.episode.episode_id
        # The cut must exist in the storyboard: cut_id becomes a filesystem path
        # component below, so an arbitrary value (e.g. "..\\..\\x") is rejected here.
        sb_path = proj.storyboard_path(ep_id)
        spec = None
        if sb_path.exists():
            try:
                sb = Storyboard.model_validate(read_json(sb_path))
                spec = next((c for c in sb.cuts if c.cut_id == cut_id), None)
            except Exception:
                spec = None
        if spec is None:
            raise WebError(404, f"分镜里没有 cut: {cut_id}")
        root = proj.root.resolve()
        ts_path = (proj.cut_stage_dir(spec.cut_id, "genga", ep_id) / "timesheet.json").resolve()
        try:
            ts_path.relative_to(root)
        except ValueError:
            raise WebError(404, f"分镜里没有 cut: {cut_id}")
        if not ts_path.exists():
            raise WebError(404, "律表尚未生成")
        try:
            ts = Timesheet.model_validate(read_json(ts_path))
        except ValidationError as exc:
            raise WebError(422, "律表读取失败: " + _first_validation_message(exc))
        except Exception as exc:
            raise WebError(422, f"律表读取失败: {exc}")
        try:
            ctx = ts_frame_context(ts, int(frame))
        except (ValueError, TypeError) as exc:
            raise WebError(422, str(exc))
        ctx.update(
            {
                "cut_id": spec.cut_id,
                "fps": ts.fps,
                "duration_frames": ts.duration_frames,
                "atmosphere": spec.atmosphere,
            }
        )
        return ctx

    # ------------------------------------------------------------------ #
    # Build stack ("从线稿往上搭") — layer stack + mechanism manifest
    # ------------------------------------------------------------------ #

    def build(self, pid: str, cut_id: str, frame: int | None = None) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        try:
            return build_mod.cut_build(proj, cut_id, frame)
        except KeyError:
            raise WebError(404, f"cut 不存在: {cut_id}")

    def mechanisms(self) -> dict[str, Any]:
        return build_mod.mechanisms()

    # ------------------------------------------------------------------ #
    # AI self-check: pinned issues, scan, fix, calibration
    # ------------------------------------------------------------------ #

    def _issue_call(self, fn):
        try:
            return fn()
        except issues_mod.IssueError as exc:
            raise WebError(exc.status, exc.detail)
        except editing.EditingError as exc:
            raise WebError(exc.status, exc.detail)

    def _known_cut(self, proj: Project, cut_id: str) -> None:
        state = proj.load_state()
        ep_id = state.episode.episode_id
        if issues_mod.cut_spec(proj, cut_id, ep_id) is None:
            raise WebError(404, f"cut 不存在: {cut_id}")

    def cut_issues(self, pid: str, cut_id: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        self._known_cut(proj, cut_id)
        return issues_mod.get_issues(proj, cut_id)

    def scan_issues(self, pid: str, cut_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        stage = payload.get("stage")
        if stage is not None and stage not in ("layout", "genga", "douga", "finish", "background", "composite"):
            raise WebError(422, f"不支持的阶段: {stage}")
        drawing_ref = payload.get("drawing_ref") or None
        with self._mut(pid):
            proj = self.resolve_project(pid)
            self._known_cut(proj, cut_id)
            res = self._issue_call(lambda: issues_mod.scan(proj, cut_id, stage, drawing_ref=drawing_ref))
            res["calibration"] = issues_mod.calibration_stats(proj)
            return res

    def add_issue(self, pid: str, cut_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise WebError(422, "无效的请求体")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            return self._issue_call(lambda: issues_mod.add_human_issue(proj, cut_id, payload))

    def fix_issue(self, pid: str, cut_id: str, issue_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        provider = str(payload.get("provider") or "mock").lower()
        if provider not in _PROVIDERS:
            raise WebError(422, f"不支持的 provider: {provider}")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            res = self._issue_call(lambda: issues_mod.fix_issue(proj, state, cut_id, issue_id, provider))
            res["calibration"] = issues_mod.calibration_stats(proj)
            return res

    def dismiss_issue(self, pid: str, cut_id: str, issue_id: str) -> dict[str, Any]:
        with self._mut(pid):
            proj = self.resolve_project(pid)
            return self._issue_call(lambda: issues_mod.dismiss_issue(proj, cut_id, issue_id))

    def fix_all_issues(self, pid: str, cut_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        provider = str(payload.get("provider") or "mock").lower()
        if provider not in _PROVIDERS:
            raise WebError(422, f"不支持的 provider: {provider}")
        with self._mut(pid):
            proj = self.resolve_project(pid)
            state = proj.load_state()
            res = self._issue_call(lambda: issues_mod.fix_all(proj, state, cut_id, provider))
            res["calibration"] = issues_mod.calibration_stats(proj)
            return res

    def selfcheck_report(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        stats = issues_mod.calibration_stats(proj)
        state = proj.load_state()
        ep_id = state.episode.episode_id
        per_cut: list[dict[str, Any]] = []
        for cid in sorted(state.episode.cuts.keys()):
            book = issues_mod.load_book(proj, cid, ep_id)
            open_items = [i for i in book.issues if i.status == "open"]
            per_cut.append(
                {
                    "cut_id": cid,
                    "open": len(open_items),
                    "blocking": sum(1 for i in open_items if i.severity == "S1"),
                    "fixed": sum(1 for i in book.issues if i.status == "fixed"),
                    "codes": sorted({i.code for i in open_items}),
                }
            )
        return {**stats, "cuts": per_cut}

    # ------------------------------------------------------------------ #
    # Reviews & reports
    # ------------------------------------------------------------------ #

    def apply_review(self, pid: str, payload: dict[str, Any]) -> dict[str, Any]:
        gate = str(payload.get("gate") or "")
        decision = str(payload.get("decision") or "")
        reviewer = str(payload.get("reviewer") or "").strip()
        if not reviewer:
            raise WebError(422, "请填写评审人")
        if decision not in ("approve", "request_changes"):
            raise WebError(422, "decision 必须是 approve 或 request_changes")
        if gate not in EPISODE_GATES and gate not in CUT_GATES:
            raise WebError(422, f"未知关口: {gate}")
        notes = str(payload.get("notes") or "")
        role = str(payload.get("role") or "")
        target_stage = payload.get("target_stage") or None
        cut_id = payload.get("cut_id") or None
        reopen = bool(payload.get("reopen", False))
        if decision == "approve" and reopen:
            raise WebError(422, "approve 不能与 reopen 同时使用")
        corrections: list[Correction] = []
        raw_corr = payload.get("corrections") or []
        if not isinstance(raw_corr, list):
            raise WebError(422, "corrections 必须是数组")
        for i, c in enumerate(raw_corr):
            if not isinstance(c, dict):
                raise WebError(422, f"corrections[{i}] 必须是对象")
            try:
                corrections.append(
                    Correction(
                        severity=c.get("severity", "red") if c.get("severity") in ("red", "yellow") else "red",
                        region=str(c.get("region", "") or ""),
                        drawing_ref=str(c.get("drawing_ref", "") or ""),
                        instruction=str(c.get("instruction", "") or ""),
                        target_stage=str(c.get("target_stage", "") or ""),
                    )
                )
            except ValidationError as exc:
                raise WebError(422, _first_validation_message(exc))
        with self._mut(pid):
            proj = self.resolve_project(pid)
            eng = Engine(proj)
            try:
                if gate in EPISODE_GATES:
                    if cut_id:
                        raise WebError(422, f"关口 {gate} 是剧集级关口，不应指定 cut_id")
                    if decision == "approve":
                        rec = eng.approve_episode_gate(gate, reviewer, role=role, notes=notes)
                    else:
                        rec = eng.request_changes_episode_gate(
                            gate, reviewer, notes=notes, target_stage=target_stage,
                            role=role, corrections=corrections, reopen=reopen,
                        )
                else:
                    if not cut_id:
                        raise WebError(422, f"关口 {gate} 是 cut 级关口，需要 cut_id")
                    if decision == "approve":
                        rec = eng.approve_cut_gate(cut_id, gate, reviewer, role=role, notes=notes)
                    else:
                        rec = eng.request_changes_cut_gate(
                            cut_id, gate, reviewer, notes=notes, target_stage=target_stage,
                            role=role, corrections=corrections, reopen=reopen,
                        )
            except WebError:
                raise
            except (ValueError, KeyError) as exc:
                status = 404 if isinstance(exc, KeyError) else 409
                raise WebError(status, str(exc))
            rec_dict = rec.model_dump(mode="json")
            # self-supervision: join the human verdict with the AI issue state at this moment
            try:
                issues_mod.record_review_calibration(proj, rec_dict)
            except Exception:
                pass
            return rec_dict

    def reviews_list(self, pid: str) -> list[dict[str, Any]]:
        proj = self.resolve_project(pid)
        return read_jsonl(proj.reviews_path)

    def ledger(self, pid: str) -> list[dict[str, Any]]:
        proj = self.resolve_project(pid)
        return read_jsonl(proj.ledger_path)

    def runs(self, pid: str) -> list[dict[str, Any]]:
        proj = self.resolve_project(pid)
        return read_jsonl(proj.runs_path)

    def report(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        return build_report(proj)

    def validate(self, pid: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        results = validate_project(proj)
        failed = [r for r in results if not r["ok"] and not r.get("skipped")]
        return {"ok": not failed, "results": results, "failed": len(failed)}

    def gates_meta(self) -> dict[str, Any]:
        path = CHECKLISTS_DIR / "gates.yaml"
        data: dict[str, Any] = {}
        if path.exists():
            try:
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            except Exception:
                data = {}
        return {"gates": data.get("gates", {}), "labels": GATE_LABELS}

    # ------------------------------------------------------------------ #
    # Run jobs
    # ------------------------------------------------------------------ #

    def _run_engine(self, pid: str, provider_name: str, auto_approve: bool, reviewer: str) -> dict[str, Any]:
        proj = self.resolve_project(pid)
        try:
            provider = get_provider(provider_name)
        except ProviderError as exc:
            raise RuntimeError(f"无法初始化 provider {provider_name}: {exc}")
        eng = Engine(proj, provider=provider, auto_approve=auto_approve, reviewer=reviewer or "web-director")
        return eng.run()

    def start_run(self, pid: str, payload: dict[str, Any]) -> dict[str, Any]:
        provider_name = str(payload.get("provider") or "mock").lower()
        if provider_name not in _PROVIDERS:
            raise WebError(422, f"不支持的 provider: {provider_name}")
        self.resolve_project(pid)  # existence
        auto_approve = bool(payload.get("auto_approve", False))
        if auto_approve and provider_name != "mock":
            raise WebError(422, "auto_approve（自动演示）仅支持 mock provider")
        reviewer = str(payload.get("reviewer") or "web-director")
        lock = self._acquire(pid)
        try:
            job = self._spawn_job(
                pid,
                "run",
                lambda: self._run_engine(pid, provider_name, auto_approve, reviewer),
                release_lock=lock,
            )
        except Exception:
            lock.release()
            raise
        return job

    # ------------------------------------------------------------------ #
    # File access
    # ------------------------------------------------------------------ #

    def file_path(self, pid: str, rel: str) -> Path:
        proj = self.resolve_project(pid)
        if not rel or "\x00" in rel:
            raise WebError(400, "无效的路径")
        p = Path(rel)
        if p.is_absolute():
            raise WebError(400, "只允许项目内相对路径")
        target = (proj.root / p).resolve()
        try:
            target.relative_to(proj.root)
        except ValueError:
            raise WebError(403, "路径越界")
        if not target.exists() or not target.is_file():
            raise WebError(404, "文件不存在")
        return target
