"""Artifact validation against the canonical pydantic models."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from .models import (
    ArtBible,
    AssetRegistry,
    AutoQAReport,
    BackgroundArtifact,
    CharacterSheet,
    CompositeArtifact,
    DougaArtifact,
    EditList,
    EpisodeState,
    FinishArtifact,
    GengaArtifact,
    LayoutArtifact,
    LedgerEntry,
    ProjectSpec,
    ProjectState,
    ReviewRecord,
    SeriesPlan,
    SourceAnalysis,
    SourceIndex,
    StoryBible,
    Storyboard,
    Screenplay,
    Timesheet,
)
from .project import Project, read_json, read_jsonl
from .render import find_ffmpeg


def _check(path: Path, model: type[BaseModel], root: Path) -> dict[str, Any]:
    rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
    if not path.exists():
        return {"path": rel, "ok": True, "skipped": True}
    try:
        data = read_json(path)
        model.model_validate(data)
        return {"path": rel, "ok": True, "model": model.__name__}
    except Exception as e:
        return {"path": rel, "ok": False, "model": model.__name__, "error": str(e)[:400]}


def _check_media(project: Project, refs: list[str], label: str) -> dict[str, Any]:
    missing = [r for r in refs if r and not project.abs(r).exists()]
    return {
        "path": label,
        "ok": not missing,
        "model": "MediaFiles",
        "error": ("missing: " + ", ".join(missing[:8])) if missing else "",
    }


def _check_cut_media(project: Project, cdir: Path, cid: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def _load(sub: str, fname: str, model: type[BaseModel]):
        p = cdir / sub / fname
        if not p.exists():
            return None
        try:
            return model.model_validate(read_json(p))
        except Exception:
            return None

    layout = _load("layout", "layout.json", LayoutArtifact)
    if layout is not None:
        out.append(_check_media(project, list(layout.files), f"{cid}:layout media"))
    genga = _load("genga", "genga.json", GengaArtifact)
    if genga is not None:
        refs = [d.file for d in genga.drawings] + ([genga.timesheet_file] if genga.timesheet_file else [])
        out.append(_check_media(project, refs, f"{cid}:genga media"))
    douga = _load("douga", "douga.json", DougaArtifact)
    if douga is not None:
        out.append(_check_media(project, [d.file for d in douga.drawings], f"{cid}:douga media"))
    finish = _load("finish", "finish.json", FinishArtifact)
    if finish is not None:
        out.append(_check_media(project, [f.file for d in finish.drawings for f in d.files], f"{cid}:finish media"))
    bg = _load("background", "background.json", BackgroundArtifact)
    if bg is not None:
        out.append(_check_media(project, [l.file for l in bg.layers], f"{cid}:background media"))
    comp = _load("composite", "composite.json", CompositeArtifact)
    if comp is not None:
        refs = []
        if comp.output_video:
            refs.append(comp.output_video)
            frames_dir = project.abs(comp.render_plan.frames_dir) if comp.render_plan.frames_dir else (cdir / "composite" / "frames")
            n = len(list(frames_dir.glob("f*.png"))) if frames_dir.exists() else 0
            out.append({
                "path": f"{cid}:composite frames",
                "ok": frames_dir.exists() and n == comp.render_plan.duration_frames,
                "model": "MediaFiles",
                "error": "" if frames_dir.exists() and n == comp.render_plan.duration_frames else f"frames {n}/{comp.render_plan.duration_frames} in {frames_dir}",
            })
        elif find_ffmpeg():
            out.append({
                "path": f"{cid}:composite media",
                "ok": False,
                "model": "MediaFiles",
                "error": "composite.output_video is empty although ffmpeg is available",
            })
        out.append(_check_media(project, refs, f"{cid}:composite media"))
    return out


def validate_project(project: Project) -> list[dict[str, Any]]:
    root = project.root
    results: list[dict[str, Any]] = []

    # project.yaml
    try:
        spec = project.spec
        results.append({"path": "project.yaml", "ok": True, "model": "ProjectSpec"})
    except Exception as e:
        results.append({"path": "project.yaml", "ok": False, "model": "ProjectSpec", "error": str(e)[:400]})
        return results

    fixed: list[tuple[Path, type[BaseModel]]] = [
        (root / "state" / "state.json", ProjectState),
        (project.source_index_path, SourceIndex),
        (project.source_analysis_path, SourceAnalysis),
        (project.story_bible_path, StoryBible),
        (project.series_plan_path, SeriesPlan),
        (project.asset_registry_path, AssetRegistry),
        (project.art_bible_path, ArtBible),
    ]
    ep = EpisodeState()
    if project.state_path.exists():
        try:
            ep = ProjectState.model_validate(read_json(project.state_path)).episode
        except Exception:
            ep = EpisodeState()  # the failed state.json check is reported in `fixed`
    ep_id = ep.episode_id
    fixed += [
        (project.screenplay_path(ep_id), Screenplay),
        (project.storyboard_path(ep_id), Storyboard),
        (project.edit_dir(ep_id) / "edit_list.json", EditList),
        (project.episode_qc_path(ep_id), AutoQAReport),
    ]
    for p, m in fixed:
        results.append(_check(p, m, root))

    # character sheets & asset files existence
    reg_path = project.asset_registry_path
    if reg_path.exists():
        try:
            reg = AssetRegistry.model_validate(read_json(reg_path))
            for asset in reg.by_type("character"):
                sp = project.character_dir(asset.asset_id) / "sheet.json"
                results.append(_check(sp, CharacterSheet, root))
            missing = []
            for asset in reg.assets:
                for ver in asset.versions:
                    for f in ver.files:
                        if not project.abs(f.file).exists():
                            missing.append(f.file)
            results.append(
                {"path": "assets/registry.json#files", "ok": not missing, "model": "AssetFiles",
                 "error": ("missing: " + ", ".join(missing[:8])) if missing else ""}
            )
        except Exception:
            pass

    # per-cut artifacts for instantiated cuts
    for cid in ep.cuts:
        cdir = project.cut_dir(cid, ep_id)
        pairs: list[tuple[Path, type[BaseModel]]] = [
            (cdir / "layout" / "layout.json", LayoutArtifact),
            (cdir / "layout" / "layout_qa.json", AutoQAReport),
            (cdir / "genga" / "genga.json", GengaArtifact),
            (cdir / "genga" / "timesheet.json", Timesheet),
            (cdir / "genga" / "genga_qa.json", AutoQAReport),
            (cdir / "douga" / "douga.json", DougaArtifact),
            (cdir / "douga" / "douga_qa.json", AutoQAReport),
            (cdir / "finish" / "finish.json", FinishArtifact),
            (cdir / "finish" / "finish_qa.json", AutoQAReport),
            (cdir / "background" / "background.json", BackgroundArtifact),
            (cdir / "background" / "background_qa.json", AutoQAReport),
            (cdir / "composite" / "composite.json", CompositeArtifact),
            (cdir / "composite" / "composite_qa.json", AutoQAReport),
        ]
        for p, m in pairs:
            results.append(_check(p, m, root))
        results.extend(_check_cut_media(project, cdir, cid))

    # episode-level media referenced by the edit list
    edit_path = project.edit_dir(ep_id) / "edit_list.json"
    if edit_path.exists():
        try:
            el = EditList.model_validate(read_json(edit_path))
            if el.output_video:
                results.append(_check_media(project, [el.output_video], "episode:output video"))
        except Exception:
            pass

    # jsonl logs (tolerate malformed lines / unreadable files: report, never crash)
    for fname, model in (("reviews/reviews.jsonl", ReviewRecord), ("logs/ledger.jsonl", LedgerEntry)):
        p = root / fname
        if not p.exists():
            continue
        bad = 0
        err = ""
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except Exception as e:
            results.append({"path": fname, "ok": False, "model": model.__name__, "error": str(e)[:200]})
            continue
        for i, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                model.model_validate(json.loads(line))
            except Exception as e:
                bad += 1
                err = f"line {i + 1}: {str(e)[:200]}"
                break
        results.append({"path": fname, "ok": bad == 0, "model": model.__name__, "error": err})

    return results


def summarize(results: list[dict[str, Any]]) -> str:
    checked = [r for r in results if not r.get("skipped")]
    failed = [r for r in checked if not r["ok"]]
    lines = [f"校验完成：{len(checked)} 项，通过 {len(checked) - len(failed)}，失败 {len(failed)}"]
    for r in failed:
        lines.append(f"  ✗ {r['path']} ({r.get('model', '')}): {r.get('error', '')}")
    return "\n".join(lines)
