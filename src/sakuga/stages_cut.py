"""Cut-level stage implementations: C1 Layout → C6 Composite."""

from __future__ import annotations

import math
import re
import shutil
from pathlib import Path
from collections import defaultdict
from types import SimpleNamespace

from .context import StageContext
from .models import (
    ArtBible,
    BackgroundArtifact,
    BgLayer,
    CameraKey,
    CompositeArtifact,
    CutSpec,
    DialogueTiming,
    DougaArtifact,
    DougaDrawing,
    FinishArtifact,
    FinishDrawing,
    GengaArtifact,
    GengaDrawing,
    LayerFile,
    LayoutArtifact,
    LayoutSubject,
    Provenance,
    QACheck,
    RenderPass,
    RenderPlan,
    StoryBible,
    Storyboard,
    Timesheet,
    TimesheetCell,
    TimesheetLayer,
)
from . import issues as issue_book
from . import layers as finish_layers
from .project import next_version, read_json, write_json, write_versioned_json
from .providers.base import ImageRequest, VisionRequest
from .qa import check, file_exists, image_readable, make_report
from .render import find_ffmpeg, render_cut
from .state import utc_now
from .stages_episode import load_character_sheets
from .timesheet import expand_layer, find_layer, summarise_cadence


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _find_cut(ctx: StageContext, cut_id: str) -> CutSpec:
    sb = Storyboard.model_validate(read_json(ctx.project.storyboard_path(ctx.episode_id)))
    for c in sb.cuts:
        if c.cut_id == cut_id:
            return c
    raise KeyError(f"cut {cut_id!r} not found in storyboard")


def _loc_name(ctx: StageContext, location_id: str | None) -> str:
    if not location_id or not ctx.project.art_bible_path.exists():
        return ""
    try:
        art = ArtBible.model_validate(read_json(ctx.project.art_bible_path))
    except Exception:
        return ""
    for loc in art.locations:
        if loc.location_id == location_id:
            return loc.name
    return ""


def _attempt(ctx: StageContext, cut_id: str, stage: str) -> int:
    cut_state = ctx.state.episode.cuts.get(cut_id)
    if cut_state is None:
        return 1
    return int(cut_state.attempts.get(stage, 0)) + 1


def _refs_for_cut(ctx: StageContext, cut: CutSpec) -> tuple[list[dict], list[str]]:
    sheets = load_character_sheets(ctx.project)
    sheets_used: list[dict] = []
    refs: list[str] = []
    seen: set[str] = set()
    for cc in cut.characters:
        if cc.character_id in seen:
            continue
        seen.add(cc.character_id)
        sheet = sheets.get(cc.character_id)
        if sheet is None:
            continue
        sheets_used.append(sheet.model_dump(mode="json"))
        for img in sheet.turnaround[:1] + sheet.expressions[:1]:
            if img.file:
                refs.append(img.file)
    return sheets_used, refs


def _camera_keys(cut: CutSpec, duration: int, width: int, height: int) -> list[CameraKey]:
    last = max(0, duration - 1)
    move = (cut.camera_move or "LOCKED").upper().replace(" ", "_")
    note = cut.camera_notes
    if move in ("TU", "TRACK_UP", "ZOOM_IN"):
        return [
            CameraKey(frame=0, zoom=1.0, note=note),
            CameraKey(frame=last, zoom=1.10, note=note),
        ]
    if move in ("TB", "TRACK_DOWN", "ZOOM_OUT"):
        return [
            CameraKey(frame=0, zoom=1.10, note=note),
            CameraKey(frame=last, zoom=1.0, note=note),
        ]
    if move in ("PAN", "FOLLOW", "TRACK"):
        d = round(width * 0.03)
        return [
            CameraKey(frame=0, zoom=1.06, x=float(d), note=note),
            CameraKey(frame=last, zoom=1.06, x=float(-d), note=note),
        ]
    if move in ("TILT", "TILT_UP", "TILT_DOWN"):
        d = round(height * 0.02)
        return [
            CameraKey(frame=0, zoom=1.06, y=float(d), note=note),
            CameraKey(frame=last, zoom=1.06, y=float(-d), note=note),
        ]
    return [CameraKey(frame=0, zoom=1.0, note=note), CameraKey(frame=last, zoom=1.0, note=note)]


_DIALOGUE_RANGE_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)\s*s?\s*[–—\-~]\s*([0-9]+(?:\.[0-9]+)?)\s*s"
)


def _dialogue_timings(cut: CutSpec, duration: int, fps: int) -> list[DialogueTiming]:
    out: list[DialogueTiming] = []
    cursor = 0
    for d in cut.dialogue:
        m = _DIALOGUE_RANGE_RE.search(d.timing_hint or "")
        explicit = m is not None
        if m:
            start = int(round(float(m.group(1)) * fps))
            end = int(round(float(m.group(2)) * fps))
        else:
            est = max(12, int(len(d.line) * 0.25 * fps))
            start = cursor if cursor else int(duration * 0.2)
            end = start + est
        if explicit:
            if start < 0 or start >= duration or end > duration or end <= start:
                raise ValueError(
                    f"cut {cut.cut_id}: dialogue {d.line!r} timing [{start}, {end}) frames "
                    f"does not fit cut duration {duration} frames; fix timing_hint or storyboard"
                )
        else:
            # Auto-estimated timing (no explicit hint): clamp to fit the cut.
            start = max(0, min(duration - 1, start))
            end = max(start + 1, min(duration, end))
        out.append(
            DialogueTiming(
                character_id=d.character_id,
                line=d.line,
                start_frame=start,
                end_frame=end,
                note=d.emotion or d.timing_hint,
                kind=d.kind,
                on_screen=d.on_screen,
            )
        )
        cursor = end + 6
    return out


