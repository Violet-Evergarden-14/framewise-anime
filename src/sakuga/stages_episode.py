"""Episode-level (pre-production + assembly) stage implementations."""

from __future__ import annotations

from types import SimpleNamespace

from .context import StageContext
from .models import (
    ArtBible,
    Asset,
    AssetFile,
    AssetRegistry,
    AssetVersion,
    CharacterBibleEntry,
    CharacterSheet,
    CompositeArtifact,
    EditEntry,
    EditList,
    Provenance,
    SeriesPlan,
    SheetImage,
    SourceAnalysis,
    StoryBible,
    Storyboard,
    Screenplay,
    Timesheet,
)
from .project import extract_text, next_version, read_json, read_source_preview, write_json, write_versioned_json
from .providers.base import ImageRequest
from .qa import check, file_exists, image_readable, make_report
from .render import concat_videos, find_ffmpeg, probe_video
from .state import utc_now

EXPRESSIONS = ["平静", "微笑", "惊讶"]
TURNAROUND_VIEWS = ["front", "side", "back"]


def _strip(data: dict, *keys: str) -> dict:
    return {k: v for k, v in data.items() if k not in keys}


def _upsert_asset_version(asset: Asset, ver: AssetVersion) -> None:
    """Replace an existing version entry with the same number, or append."""
    for i, existing in enumerate(asset.versions):
        if existing.version == ver.version:
            asset.versions[i] = ver
            return
    asset.versions.append(ver)


def load_registry(project) -> AssetRegistry:
    if project.asset_registry_path.exists():
        return AssetRegistry.model_validate(read_json(project.asset_registry_path))
    return AssetRegistry(project_id=project.spec.project_id)


def load_character_sheets(project) -> dict[str, CharacterSheet]:
    reg = load_registry(project)
    out: dict[str, CharacterSheet] = {}
    for asset in reg.by_type("character"):
        p = project.character_dir(asset.asset_id) / "sheet.json"
        if p.exists():
            sheet = CharacterSheet.model_validate(read_json(p))
            out[sheet.character_id] = sheet
    return out


# --------------------------------------------------------------------------- #
# P1 — source analysis
# --------------------------------------------------------------------------- #


def run_source_analysis(ctx: StageContext) -> None:
    project = ctx.project
    idx = project.load_source_index()
    manifest = []
    for s in idx.sources:
        txt = extract_text(project.abs(s.filename))
        manifest.append(
            {
                "source_id": s.source_id,
                "kind": s.kind,
                "filename": s.filename,
                "text_chars": len(txt) if txt is not None else None,
            }
        )
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "sources_preview": read_source_preview(project),
        "source_ids": [s.source_id for s in idx.sources],
        "sources_manifest": manifest,
    }
    res = ctx.llm(
        "source_analysis",
        payload,
        target_id=ctx.episode_id,
        schema_name="SourceAnalysis",
        title=ctx.spec.title,
        sources_preview=payload["sources_preview"],
    )
    data = _strip(res.data, "schema_version", "project_id", "provenance")
    sa = SourceAnalysis(project_id=ctx.spec.project_id, provenance=ctx.provenance(res), **data)
    write_json(project.source_analysis_path, sa)


# --------------------------------------------------------------------------- #
# P2 — adaptation: story bible + series plan
# --------------------------------------------------------------------------- #


def run_adaptation(ctx: StageContext) -> None:
    project = ctx.project
    sa = SourceAnalysis.model_validate(read_json(project.source_analysis_path))
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "source_analysis": sa.model_dump(mode="json"),
    }
    res = ctx.llm(
        "adaptation",
        payload,
        target_id=ctx.episode_id,
        schema_name="AdaptationPlan",
        title=ctx.spec.title,
        logline=sa.logline,
    )
    prov = ctx.provenance(res)
    sb_data = _strip(res.data.get("story_bible", {}), "schema_version", "project_id", "provenance")
    sp_data = _strip(res.data.get("series_plan", {}), "schema_version", "project_id", "provenance")
    bible = StoryBible(project_id=ctx.spec.project_id, provenance=prov, **sb_data)
    plan = SeriesPlan(project_id=ctx.spec.project_id, provenance=prov, **sp_data)
    write_json(project.story_bible_path, bible)
    write_json(project.series_plan_path, plan)


