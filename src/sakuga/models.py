"""Canonical data contracts (artifacts) for the SAKUGA pipeline.

Every artifact written by a stage is validated against one of these models.
`scripts/export_schemas.py` exports them to `schemas/*.schema.json`.

Conventions
-----------
* All ids are stable slugs: ``ep01``, ``S01``, ``C001``, ``CH-001``, ``LOC-001``.
* ``*_frames`` are integers on the 24 fps frame grid (0-based indices).
* Every generated artifact carries a ``Provenance`` block so that a reviewer can
  trace which provider/model/attempt produced it.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from . import SCHEMA_VERSION


class SakugaModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# --------------------------------------------------------------------------- #
# Provenance & QA
# --------------------------------------------------------------------------- #


class Provenance(SakugaModel):
    generator: str = "mock"  # "mock" | "human" | "gpt-6.3-astra" | ...
    provider: str = "mock"
    created_at: str = ""
    attempt: int = 1
    notes: str = ""


class QACheck(SakugaModel):
    name: str
    passed: bool
    detail: str = ""
    severity: Literal["error", "warning"] = "error"


class IssueRegion(SakugaModel):
    """Normalised bounding box (0..1 of the image) — where the problem is on the picture."""

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    w: float = Field(gt=0.0, le=1.0)
    h: float = Field(gt=0.0, le=1.0)


IssueSource = Literal["deterministic", "vlm", "human"]
IssueSeverity = Literal["S1", "S2", "S3"]
IssueStatus = Literal["open", "fixing", "fixed", "dismissed", "superseded"]
# deterministic autofix kinds: fill (涂り漏れ) / recolor (色パカ) / clip (色はみ出し)
# model retouch kinds: retouch (局部重画) / note (人给的备注，仅提示)
IssueFixKind = Literal["none", "fill", "recolor", "clip", "retouch", "rerender"]


class ImageIssue(SakugaModel):
    """One self-check finding pinned to a position on one image."""

    issue_id: str = ""
    stage: str = ""  # layout / genga / douga / finish / background / composite
    drawing_ref: str = ""
    file: str = ""  # image the pin lives on (project-relative)
    artifact_version: int = 1
    code: str = "generic"  # fill_hole / color_bleed / color_mismatch / flicker / vlm:<check>
    source: IssueSource = "deterministic"
    title: str = ""
    detail: str = ""
    severity: IssueSeverity = "S2"
    region: IssueRegion | None = None
    fix_kind: IssueFixKind = "none"
    fix_params: dict[str, Any] = Field(default_factory=dict)
    status: IssueStatus = "open"
    fix_note: str = ""
    fingerprint: str = ""
    created_at: str = ""
    resolved_at: str = ""


class AutoQAReport(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    target: str  # e.g. "layout:C001" / "cut:C001" / "episode:ep01"
    passed: bool
    checks: list[QACheck] = Field(default_factory=list)
    issues: list[ImageIssue] = Field(default_factory=list)
    provenance: Provenance = Field(default_factory=lambda: Provenance(generator="code"))


class IssueHistoryEntry(SakugaModel):
    at: str = ""
    action: str = ""  # found / fixed / dismissed / superseded / human_added / scanned
    issue_id: str = ""
    detail: str = ""


class IssueBook(SakugaModel):
    """Per-cut issue ledger: every self-check finding pinned to a picture, with its fix history."""

    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str = "ep01"
    updated_at: str = ""
    issues: list[ImageIssue] = Field(default_factory=list)
    history: list[IssueHistoryEntry] = Field(default_factory=list)


class CalibrationRecord(SakugaModel):
    """One human gate verdict joined with the AI self-check state at that moment.

    This is the 'self-supervision' loop: when the AI said pass but the human
    rejected (or vice versa) the case becomes a calibration sample.
    """

    review_id: str = ""
    gate: str = ""
    cut_id: str = ""
    decision: Literal["approve", "request_changes"] = "approve"
    open_issues: int = 0
    open_codes: list[str] = Field(default_factory=list)
    outcome: Literal["agree_pass", "agree_reject", "ai_pass_human_reject", "ai_flag_human_approve"] = "agree_pass"
    notes: str = ""
    created_at: str = ""


# --------------------------------------------------------------------------- #
# Project & sources
# --------------------------------------------------------------------------- #


class FormatSpec(SakugaModel):
    fps: int = 24
    width: int = Field(default=1920, ge=16, le=3840)  # 4K UHD (3840x2160) is the maximum
    height: int = Field(default=1080, ge=16, le=2160)
    aspect: str = "16:9"
    animation_tier: Literal["limited", "standard", "full"] = "limited"
    target_runtime_sec: int = 60
    episode_count: int = 1

    @field_validator("fps")
    @classmethod
    def _fps_supported(cls, v: int) -> int:
        if v not in (24, 25, 30):
            raise ValueError("fps must be 24, 25 or 30 (TV anime standard is 24)")
        return v


class BudgetSpec(SakugaModel):
    max_image_attempts_per_asset: int = 4
    max_rework_rounds_per_gate: int = 2
    max_douga_interp_retries: int = 2


class ProjectSpec(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    title: str
    kind: Literal[
        "original", "novel_adaptation", "manga_adaptation", "game_adaptation", "other"
    ] = "original"
    logline: str = ""
    target_audience: str = ""
    language: str = "zh-CN"
    format: FormatSpec = Field(default_factory=FormatSpec)
    budget: BudgetSpec = Field(default_factory=BudgetSpec)
    style_refs: list[str] = Field(default_factory=list)
    created_at: str = ""


class SourceEntry(SakugaModel):
    source_id: str
    kind: Literal["novel", "manga", "script", "notes", "reference", "other"]
    filename: str  # path relative to the project directory
    sha256: str
    bytes: int = 0
    added_at: str = ""
    notes: str = ""


class SourceIndex(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    sources: list[SourceEntry] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# P1 — Source analysis (原作理解)
# --------------------------------------------------------------------------- #


class EvidenceRef(SakugaModel):
    source_id: str
    locator: str = ""  # "ch.1" / "p.12 panel 3" / "scene 2"
    quote: str = ""


class CharacterAnalysis(SakugaModel):
    character_id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    role: str = ""  # protagonist / antagonist / supporting / ...
    summary: str = ""
    appearance: str = ""
    personality: str = ""
    speech_style: str = ""
    motivation: str = ""
    arc: str = ""
    relationships: list[str] = Field(default_factory=list)
    iconic_lines: list[str] = Field(default_factory=list)
    visual_cues: list[str] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)


class LocationEntry(SakugaModel):
    location_id: str
    name: str
    description: str = ""
    time_variants: list[str] = Field(default_factory=list)
    visual_cues: list[str] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)


class WorldAnalysis(SakugaModel):
    setting: str = ""
    rules: list[str] = Field(default_factory=list)
    locations: list[LocationEntry] = Field(default_factory=list)
    terminology: list[str] = Field(default_factory=list)


class ChapterSummary(SakugaModel):
    ref_id: str
    title: str = ""
    locator: str = ""
    summary: str = ""
    characters: list[str] = Field(default_factory=list)
    key_events: list[str] = Field(default_factory=list)


class TimelineEvent(SakugaModel):
    order: int
    event: str
    source_refs: list[EvidenceRef] = Field(default_factory=list)


class IconicScene(SakugaModel):
    scene_id: str
    name: str
    source_refs: list[EvidenceRef] = Field(default_factory=list)
    why_it_matters: str = ""
    adaptation_priority: Literal["must_keep", "should_keep", "optional"] = "should_keep"


class CanonConstraint(SakugaModel):
    constraint_id: str
    statement: str
    severity: Literal["hard", "soft"] = "soft"
    source_refs: list[EvidenceRef] = Field(default_factory=list)


class AdaptationRisk(SakugaModel):
    risk: str
    severity: Literal["high", "medium", "low"] = "medium"
    mitigation: str = ""


class SourceAnalysis(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    provenance: Provenance = Field(default_factory=Provenance)
    sources_used: list[str] = Field(default_factory=list)
    logline: str = ""
    synopsis_short: str = ""
    synopsis_long: str = ""
    chapter_index: list[ChapterSummary] = Field(default_factory=list)
    characters: list[CharacterAnalysis] = Field(default_factory=list)
    world: WorldAnalysis = Field(default_factory=WorldAnalysis)
    themes: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    timeline: list[TimelineEvent] = Field(default_factory=list)
    iconic_scenes: list[IconicScene] = Field(default_factory=list)
    canon_constraints: list[CanonConstraint] = Field(default_factory=list)
    adaptation_risks: list[AdaptationRisk] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# P2 — Story bible & series plan
# --------------------------------------------------------------------------- #


class AdaptationPolicy(SakugaModel):
    faithfulness: Literal["faithful", "balanced", "loose"] = "balanced"
    tone: str = ""
    target_audience: str = ""
    must_keep: list[str] = Field(default_factory=list)
    may_change: list[str] = Field(default_factory=list)
    forbidden: list[str] = Field(default_factory=list)
    adaptation_notes: str = ""


class CharacterBibleEntry(SakugaModel):
    character_id: str
    name: str
    role: str = ""
    identity_notes: str = ""
    personality_notes: str = ""
    speech_style: str = ""
    relationships: list[str] = Field(default_factory=list)
    arc: str = ""
    must_match_features: list[str] = Field(default_factory=list)
    design_notes: str = ""


class StyleGuide(SakugaModel):
    art_style: str = ""
    line_weight: str = ""
    shading: str = ""
    color_mood: str = ""
    camera_language: str = ""
    reference_notes: str = ""


class WorldBible(SakugaModel):
    setting_summary: str = ""
    rules: list[str] = Field(default_factory=list)
    locations: list[LocationEntry] = Field(default_factory=list)
    glossary: list[str] = Field(default_factory=list)


class StoryBible(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    provenance: Provenance = Field(default_factory=Provenance)
    adaptation_policy: AdaptationPolicy = Field(default_factory=AdaptationPolicy)
    characters: list[CharacterBibleEntry] = Field(default_factory=list)
    world: WorldBible = Field(default_factory=WorldBible)
    themes: list[str] = Field(default_factory=list)
    motifs: list[str] = Field(default_factory=list)
    continuity_rules: list[str] = Field(default_factory=list)
    style_guide: StyleGuide = Field(default_factory=StyleGuide)
    do_not_change: list[str] = Field(default_factory=list)


class EpisodePlan(SakugaModel):
    episode_id: str
    title: str = ""
    logline: str = ""
    source_refs: list[str] = Field(default_factory=list)
    target_duration_sec: float = 60.0
    beats: list[str] = Field(default_factory=list)
    characters: list[str] = Field(default_factory=list)
    cliffhanger: str = ""


class SeriesPlan(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    provenance: Provenance = Field(default_factory=Provenance)
    total_episodes: int = 1
    arc_summary: str = ""
    episodes: list[EpisodePlan] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# P3 — Screenplay (脚本)
# --------------------------------------------------------------------------- #


class Beat(SakugaModel):
    beat_id: str
    type: Literal["action", "dialogue", "monologue", "narration", "sfx", "transition"]
    description: str = ""
    character_id: str = ""
    line: str = ""
    emotion: str = ""
    est_duration_sec: float = 0.0


class Scene(SakugaModel):
    scene_id: str
    slug: str = ""  # "EXT. OLD STATION - SUMMER AFTERNOON"
    int_ext: Literal["INT", "EXT", "INT/EXT"] = "EXT"
    location_id: str = ""
    time_of_day: str = ""
    summary: str = ""
    source_refs: list[str] = Field(default_factory=list)
    beats: list[Beat] = Field(default_factory=list)
    est_duration_sec: float = 0.0


class Screenplay(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    episode_id: str
    title: str = ""
    logline: str = ""
    provenance: Provenance = Field(default_factory=Provenance)
    scenes: list[Scene] = Field(default_factory=list)
    est_duration_sec: float = 0.0


# --------------------------------------------------------------------------- #
# P4 — Storyboard / cut list (絵コンテ)
# --------------------------------------------------------------------------- #

ShotSize = Literal[
    "ECU", "CU", "MCU", "MS", "MLS", "WS", "EWS", "INSERT", "OTS", "POV"
]
CameraAngle = Literal["eye_level", "high", "low", "dutch", "overhead", "worm"]
Transition = Literal["cut", "dissolve", "wipe", "fade_in", "fade_out", "match_cut", "iris"]


class CutCharacter(SakugaModel):
    character_id: str
    expression: str = ""
    action: str = ""
    note: str = ""


class CutDialogue(SakugaModel):
    character_id: str = ""  # "" / "narration" for off-screen voice
    line: str = ""
    emotion: str = ""
    timing_hint: str = ""
    kind: Literal["dialogue", "monologue", "narration", "sfx"] = "dialogue"
    on_screen: bool = True  # False for OFF-screen voice / monologue / narration


class SfxCue(SakugaModel):
    """A frame-timed sound effect / ambient cue within a cut (風鈴、蝉鳴、汽笛…)."""

    name: str
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    note: str = ""

    @model_validator(mode="after")
    def _check_range(self) -> "SfxCue":
        if self.end_frame <= self.start_frame:
            raise ValueError("sfx cue end_frame must be > start_frame")
        return self


class BgmCue(SakugaModel):
    """A frame-timed music cue. Reuse the same ``cue_id`` across cuts for continuous music."""

    cue_id: str = "M01"
    name: str = ""
    mood: str = ""
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    intensity: str = ""  # free text, e.g. low / medium / high
    note: str = ""

    @model_validator(mode="after")
    def _check_range(self) -> "BgmCue":
        if self.end_frame <= self.start_frame:
            raise ValueError("bgm cue end_frame must be > start_frame")
        return self


class CutSpec(SakugaModel):
    cut_id: str
    order: int
    scene_id: str = ""
    duration_frames: int = Field(gt=0)
    shot_size: ShotSize = "MS"
    camera_angle: CameraAngle = "eye_level"
    camera_move: str = "LOCKED"  # LOCKED / PAN / TILT / TU / TB / TRACK / FOLLOW / ...
    camera_notes: str = ""
    action: str = ""
    characters: list[CutCharacter] = Field(default_factory=list)
    background_location_id: str | None = None
    time_of_day: str = ""
    props: list[str] = Field(default_factory=list)
    atmosphere: str = ""  # overall mood / atmosphere of the cut (e.g. 夏日午后、安静、怀旧)
    dialogue: list[CutDialogue] = Field(default_factory=list)
    sfx: list[str] = Field(default_factory=list)
    sfx_cues: list[SfxCue] = Field(default_factory=list)
    bgm_cues: list[BgmCue] = Field(default_factory=list)
    transition_in: Transition = "cut"
    transition_out: Transition = "cut"
    layout_notes: str = ""
    performance_notes: str = ""
    reuse_of: str | None = None  # 兼用カット: reuse an already produced cut
    panel_file: str = ""  # optional storyboard panel sketch (not generated in the offline scaffold)
    source_refs: list[str] = Field(default_factory=list)
    notes: str = ""

    @field_validator("cut_id")
    @classmethod
    def _cut_id_pattern(cls, v: str) -> str:
        if not re.match(r"^C\d{3,}$", v):
            raise ValueError("cut_id must look like C001")
        return v

    @model_validator(mode="after")
    def _check_cues_within_cut(self) -> "CutSpec":
        for cue in list(self.sfx_cues) + list(self.bgm_cues):
            if cue.end_frame > self.duration_frames:
                raise ValueError(
                    f"cut {self.cut_id}: cue {getattr(cue, 'name', '') or getattr(cue, 'cue_id', '')!r} "
                    f"ends at frame {cue.end_frame}, beyond duration_frames={self.duration_frames}"
                )
        return self


class Storyboard(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    episode_id: str
    title: str = ""
    fps: int = 24
    provenance: Provenance = Field(default_factory=Provenance)
    total_duration_frames: int = 0
    cuts: list[CutSpec] = Field(default_factory=list)
    continuity_notes: list[str] = Field(default_factory=list)

    @field_validator("fps")
    @classmethod
    def _fps_supported(cls, v: int) -> int:
        if v not in (24, 25, 30):
            raise ValueError("fps must be 24, 25 or 30")
        return v

    @model_validator(mode="after")
    def _check_totals(self) -> "Storyboard":
        ids = [c.cut_id for c in self.cuts]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate cut_id in storyboard")
        total = sum(c.duration_frames for c in self.cuts)
        if self.total_duration_frames and self.total_duration_frames != total:
            raise ValueError(
                f"total_duration_frames={self.total_duration_frames} != sum(cuts)={total}"
            )
        self.total_duration_frames = total
        order_by_id = {c.cut_id: c.order for c in self.cuts}
        for c in self.cuts:
            if c.reuse_of:
                if c.reuse_of == c.cut_id or c.reuse_of not in order_by_id:
                    raise ValueError(
                        f"cut {c.cut_id}: reuse_of={c.reuse_of!r} must reference another cut in the storyboard"
                    )
                if order_by_id[c.reuse_of] >= c.order:
                    raise ValueError(
                        f"cut {c.cut_id}: reuse_of={c.reuse_of!r} must reference an earlier cut"
                    )
        return self


# --------------------------------------------------------------------------- #
# P5 — Design: character sheets, art bible, asset registry (設定)
# --------------------------------------------------------------------------- #


class PaletteColor(SakugaModel):
    slot: str  # skin / hair / eye / outfit_main / outfit_secondary / shadow / line ...
    name: str = ""
    hex: str = "#000000"
    usage: str = ""

    @field_validator("hex")
    @classmethod
    def _hex_color(cls, v: str) -> str:
        if not re.match(r"^#[0-9A-Fa-f]{6}$", v):
            raise ValueError("hex color must look like #RRGGBB")
        return v.upper()


class SheetImage(SakugaModel):
    label: str  # "front" / "side" / "back" / "smile" / "pose_run"
    file: str  # relative to the project directory
    note: str = ""


class CharacterSheet(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    asset_id: str
    character_id: str
    name: str
    role: str = ""
    provenance: Provenance = Field(default_factory=Provenance)
    version: int = 1
    proportions: dict[str, str] = Field(default_factory=dict)
    features: list[str] = Field(default_factory=list)  # must-match identity features
    palette: list[PaletteColor] = Field(default_factory=list)
    line_color: str = "#1A1A1A"
    turnaround: list[SheetImage] = Field(default_factory=list)
    expressions: list[SheetImage] = Field(default_factory=list)
    poses: list[SheetImage] = Field(default_factory=list)
    consistency_anchors: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)
    prompt_positive: str = ""
    prompt_negative: str = ""


class ColorScriptEntry(SakugaModel):
    scene_id: str
    mood: str = ""
    palette: list[PaletteColor] = Field(default_factory=list)
    notes: str = ""


class LocationDesign(SakugaModel):
    location_id: str
    name: str
    description: str = ""
    time_of_day: str = ""
    palette: list[PaletteColor] = Field(default_factory=list)
    palette_by_time: dict[str, list[PaletteColor]] = Field(default_factory=dict)  # 色変え: time_of_day -> palette
    reference_files: list[str] = Field(default_factory=list)
    notes: str = ""


class ArtBible(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    provenance: Provenance = Field(default_factory=Provenance)
    style_guide: StyleGuide = Field(default_factory=StyleGuide)
    color_script: list[ColorScriptEntry] = Field(default_factory=list)
    locations: list[LocationDesign] = Field(default_factory=list)
    art_board_files: list[str] = Field(default_factory=list)
    notes: str = ""


class AssetFile(SakugaModel):
    file: str
    kind: str = ""
    note: str = ""


class AssetVersion(SakugaModel):
    version: int = 1
    files: list[AssetFile] = Field(default_factory=list)
    prompt: str = ""
    refs: list[str] = Field(default_factory=list)
    created_by: str = "mock"
    created_at: str = ""
    notes: str = ""


class Asset(SakugaModel):
    asset_id: str
    type: Literal["character", "prop", "location", "style", "bank"]
    name: str
    status: Literal["draft", "approved", "locked"] = "draft"
    current_version: int = 1
    versions: list[AssetVersion] = Field(default_factory=list)


class AssetRegistry(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    provenance: Provenance = Field(default_factory=Provenance)
    assets: list[Asset] = Field(default_factory=list)

    def get(self, asset_id: str) -> Asset | None:
        for a in self.assets:
            if a.asset_id == asset_id:
                return a
        return None

    def by_type(self, asset_type: str) -> list[Asset]:
        return [a for a in self.assets if a.type == asset_type]


# --------------------------------------------------------------------------- #
# Cut-level artifacts: C1 Layout → C2 Genga + Timesheet → C3 Douga →
# C4 Finish → C5 Background → C6 Composite
# --------------------------------------------------------------------------- #


class LayoutSubject(SakugaModel):
    character_id: str
    position: str = ""  # "画面左1/3, 中景"
    scale: str = ""  # "全身 / 占画高 2/3"
    facing: str = ""
    pose_note: str = ""


class LayoutArtifact(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    files: list[str] = Field(default_factory=list)  # relative to the project dir
    prompt: str = ""
    refs: list[str] = Field(default_factory=list)
    camera: dict[str, str] = Field(default_factory=dict)  # frame / horizon / perspective
    subjects: list[LayoutSubject] = Field(default_factory=list)
    background_notes: str = ""


class GengaDrawing(SakugaModel):
    drawing_ref: str  # "G1"
    drawing_no: int = 1
    file: str = ""
    pose: str = ""
    expression: str = ""
    notes: str = ""


class GengaArtifact(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    layout_version: int = 1
    drawings: list[GengaDrawing] = Field(default_factory=list)
    timesheet_file: str = ""
    prompt: str = ""
    refs: list[str] = Field(default_factory=list)
    review_feedback: str = ""


class TimesheetCell(SakugaModel):
    drawing_ref: str
    start: int = Field(ge=0)
    hold: int = Field(gt=0)
    note: str = ""


class TimesheetLayer(SakugaModel):
    layer_id: str
    name: str = ""
    kind: Literal["character", "background", "prop", "fx", "other"] = "character"
    cells: list[TimesheetCell] = Field(default_factory=list)


class DialogueTiming(SakugaModel):
    character_id: str = ""
    line: str = ""
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    note: str = ""
    kind: Literal["dialogue", "monologue", "narration", "sfx"] = "dialogue"
    on_screen: bool = True


class CameraKey(SakugaModel):
    frame: int = Field(ge=0)
    zoom: float = 1.0
    x: float = 0.0  # horizontal offset in pixels at output resolution
    y: float = 0.0  # vertical offset in pixels
    note: str = ""


class Timesheet(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    fps: int = 24
    duration_frames: int = Field(gt=0)
    layers: list[TimesheetLayer] = Field(default_factory=list)
    dialogue: list[DialogueTiming] = Field(default_factory=list)
    sfx_cues: list[SfxCue] = Field(default_factory=list)
    bgm_cues: list[BgmCue] = Field(default_factory=list)
    camera_keys: list[CameraKey] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    exposure_summary: str = ""

    @model_validator(mode="after")
    def _check_layer_coverage(self) -> "Timesheet":
        for layer in self.layers:
            f = 0
            for cell in sorted(layer.cells, key=lambda c: c.start):
                if cell.start != f:
                    raise ValueError(
                        f"layer {layer.layer_id}: gap/overlap at frame {f} "
                        f"(next cell starts at {cell.start})"
                    )
                f += cell.hold
            if f != self.duration_frames:
                raise ValueError(
                    f"layer {layer.layer_id}: cells cover {f} frames, "
                    f"expected {self.duration_frames}"
                )
        for cue in list(self.sfx_cues) + list(self.bgm_cues):
            if cue.end_frame > self.duration_frames:
                raise ValueError(
                    f"timesheet {self.cut_id}: cue ends at frame {cue.end_frame}, "
                    f"beyond duration_frames={self.duration_frames}"
                )
        return self


class DougaDrawing(SakugaModel):
    drawing_ref: str
    file: str = ""
    source: Literal[
        "genga", "inbetween_interp", "inbetween_model", "inbetween_human"
    ] = "genga"
    frames: list[int] = Field(default_factory=list)
    qa_passed: bool = True
    note: str = ""


class DougaArtifact(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    timesheet_version: int = 1
    drawings: list[DougaDrawing] = Field(default_factory=list)
    # drawings whose automatic in-between failed and need a new key drawing
    interp_failures: list[str] = Field(default_factory=list)


LayerRole = Literal["line", "color", "shadow", "highlight", "fx", "combined"]
# bottom → top z-order of a cel's paint layers (combined is the baked result, not stacked)
LAYER_Z: dict[str, int] = {"color": 10, "shadow": 20, "highlight": 30, "fx": 40, "line": 50, "combined": 99}


class LayerFile(SakugaModel):
    role: LayerRole = "combined"
    file: str = ""
    title: str = ""
    z: int = 0
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    blend: Literal["normal", "multiply", "screen", "overlay"] = "normal"
    method: Literal["code", "model", "hybrid"] = "model"  # how this layer was built
    note: str = ""


class FinishDrawing(SakugaModel):
    drawing_ref: str
    # files[0] is ALWAYS the combined (baked) cel — renderer and retouch rely on it.
    files: list[LayerFile] = Field(default_factory=list)
    palette_checked: bool = True
    stacked: bool = False  # True when built bottom-up (line → base → shadow → highlight → combined)
    line_source: str = ""  # where the line art came from (douga ref / genga ref)


class FinishArtifact(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    color_design_ref: str = ""
    drawings: list[FinishDrawing] = Field(default_factory=list)


class BgLayer(SakugaModel):
    name: str  # "far" / "mid" / "fg"
    file: str = ""
    parallax: float = 0.0


class BackgroundArtifact(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    location_id: str = ""
    time_of_day: str = ""
    layers: list[BgLayer] = Field(default_factory=list)
    reuse_of: str | None = None
    layout_version: int = 0


class RenderPass(SakugaModel):
    """One ordered pass of the deterministic 撮影 (composite) build-up."""

    order: int = 1
    pass_id: str = ""  # bg.far / bg.mid / bg.fg / cel / subtitle / transition / encode
    title: str = ""
    kind: Literal["background", "cel", "fx", "subtitle", "transition", "encode"] = "cel"
    detail: str = ""
    params: dict[str, Any] = Field(default_factory=dict)


class RenderPlan(SakugaModel):
    fps: int = 24
    width: int = 1920
    height: int = 1080
    duration_frames: int = 0
    character_layer_id: str = "A"
    camera_keys: list[CameraKey] = Field(default_factory=list)
    transition_in: Transition = "cut"
    transition_out: Transition = "cut"
    effects: list[str] = Field(default_factory=list)
    subtitle_mode: Literal["none", "burn_in"] = "burn_in"  # preview default; masters should separate subtitles
    output_video: str = ""
    frames_dir: str = ""
    passes: list[RenderPass] = Field(default_factory=list)


class CompositeArtifact(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    cut_id: str
    episode_id: str
    version: int = 1
    provenance: Provenance = Field(default_factory=Provenance)
    timesheet_version: int = 1
    finish_version: int = 1
    background_version: int = 1
    render_plan: RenderPlan = Field(default_factory=RenderPlan)
    output_video: str = ""
    qc: AutoQAReport | None = None


class EditEntry(SakugaModel):
    cut_id: str
    order: int
    source_file: str = ""
    duration_frames: int = 0
    transition: Transition = "cut"


class EditList(SakugaModel):
    schema_version: str = SCHEMA_VERSION
    project_id: str
    episode_id: str
    provenance: Provenance = Field(default_factory=Provenance)
    fps: int = 24
    cuts: list[EditEntry] = Field(default_factory=list)
    total_duration_frames: int = 0
    output_video: str = ""


# --------------------------------------------------------------------------- #
# Reviews & ledger
# --------------------------------------------------------------------------- #


class Correction(SakugaModel):
    severity: Literal["red", "yellow"] = "red"
    region: str = ""  # "left hand", "x:340,y:200,w:120,h:90"
    drawing_ref: str = ""
    instruction: str = ""
    target_stage: str = ""  # optional per-correction routing


class ReviewRecord(SakugaModel):
    review_id: str = ""
    gate: str  # source / script / storyboard / design / layout / genga / cut / final
    target_type: Literal["episode", "cut"] = "episode"
    target_id: str = ""
    episode_id: str = "ep01"
    decision: Literal["approve", "request_changes"] = "approve"
    reviewer: str = ""
    reviewer_role: str = ""
    notes: str = ""
    corrections: list[Correction] = Field(default_factory=list)
    target_stage: str | None = None
    artifact_version: int | None = None
    auto_simulated: bool = False
    created_at: str = ""


class LedgerEntry(SakugaModel):
    created_at: str = ""
    episode_id: str = ""
    target_id: str = ""
    stage: str = ""
    provider: str = ""
    model: str = ""
    kind: Literal["llm", "image", "vision", "render", "human"] = "llm"
    units: dict[str, float] = Field(default_factory=dict)
    cost_usd: float = 0.0
    note: str = ""


# --------------------------------------------------------------------------- #
# State (project-level orchestration state)
# --------------------------------------------------------------------------- #

StageStatus = Literal["pending", "running", "done", "rework", "skipped"]
GateStatus = Literal["none", "awaiting_review", "approved", "changes_requested"]


class CutState(SakugaModel):
    cut_id: str
    stages: dict[str, StageStatus] = Field(default_factory=dict)
    gates: dict[str, GateStatus] = Field(default_factory=dict)
    attempts: dict[str, int] = Field(default_factory=dict)
    reworks: dict[str, int] = Field(default_factory=dict)
    approved: bool = False
    locked: bool = False
    # light-weight production management metadata (香盤表-style; not part of the state machine)
    assignee: str = ""
    due_date: str = ""
    production_notes: str = ""


class EpisodeState(SakugaModel):
    episode_id: str = "ep01"
    stages: dict[str, StageStatus] = Field(default_factory=dict)
    gates: dict[str, GateStatus] = Field(default_factory=dict)
    reworks: dict[str, int] = Field(default_factory=dict)
    cuts: dict[str, CutState] = Field(default_factory=dict)
    cuts_instantiated: bool = False


class ProjectState(SakugaModel):
    schema_version: int = 1
    project_id: str
    updated_at: str = ""
    episode: EpisodeState = Field(default_factory=EpisodeState)