def _build_timesheet(
    cut: CutSpec,
    key_frames: list[int],
    cadence: int,
    fps: int,
    version: int,
    prov: Provenance,
    width: int,
    height: int,
    episode_id: str = "ep01",
) -> Timesheet:
    duration = cut.duration_frames
    cells: list[TimesheetCell] = []
    for i, kf in enumerate(key_frames):
        seg_end = key_frames[i + 1] if i + 1 < len(key_frames) else duration
        seg = seg_end - kf
        if seg <= 0:
            continue
        g_ref = f"G{i + 1}"
        if i == len(key_frames) - 1:
            cells.append(TimesheetCell(drawing_ref=g_ref, start=kf, hold=seg, note="key hold"))
            continue
        n_cells = math.ceil(seg / cadence)
        if n_cells <= 1:
            cells.append(TimesheetCell(drawing_ref=g_ref, start=kf, hold=seg, note="key"))
            continue
        cells.append(TimesheetCell(drawing_ref=g_ref, start=kf, hold=cadence, note="key"))
        t = kf + cadence
        for j in range(1, n_cells):
            hold = min(cadence, seg_end - t)
            ref = f"I{kf:03d}-{seg_end:03d}-{j:02d}"
            cells.append(TimesheetCell(drawing_ref=ref, start=t, hold=hold, note="in-between"))
            t += hold

    char_layer = TimesheetLayer(
        layer_id="A", name="character", kind="character", cells=cells
    )
    bg_layer = TimesheetLayer(
        layer_id="BG",
        name="background",
        kind="background",
        cells=[TimesheetCell(drawing_ref="BG", start=0, hold=duration, note="background hold")],
    )
    summary = summarise_cadence(char_layer, fps)
    notes = [
        f"cadence: {cadence}-frame 作画节奏（一拍{"一二三四"[max(1, min(4, cadence)) - 1]}）",
        f"key frames: {key_frames}",
        f"frame grid: {fps} fps, {duration} frames",
    ]
    if cut.performance_notes:
        notes.append(f"演出备注: {cut.performance_notes}")
    return Timesheet(
        cut_id=cut.cut_id,
        episode_id=episode_id,
        version=version,
        provenance=prov,
        fps=fps,
        duration_frames=duration,
        layers=[char_layer, bg_layer],
        dialogue=_dialogue_timings(cut, duration, fps),
        sfx_cues=list(cut.sfx_cues),
        bgm_cues=list(cut.bgm_cues),
        camera_keys=_camera_keys(cut, duration, width, height),
        notes=notes,
        exposure_summary=summary,
    )


# --------------------------------------------------------------------------- #
# C1 — Layout
# --------------------------------------------------------------------------- #


def run_layout(ctx: StageContext, cut_id: str, extra_instruction: str = "") -> None:
    project = ctx.project
    fmt = ctx.spec.format
    cut = _find_cut(ctx, cut_id)
    sheets_used, refs = _refs_for_cut(ctx, cut)
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "cut": cut.model_dump(mode="json"),
        "character_sheets": sheets_used,
        "episode_id": ctx.episode_id,
        "review_feedback": ctx.review_feedback(cut_id, "layout"),
    }
    if extra_instruction:
        payload["assistant_instruction"] = extra_instruction
    if project.story_bible_path.exists():
        payload["story_bible"] = StoryBible.model_validate(
            read_json(project.story_bible_path)
        ).model_dump(mode="json")
    res = ctx.llm(
        "layout",
        payload,
        target_id=cut_id,
        schema_name="LayoutPlan",
        cut_id=cut_id,
        shot_size=cut.shot_size,
        camera_move=cut.camera_move,
        action=cut.action,
        layout_notes=cut.layout_notes,
    )
    data = res.data
    layout_dir = project.cut_stage_dir(cut_id, "layout", ctx.episode_id)
    layout_path = layout_dir / "layout.json"
    version = next_version(layout_path)
    attempt = _attempt(ctx, cut_id, "layout")
    out = layout_dir / f"layout_v{version}.png"

    render_subjects = data.get("render_subjects") or [
        {
            "character_id": c.character_id,
            "x": 0.5 if len(cut.characters) == 1 else 0.3 + 0.4 * i,
            "y": 0.42,
            "height_ratio": {"WS": 0.42, "MS": 0.52, "MCU": 0.64, "CU": 0.72}.get(cut.shot_size, 0.5),
        }
        for i, c in enumerate(cut.characters)
    ]
    meta = {
        "cut_id": cut_id,
        "version": version,
        "shot_size": cut.shot_size,
        "camera_move": cut.camera_move,
        "character_id": cut.characters[0].character_id if cut.characters else "",
        "action": cut.action,
        "atmosphere": cut.atmosphere,
        "subjects": render_subjects,
        "location_name": _loc_name(ctx, cut.background_location_id) or "场景",
    }
    mood_note = f". Atmosphere: {cut.atmosphere}" if cut.atmosphere else ""
    if extra_instruction:
        mood_note += f". Edit instruction (apply precisely, keep everything else): {extra_instruction}"
        meta["edit_instruction"] = extra_instruction
    img_res, qa_report = ctx.checked_image(
        ImageRequest(
            kind="layout",
            label=f"{cut_id} layout v{version}",
            prompt=(data.get("prompt") or res.prompt or "") + mood_note,
            out_path=out,
            width=fmt.width,
            height=fmt.height,
            refs=refs,
            seed=attempt,
            meta=meta,
        ),
        stage="layout",
        target_id=cut_id,
        checks=[
            "layout_follows_storyboard_camera_and_composition",
            "perspective_and_horizon_consistent",
            "character_scale_and_placement_reasonable",
        ],
    )
    subjects = []
    for s in data.get("subjects") or []:
        try:
            subjects.append(LayoutSubject(**s))
        except Exception:
            continue
    art = LayoutArtifact(
        cut_id=cut_id,
        episode_id=ctx.episode_id,
        version=version,
        provenance=ctx.provenance(res, attempt=attempt),
        files=[project.rel(out)],
        prompt=data.get("prompt", ""),
        refs=refs,
        camera={str(k): str(v) for k, v in (data.get("camera") or {}).items()},
        subjects=subjects,
        background_notes=data.get("background_notes", ""),
    )
    write_versioned_json(layout_path, art, version)
    write_json(layout_dir / "layout_qa.json", qa_report)
    issue_book.sync_issues(
        project, cut_id, "layout", list(qa_report.issues), artifact_version=version, episode_id=ctx.episode_id
    )