# --------------------------------------------------------------------------- #
# P3 — screenplay
# --------------------------------------------------------------------------- #


def run_screenplay(ctx: StageContext) -> None:
    project = ctx.project
    sa = SourceAnalysis.model_validate(read_json(project.source_analysis_path))
    bible = StoryBible.model_validate(read_json(project.story_bible_path))
    plan = SeriesPlan.model_validate(read_json(project.series_plan_path))
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "source_analysis": sa.model_dump(mode="json"),
        "story_bible": bible.model_dump(mode="json"),
        "series_plan": plan.model_dump(mode="json"),
        "episode_id": ctx.episode_id,
    }
    res = ctx.llm(
        "screenplay",
        payload,
        target_id=ctx.episode_id,
        schema_name="Screenplay",
        title=ctx.spec.title,
        episode_id=ctx.episode_id,
    )
    data = _strip(res.data, "schema_version", "project_id", "provenance", "episode_id")
    sp = Screenplay(
        project_id=ctx.spec.project_id,
        episode_id=ctx.episode_id,
        provenance=ctx.provenance(res),
        **data,
    )
    write_json(project.screenplay_path(ctx.episode_id), sp)


# --------------------------------------------------------------------------- #
# P4 — storyboard (cut list)
# --------------------------------------------------------------------------- #


def run_storyboard(ctx: StageContext) -> None:
    project = ctx.project
    sp = Screenplay.model_validate(read_json(project.screenplay_path(ctx.episode_id)))
    bible = StoryBible.model_validate(read_json(project.story_bible_path))
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "screenplay": sp.model_dump(mode="json"),
        "story_bible": bible.model_dump(mode="json"),
        "episode_id": ctx.episode_id,
    }
    res = ctx.llm(
        "storyboard",
        payload,
        target_id=ctx.episode_id,
        schema_name="Storyboard",
        title=ctx.spec.title,
        episode_id=ctx.episode_id,
        target_frames=int(ctx.spec.format.target_runtime_sec * ctx.spec.format.fps),
    )
    data = _strip(res.data, "schema_version", "project_id", "provenance", "episode_id")
    sb = Storyboard(
        project_id=ctx.spec.project_id,
        episode_id=ctx.episode_id,
        fps=ctx.spec.format.fps,
        provenance=ctx.provenance(res),
        **data,
    )
    target_frames = int(round(ctx.spec.format.target_runtime_sec * ctx.spec.format.fps))
    if sb.total_duration_frames != target_frames:
        raise ValueError(
            f"storyboard total_duration_frames={sb.total_duration_frames} != "
            f"target_runtime_sec*fps={target_frames}; adjust cut durations so the cut list "
            f"matches the project format"
        )
    write_json(project.storyboard_path(ctx.episode_id), sb)


# --------------------------------------------------------------------------- #
# P5 — design: character sheets, art bible, asset registry
# --------------------------------------------------------------------------- #


