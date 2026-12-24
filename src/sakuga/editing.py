"""Human / AI editing primitives shared by the web API and the AI assistant.

Two families of edits live here:

* **Online edits** — storyboard cuts and design settings (character sheets,
  art bible) may be edited while their gate is still open (``awaiting_review``)
  or after a reject / reopen (``changes_requested``), and before cuts are
  instantiated.  Once the gate is approved the edit window closes until the
  gate is reopened.  Every patch is validated with the same pydantic models /
  constraints as the pipeline.
* **AI touch-ups** — regenerate a layout, a single genga drawing, finish
  drawings, the background or the composite, or a character sheet's images,
  with an instruction, while the relevant review gate is still open.  Code
  checks / vision QA are refreshed, downstream composite is re-rendered when
  needed, and a ``changes_requested`` gate is put back to ``awaiting_review``
  once the fix is in.

Nothing here mutates the state machine's transition rules: promotion back to
``awaiting_review`` is only done for a gate that is currently
``changes_requested`` (the human asked for a fix and just got one).
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from . import layers as finish_layers
from .context import StageContext
from .models import (
    ArtBible,
    BackgroundArtifact,
    CharacterSheet,
    CutSpec,
    CutState,
    FinishArtifact,
    GengaArtifact,
    ProjectState,
    SheetImage,
    Storyboard,
    Timesheet,
)
from .providers import Provider, get_provider
from .providers.base import ImageRequest
from .qa import check as qa_check
from .qa import image_readable, make_report
from .project import Project, read_json, write_json
from .stages_cut import _dialogue_timings, run_background, run_composite, run_layout
from .stages_episode import load_character_sheets, load_registry
from .state import utc_now


class EditingError(Exception):
    """An edit was refused (bad window / validation / missing artifact)."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# --------------------------------------------------------------------------- #
# Shared constants
# --------------------------------------------------------------------------- #

EDITABLE_CUT_FIELDS = {
    "duration_frames",
    "shot_size",
    "camera_angle",
    "camera_move",
    "camera_notes",
    "action",
    "characters",
    "atmosphere",
    "dialogue",
    "sfx",
    "sfx_cues",
    "bgm_cues",
    "background_location_id",
    "time_of_day",
    "props",
    "transition_in",
    "transition_out",
    "layout_notes",
    "performance_notes",
    "reuse_of",
    "source_refs",
    "notes",
}

EDITABLE_CHARACTER_FIELDS = {
    "role",
    "proportions",
    "features",
    "palette",
    "line_color",
    "consistency_anchors",
    "avoid",
    "prompt_positive",
    "prompt_negative",
}

EDITABLE_ART_BIBLE_FIELDS = {"style_guide", "notes", "color_script"}


def _first_validation_message(exc: ValidationError) -> str:
    try:
        err = exc.errors()[0]
        loc = ".".join(str(x) for x in err.get("loc", []))
        msg = err.get("msg", "invalid value")
        return f"{loc}: {msg}" if loc else msg
    except Exception:
        return str(exc)[:300]