# --------------------------------------------------------------------------- #
# C2 — Genga + timesheet (原画 + 律表)
# --------------------------------------------------------------------------- #


def run_genga(ctx: StageContext, cut_id: str, extra_instruction: str = "") -> None:
    project = ctx.project
    fmt = ctx.spec.format
    cut = _find_cut(ctx, cut_id)
    layout = LayoutArtifact.model_validate(
        read_json(project.cut_stage_dir(cut_id, "layout", ctx.episode_id) / "layout.json")
    )
    sheets_used, refs = _refs_for_cut(ctx, cut)
    refs = list(layout.files) + refs  # approved layout first, then model sheets
    feedback = ctx.review_feedback(cut_id, "genga")
    payload = {
        "project": ctx.spec.model_dump(mode="json"),
        "cut": cut.model_dump(mode="json"),
        "layout": layout.model_dump(mode="json"),
        "character_sheets": sheets_used,
        "episode_id": ctx.episode_id,
        "review_feedback": feedback,
    }
    if extra_instruction:
        payload["assistant_instruction"] = extra_instruction
    if project.story_bible_path.exists():
        payload["story_bible"] = StoryBible.model_validate(
            read_json(project.story_bible_path)
        ).model_dump(mode="json")
    res = ctx.llm(
        "genga",
        payload,
        target_id=cut_id,
        schema_name="GengaPlan",
        cut_id=cut_id,
        action=cut.action,
        performance_notes=cut.performance_notes,
        duration_frames=cut.duration_frames,
        fps=fmt.fps,
    )
    data = res.data
    fps = fmt.fps
    duration = cut.duration_frames
    cadence = int(data.get("cadence") or 2)
    cadence = max(1, min(4, cadence))

    # Normalise key poses onto a frame grid.
    poses: list[tuple[int, dict]] = []
    seen: set[int] = set()
    for p in data.get("key_poses") or []:
        try:
            f = int(round(float(p.get("at_sec", 0)) * fps))
        except Exception:
            f = 0
        f = max(0, min(duration - 1, f))
        if f in seen:
            continue
        seen.add(f)
        poses.append((f, p))
    if not poses:
        poses = [(0, {"pose": "关键姿态", "expression": "", "notes": ""})]
    poses.sort(key=lambda x: x[0])
    if poses[0][0] != 0:
        f0, p0 = poses[0]
        poses[0] = (0, p0)
    key_frames = [f for f, _ in poses]

    genga_dir = project.cut_stage_dir(cut_id, "genga", ctx.episode_id)
    genga_path = genga_dir / "genga.json"
    version = next_version(genga_path)
    attempt = _attempt(ctx, cut_id, "genga")
    genga_bgm_moods = "; ".join(dict.fromkeys(m.mood for m in cut.bgm_cues if m.mood))
    genga_mood_suffix = (f". Atmosphere: {cut.atmosphere}" if cut.atmosphere else "") + (
        f"; music mood: {genga_bgm_moods}" if genga_bgm_moods else ""
    )

    drawings: list[GengaDrawing] = []
    precheck_checks = []
    genga_issues = []
    for i, (kf, p) in enumerate(poses):
        ref = f"G{i + 1}"
        out = genga_dir / f"v{version}_{ref}.png"
        pose_text = str(p.get("pose", ""))
        expr = str(p.get("expression", ""))
        _, qa_report = ctx.checked_image(
            ImageRequest(
                kind="genga",
                label=f"{cut_id} {ref}",
                prompt=(
                    f"{data.get('prompt', '')}, key pose: {pose_text}, expression: {expr}"
                    + genga_mood_suffix
                    + (f". Edit instruction (apply precisely): {extra_instruction}" if extra_instruction else "")
                ),
                out_path=out,
                width=fmt.width,
                height=fmt.height,
                refs=refs,
                seed=i + 1,
                meta={
                    "cut_id": cut_id,
                    "drawing_ref": ref,
                    "pose": pose_text,
                    "variant": i,
                    "cadence": cadence,
                    "hold_hint": f"key @ f{kf}",
                    "atmosphere": cut.atmosphere,
                },
            ),
            stage="genga",
            target_id=cut_id,
            checks=[
                "follows_approved_layout",
                "character_on_model",
                "clean_lineart_ready_for_inbetweening",
            ],
        )
        drawings.append(
            GengaDrawing(
                drawing_ref=ref,
                drawing_no=i + 1,
                file=project.rel(out),
                pose=pose_text,
                expression=expr,
                notes=str(p.get("notes", "")),
            )
        )
        for c in qa_report.checks:
            precheck_checks.append(
                QACheck(
                    name=c.name,
                    passed=c.passed,
                    detail=(f"[{ref}] {c.detail}" if c.detail else f"[{ref}]"),
                    severity=c.severity,
                )
            )
        genga_issues.extend(qa_report.issues)

    prov = ctx.provenance(res, attempt=attempt)
    ts = _build_timesheet(
        cut, key_frames, cadence, fps, version, prov, fmt.width, fmt.height, ctx.episode_id
    )
    ts_path = genga_dir / "timesheet.json"
    write_versioned_json(ts_path, ts, version)

    genga = GengaArtifact(
        cut_id=cut_id,
        episode_id=ctx.episode_id,
        version=version,
        provenance=prov,
        layout_version=layout.version,
        drawings=drawings,
        timesheet_file=project.rel(genga_dir / f"timesheet_v{version}.json"),
        prompt=data.get("prompt", ""),
        refs=refs,
        review_feedback=feedback,
    )
    write_versioned_json(genga_path, genga, version)

    checks = [
        check("key_drawing_count", len(drawings) >= 1, f"{len(drawings)} key drawings"),
        check("drawing_files_exist", all(file_exists(project.abs(d.file)) for d in drawings), ""),
        check(
            "timesheet_expands_to_duration",
            len(expand_layer(ts.layers[0])) == duration,
            f"{len(expand_layer(ts.layers[0]))}/{duration}",
        ),
        check(
            "key_frames_sorted_and_in_range",
            key_frames == sorted(set(key_frames)) and all(0 <= f < duration for f in key_frames),
            str(key_frames),
        ),
    ] + precheck_checks
    write_json(genga_dir / "genga_qa.json", make_report(f"genga:{cut_id}", checks, issues=genga_issues))
    issue_book.sync_issues(
        project,
        cut_id,
        "genga",
        genga_issues,
        drawings={d.drawing_ref for d in drawings},
        artifact_version=version,
        episode_id=ctx.episode_id,
    )


