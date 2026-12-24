"""Project layout, I/O helpers and project scaffolding (`sakuga init`)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

import yaml

from . import SCHEMA_VERSION
from .models import (
    ProjectSpec,
    ProjectState,
    SourceEntry,
    SourceIndex,
)
from .state import new_project_state, utc_now

# --------------------------------------------------------------------------- #
# Low-level helpers
# --------------------------------------------------------------------------- #


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slugify(text: str) -> str:
    s = re.sub(r"[^0-9A-Za-z]+", "-", text).strip("-").lower()
    return s or "item"


def write_json(path: Path, obj: Any) -> None:
    """Atomically write a pydantic model or plain dict/list as pretty UTF-8 JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(obj, "model_dump"):
        data = obj.model_dump(mode="json")
    else:
        data = obj
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tmp.replace(path)  # os.replace: atomic on the same filesystem


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_versioned_json(path: Path, obj: Any, version: int) -> None:
    """Write the latest JSON and keep an immutable ``<stem>_v<n>.json`` copy.

    This keeps old artifact versions resolvable after a rework (the ``*.json``
    pointer is overwritten, the versioned copies are never modified).
    """
    write_json(path, obj)
    vp = path.with_name(f"{path.stem}_v{version}{path.suffix}")
    if vp != path:
        write_json(vp, obj)