def _diff(old: dict[str, Any], patch: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for k, v in patch.items():
        before = old.get(k)
        if before != v:
            out.append({"field": k, "before": before, "after": v})
    return out


# --------------------------------------------------------------------------- #
# Storyboard online editing
# --------------------------------------------------------------------------- #


def storyboard_editable(proj: Project, state: ProjectState) -> tuple[bool, str]:
    ep = state.episode
    if not proj.storyboard_path(ep.episode_id).exists():
        return False, "分镜尚未生成"
    if ep.cuts_instantiated or ep.gates.get("storyboard") == "approved":
        return False, "Gate A 已通过并锁定；如需改稿请先打回或重新打开 Gate A"
    if ep.gates.get("storyboard") == "awaiting_review" and ep.stages.get("storyboard") == "done":
        return True, ""
    if ep.gates.get("storyboard") == "changes_requested" and ep.stages.get("storyboard") == "rework":
        # Gate A was rejected (or reopened): the cut list may be edited online
        # directly, then submitted back to awaiting_review via submit_storyboard().
        return True, ""
    if ep.stages.get("storyboard") != "done":
        return False, "分镜尚未生成"
    return False, "当前不在分镜待审/打回状态"


def _storyboard_and_cut(proj: Project, state: ProjectState, cut_id: str) -> tuple[Storyboard, CutSpec]:
    ep = state.episode
    sb_path = proj.storyboard_path(ep.episode_id)
    if not sb_path.exists():
        raise EditingError(404, "分镜尚未生成")
    try:
        sb = Storyboard.model_validate(read_json(sb_path))
    except Exception as exc:
        raise EditingError(500, f"读取分镜失败: {exc}")
    cut = next((c for c in sb.cuts if c.cut_id == cut_id), None)
    if cut is None:
        raise EditingError(404, f"cut 不存在: {cut_id}")
    return sb, cut


def plan_storyboard_patches(
    proj: Project, state: ProjectState, patches: dict[str, dict[str, Any]]
) -> tuple[dict[str, CutSpec], Storyboard, list[dict[str, Any]]]:
    """Validate patches for one or more cuts without writing.

    Multi-cut patches make duration edits possible: shortening one cut must be
    compensated on another so the episode total stays equal to the target.
    """
    if not isinstance(patches, dict) or not patches:
        raise EditingError(422, "没有要修改的字段")
    editable, reason = storyboard_editable(proj, state)
    if not editable:
        raise EditingError(409, reason or "当前不可编辑分镜")
    ep = state.episode
    sb_path = proj.storyboard_path(ep.episode_id)
    if not sb_path.exists():
        raise EditingError(404, "分镜尚未生成")
    try:
        sb = Storyboard.model_validate(read_json(sb_path))
    except Exception as exc:
        raise EditingError(500, f"读取分镜失败: {exc}")
    by_id = {c.cut_id: c for c in sb.cuts}
    multi = len(patches) > 1
    new_cuts: dict[str, CutSpec] = {}
    diff: list[dict[str, Any]] = []
    for cut_id, patch in patches.items():
        label = f"{cut_id}: " if multi else ""
        cut = by_id.get(str(cut_id))
        if cut is None:
            raise EditingError(404, f"cut 不存在: {cut_id}")
        if not isinstance(patch, dict) or not patch:
            raise EditingError(422, f"{label}没有要修改的字段")
        bad = [k for k in patch if k not in EDITABLE_CUT_FIELDS]
        if bad:
            raise EditingError(
                422,
                label
                + "以下字段不允许在线编辑: "
                + ", ".join(sorted(bad))
                + "（可编辑: "
                + ", ".join(sorted(EDITABLE_CUT_FIELDS))
                + "）",
            )
        old = cut.model_dump(mode="json")
        merged = dict(old)
        merged.update(patch)
        try:
            new_cut = CutSpec.model_validate(merged)
        except ValidationError as exc:
            raise EditingError(422, label + "字段校验失败 — " + _first_validation_message(exc))
        try:
            # explicit dialogue timing_hint ranges must fit the cut, or genga would fail later
            _dialogue_timings(new_cut, new_cut.duration_frames, proj.spec.format.fps)
        except ValueError as exc:
            raise EditingError(422, label + "台词时机校验失败 — " + str(exc))
        new_cuts[cut.cut_id] = new_cut
        changes = _diff(old, {k: new_cut.model_dump(mode="json").get(k) for k in patch})
        if multi:
            for d in changes:
                d["cut_id"] = cut.cut_id
        diff.extend(changes)
    sb_data = sb.model_dump(mode="json")
    sb_data["cuts"] = [(new_cuts.get(c.cut_id) or c).model_dump(mode="json") for c in sb.cuts]
    # Recompute the total so the Storyboard model validator does not mask the
    # friendlier target-frames message below when durations change.
    sb_data["total_duration_frames"] = sum(int(c["duration_frames"]) for c in sb_data["cuts"])
    try:
        new_sb = Storyboard.model_validate(sb_data)
    except ValidationError as exc:
        raise EditingError(422, "分镜校验失败 — " + _first_validation_message(exc))
    target_frames = int(round(proj.spec.format.target_runtime_sec * proj.spec.format.fps))
    if new_sb.total_duration_frames != target_frames:
        delta = target_frames - new_sb.total_duration_frames
        raise EditingError(
            422,
            f"分镜总帧数为 {new_sb.total_duration_frames}，必须等于目标 {target_frames}"
            f"（{proj.spec.format.target_runtime_sec}s × {proj.spec.format.fps}fps）；"
            f"请同时调整其他 cut 的 duration_frames（还差 {delta:+d} 帧）",
        )
    return new_cuts, new_sb, diff


def plan_storyboard_patch(
    proj: Project, state: ProjectState, cut_id: str, patch: dict[str, Any]
) -> tuple[CutSpec, Storyboard, list[dict[str, Any]]]:
    """Validate a single-cut patch without writing.  Raises EditingError on failure."""
    new_cuts, new_sb, diff = plan_storyboard_patches(proj, state, {cut_id: patch})
    return new_cuts[cut_id], new_sb, diff


def patch_storyboard_cuts(
    proj: Project, state: ProjectState, patches: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    new_cuts, new_sb, diff = plan_storyboard_patches(proj, state, patches)
    write_json(proj.storyboard_path(state.episode.episode_id), new_sb)
    return {
        "cuts": {cid: c.model_dump(mode="json") for cid, c in new_cuts.items()},
        "cut": next(iter(new_cuts.values())).model_dump(mode="json") if len(new_cuts) == 1 else None,
        "storyboard": new_sb.model_dump(mode="json"),
        "diff": diff,
    }


def patch_storyboard_cut(
    proj: Project, state: ProjectState, cut_id: str, patch: dict[str, Any]
) -> dict[str, Any]:
    res = patch_storyboard_cuts(proj, state, {cut_id: patch})
    return {"cut": res["cut"], "storyboard": res["storyboard"], "diff": res["diff"]}


def submit_storyboard(proj: Project, state: ProjectState) -> dict[str, Any]:
    """After Gate A was rejected (or reopened) the storyboard stage sits in
    ``rework``; editing the cut list online and submitting here marks the
    rework finished without regenerating (and overwriting) the document."""
    ep = state.episode
    if ep.cuts_instantiated or ep.gates.get("storyboard") == "approved":
        raise EditingError(409, "Gate A 已通过；如需改稿请走评审打回或 --reopen")
    if not proj.storyboard_path(ep.episode_id).exists():
        raise EditingError(409, "分镜尚未生成")
    if ep.stages.get("storyboard") == "rework" and ep.gates.get("storyboard") == "changes_requested":
        try:
            sb = Storyboard.model_validate(read_json(proj.storyboard_path(ep.episode_id)))
        except ValidationError as exc:
            raise EditingError(422, "分镜校验失败 — " + _first_validation_message(exc))
        target_frames = int(round(proj.spec.format.target_runtime_sec * proj.spec.format.fps))
        if sb.total_duration_frames != target_frames:
            raise EditingError(422, f"分镜总帧数为 {sb.total_duration_frames}，必须等于目标 {target_frames}")
        ep.stages["storyboard"] = "done"
        ep.gates["storyboard"] = "awaiting_review"
        proj.save_state(state)
    elif ep.gates.get("storyboard") == "awaiting_review" and ep.stages.get("storyboard") == "done":
        pass  # already waiting for Gate A
    else:
        raise EditingError(409, "当前状态无需提交复审（分镜需处于待审或打回状态）")
    return {"stage": ep.stages["storyboard"], "gate": ep.gates["storyboard"]}


# --------------------------------------------------------------------------- #
# Design (settings) online editing — Gate B window
# --------------------------------------------------------------------------- #


def design_editable(proj: Project, state: ProjectState) -> tuple[bool, str]:
    ep = state.episode
    has_docs = proj.art_bible_path.exists() or any(
        (proj.root / "assets" / "characters").glob("*/sheet.json")
    )
    if ep.cuts_instantiated or ep.gates.get("design") == "approved":
        return False, "Gate B 已通过并锁定；如需改设定请先打回或重新打开 Gate B"
    if not has_docs:
        return False, "设定尚未生成"
    if ep.gates.get("design") == "awaiting_review" and ep.stages.get("design") == "done":
        return True, ""
    if ep.gates.get("design") == "changes_requested" and ep.stages.get("design") == "rework":
        return True, ""
    if ep.stages.get("design") != "done":
        return False, "设定尚未生成"
    return False, "当前不在设定待审 / 打回状态"


_CID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")


def _character_sheet_path(proj: Project, character_id: str):
    cid = str(character_id or "")
    if not _CID_RE.fullmatch(cid):
        raise EditingError(422, f"无效的角色 ID: {character_id!r}")
    return proj.character_dir(cid) / "sheet.json"


def plan_character_patch(
    proj: Project, state: ProjectState, character_id: str, patch: dict[str, Any]
) -> tuple[CharacterSheet, list[dict[str, Any]]]:
    if not isinstance(patch, dict) or not patch:
        raise EditingError(422, "没有要修改的字段")
    bad = [k for k in patch if k not in EDITABLE_CHARACTER_FIELDS]
    if bad:
        raise EditingError(422, "以下角色设定字段不可修改: " + ", ".join(sorted(bad)))
    # validate the id format before the edit window so traversal-style ids are always 422
    path = _character_sheet_path(proj, character_id)
    editable, reason = design_editable(proj, state)
    if not editable:
        raise EditingError(409, reason or "当前不可修改设定")
    if not path.exists():
        raise EditingError(404, f"角色设定不存在: {character_id}")
    old = read_json(path)
    merged = dict(old)
    merged.update(patch)
    try:
        sheet = CharacterSheet.model_validate(merged)
    except ValidationError as exc:
        raise EditingError(422, "角色设定校验失败 — " + _first_validation_message(exc))
    return sheet, _diff(old, {k: sheet.model_dump(mode="json").get(k) for k in patch})


def _resubmit_design(proj: Project, state: ProjectState) -> bool:
    """After an online/AI fix in a changes_requested Gate B window, send it back to review."""
    ep = state.episode
    if ep.stages.get("design") == "rework" and ep.gates.get("design") == "changes_requested":
        ep.stages["design"] = "done"
        ep.gates["design"] = "awaiting_review"
        return True
    return False


def _sync_character_registry(proj: Project, sheet: CharacterSheet, file_map: dict[str, str] | None = None) -> None:
    if not proj.asset_registry_path.exists():
        return
    try:
        reg = load_registry(proj)
    except Exception:
        return
    changed = False
    for asset in reg.assets:
        if asset.asset_id != sheet.character_id:
            continue
        if asset.versions and asset.versions[-1].prompt != sheet.prompt_positive:
            asset.versions[-1].prompt = sheet.prompt_positive
            changed = True
        if file_map:
            for ver in asset.versions:
                for f in ver.files:
                    if f.file in file_map:
                        f.file = file_map[f.file]
                        changed = True
    if changed:
        write_json(proj.asset_registry_path, reg)


def patch_character_sheet(
    proj: Project, state: ProjectState, character_id: str, patch: dict[str, Any]
) -> dict[str, Any]:
    sheet, diff = plan_character_patch(proj, state, character_id, patch)
    write_json(_character_sheet_path(proj, character_id), sheet)
    _sync_character_registry(proj, sheet)
    promoted = _resubmit_design(proj, state)
    if promoted:
        proj.save_state(state)
    return {"character_id": character_id, "sheet": sheet.model_dump(mode="json"), "diff": diff, "resubmitted": promoted}


def plan_art_bible_patch(
    proj: Project, state: ProjectState, patch: dict[str, Any]
) -> tuple[ArtBible, list[dict[str, Any]]]:
    if not isinstance(patch, dict) or not patch:
        raise EditingError(422, "没有要修改的字段")
    bad = [k for k in patch if k not in EDITABLE_ART_BIBLE_FIELDS]
    if bad:
        raise EditingError(422, "以下美术设定字段不可修改: " + ", ".join(sorted(bad)))
    editable, reason = design_editable(proj, state)
    if not editable:
        raise EditingError(409, reason or "当前不可修改设定")
    if not proj.art_bible_path.exists():
        raise EditingError(404, "美术设定尚未生成")
    old = read_json(proj.art_bible_path)
    merged = dict(old)
    applied = dict(patch)
    # style_guide is a small record: accept partial patches and merge field by field
    if isinstance(patch.get("style_guide"), dict) and isinstance(old.get("style_guide"), dict):
        merged_sg = {**old["style_guide"], **patch["style_guide"]}
        merged["style_guide"] = merged_sg
        applied["style_guide"] = merged_sg
    else:
        merged.update(patch)
    try:
        art = ArtBible.model_validate(merged)
    except ValidationError as exc:
        raise EditingError(422, "美术设定校验失败 — " + _first_validation_message(exc))
    dumped = art.model_dump(mode="json")
    return art, _diff(old, {k: dumped.get(k) for k in applied})


def patch_art_bible(proj: Project, state: ProjectState, patch: dict[str, Any]) -> dict[str, Any]:
    art, diff = plan_art_bible_patch(proj, state, patch)
    write_json(proj.art_bible_path, art)
    promoted = _resubmit_design(proj, state)
    if promoted:
        proj.save_state(state)
    return {"art_bible": art.model_dump(mode="json"), "diff": diff, "resubmitted": promoted}


def submit_design(proj: Project, state: ProjectState) -> dict[str, Any]:
    ep = state.episode
    if ep.cuts_instantiated or ep.gates.get("design") == "approved":
        raise EditingError(409, "Gate B 已通过；如需改稿请走评审打回或重新打开")
    if ep.stages.get("design") == "rework" and ep.gates.get("design") == "changes_requested":
        for p in (proj.root / "assets" / "characters").glob("*/sheet.json"):
            try:
                CharacterSheet.model_validate(read_json(p))
            except Exception as exc:
                raise EditingError(422, f"角色设定校验失败（{p.parent.name}）: {exc}")
        if proj.art_bible_path.exists():
            try:
                ArtBible.model_validate(read_json(proj.art_bible_path))
            except Exception as exc:
                raise EditingError(422, f"美术设定校验失败: {exc}")
        ep.stages["design"] = "done"
        ep.gates["design"] = "awaiting_review"
        proj.save_state(state)
    elif ep.gates.get("design") == "awaiting_review" and ep.stages.get("design") == "done":
        pass
    else:
        raise EditingError(409, "当前状态无需提交复审（设定需处于待审或打回状态）")
    return {"stage": ep.stages["design"], "gate": ep.gates["design"]}


# --------------------------------------------------------------------------- #
# AI touch-ups (image regeneration with an instruction)
# --------------------------------------------------------------------------- #


def _ctx(project: Project, state: ProjectState, provider: Provider | str | None) -> StageContext:
    if isinstance(provider, Provider):
        prov = provider
    else:
        try:
            prov = get_provider(provider or "mock")
        except Exception as exc:
            raise EditingError(503, f"无法初始化 provider: {exc}")
    return StageContext(project, prov, state)


def _clean_instruction(instruction: str) -> str:
    text = " ".join(str(instruction or "").split()).strip()
    if not text:
        raise EditingError(422, "缺少修改说明（instruction）")
    return text[:500]


def _cut_state(state: ProjectState, cut_id: str) -> CutState:
    cut = state.episode.cuts.get(cut_id)
    if cut is None:
        raise EditingError(404, f"cut {cut_id} 尚未开始作画（需先通过分镜定稿与设定定稿）")
    return cut


def _guard_cut_editable(cut: CutState, purpose: str) -> None:
    if cut.locked:
        raise EditingError(409, "全片已锁定（全片终审已通过）；如需修改请先重新打开全片终审")
    if cut.approved:
        raise EditingError(409, f"cut {cut.cut_id} 已通过成片审；如需再修请先打回或重新打开成片审（{purpose}）")


def _refs_existing(project: Project, refs: list[str]) -> list[str]:
    out: list[str] = []
    for r in refs:
        if r and r not in out and project.abs(r).exists():
            out.append(r)
    return out


def _next_ai_index(stage_dir, stem: str) -> int:
    n = 1
    while (stage_dir / f"{stem}_ai{n}.png").exists() or (stage_dir / f"{stem}_ai{n}_color.png").exists():
        n += 1
    return n


def _promote_gate_if_changes(cut: CutState, gate: str, stages_done: list[str] | None = None) -> bool:
    """A gate rejected/reopened to rework goes back to review once an AI fix landed.

    The corresponding stage(s) are marked ``done`` again so the next engine run
    does not re-execute (and overwrite) the fixed artifact.
    """
    if cut.gates.get(gate) == "changes_requested":
        cut.gates[gate] = "awaiting_review"
        for s in stages_done or [gate]:
            if s in cut.stages:
                cut.stages[s] = "done"
        return True
    return False


def retouch_genga(
    project: Project,
    state: ProjectState,
    cut_id: str,
    drawing_ref: str,
    instruction: str,
    provider: Provider | str | None = None,
) -> dict[str, Any]:
    """Redraw one genga drawing (e.g. G2) with an edit instruction; other drawings stay untouched."""
    text = _clean_instruction(instruction)
    cut_state = _cut_state(state, cut_id)
    _guard_cut_editable(cut_state, "原画")
    gate = cut_state.gates.get("genga")
    if gate not in ("awaiting_review", "changes_requested"):
        if gate == "approved":
            raise EditingError(409, "原画审（Gate D）已通过；如需修原画请先打回原画审")
        raise EditingError(409, "原画尚未生成，无法修原画")
    ep_id = state.episode.episode_id
    genga_dir = project.cut_stage_dir(cut_id, "genga", ep_id)
    genga_path = genga_dir / "genga.json"
    if not genga_path.exists():
        raise EditingError(404, "原画尚未生成")
    genga = GengaArtifact.model_validate(read_json(genga_path))
    cut = next((c for c in Storyboard.model_validate(read_json(project.storyboard_path(ep_id))).cuts if c.cut_id == cut_id), None)
    if cut is None:
        raise EditingError(404, f"分镜里找不到 cut {cut_id}")
    ref = (drawing_ref or "").strip().upper()
    if not ref:
        ref = genga.drawings[0].drawing_ref if genga.drawings else "G1"
    drawing = next((d for d in genga.drawings if d.drawing_ref.upper() == ref), None)
    if drawing is None:
        raise EditingError(
            404, f"找不到原画 {drawing_ref}；可修的原画: " + ", ".join(d.drawing_ref for d in genga.drawings)
        )
    old_rel = drawing.file
    old_abs = project.abs(old_rel)
    k = _next_ai_index(genga_dir, f"v{genga.version}_{drawing.drawing_ref}")
    out = genga_dir / f"v{genga.version}_{drawing.drawing_ref}_ai{k}.png"
    refs = _refs_existing(project, [old_rel] + list(genga.refs))
    fmt = project.spec.format
    ctx = _ctx(project, state, provider)
    prompt = (
        f"{genga.prompt}, key pose: {drawing.pose}, expression: {drawing.expression}"
        + (f". Atmosphere: {cut.atmosphere}" if cut.atmosphere else "")
        + f". Edit instruction (apply precisely, keep everything else identical): {text}"
    )
    checks = ["follows_approved_layout", "character_on_model", "clean_lineart_ready_for_inbetweening"]
    _img_res, qa_report = ctx.checked_image(
        ImageRequest(
            kind="genga",
            label=f"{cut_id} {drawing.drawing_ref} AI 修图",
            prompt=prompt,
            out_path=out,
            width=fmt.width,
            height=fmt.height,
            refs=refs,
            seed=drawing.drawing_no + 23 + k,
            meta={
                "cut_id": cut_id,
                "drawing_ref": drawing.drawing_ref,
                "pose": drawing.pose,
                "variant": drawing.drawing_no + 20 + k,
                "atmosphere": cut.atmosphere,
                "edit_instruction": text,
            },
        ),
        stage="genga",
        target_id=cut_id,
        checks=checks,
    )
    drawing.file = project.rel(out)
    note = f"AI 修图：{text[:80]}"
    drawing.notes = f"{drawing.notes} · {note}" if drawing.notes else note
    write_json(genga_path, genga)

    # Merge the fresh vision checks into genga_qa.json (code checks stay valid).
    qa_path = genga_dir / "genga_qa.json"
    try:
        qa_doc = read_json(qa_path) if qa_path.exists() else {}
    except Exception:
        qa_doc = {}
    if not isinstance(qa_doc, dict) or not isinstance(qa_doc.get("checks"), list) or not qa_doc.get("target"):
        # qa file missing / corrupt: rebuild the report envelope so the merge still works
        qa_doc = make_report(f"genga:{cut_id}", []).model_dump(mode="json")
    prefix = f"[AI 修图 {drawing.drawing_ref}] "
    orig_prefix = f"[{drawing.drawing_ref}]"

    def _own_detail(detail: str) -> bool:
        # "[Gx]", "[Gx] detail", "[AI 修图 Gx] ..." — but never "[Gx0]" for drawing Gx
        return detail == orig_prefix or detail.startswith(orig_prefix + " ") or detail.startswith(prefix)

    # replace this drawing's previous checks (original [Gx] and earlier AI retouch checks)
    # so a re-retouch can recover a previously failed check
    checks_list = [c for c in qa_doc["checks"] if not _own_detail(str(c.get("detail", "")))]
    for c in qa_report.checks:
        checks_list.append(
            {"name": c.name, "passed": c.passed, "detail": prefix + c.detail, "severity": c.severity}
        )
    qa_doc["checks"] = checks_list
    qa_doc["passed"] = all(c.get("passed", True) for c in checks_list if c.get("severity") == "error")
    write_json(qa_path, qa_doc)

    if _promote_gate_if_changes(cut_state, "genga", ["genga"]):
        project.save_state(state)
    return {
        "target": "genga",
        "cut_id": cut_id,
        "drawing_ref": drawing.drawing_ref,
        "instruction": text,
        "before_file": old_rel,
        "after_file": project.rel(out),
        "files": [{"label": drawing.drawing_ref, "before": old_rel, "after": project.rel(out)}],
        "version": genga.version,
        "qa_passed": bool(qa_report.passed),
        "rerendered": False,
    }


def regenerate_layout(
    project: Project,
    state: ProjectState,
    cut_id: str,
    instruction: str,
    provider: Provider | str | None = None,
) -> dict[str, Any]:
    text = _clean_instruction(instruction)
    cut_state = _cut_state(state, cut_id)
    _guard_cut_editable(cut_state, "Layout")
    gate = cut_state.gates.get("layout")
    if gate not in ("awaiting_review", "changes_requested"):
        if gate == "approved":
            raise EditingError(409, "Layout 审（Gate C）已通过；如需改 Layout 请先打回 Layout 审")
        raise EditingError(409, "Layout 尚未生成，无法修改")
    ep_id = state.episode.episode_id
    layout_dir = project.cut_stage_dir(cut_id, "layout", ep_id)
    old_files = []
    if (layout_dir / "layout.json").exists():
        old_files = list(read_json(layout_dir / "layout.json").get("files") or [])
    ctx = _ctx(project, state, provider)
    try:
        run_layout(ctx, cut_id, extra_instruction=text)
    except EditingError:
        raise
    except Exception as exc:
        raise EditingError(500, f"重新生成 Layout 失败: {exc}")
    art = read_json(layout_dir / "layout.json")
    qa = read_json(layout_dir / "layout_qa.json") if (layout_dir / "layout_qa.json").exists() else {}
    if _promote_gate_if_changes(cut_state, "layout", ["layout"]):
        project.save_state(state)
    after = (art.get("files") or [""])[0]
    before = old_files[0] if old_files else ""
    return {
        "target": "layout",
        "cut_id": cut_id,
        "instruction": text,
        "before_file": before,
        "after_file": after,
        "files": [{"label": f"Layout v{art.get('version')}", "before": before, "after": after}],
        "version": art.get("version"),
        "qa_passed": bool(qa.get("passed", True)),
        "rerendered": False,
    }


def _style_note(project: Project, cut: CutSpec) -> str:
    note = ""
    if project.art_bible_path.exists():
        try:
            art = ArtBible.model_validate(read_json(project.art_bible_path))
            sg = art.style_guide
            note = f" Style: {sg.art_style}; shading: {sg.shading}; color mood: {sg.color_mood}."
        except Exception:
            note = ""
    if cut.atmosphere:
        note += f" Atmosphere: {cut.atmosphere}."
    bgm_moods = "; ".join(dict.fromkeys(m.mood for m in cut.bgm_cues if m.mood))
    if bgm_moods:
        note += f" Music mood: {bgm_moods}."
    return note


def retouch_finish(
    project: Project,
    state: ProjectState,
    cut_id: str,
    drawing_ref: str,
    instruction: str,
    provider: Provider | str | None = None,
) -> dict[str, Any]:
    """Redraw coloured finish drawings (one ``drawing_ref`` or all when empty) and re-composite."""
    text = _clean_instruction(instruction)
    cut_state = _cut_state(state, cut_id)
    _guard_cut_editable(cut_state, "上色")
    if cut_state.gates.get("cut") == "approved":
        raise EditingError(409, "成片审（Gate E）已通过；如需再修请先打回成片审")
    if cut_state.gates.get("genga") != "approved":
        raise EditingError(409, "原画审（Gate D）还没通过，上色尚未定稿；请先处理原画审")
    if cut_state.stages.get("finish") not in ("done", "rework"):
        raise EditingError(409, "动画中割 / 上色还没有就绪（可能正被打回）；请先重新生成动画中割 → 上色，再修上色")
    if cut_state.gates.get("cut") == "changes_requested":
        if cut_state.stages.get("finish") == "pending" or cut_state.stages.get("background") != "done":
            raise EditingError(409, "成片审这次打回的不是上色 / 合成（比如是背景或更早的工序）；请先处理被打回的那个工序")
    ep_id = state.episode.episode_id
    finish_dir = project.cut_stage_dir(cut_id, "finish", ep_id)
    finish_path = finish_dir / "finish.json"
    if not finish_path.exists():
        raise EditingError(409, "上色尚未生成（需先通过原画审并跑完动画中割 · 上色）")
    finish = FinishArtifact.model_validate(read_json(finish_path))
    cut = next(
        (c for c in Storyboard.model_validate(read_json(project.storyboard_path(ep_id))).cuts if c.cut_id == cut_id),
        None,
    )
    if cut is None:
        raise EditingError(404, f"分镜里找不到 cut {cut_id}")
    ref = (drawing_ref or "").strip().upper()
    targets = [d for d in finish.drawings if not ref or d.drawing_ref.upper() == ref]
    if not targets:
        avail = ", ".join(d.drawing_ref for d in finish.drawings[:12])
        raise EditingError(404, f"找不到上色图 {drawing_ref}；可修的有: {avail} …")
    sheets = load_character_sheets(project)
    primary = None
    for cc in cut.characters:
        if cc.character_id in sheets:
            primary = sheets[cc.character_id]
            break
    if primary is None and sheets:
        primary = next(iter(sheets.values()))
    palette_dict = {c.slot: c.hex for c in primary.palette} if primary else {}
    model_refs = [img.file for img in primary.turnaround[:1] + primary.expressions[:1]] if primary else []
    style = _style_note(project, cut)
    fmt = project.spec.format
    ctx = _ctx(project, state, provider)
    mapping: list[dict[str, str]] = []
    for idx, d in enumerate(targets):
        if not d.files:
            continue
        old_rel = d.files[0].file
        k = _next_ai_index(finish_dir, f"v{finish.version}_{d.drawing_ref}")
        out = finish_dir / f"v{finish.version}_{d.drawing_ref}_ai{k}_color.png"
        refs = _refs_existing(project, [old_rel] + model_refs)
        ctx.image(
            ImageRequest(
                kind="finish",
                label=f"{cut_id} {d.drawing_ref} AI 修图",
                prompt=(
                    f"anime cel finish (colored layer) for {cut_id} drawing {d.drawing_ref}, "
                    f"flat cel colors following the color design, clean lines, transparent background."
                    + style
                    + f". Edit instruction (apply precisely, keep everything else identical): {text}"
                ),
                out_path=out,
                width=fmt.width,
                height=fmt.height,
                refs=refs,
                seed=idx + 41 + k,
                meta={
                    "cut_id": cut_id,
                    "drawing_ref": d.drawing_ref,
                    "variant": idx + 30 + k,
                    "palette": palette_dict,
                    "line_color": primary.line_color if primary else "#1A1A1A",
                    "edit_instruction": text,
                },
            ),
            stage="finish",
            target_id=cut_id,
        )
        # Rebuild the cel stack for the retouched drawing: mock wrote sibling layers;
        # a real model returns one flat cel which is decomposed ("先合后拆").
        sib = finish_layers.sibling_layer_paths(out)
        stacked = all(sib[r].exists() for r in ("line", "color"))
        d.files = finish_layers.collect_finish_layers(
            project.rel, out, palette_dict, primary.line_color if primary else "#1A1A1A", stacked_hint=stacked
        )
        d.palette_checked = image_readable(out)
        d.stacked = True
        mapping.append({"label": d.drawing_ref, "before": old_rel, "after": project.rel(out)})
    write_json(finish_path, finish)
    # refresh the code-level QA report
    try:
        douga = read_json(project.cut_stage_dir(cut_id, "douga", ep_id) / "douga.json")
        refs_ok = [d.drawing_ref for d in finish.drawings] == [d.drawing_ref for d in douga.get("drawings", [])]
    except Exception:
        refs_ok = True
    report = make_report(
        f"finish:{cut_id}",
        [
            qa_check("finish_covers_all_douga_drawings", refs_ok, f"{len(finish.drawings)} drawings"),
            qa_check(
                "all_finish_files_readable",
                all(image_readable(project.abs(f.file)) for d in finish.drawings for f in d.files),
                "",
            ),
            qa_check("palette_design_present", bool(palette_dict), f"{len(palette_dict)} color slots", severity="warning"),
        ],
    )
    write_json(finish_dir / "finish_qa.json", report)
    # re-run the deterministic self-check on the retouched drawings → refresh pinned issues
    try:
        from . import issues as issue_book

        new_issues = []
        for d in targets:
            _cs, _iss = issue_book.finish_drawing_checks(project, d, palette_dict, version=finish.version)
            new_issues.extend(_iss)
        issue_book.sync_issues(
            project,
            cut_id,
            "finish",
            issue_book._merge_open_issues(
                project, cut_id, ep_id, "finish", new_issues, {d.drawing_ref for d in targets}
            ),
            drawings={d.drawing_ref for d in targets},
            artifact_version=finish.version,
            episode_id=ep_id,
        )
    except Exception:
        pass

    state_changed = False
    if cut_state.stages.get("finish") == "rework":
        cut_state.stages["finish"] = "done"
        state_changed = True
    rerendered = False
    comp_dir = project.cut_stage_dir(cut_id, "composite", ep_id)
    if (comp_dir / "composite.json").exists():
        try:
            run_composite(ctx, cut_id)
            rerendered = True
        except Exception as exc:
            # never leave a stale video behind an "awaiting review" gate
            cut_state.stages["composite"] = "rework"
            if cut_state.gates.get("cut") == "awaiting_review":
                cut_state.gates["cut"] = "changes_requested"
            project.save_state(state)
            raise EditingError(500, f"上色已修改，但重新合成成片失败：{exc}；请重新生成（重做合成）后再送审")
        if _promote_gate_if_changes(cut_state, "cut", ["composite"]):
            state_changed = True
    if state_changed:
        project.save_state(state)
    first = mapping[0] if mapping else {"label": "", "before": "", "after": ""}
    return {
        "target": "finish",
        "cut_id": cut_id,
        "drawing_ref": ref or "全部",
        "instruction": text,
        "before_file": first["before"],
        "after_file": first["after"],
        "files": mapping,
        "version": finish.version,
        "qa_passed": bool(report.passed),
        "rerendered": rerendered,
    }


def regenerate_background(
    project: Project,
    state: ProjectState,
    cut_id: str,
    instruction: str,
    provider: Provider | str | None = None,
) -> dict[str, Any]:
    text = _clean_instruction(instruction)
    cut_state = _cut_state(state, cut_id)
    _guard_cut_editable(cut_state, "背景")
    if cut_state.gates.get("layout") != "approved":
        raise EditingError(409, "背景要等 Layout 审通过后才能画；请先通过 Layout 审")
    if cut_state.gates.get("cut") == "approved":
        raise EditingError(409, "成片审（Gate E）已通过；如需再修请先打回成片审")
    if cut_state.gates.get("cut") == "changes_requested":
        if not (
            cut_state.gates.get("genga") == "approved"
            and cut_state.stages.get("finish") == "done"
            and cut_state.stages.get("background") in ("done", "rework")
        ):
            raise EditingError(409, "成片审这次打回的不是背景 / 合成（比如是动画中割、上色或更早的工序）；请先处理被打回的那个工序")
    ep_id = state.episode.episode_id
    bg_dir = project.cut_stage_dir(cut_id, "background", ep_id)
    bg_path = bg_dir / "background.json"
    old_file = ""
    if bg_path.exists():
        try:
            old_file = (read_json(bg_path).get("layers") or [{}])[0].get("file", "")
        except Exception:
            old_file = ""
    try:
        sb = Storyboard.model_validate(read_json(project.storyboard_path(ep_id)))
        cut = next((c for c in sb.cuts if c.cut_id == cut_id), None)
    except Exception:
        sb = None
        cut = None
    if cut is not None and cut.reuse_of:
        raise EditingError(
            409, f"cut {cut_id} 的背景是兼用（复用 {cut.reuse_of}）；请改源 cut 的背景，或修改分镜里的 reuse_of"
        )
    if not project.art_bible_path.exists():
        raise EditingError(409, "美术设定尚未生成，无法重画背景")
    if not bg_path.exists() and cut_state.stages.get("background") == "pending":
        raise EditingError(409, "背景还没开始画；请先点「开始生成」")
    # 兼用 cuts that already drew their background from this cut must be redone;
    # refuse up front if one of them is already approved / locked.
    dependents = [c.cut_id for c in (sb.cuts if sb is not None else []) if c.cut_id != cut_id and c.reuse_of == cut_id]
    for dep in dependents:
        dcs = state.episode.cuts.get(dep)
        if dcs is None:
            continue
        if dcs.locked or dcs.approved or dcs.gates.get("cut") == "approved":
            raise EditingError(
                409,
                f"cut {dep} 兼用了 {cut_id} 的背景，并且已通过成片审或已锁定；"
                f"请先打回 {dep} 的成片审（重新打开），再重画 {cut_id} 的背景",
            )
    ctx = _ctx(project, state, provider)
    try:
        run_background(ctx, cut_id, extra_instruction=text)
    except EditingError:
        raise
    except Exception as exc:
        raise EditingError(500, f"重画背景失败: {exc}")
    art = read_json(bg_path)
    qa = read_json(bg_dir / "background_qa.json") if (bg_dir / "background_qa.json").exists() else {}
    after = (art.get("layers") or [{}])[0].get("file", "")
    state_changed = False
    if cut_state.stages.get("background") == "rework":
        cut_state.stages["background"] = "done"
        state_changed = True
    rerendered = False
    if (project.cut_stage_dir(cut_id, "composite", ep_id) / "composite.json").exists():
        try:
            run_composite(ctx, cut_id)
            rerendered = True
        except Exception as exc:
            cut_state.stages["composite"] = "rework"
            if cut_state.gates.get("cut") == "awaiting_review":
                cut_state.gates["cut"] = "changes_requested"
            project.save_state(state)
            raise EditingError(500, f"背景已更新，但重新合成成片失败：{exc}；请重新生成（重做合成）后再送审")
        if _promote_gate_if_changes(cut_state, "cut", ["composite"]):
            state_changed = True
    # 兼用 cuts that already had a background: mark them so the next engine run
    # re-copies the new source background and re-composites them.
    marked_dependents: list[str] = []
    for dep in dependents:
        dcs = state.episode.cuts.get(dep)
        if dcs is None or dcs.stages.get("background") != "done":
            continue
        dcs.stages["background"] = "rework"
        dcs.stages["composite"] = "pending"
        if dcs.gates.get("cut") == "awaiting_review":
            dcs.gates["cut"] = "changes_requested"
        dcs.approved = False
        marked_dependents.append(dep)
        state_changed = True
    if state_changed:
        project.save_state(state)
    return {
        "target": "background",
        "cut_id": cut_id,
        "instruction": text,
        "before_file": old_file,
        "after_file": after,
        "files": [{"label": f"背景 v{art.get('version')}", "before": old_file, "after": after}],
        "version": art.get("version"),
        "qa_passed": bool(qa.get("passed", True)),
        "rerendered": rerendered,
        "dependent_cuts": marked_dependents,
    }


def rerender_composite(
    project: Project, state: ProjectState, cut_id: str, provider: Provider | str | None = None
) -> dict[str, Any]:
    cut_state = _cut_state(state, cut_id)
    _guard_cut_editable(cut_state, "成片")
    if cut_state.gates.get("layout") != "approved" or cut_state.gates.get("genga") != "approved":
        raise EditingError(409, "构图审或原画审还没通过；成片要等上色与背景都完成后再合成")
    if cut_state.stages.get("finish") != "done" or cut_state.stages.get("background") != "done":
        raise EditingError(409, "上色或背景还没有就绪（可能正被打回）；请先完成对应工序，再重新合成")
    ep_id = state.episode.episode_id
    comp_dir = project.cut_stage_dir(cut_id, "composite", ep_id)
    old_video = ""
    if (comp_dir / "composite.json").exists():
        old_video = read_json(comp_dir / "composite.json").get("output_video", "")
    ctx = _ctx(project, state, provider)
    try:
        run_composite(ctx, cut_id)
    except Exception as exc:
        raise EditingError(422, f"重新合成失败: {exc}")
    art = read_json(comp_dir / "composite.json")
    if _promote_gate_if_changes(cut_state, "cut", ["composite"]):
        project.save_state(state)
    after = art.get("output_video", "")
    qa = read_json(comp_dir / "composite_qa.json") if (comp_dir / "composite_qa.json").exists() else {}
    return {
        "target": "composite",
        "cut_id": cut_id,
        "instruction": "",
        "before_file": old_video,
        "after_file": after,
        "files": [{"label": f"成片 v{art.get('version')}", "before": old_video, "after": after}],
        "version": art.get("version"),
        "qa_passed": bool(qa.get("passed", True)),
        "rerendered": True,
    }


def retouch_character_images(
    project: Project,
    state: ProjectState,
    character_id: str,
    instruction: str,
    provider: Provider | str | None = None,
) -> dict[str, Any]:
    """Redraw a character sheet's turnaround / expression images with an instruction (Gate B window)."""
    text = _clean_instruction(instruction)
    editable, reason = design_editable(project, state)
    if not editable:
        raise EditingError(409, reason or "当前不可修改设定")
    path = _character_sheet_path(project, character_id)
    if not path.exists():
        raise EditingError(404, f"角色设定不存在: {character_id}")
    sheet = CharacterSheet.model_validate(read_json(path))
    sheet_dir = project.character_dir(character_id)
    palette_dict = {c.slot: c.hex for c in sheet.palette}
    fmt_w, fmt_h = 768, 512
    ctx = _ctx(project, state, provider)
    k = 1
    while any(sheet_dir.glob(f"v{sheet.version}_ai{k}_*.png")):
        k += 1
    front_rel = sheet.turnaround[0].file if sheet.turnaround else ""
    mapping: list[dict[str, str]] = []
    for i, img in enumerate(list(sheet.turnaround)):
        old_rel = img.file
        out = sheet_dir / f"v{sheet.version}_ai{k}_{img.label}.png"
        refs = _refs_existing(project, ([front_rel] if front_rel else []) + [old_rel])
        ctx.image(
            ImageRequest(
                kind="character_sheet",
                label=f"{sheet.name} · {img.label} AI 修图",
                prompt=(
                    f"{sheet.prompt_positive}, turnaround {img.label} view, full body."
                    f" Edit instruction (apply precisely, keep character identity): {text}"
                ),
                out_path=out,
                width=fmt_w,
                height=fmt_h,
                refs=refs,
                seed=i + 51 + k,
                meta={
                    "label": f"{sheet.name} · {img.label}",
                    "palette": palette_dict,
                    "variant": i + 10 + k,
                    "version": sheet.version,
                    "edit_instruction": text,
                },
            ),
            stage="character_design",
            target_id=character_id,
        )
        img.file = project.rel(out)
        if i == 0:
            front_rel = img.file
        mapping.append({"label": img.label, "before": old_rel, "after": project.rel(out)})
    for i, img in enumerate(list(sheet.expressions)):
        old_rel = img.file
        out = sheet_dir / f"v{sheet.version}_ai{k}_expr_{i}.png"
        refs = _refs_existing(project, [front_rel, old_rel])
        ctx.image(
            ImageRequest(
                kind="character_sheet",
                label=f"{sheet.name} · 表情 {img.label} AI 修图",
                prompt=(
                    f"{sheet.prompt_positive}, expression sheet: {img.label}."
                    f" Edit instruction (apply precisely, keep character identity): {text}"
                ),
                out_path=out,
                width=fmt_w,
                height=fmt_h,
                refs=refs,
                seed=60 + i + k,
                meta={
                    "label": f"{sheet.name} · 表情 · {img.label}",
                    "palette": palette_dict,
                    "variant": i + 20 + k,
                    "version": sheet.version,
                    "edit_instruction": text,
                },
            ),
            stage="character_design",
            target_id=character_id,
        )
        img.file = project.rel(out)
        mapping.append({"label": f"表情·{img.label}", "before": old_rel, "after": project.rel(out)})
    if not mapping:
        raise EditingError(409, "角色设定里没有可重画的设定图")
    write_json(path, sheet)
    _sync_character_registry(project, sheet, {m["before"]: m["after"] for m in mapping})
    promoted = _resubmit_design(project, state)
    if promoted:
        project.save_state(state)
    first = mapping[0]
    return {
        "target": "character_sheet",
        "character_id": character_id,
        "instruction": text,
        "before_file": first["before"],
        "after_file": first["after"],
        "files": mapping,
        "version": sheet.version,
        "qa_passed": True,
        "rerendered": False,
    }