# --------------------------------------------------------------------------- #
# C3 — Douga / in-between (動画・中割り)
# --------------------------------------------------------------------------- #


def run_douga(ctx: StageContext, cut_id: str) -> None:
    project = ctx.project
    fmt = ctx.spec.format
    genga_dir = project.cut_stage_dir(cut_id, "genga", ctx.episode_id)
    ts = Timesheet.model_validate(read_json(genga_dir / "timesheet.json"))
    genga = GengaArtifact.model_validate(read_json(genga_dir / "genga.json"))
    layer = find_layer(ts)
    if layer is None:
        raise ValueError(f"{cut_id}: timesheet has no character layer")

    frame_map = expand_layer(layer)
    frames_by_ref: dict[str, list[int]] = defaultdict(list)
    for f, ref in enumerate(frame_map):
        frames_by_ref[ref].append(f)
    refs_order: list[str] = []
    for cell in sorted(layer.cells, key=lambda c: c.start):
        if cell.drawing_ref not in refs_order:
            refs_order.append(cell.drawing_ref)

    genga_by_ref = {d.drawing_ref: d for d in genga.drawings}
    douga_dir = project.cut_stage_dir(cut_id, "douga", ctx.episode_id)
    douga_path = douga_dir / "douga.json"
    version = next_version(douga_path)

    drawings: list[DougaDrawing] = []
    interp_failures: list[str] = []
    inbetween_count = 0
    douga_feedback = ctx.review_feedback(cut_id, "douga")
    for idx, ref in enumerate(refs_order):
        if ref in genga_by_ref:
            gd = genga_by_ref[ref]
            drawings.append(
                DougaDrawing(
                    drawing_ref=ref,
                    file=gd.file,
                    source="genga",
                    frames=frames_by_ref[ref],
                    qa_passed=True,
                )
            )
            continue
        # In-between drawing: deterministic interpolation placeholder (mock)
        # or an image model / human fallback in a real deployment.
        inbetween_count += 1
        out = douga_dir / f"v{version}_{ref}.png"
        ctx.image(
            ImageRequest(
                kind="douga",
                label=f"{cut_id} {ref}",
                prompt=(
                    f"anime in-between drawing {ref} between key poses of cut {cut_id}, clean lineart, on model"
                    + (f". Review feedback: {douga_feedback}" if douga_feedback else "")
                ),
                out_path=out,
                width=fmt.width,
                height=fmt.height,
                refs=genga.refs,
                seed=idx,
                meta={"cut_id": cut_id, "drawing_ref": ref, "variant": idx},
            ),
            stage="douga",
            target_id=cut_id,
        )
        ok = image_readable(out)
        if not ok:
            interp_failures.append(ref)
        drawings.append(
            DougaDrawing(
                drawing_ref=ref,
                file=project.rel(out),
                source="inbetween_interp",
                frames=frames_by_ref[ref],
                qa_passed=ok,
            )
        )

    douga = DougaArtifact(
        cut_id=cut_id,
        episode_id=ctx.episode_id,
        version=version,
        provenance=Provenance(generator="code", provider="local", created_at=utc_now(), attempt=version),
        timesheet_version=ts.version,
        drawings=drawings,
        interp_failures=interp_failures,
    )
    write_versioned_json(douga_path, douga, version)

    used_frames = sum(len(d.frames) for d in drawings)
    checks = [
        check("every_frame_has_drawing", used_frames == ts.duration_frames, f"{used_frames}/{ts.duration_frames}"),
        check("all_drawing_files_readable", all(image_readable(project.abs(d.file)) for d in drawings), ""),
        check("every_drawing_used", all(len(d.frames) > 0 for d in drawings), ""),
        check("no_interp_failures", not interp_failures, ", ".join(interp_failures)),
    ]
    d_checks, d_issues = issue_book.douga_checks(project, cut_id, ctx.episode_id)
    write_json(douga_dir / "douga_qa.json", make_report(f"douga:{cut_id}", checks + d_checks, issues=d_issues))
    issue_book.sync_issues(
        project, cut_id, "douga", d_issues, artifact_version=version, episode_id=ctx.episode_id
    )

    ns = SimpleNamespace(
        provider="local", model="interpolator",
        usage={"inbetweens": float(inbetween_count)}, cost_usd=0.0,
    )
    ctx.record_ledger("douga", cut_id, "render", ns)