def run_design(ctx: StageContext) -> None:
    project = ctx.project
    sa = SourceAnalysis.model_validate(read_json(project.source_analysis_path))
    bible = StoryBible.model_validate(read_json(project.story_bible_path))
    fmt = ctx.spec.format
    attempt = ctx.state.episode.reworks.get("design", 0) + 1
    sa_chars = {c.character_id: c for c in sa.characters}

    registry = load_registry(project)
    assets_by_id = {a.asset_id: a for a in registry.assets}

    # --- characters --------------------------------------------------------
    for entry in bible.characters:
        payload = {
            "project": ctx.spec.model_dump(mode="json"),
            "character": entry.model_dump(mode="json"),
            "style_guide": bible.style_guide.model_dump(mode="json"),
            "source_character": sa_chars[entry.character_id].model_dump(mode="json")
            if entry.character_id in sa_chars
            else None,
        }
        res = ctx.llm(
            "character_design",
            payload,
            target_id=entry.character_id,
            schema_name="CharacterDesign",
            name=entry.name,
            role=entry.role,
        )
        data = _strip(res.data, "schema_version", "project_id", "provenance", "version")
        # Ensure ids are consistent regardless of what the model returned.
        data["asset_id"] = entry.character_id
        data["character_id"] = entry.character_id
        data["name"] = data.get("name") or entry.name
        data["role"] = data.get("role") or entry.role

        sheet_dir = project.character_dir(entry.character_id)
        sheet_path = sheet_dir / "sheet.json"
        version = next_version(sheet_path)
        sheet = CharacterSheet(
            provenance=ctx.provenance(res, attempt=attempt),
            version=version,
            **data,
        )
        palette_dict = {c.slot: c.hex for c in sheet.palette}
        files: list[AssetFile] = []

        # turnaround views (front first; later views reference the front view)
        turnaround: list[SheetImage] = []
        front_ref = ""
        for i, view in enumerate(TURNAROUND_VIEWS):
            out = sheet_dir / f"v{version}_{view}.png"
            ctx.image(
                ImageRequest(
                    kind="character_sheet",
                    label=f"{sheet.name} · {view}",
                    prompt=f"{sheet.prompt_positive}, turnaround {view} view, full body",
                    out_path=out,
                    width=768,
                    height=512,
                    refs=[front_ref] if front_ref else [],
                    seed=i + 1,
                    meta={
                        "label": f"{sheet.name} · {view}",
                        "palette": palette_dict,
                        "variant": i,
                        "version": version,
                    },
                ),
                stage="character_design",
                target_id=entry.character_id,
            )
            rel = project.rel(out)
            if i == 0:
                front_ref = rel
            turnaround.append(SheetImage(label=view, file=rel))
            files.append(AssetFile(file=rel, kind="turnaround", note=view))

        # expressions (reference the front view for face identity)
        expressions: list[SheetImage] = []
        for i, expr in enumerate(EXPRESSIONS):
            out = sheet_dir / f"v{version}_expr_{i}.png"
            ctx.image(
                ImageRequest(
                    kind="character_sheet",
                    label=f"{sheet.name} · 表情 {expr}",
                    prompt=f"{sheet.prompt_positive}, expression sheet: {expr}",
                    out_path=out,
                    width=768,
                    height=512,
                    refs=[front_ref] if front_ref else [],
                    seed=10 + i,
                    meta={
                        "label": f"{sheet.name} · 表情 · {expr}",
                        "palette": palette_dict,
                        "variant": i,
                        "version": version,
                    },
                ),
                stage="character_design",
                target_id=entry.character_id,
            )
            rel = project.rel(out)
            expressions.append(SheetImage(label=expr, file=rel))
            files.append(AssetFile(file=rel, kind="expression", note=expr))

        sheet.turnaround = turnaround
        sheet.expressions = expressions
        write_versioned_json(sheet_path, sheet, version)

        asset = assets_by_id.get(entry.character_id)
        if asset is None:
            asset = Asset(asset_id=entry.character_id, type="character", name=sheet.name)
            assets_by_id[entry.character_id] = asset
        asset.name = sheet.name
        asset.status = "draft"
        asset.current_version = version
        _upsert_asset_version(
            asset,
            AssetVersion(
                version=version,
                files=files,
                prompt=sheet.prompt_positive,
                created_by=res.model or ctx.provider.name,
                created_at=utc_now(),
            ),
        )

    # --- art bible -----------------------------------------------------------
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "story_bible": bible.model_dump(mode="json"),
        "source_analysis": sa.model_dump(mode="json"),
    }
    res = ctx.llm(
        "art_bible",
        payload,
        target_id=ctx.episode_id,
        schema_name="ArtBible",
        title=ctx.spec.title,
    )
    ab_data = _strip(res.data, "schema_version", "project_id", "provenance")
    art = ArtBible(project_id=ctx.spec.project_id, provenance=ctx.provenance(res, attempt=attempt), **ab_data)

    art_dir = project.art_bible_path.parent
    board_files: list[str] = []
    loc_versions: dict[str, int] = {}
    for loc in art.locations:
        existing = assets_by_id.get(loc.location_id)
        loc_version = (max([v.version for v in existing.versions], default=0) + 1) if existing else 1
        loc_versions[loc.location_id] = loc_version
        out = art_dir / f"artboard_{loc.location_id}_v{loc_version}.png"
        palette_dict = {c.slot: c.hex for c in loc.palette}
        ctx.image(
            ImageRequest(
                kind="art_board",
                label=f"{loc.name} 美术板",
                prompt=f"anime art board / background concept, {loc.description}",
                out_path=out,
                width=fmt.width,
                height=fmt.height,
                seed=1,
                meta={"label": loc.name, "time_of_day": loc.time_of_day, "palette": palette_dict},
            ),
            stage="art_bible",
            target_id=loc.location_id,
        )
        rel = project.rel(out)
        board_files.append(rel)
        loc.reference_files = [rel]
    art.art_board_files = board_files
    write_json(project.art_bible_path, art)

    # registry: locations + style
    loc_files: list[AssetFile] = []
    for loc in art.locations:
        asset = assets_by_id.get(loc.location_id)
        if asset is None:
            asset = Asset(asset_id=loc.location_id, type="location", name=loc.name)
            assets_by_id[loc.location_id] = asset
        asset.name = loc.name
        asset.status = "draft"
        loc_version = loc_versions.get(loc.location_id, 1)
        asset.current_version = loc_version
        files = [AssetFile(file=f, kind="art_board") for f in loc.reference_files]
        loc_files.extend(files)
        _upsert_asset_version(
            asset,
            AssetVersion(
                version=loc_version,
                files=files,
                prompt=loc.description,
                created_by=res.model or ctx.provider.name,
                created_at=utc_now(),
            ),
        )
    style_asset = assets_by_id.get("STYLE-001")
    if style_asset is None:
        style_asset = Asset(asset_id="STYLE-001", type="style", name="美术风格 / 设定")
        assets_by_id["STYLE-001"] = style_asset
    style_asset.status = "draft"
    style_version = max([v.version for v in style_asset.versions], default=0) + 1
    style_asset.current_version = style_version
    _upsert_asset_version(
        style_asset,
        AssetVersion(
            version=style_version,
            files=loc_files,
            prompt=art.notes,
            created_by=res.model or ctx.provider.name,
            created_at=utc_now(),
        ),
    )

    registry.assets = list(assets_by_id.values())
    registry.provenance = ctx.provenance(res, attempt=attempt)
    write_json(project.asset_registry_path, registry)