def append_jsonl(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(obj, "model_dump"):
        obj = obj.model_dump(mode="json")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def dump_yaml(data: Any) -> str:
    if hasattr(data, "model_dump"):
        data = data.model_dump(mode="json")
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def next_version(path: Path, key: str = "version") -> int:
    """Next artifact version by reading the existing JSON file (1 if missing)."""
    if path.exists():
        try:
            return int(read_json(path).get(key, 0)) + 1
        except Exception:
            pass
    return 1


# --------------------------------------------------------------------------- #
# Project container
# --------------------------------------------------------------------------- #


class Project:
    """A SAKUGA production folder (created by ``sakuga init``)."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        if not (self.root / "project.yaml").exists():
            raise FileNotFoundError(
                f"{self.root} is not a SAKUGA project (project.yaml missing)"
            )

    # -- spec & state -------------------------------------------------------

    @property
    def spec_path(self) -> Path:
        return self.root / "project.yaml"

    @property
    def spec(self) -> ProjectSpec:
        data = yaml.safe_load(self.spec_path.read_text(encoding="utf-8"))
        return ProjectSpec.model_validate(data)

    def save_spec(self, spec: ProjectSpec) -> None:
        self.spec_path.write_text(dump_yaml(spec), encoding="utf-8")

    @property
    def state_path(self) -> Path:
        return self.root / "state" / "state.json"

    def load_state(self) -> ProjectState:
        if not self.state_path.exists():
            st = new_project_state(self.spec.project_id)
            self.save_state(st)
            return st
        return ProjectState.model_validate(read_json(self.state_path))

    def save_state(self, state: ProjectState) -> None:
        state.updated_at = utc_now()
        write_json(self.state_path, state)

    # -- paths ----------------------------------------------------------------

    @property
    def sources_dir(self) -> Path:
        return self.root / "sources"

    @property
    def source_index_path(self) -> Path:
        return self.sources_dir / "index.json"

    @property
    def source_analysis_path(self) -> Path:
        return self.root / "analysis" / "source_analysis.json"

    @property
    def story_bible_path(self) -> Path:
        return self.root / "bible" / "story_bible.json"

    @property
    def series_plan_path(self) -> Path:
        return self.root / "bible" / "series_plan.json"

    @property
    def asset_registry_path(self) -> Path:
        return self.root / "assets" / "registry.json"

    def character_dir(self, asset_id: str) -> Path:
        return self.root / "assets" / "characters" / asset_id

    @property
    def art_bible_path(self) -> Path:
        return self.root / "assets" / "art" / "art_bible.json"

    def episode_dir(self, episode_id: str = "ep01") -> Path:
        return self.root / "episodes" / episode_id

    def screenplay_path(self, episode_id: str = "ep01") -> Path:
        return self.episode_dir(episode_id) / "screenplay.json"

    def storyboard_path(self, episode_id: str = "ep01") -> Path:
        return self.episode_dir(episode_id) / "storyboard.json"

    def edit_dir(self, episode_id: str = "ep01") -> Path:
        return self.episode_dir(episode_id) / "edit"

    def episode_qc_path(self, episode_id: str = "ep01") -> Path:
        return self.episode_dir(episode_id) / "episode_qc.json"

    def episode_video_path(self, episode_id: str = "ep01") -> Path:
        return self.episode_dir(episode_id) / "episode.mp4"

    def cut_dir(self, cut_id: str, episode_id: str = "ep01") -> Path:
        return self.episode_dir(episode_id) / "cuts" / cut_id

    def cut_stage_dir(self, cut_id: str, stage: str, episode_id: str = "ep01") -> Path:
        return self.cut_dir(cut_id, episode_id) / stage

    def rel(self, path: Path) -> str:
        """Project-relative POSIX path (what artifacts store)."""
        try:
            return path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def abs(self, rel_path: str) -> Path:
        return (self.root / rel_path).resolve()

    # -- logs & reviews --------------------------------------------------------

    @property
    def reviews_path(self) -> Path:
        return self.root / "reviews" / "reviews.jsonl"

    @property
    def ledger_path(self) -> Path:
        return self.root / "logs" / "ledger.jsonl"

    @property
    def runs_path(self) -> Path:
        return self.root / "logs" / "runs.jsonl"

    # -- source index ----------------------------------------------------------

    def load_source_index(self) -> SourceIndex:
        if not self.source_index_path.exists():
            return SourceIndex()
        return SourceIndex.model_validate(read_json(self.source_index_path))

    def save_source_index(self, idx: SourceIndex) -> None:
        write_json(self.source_index_path, idx)

    def next_source_id(self) -> str:
        idx = self.load_source_index()
        nums = []
        for s in idx.sources:
            m = re.search(r"(\d+)$", s.source_id)
            if m:
                nums.append(int(m.group(1)))
        return f"SRC-{max(nums, default=0) + 1:03d}"


# --------------------------------------------------------------------------- #
# Scaffolding & intake
# --------------------------------------------------------------------------- #

DIRS = [
    "sources",
    "analysis",
    "bible",
    "assets/characters",
    "assets/art",
    "episodes/ep01/cuts",
    "reviews",
    "logs",
    "state",
]


def init_project(
    root: str | Path,
    title: str,
    *,
    project_id: str | None = None,
    kind: str = "original",
    logline: str = "",
    target_audience: str = "",
    fps: int = 24,
    width: int = 1920,
    height: int = 1080,
    animation_tier: str = "limited",
    target_runtime_sec: int = 60,
    episode_count: int = 1,
) -> Project:
    root = Path(root).resolve()
    if (root / "project.yaml").exists():
        raise FileExistsError(f"a project already exists at {root}")
    root.mkdir(parents=True, exist_ok=True)
    for d in DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)

    pid = project_id or slugify(root.name)
    spec = ProjectSpec(
        project_id=pid,
        title=title,
        kind=kind,  # type: ignore[arg-type]
        logline=logline,
        target_audience=target_audience,
        format={
            "fps": fps,
            "width": width,
            "height": height,
            "animation_tier": animation_tier,
            "target_runtime_sec": target_runtime_sec,
            "episode_count": episode_count,
        },
        created_at=utc_now(),
    )
    (root / "project.yaml").write_text(dump_yaml(spec), encoding="utf-8")
    proj = Project(root)
    proj.save_state(new_project_state(pid))
    proj.save_source_index(SourceIndex())
    return proj


_KIND_BY_EXT = {
    ".txt": "novel",
    ".md": "novel",
    ".docx": "novel",
    ".pdf": "manga",
    ".png": "reference",
    ".jpg": "reference",
    ".jpeg": "reference",
    ".webp": "reference",
}


def add_source(
    project: Project,
    path: str | Path,
    *,
    kind: str | None = None,
    notes: str = "",
    source_id: str | None = None,
) -> SourceEntry:
    """Copy a source file into ``sources/`` and register it with a sha256."""
    src = Path(path).resolve()
    if not src.exists():
        raise FileNotFoundError(src)
    if kind is None:
        kind = _KIND_BY_EXT.get(src.suffix.lower(), "other")
    idx = project.load_source_index()
    sid = source_id or project.next_source_id()
    dest_name = f"{sid}__{src.name}"
    dest = project.sources_dir / dest_name
    shutil.copy2(src, dest)
    data = dest.read_bytes()
    entry = SourceEntry(
        source_id=sid,
        kind=kind,  # type: ignore[arg-type]
        filename=project.rel(dest),
        sha256=sha256_bytes(data),
        bytes=len(data),
        added_at=utc_now(),
        notes=notes,
    )
    idx.sources.append(entry)
    project.save_source_index(idx)
    return entry


def write_source_text(
    project: Project,
    text: str,
    filename: str,
    *,
    kind: str = "novel",
    notes: str = "",
) -> SourceEntry:
    """Write an in-memory text into ``sources/`` and register it."""
    idx = project.load_source_index()
    sid = project.next_source_id()
    dest = project.sources_dir / f"{sid}__{filename}"
    dest.write_text(text, encoding="utf-8")
    data = dest.read_bytes()
    entry = SourceEntry(
        source_id=sid,
        kind=kind,  # type: ignore[arg-type]
        filename=project.rel(dest),
        sha256=sha256_bytes(data),
        bytes=len(data),
        added_at=utc_now(),
        notes=notes,
    )
    idx.sources.append(entry)
    project.save_source_index(idx)
    return entry


def extract_text(path: Path) -> str | None:
    """Best-effort plain-text extraction for source files.

    Supported offline: ``.txt`` / ``.md`` (UTF-8) and ``.docx`` (text of
    ``word/document.xml``). PDF / images return ``None`` — they need page-level
    OCR/VLM preprocessing before P1 (see docs/03 §2.2); this is an M1 TODO.
    """
    suf = path.suffix.lower()
    if suf in (".txt", ".md"):
        return path.read_text(encoding="utf-8", errors="replace")
    if suf == ".docx":
        try:
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", errors="replace")
        except Exception:
            return None
        paras: list[str] = []
        for para in xml.split("</w:p>"):
            texts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", para, flags=re.S)
            if texts:
                line = "".join(texts)
                line = (
                    line.replace("&amp;", "&")
                    .replace("&lt;", "<")
                    .replace("&gt;", ">")
                    .replace("&quot;", '"')
                    .replace("&apos;", "'")
                )
                paras.append(line)
        return "\n".join(paras)
    return None


def read_source_preview(project: Project, max_chars: int = 12000) -> str:
    """Concatenate extracted source text for provider grounding.

    Text sources are trimmed to ``max_chars`` **with an explicit truncation
    notice**; binaries without extraction are labelled so the model does not
    pretend to have read them.
    """
    idx = project.load_source_index()
    chunks: list[str] = []
    budget = max_chars
    for s in idx.sources:
        p = project.abs(s.filename)
        txt = extract_text(p)
        if txt is None:
            chunks.append(
                f"### {s.source_id} ({s.kind}) {p.name} "
                "[binary source: 未提取文本；漫画/PDF/图片需先做页级 OCR/VLM 预处理，见 docs/03 §2.2]"
            )
            continue
        if budget <= 0:
            chunks.append(
                f"### {s.source_id} ({s.kind}) {p.name} ({len(txt)} chars) "
                "[skipped: preview budget exhausted]"
            )
            continue
        take = txt[:budget]
        notice = ""
        if len(take) < len(txt):
            notice = f"\n... [truncated: {len(txt) - len(take)} chars omitted; max_chars={max_chars}]"
        chunks.append(
            f"### {s.source_id} ({s.kind}) {p.name} ({len(txt)} chars total)\n{take}{notice}"
        )
        budget -= len(take)
    return "\n\n".join(chunks)