# --------------------------------------------------------------------------- #
# C4 — Finish (仕上げ・彩色)
# --------------------------------------------------------------------------- #


def run_finish(ctx: StageContext, cut_id: str, extra_instruction: str = "") -> None:
    project = ctx.project
    fmt = ctx.spec.format
    cut = _find_cut(ctx, cut_id)
    douga = DougaArtifact.model_validate(
        read_json(project.cut_stage_dir(cut_id, "douga", ctx.episode_id) / "douga.json")
    )
    sheets = load_character_sheets(project)
    primary = None
    for cc in cut.characters:
        if cc.character_id in sheets:
            primary = sheets[cc.character_id]
            break
    if primary is None and sheets:
        primary = next(iter(sheets.values()))
    palette_dict = {c.slot: c.hex for c in primary.palette} if primary else {}
    model_refs = (
        [img.file for img in primary.turnaround[:1] + primary.expressions[:1]] if primary else []
    )

    finish_dir = project.cut_stage_dir(cut_id, "finish", ctx.episode_id)
    finish_path = finish_dir / "finish.json"
    version = next_version(finish_path)
    finish_feedback = ctx.review_feedback(cut_id, "finish")
    style_note = ""
    if project.art_bible_path.exists():
        try:
            art = ArtBible.model_validate(read_json(project.art_bible_path))
            sg = art.style_guide
            style_note = f" Style: {sg.art_style}; shading: {sg.shading}; color mood: {sg.color_mood}."
        except Exception:
            style_note = ""
    if cut.atmosphere:
        style_note += f" Atmosphere: {cut.atmosphere}."
    finish_bgm_moods = "; ".join(dict.fromkeys(m.mood for m in cut.bgm_cues if m.mood))
    if finish_bgm_moods:
        style_note += f" Music mood: {finish_bgm_moods}."
    if extra_instruction:
        style_note += f" Edit instruction (apply precisely, keep everything else): {extra_instruction}"

    drawings: list[FinishDrawing] = []
    checks_by_ref: dict[str, list[QACheck]] = {}
    all_issues = []
    for idx, d in enumerate(douga.drawings):
        out = finish_dir / f"v{version}_{d.drawing_ref}_color.png"
        # Offline mock: the first key drawing of a fresh cut is delivered with a real
        # 涂色遗漏 (skirt base fill missing) so the self-check → pin → fix loop is visible.
        inject_defect = version == 1 and d.drawing_ref == "G1"
        ctx.image(
            ImageRequest(
                kind="finish",
                label=f"{cut_id} {d.drawing_ref}",
                prompt=(
                    f"anime cel finish (colored layer) for {cut_id} drawing {d.drawing_ref}, "
                    f"flat cel colors following the color design, clean lines, transparent background."
                    + style_note
                    + (f". Review feedback: {finish_feedback}" if finish_feedback else "")
                ),
                out_path=out,
                width=fmt.width,
                height=fmt.height,
                refs=model_refs,
                seed=idx,
                meta={
                    "cut_id": cut_id,
                    "drawing_ref": d.drawing_ref,
                    "variant": idx,
                    "version": version,
                    "palette": palette_dict,
                    "line_color": primary.line_color if primary else "#1A1A1A",
                    "inject_defect": inject_defect,
                },
            ),
            stage="finish",
            target_id=cut_id,
        )
        # Build the cel stack: mock wrote sibling layers while drawing; a real model
        # returns one flat cel which we decompose ("先合后拆").
        sib = finish_layers.sibling_layer_paths(out)
        stacked = all(sib[r].exists() for r in ("line", "color"))
        files = finish_layers.collect_finish_layers(
            project.rel, out, palette_dict, primary.line_color if primary else "#1A1A1A", stacked_hint=stacked
        )
        drawing = FinishDrawing(
            drawing_ref=d.drawing_ref,
            files=files,
            palette_checked=image_readable(out),
            stacked=True,
            line_source=d.drawing_ref,
        )
        drawings.append(drawing)

        # deterministic self-check (referee #1): 漏涂 / 溢色 / 色指定 / 重算一致
        draw_checks, draw_issues = issue_book.finish_drawing_checks(project, drawing, palette_dict, version=version)
        checks_by_ref[d.drawing_ref] = draw_checks
        all_issues.extend(draw_issues)

        # VLM self-check (referee #2) on key drawings: look at the baked cel against the
        # line art it was painted from + the model sheet.
        if d.drawing_ref.startswith("G"):
            vlm_issues = _finish_vlm_check(ctx, cut_id, d, out, palette_dict, checks_by_ref)
            all_issues.extend(vlm_issues)

    finish = FinishArtifact(
        cut_id=cut_id,
        episode_id=ctx.episode_id,
        version=version,
        provenance=Provenance(generator="code", provider="local", created_at=utc_now(), attempt=version),
        color_design_ref=(
            project.rel(project.character_dir(primary.asset_id) / "sheet.json") if primary else ""
        ),
        drawings=drawings,
    )
    write_versioned_json(finish_path, finish, version)
    issue_book.record_finish_issues(
        project, checks_by_ref, all_issues, version=version, episode_id=ctx.episode_id, cut_id=cut_id
    )