def lock_assets(project) -> None:
    """Called when Gate B (design) is approved: lock the 设定圣经 assets."""
    reg = load_registry(project)
    for a in reg.assets:
        a.status = "locked"
    write_json(project.asset_registry_path, reg)


# --------------------------------------------------------------------------- #
# Post-production — assembly (編集) + episode QC
# --------------------------------------------------------------------------- #


def run_assembly(ctx: StageContext) -> None:
    project = ctx.project
    ep_id = ctx.episode_id
    sb = Storyboard.model_validate(read_json(project.storyboard_path(ep_id)))
    fmt = ctx.spec.format

    entries: list[EditEntry] = []
    for cut in sorted(sb.cuts, key=lambda c: c.order):
        comp_path = project.cut_stage_dir(cut.cut_id, "composite", ep_id) / "composite.json"
        source_file = ""
        if comp_path.exists():
            comp = CompositeArtifact.model_validate(read_json(comp_path))
            # Only use the video the composite actually produced (never the
            # planned path — that could be a stale file from an earlier version).
            source_file = comp.output_video or ""
        entries.append(
            EditEntry(
                cut_id=cut.cut_id,
                order=cut.order,
                source_file=source_file,
                duration_frames=cut.duration_frames,
                transition=cut.transition_out,
            )
        )

    total = sum(e.duration_frames for e in entries)
    videos = [project.abs(e.source_file) for e in entries if e.source_file]
    all_videos_exist = len(videos) == len(entries) and all(v.exists() for v in videos)
    out_video = project.episode_video_path(ep_id)
    video_ok = False
    video_err = ""
    if all_videos_exist:
        video_ok, video_err = concat_videos(videos, out_video, fps=fmt.fps)
    else:
        video_err = "some cut videos are missing"

    edit_list = EditList(
        project_id=ctx.spec.project_id,
        episode_id=ep_id,
        provenance=Provenance(generator="code", provider="local", created_at=utc_now()),
        fps=fmt.fps,
        cuts=entries,
        total_duration_frames=total,
        output_video=project.rel(out_video) if video_ok else "",
    )
    write_json(project.edit_dir(ep_id) / "edit_list.json", edit_list)

    # Absolute-frame dialogue timing table for the future audio / lip-sync stage.
    dialogue_items = []
    offset = 0
    for cut in sorted(sb.cuts, key=lambda c: c.order):
        ts_path = project.cut_stage_dir(cut.cut_id, "genga", ep_id) / "timesheet.json"
        if ts_path.exists():
            ts = Timesheet.model_validate(read_json(ts_path))
            for d in ts.dialogue:
                dialogue_items.append(
                    {
                        "cut_id": cut.cut_id,
                        "episode_start_frame": offset + d.start_frame,
                        "episode_end_frame": offset + d.end_frame,
                        "character_id": d.character_id,
                        "line": d.line,
                        "kind": d.kind,
                        "on_screen": d.on_screen,
                        "note": d.note,
                    }
                )
        offset += cut.duration_frames
    write_json(
        project.edit_dir(ep_id) / "dialogue_timing.json",
        {"episode_id": ep_id, "fps": fmt.fps, "items": dialogue_items},
    )

    checks = [
        check("cut_count_matches_storyboard", len(entries) == len(sb.cuts), f"{len(entries)}/{len(sb.cuts)}"),
        check("total_duration_matches_storyboard", total == sb.total_duration_frames, f"{total}/{sb.total_duration_frames}"),
        check(
            "episode_duration_matches_target",
            total == int(round(fmt.target_runtime_sec * fmt.fps)),
            f"{total}/{int(round(fmt.target_runtime_sec * fmt.fps))} (target_runtime_sec={fmt.target_runtime_sec}, fps={fmt.fps})",
        ),
        check("all_cuts_approved", all(c.approved for c in ctx.state.episode.cuts.values()), ""),
        check(
            "episode_video_encoded",
            video_ok,
            video_err or project.rel(out_video),
            severity="error" if find_ffmpeg() else "warning",
        ),
    ]
    if video_ok:
        info = probe_video(out_video)
        nb = info.get("nb_frames")
        try:
            nb_i = int(str(nb)) if nb is not None else None
        except ValueError:
            nb_i = None
        if nb_i is not None:
            checks.append(check("episode_frame_count", abs(nb_i - total) <= 1, f"{nb_i} vs {total}"))
        if info.get("width"):
            checks.append(check("episode_resolution", int(info["width"]) == fmt.width and int(info["height"]) == fmt.height, f"{info.get('width')}x{info.get('height')}"))
    report = make_report(f"episode:{ep_id}", checks)
    write_json(project.episode_qc_path(ep_id), report)

    ns = SimpleNamespace(provider="local", model="renderer", usage={"frames": float(total)}, cost_usd=0.0)
    ctx.record_ledger("assembly", ep_id, "render", ns)