def _finish_vlm_check(ctx: StageContext, cut_id: str, d, out, palette_dict: dict, checks_by_ref: dict) -> list:
    """Ask the vision provider to review one finished cel; returns pinned issues (never raises)."""
    project = ctx.project
    refs: list[str] = []
    line_p = finish_layers.sibling_layer_paths(out).get("line")
    if line_p is not None and line_p.exists():
        refs.append(str(line_p))
    try:
        if d.file:
            p = project.abs(d.file)
            if p.exists():
                refs.append(str(p))
    except Exception:
        pass
    checks = ["finish_follows_line_art", "finish_matches_color_design"]
    try:
        vres = ctx.provider.inspect(
            VisionRequest(
                target=f"finish:{cut_id}",
                question=(
                    f"对上色成稿 {d.drawing_ref} 做自动预检：{', '.join(checks)}。"
                    "逐项判断并给出问题位置 bbox（0–1 归一化）。"
                ),
                images=[str(out)],
                reference_images=refs,
                payload={
                    "kind": "finish",
                    "checks": checks,
                    "label": f"{cut_id} {d.drawing_ref}",
                    "brief": {"cut_id": cut_id, "drawing_ref": d.drawing_ref, "palette": palette_dict},
                },
            )
        )
    except Exception as exc:  # VLM outage must not kill the stage; record a warning instead
        checks_by_ref.setdefault(d.drawing_ref, []).append(
            QACheck(name="vlm_precheck_available", passed=False, detail=f"VLM 预检失败: {str(exc)[:120]}", severity="warning")
        )
        return []
    ctx.record_ledger("finish", cut_id, "vision", vres, note=f"finish precheck {d.drawing_ref}")
    out_issues = ctx._parse_vision_issues(
        vres.data.get("issues") or [], stage="finish", drawing_ref=d.drawing_ref, file=project.rel(out)
    )
    raw_checks = vres.data.get("checks") or []
    for c in raw_checks:
        if isinstance(c, dict):
            passed = bool(c.get("passed", True))
            sev = "error" if str(c.get("severity", "error")) == "error" else "warning"
            checks_by_ref.setdefault(d.drawing_ref, []).append(
                QACheck(name=str(c.get("name", "vlm_check")), passed=passed, detail=str(c.get("detail", ""))[:200], severity=sev)
            )
            if not passed and sev == "error" and not any(i.code == f"vlm:{c.get('name')}" for i in out_issues):
                from .models import ImageIssue

                out_issues.append(
                    ImageIssue(
                        stage="finish",
                        drawing_ref=d.drawing_ref,
                        file=project.rel(out),
                        code=f"vlm:{c.get('name')}",
                        source="vlm",
                        title=str(c.get("name", "视觉预检未通过")),
                        detail=str(c.get("detail", "")),
                        severity="S1",
                        fix_kind="retouch",
                        fix_params={"instruction": str(c.get("detail", "") or "按色指定修正上色")},
                    )
                )
    return out_issues


# --------------------------------------------------------------------------- #
# C5 — Background (美術)
# --------------------------------------------------------------------------- #


def run_background(ctx: StageContext, cut_id: str, extra_instruction: str = "") -> None:
    project = ctx.project
    fmt = ctx.spec.format
    cut = _find_cut(ctx, cut_id)
    art = ArtBible.model_validate(read_json(project.art_bible_path))
    bg_dir = project.cut_stage_dir(cut_id, "background", ctx.episode_id)
    bg_path = bg_dir / "background.json"
    version = next_version(bg_path)
    layout_path = project.cut_stage_dir(cut_id, "layout", ctx.episode_id) / "layout.json"
    layout = LayoutArtifact.model_validate(read_json(layout_path)) if layout_path.exists() else None
    layout_version = layout.version if layout else 0

    # 兼用カット: reuse a previously produced background if requested.
    if cut.reuse_of:
        src = project.cut_stage_dir(cut.reuse_of, "background", ctx.episode_id) / "background.json"
        if not src.exists():
            raise ValueError(
                f"cut {cut.cut_id}: reuse_of={cut.reuse_of!r} but its background.json does not exist yet; "
                f"the source cut must be produced first (reuse_of must reference an earlier cut)"
            )
        src_art = BackgroundArtifact.model_validate(read_json(src))
        reused = src_art.model_copy(
            update={
                "cut_id": cut_id,
                "version": version,
                "reuse_of": cut.reuse_of,
                "layout_version": layout_version,
                "provenance": Provenance(generator="code", provider="local", created_at=utc_now()),
            }
        )
        write_versioned_json(bg_path, reused, version)
        write_json(
            bg_dir / "background_qa.json",
            make_report(f"background:{cut_id}", [check("reused_background", True, cut.reuse_of)]),
        )
        return

    loc_id = cut.background_location_id or (art.locations[0].location_id if art.locations else "LOC-001")
    loc = next((l for l in art.locations if l.location_id == loc_id), None)
    if loc is None and art.locations:
        loc = art.locations[0]
    loc_name = loc.name if loc else "场景"
    time_of_day = cut.time_of_day or (loc.time_of_day if loc else "afternoon")
    # 色変え: prefer the location's time-specific palette, else the base palette.
    palette_colors = (loc.palette_by_time.get(time_of_day) if loc else None) or (loc.palette if loc else [])
    palette_dict = {c.slot: c.hex for c in palette_colors}
    attempt = _attempt(ctx, cut_id, "background")
    layout_hint = layout.background_notes if layout else ""
    bg_refs = (list(layout.files) if layout else []) + (loc.reference_files if loc else [])
    bg_feedback = ctx.review_feedback(cut_id, "background")
    bgm_moods = "; ".join(dict.fromkeys(m.mood for m in cut.bgm_cues if m.mood))
    mood_block = (f". Atmosphere: {cut.atmosphere}" if cut.atmosphere else "") + (
        f"; music mood: {bgm_moods}" if bgm_moods else ""
    )
    if extra_instruction:
        mood_block += f". Edit instruction (apply precisely, keep everything else): {extra_instruction}"

    specs = [("far", 0.0), ("mid", 0.25), ("fg", 0.60)]
    layers: list[BgLayer] = []
    qa_checks = []
    qa_issues = []
    for i, (name, parallax) in enumerate(specs):
        out = bg_dir / f"v{version}_{name}.png"
        _, qa_report = ctx.checked_image(
            ImageRequest(
                kind="background",
                label=f"{cut_id} BG {name}",
                prompt=(
                    f"anime background art layer '{name}' for {loc_name} ({time_of_day}), "
                    f"cel-anime background painting, matches art bible and the approved layout "
                    f"(perspective / horizon / placement), layer separated for parallax. "
                    f"Layout notes: {layout_hint}"
                    + mood_block
                    + (f". Review feedback: {bg_feedback}" if bg_feedback else "")
                ),
                out_path=out,
                width=fmt.width,
                height=fmt.height,
                refs=bg_refs,
                seed=i + 1,
                meta={
                    "layer": name,
                    "palette": palette_dict,
                    "time_of_day": time_of_day,
                    "location_name": loc_name,
                    "roof_hex": palette_dict.get("roof", "#8A5A44"),
                    "wood_hex": palette_dict.get("wood", "#A97B5B"),
                    "ground_hex": palette_dict.get("ground", "#B49A7A"),
                    **({"edit_instruction": extra_instruction} if extra_instruction else {}),
                },
            ),
            stage="background",
            target_id=cut_id,
            checks=["background_matches_art_bible", "layer_separation_clean"],
        )
        qa_checks.extend(qa_report.checks)
        qa_issues.extend(qa_report.issues)
        layers.append(BgLayer(name=name, file=project.rel(out), parallax=parallax))

    prov = Provenance(generator="code", provider="local", created_at=utc_now(), attempt=attempt)
    bg = BackgroundArtifact(
        cut_id=cut_id,
        episode_id=ctx.episode_id,
        version=version,
        provenance=prov,
        location_id=loc_id,
        time_of_day=time_of_day,
        layers=layers,
        layout_version=layout_version,
    )
    write_versioned_json(bg_path, bg, version)

    checks = [
        check("layers_present", [l.name for l in layers] == ["far", "mid", "fg"], ""),
        check("all_layer_files_exist", all(file_exists(project.abs(l.file)) for l in layers), ""),
    ] + qa_checks
    bg_issues = list(qa_issues)
    write_json(bg_dir / "background_qa.json", make_report(f"background:{cut_id}", checks, issues=bg_issues))
    issue_book.sync_issues(
        project, cut_id, "background", bg_issues, artifact_version=version, episode_id=ctx.episode_id
    )


# --------------------------------------------------------------------------- #
# C6 — Composite (撮影・コンポジット)
# --------------------------------------------------------------------------- #


def run_composite(ctx: StageContext, cut_id: str) -> None:
    project = ctx.project
    fmt = ctx.spec.format
    cut = _find_cut(ctx, cut_id)
    cut_dir = project.cut_dir(cut_id, ctx.episode_id)
    ts = Timesheet.model_validate(read_json(cut_dir / "genga" / "timesheet.json"))
    finish = FinishArtifact.model_validate(read_json(cut_dir / "finish" / "finish.json"))
    bg = BackgroundArtifact.model_validate(read_json(cut_dir / "background" / "background.json"))

    # Pre-check referenced media so a missing file fails loudly instead of
    # rendering blank frames that still pass QA.
    missing_media: list[str] = []
    for d in finish.drawings:
        for f in d.files:
            if not f.file or not project.abs(f.file).exists():
                missing_media.append(f.file or f"<empty finish:{d.drawing_ref}>")
    for l in bg.layers:
        if not l.file or not project.abs(l.file).exists():
            missing_media.append(l.file or "<empty background>")
    if missing_media:
        raise ValueError(
            f"cut {cut_id}: missing finish/background media: {', '.join(missing_media[:6])}"
        )

    comp_dir = project.cut_stage_dir(cut_id, "composite", ctx.episode_id)
    comp_path = comp_dir / "composite.json"
    version = next_version(comp_path)
    attempt = _attempt(ctx, cut_id, "composite")
    char_layer = find_layer(ts)

    plan = RenderPlan(
        fps=fmt.fps,
        width=fmt.width,
        height=fmt.height,
        duration_frames=ts.duration_frames,
        character_layer_id=char_layer.layer_id if char_layer else "A",
        camera_keys=ts.camera_keys,
        transition_in=cut.transition_in,
        transition_out=cut.transition_out,
        effects=[],
        output_video=project.rel(comp_dir / "cut.mp4"),
        frames_dir=project.rel(comp_dir / "frames"),
        passes=_render_passes(ts, bg, finish, char_layer.layer_id if char_layer else "A", cut),
    )
    result = render_cut(project, cut_id, plan, episode_id=ctx.episode_id, encode=True)

    frames_written = len(list(result.frames_dir.glob("f*.png")))
    encode_sev = "error" if find_ffmpeg() else "warning"
    checks = [
        check("frames_rendered", result.frame_count == ts.duration_frames, f"{result.frame_count}/{ts.duration_frames}"),
        check("frame_files_written", frames_written == ts.duration_frames, f"{frames_written}/{ts.duration_frames}"),
        check("cut_video_encoded", result.encoded, "; ".join(result.warnings), severity=encode_sev),
        check("cut_video_exists", bool(result.video_path and result.video_path.exists()), str(result.video_path or ""), severity=encode_sev),
    ]
    seq_checks, seq_issues = issue_book.composite_checks(project, cut_id, ctx.episode_id)
    checks = checks + seq_checks
    qa = make_report(f"cut:{cut_id}", checks, issues=seq_issues)

    versioned_video = ""
    if result.video_path and result.video_path.exists():
        v_path = comp_dir / f"cut_v{version}.mp4"
        shutil.copy2(result.video_path, v_path)
        versioned_video = project.rel(v_path)

    comp = CompositeArtifact(
        cut_id=cut_id,
        episode_id=ctx.episode_id,
        version=version,
        provenance=Provenance(generator="renderer", provider="local", created_at=utc_now(), attempt=attempt),
        timesheet_version=ts.version,
        finish_version=finish.version,
        background_version=bg.version,
        render_plan=plan,
        output_video=versioned_video,
        qc=qa,
    )
    write_versioned_json(comp_path, comp, version)
    write_json(comp_dir / "composite_qa.json", qa)
    issue_book.sync_issues(
        project, cut_id, "composite", seq_issues, artifact_version=version, episode_id=ctx.episode_id
    )

    ns = SimpleNamespace(
        provider="local", model="renderer",
        usage={"frames": float(result.frame_count)}, cost_usd=0.0,
    )
    ctx.record_ledger("composite", cut_id, "render", ns)


def _render_passes(ts: Timesheet, bg: BackgroundArtifact, finish: FinishArtifact, layer_id: str, cut: CutSpec) -> list[RenderPass]:
    """Ordered description of what the deterministic 撮影 renderer does, frame by frame."""
    passes: list[RenderPass] = []
    n = 0
    cam_notes = {k.note for k in ts.camera_keys if k.note}
    bg_cn = {"far": "远景", "mid": "中景", "fg": "近景"}
    for layer in bg.layers:
        n += 1
        passes.append(
            RenderPass(
                order=n,
                pass_id=f"bg.{layer.name}",
                title=f"背景层 · {bg_cn.get(layer.name, layer.name)}",
                kind="background",
                detail=f"按镜头相机变换（位移倍率 1+{layer.parallax}）后叠入画面",
                params={"file": layer.file, "parallax": layer.parallax},
            )
        )
    n += 1
    passes.append(
        RenderPass(
            order=n,
            pass_id="cel",
            title="角色层（上色成稿）",
            kind="cel",
            detail="按律表取当前帧的动画编号 → 取上色成稿 → 同一相机变换 → 叠在背景之上",
            params={"character_layer_id": layer_id, "drawings": len(finish.drawings), "finish_version": finish.version, "background_version": bg.version},
        )
    )
    if ts.camera_keys:
        zs = [k.zoom for k in ts.camera_keys]
        n += 1
        passes.append(
            RenderPass(
                order=n,
                pass_id="camera",
                title="镜头运动",
                kind="fx",
                detail=f"{cut.camera_move}：相机关键帧 {len(ts.camera_keys)} 个，缩放 {min(zs):.2f}–{max(zs):.2f}",
                params={"camera_move": cut.camera_move, "keys": [k.model_dump() for k in ts.camera_keys], "notes": sorted(cam_notes)},
            )
        )
    if ts.dialogue:
        n += 1
        passes.append(
            RenderPass(
                order=n,
                pass_id="subtitle",
                title="台词字幕",
                kind="subtitle",
                detail=f"按台词帧区间显示（{len(ts.dialogue)} 条，预览烧录）",
                params={"count": len(ts.dialogue)},
            )
        )
    if cut.transition_in == "fade_in" or cut.transition_out == "fade_out":
        n += 1
        passes.append(
            RenderPass(
                order=n,
                pass_id="transition",
                title="转场（黑场渐变）",
                kind="transition",
                detail=f"入场 {cut.transition_in} · 出场 {cut.transition_out}（首尾各 min(12, 时长/4) 帧）",
                params={"in": cut.transition_in, "out": cut.transition_out},
            )
        )
    n += 1
    passes.append(
        RenderPass(
            order=n,
            pass_id="encode",
            title="逐帧输出与编码",
            kind="encode",
            detail=f"{ts.duration_frames} 帧 PNG → ffmpeg h264 cut.mp4",
            params={"fps": ts.fps, "frames": ts.duration_frames},
        )
    )
    return passes
