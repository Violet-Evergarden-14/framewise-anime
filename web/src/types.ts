export type StageStatus = "pending" | "running" | "done" | "rework" | "skipped";
export type GateStatus = "none" | "awaiting_review" | "approved" | "changes_requested";

export interface FormatSpec {
  fps: number;
  width: number;
  height: number;
  aspect: string;
  animation_tier: string;
  target_runtime_sec: number;
  episode_count: number;
}

export interface CutState {
  cut_id: string;
  stages: Record<string, StageStatus>;
  gates: Record<string, GateStatus>;
  attempts: Record<string, number>;
  reworks: Record<string, number>;
  approved: boolean;
  locked: boolean;
  assignee: string;
  due_date: string;
  production_notes: string;
}

export interface EpisodeState {
  episode_id: string;
  stages: Record<string, StageStatus>;
  gates: Record<string, GateStatus>;
  reworks: Record<string, number>;
  cuts: Record<string, CutState>;
  cuts_instantiated: boolean;
}

export interface ProjectState {
  schema_version: number;
  project_id: string;
  updated_at: string;
  episode: EpisodeState;
}

export interface SourceEntry {
  source_id: string;
  kind: string;
  filename: string;
  sha256: string;
  bytes: number;
  added_at: string;
  notes: string;
}

export interface PendingItem {
  kind: "episode_gate" | "cut_gate";
  gate: string;
  target_type: "episode" | "cut";
  target_id: string;
  cut_id: string | null;
  label: string;
}

export interface SbSummaryCut {
  cut_id: string;
  order: number;
  duration_frames: number;
  shot_size: string;
  camera_move: string;
  atmosphere: string;
  dialogue_count: number;
}

export interface Overview {
  id: string;
  title: string;
  kind: string;
  logline: string;
  target_audience: string;
  language: string;
  style_refs: string[];
  format: FormatSpec;
  created_at: string;
  episode_id: string;
  state: ProjectState;
  pending: PendingItem[];
  next: string;
  complete: boolean;
  storyboard: {
    total_duration_frames: number;
    cut_count: number;
    cuts: SbSummaryCut[];
  } | null;
  storyboard_editable: boolean;
  storyboard_edit_reason: string;
  design_editable?: boolean;
  design_edit_reason?: string;
  sources: SourceEntry[];
  validation: {
    ok: boolean;
    total: number;
    failed: number;
    failures: { path: string; error?: string; model?: string }[];
  };
}

export interface ProjectSummary {
  id: string;
  title: string;
  kind: string;
  logline: string;
  target_audience: string;
  format: FormatSpec | null;
  complete: boolean;
  next: string;
  updated_at: string;
  error: string;
  cuts_total?: number;
  cuts_approved?: number;
  pending_count?: number;
}

export interface CutCharacter {
  character_id: string;
  expression: string;
  action: string;
  note: string;
}

export interface CutDialogue {
  character_id: string;
  line: string;
  emotion: string;
  timing_hint: string;
  kind: "dialogue" | "monologue" | "narration" | "sfx";
  on_screen: boolean;
}

export interface SfxCue {
  name: string;
  start_frame: number;
  end_frame: number;
  note: string;
}

export interface BgmCue {
  cue_id: string;
  name: string;
  mood: string;
  start_frame: number;
  end_frame: number;
  intensity: string;
  note: string;
}

export interface CutSpec {
  cut_id: string;
  order: number;
  scene_id: string;
  duration_frames: number;
  shot_size: string;
  camera_angle: string;
  camera_move: string;
  camera_notes: string;
  action: string;
  characters: CutCharacter[];
  background_location_id: string | null;
  time_of_day: string;
  props: string[];
  atmosphere: string;
  dialogue: CutDialogue[];
  sfx: string[];
  sfx_cues: SfxCue[];
  bgm_cues: BgmCue[];
  transition_in: string;
  transition_out: string;
  layout_notes: string;
  performance_notes: string;
  reuse_of: string | null;
  panel_file: string;
  source_refs: string[];
  notes: string;
}

export interface CutListEntry {
  cut: CutSpec;
  state: CutState | null;
  thumb: string;
}

export interface CutListResponse {
  episode_id: string;
  instantiated: boolean;
  cuts: CutListEntry[];
  storyboard_editable: boolean;
  storyboard_edit_reason: string;
}

export interface CutDetailResponse {
  episode_id: string;
  cut: CutSpec;
  state: CutState | null;
  artifacts: Record<string, any>;
  reviews: ReviewRecord[];
}

export interface Correction {
  severity: "red" | "yellow" | string;
  region: string;
  drawing_ref: string;
  instruction: string;
  target_stage: string;
}

export interface ReviewRecord {
  review_id: string;
  gate: string;
  target_type: "episode" | "cut";
  target_id: string;
  episode_id: string;
  decision: "approve" | "request_changes";
  reviewer: string;
  reviewer_role: string;
  notes: string;
  corrections: Correction[];
  target_stage: string | null;
  artifact_version: number | null;
  auto_simulated: boolean;
  created_at: string;
}

export interface GateDef {
  label?: string;
  stage?: string;
  reviewers?: string[];
  artifacts?: string[];
  checklist?: string[];
  red_lines?: string[];
  yellow_lines?: string[];
  rework_protocol?: string;
}

export interface GatesMeta {
  gates: Record<string, GateDef>;
  labels: Record<string, string>;
}

export interface Job {
  id: string;
  project_id: string;
  kind: string;
  status: "queued" | "running" | "done" | "error";
  created_at: string;
  started_at: string;
  finished_at: string;
  result: any;
  error: string;
}

export interface DialogueTiming {
  character_id: string;
  line: string;
  start_frame: number;
  end_frame: number;
  note: string;
  kind: "dialogue" | "monologue" | "narration" | "sfx";
  on_screen: boolean;
}

export interface TimesheetCell {
  drawing_ref: string;
  start: number;
  hold: number;
  note?: string;
}

export interface TimesheetLayer {
  layer_id: string;
  name: string;
  kind: string;
  cells: TimesheetCell[];
}

export interface CameraKey {
  frame: number;
  zoom: number;
  x: number;
  y: number;
  note?: string;
}

export interface Timesheet {
  cut_id: string;
  episode_id: string;
  version: number;
  fps: number;
  duration_frames: number;
  layers: TimesheetLayer[];
  dialogue: DialogueTiming[];
  sfx_cues: SfxCue[];
  bgm_cues: BgmCue[];
  camera_keys: CameraKey[];
  notes: string[];
  exposure_summary: string;
}

export interface FrameContext {
  frame: number;
  drawing_ref: string;
  camera: { zoom: number; x: number; y: number };
  dialogue: DialogueTiming[];
  sfx: SfxCue[];
  bgm: BgmCue[];
  cut_id: string;
  fps: number;
  duration_frames: number;
  atmosphere: string;
}

export interface ReviewPayload {
  gate: string;
  cut_id?: string | null;
  decision: "approve" | "request_changes";
  reviewer: string;
  role?: string;
  notes?: string;
  target_stage?: string | null;
  reopen?: boolean;
  corrections?: Correction[];
}

export interface ReviewTarget {
  gate: string;
  cutId?: string | null;
  mode: "review" | "reopen";
  /** preset the decision when the dialog opens (e.g. "打回" button → request_changes) */
  initialDecision?: "approve" | "request_changes";
}

/* ------------------------------------------------------------------ */
/* AI assistant chat ("对话端口")                                       */
/* ------------------------------------------------------------------ */

export interface ChatImageFile {
  label: string;
  before: string;
  after: string;
}

export interface ChatEvent {
  type: "image" | "proposal" | "search" | "error" | string;
  // image
  ok?: boolean;
  target?: string;
  cut_id?: string;
  drawing_ref?: string;
  character_id?: string;
  instruction?: string;
  before_file?: string;
  after_file?: string;
  files?: ChatImageFile[];
  version?: number | string;
  qa_passed?: boolean;
  rerendered?: boolean;
  dependent_cuts?: string[];
  // proposal
  proposal_id?: string;
  // search
  query?: string;
  results?: { title: string; url: string; snippet: string }[];
  provider?: string;
  // error
  tool?: string;
  title?: string;
  detail?: string;
  error?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  created_at: string;
  provider?: string;
  events?: ChatEvent[];
  suggestions?: string[];
  context?: Record<string, unknown>;
}

export interface ChatProposal {
  id: string;
  message_id: string;
  kind: "storyboard_cut" | "character_sheet" | "art_bible" | string;
  title: string;
  summary: string;
  payload: Record<string, any>;
  diff: { field: string; before: any; after: any; cut_id?: string }[];
  status: "pending" | "applied" | "dismissed" | string;
  created_at: string;
  applied_at: string;
}

export interface ChatState {
  messages: ChatMessage[];
  proposals: ChatProposal[];
  updated_at: string;
}

export interface ChatContext {
  step?: string;
  cut_id?: string;
  stage?: string;
  drawing_ref?: string;
  frame?: number;
  character_id?: string;
}

/* ---- model provider API settings（「API 接入」） ---- */

export interface ProviderInfo {
  name: string;
  label: string;
  description?: string;
  configurable?: boolean;
  configured: boolean;
  api_key_set?: boolean;
  api_key_masked?: string;
  api_key_source?: "local" | "env" | "none" | string;
  api_key_env?: string;
  env_key_present?: boolean;
  local_key_saved?: boolean;
  base_url?: string;
  base_url_source?: string;
  base_url_default?: string;
  llm_model?: string;
  llm_model_source?: string;
  llm_model_default?: string;
  vision_model?: string;
  vision_model_source?: string;
  vision_model_default?: string;
  image_model?: string;
  image_model_source?: string;
  image_model_default?: string;
  local?: { base_url?: string; llm_model?: string; vision_model?: string; image_model?: string };
}

export interface ProviderUpdate {
  api_key?: string;
  clear_api_key?: boolean;
  base_url?: string;
  llm_model?: string;
  vision_model?: string;
  image_model?: string;
}

export interface ProviderTestResult {
  ok: boolean;
  model?: string;
  base_url?: string;
  latency_ms?: number;
  reply_ok?: boolean;
  error?: string;
}

/* ---- build stack (从线稿往上搭) & AI self-check (图上标注 / 一键修复) ---- */

export interface IssueRegion {
  x: number;
  y: number;
  w: number;
  h: number;
}

export type IssueSeverity = "S1" | "S2" | "S3";
export type IssueStatus = "open" | "fixing" | "fixed" | "dismissed" | "superseded";
export type IssueFixKind = "none" | "fill" | "recolor" | "clip" | "retouch" | "rerender";

export interface ImageIssue {
  issue_id: string;
  stage: string;
  drawing_ref: string;
  file: string;
  artifact_version: number;
  code: string;
  source: "deterministic" | "vlm" | "human";
  title: string;
  detail: string;
  severity: IssueSeverity;
  region: IssueRegion | null;
  fix_kind: IssueFixKind;
  fix_params: Record<string, any>;
  status: IssueStatus;
  fix_note: string;
  fingerprint: string;
  created_at: string;
  resolved_at: string;
}

export interface IssueHistoryEntry {
  at: string;
  action: string;
  issue_id: string;
  detail: string;
}

export interface CalibrationStats {
  total: number;
  counts: Record<string, number>;
  by_gate: Record<string, Record<string, number>>;
  missed_detection_rate: number | null;
  false_positive_rate: number | null;
  recent: any[];
  cuts?: { cut_id: string; open: number; blocking: number; fixed: number; codes: string[] }[];
}

export interface IssuesResponse {
  cut_id: string;
  updated_at: string;
  issues: ImageIssue[];
  open_count: number;
  blocking_count: number;
  history: IssueHistoryEntry[];
  calibration?: CalibrationStats;
  fixed?: { issue_id: string; title: string; ok: boolean; fix_note?: string }[];
  errors?: { issue_id: string; title: string; error: string }[];
}

export interface BuildLayer {
  id: string;
  group: "ref" | "bg" | "cel" | "result";
  stage: string;
  step_id: string;
  role: string;
  title: string;
  subtitle: string;
  file: string;
  exists: boolean;
  rev: string;
  z: number;
  opacity: number;
  blend: string;
  default_visible: boolean;
  note: string;
  source: string;
  issue_ids?: string[];
}

export interface BuildStep {
  id: string;
  stage: string;
  role?: string;
  order: number;
  step_no: string;
  title: string;
  subtitle: string;
  kind: string;
  by: string;
  inputs: string[];
  operation: string;
  output: string;
  checks: string[];
  fallback: string;
  prompt_ref: string;
  status: StageStatus | string;
  artifact_version: number | null;
  layers: any[];
  issues_open: number;
  parallel: boolean;
  gate: string;
  passes?: { order: number; pass_id: string; title: string; kind: string; detail: string; params: Record<string, any> }[];
}

export interface BuildResponse {
  cut_id: string;
  episode_id: string;
  frame: number;
  fps: number;
  duration_frames: number;
  width: number;
  height: number;
  drawing_ref: string;
  genga_ref: string;
  cut: {
    cut_id: string;
    order: number;
    shot_size: string;
    camera_angle: string;
    camera_move: string;
    action: string;
    atmosphere: string;
    time_of_day: string;
    duration_frames: number;
    characters: string[];
  };
  stack: BuildLayer[];
  steps: BuildStep[];
  comp_passes: any[];
  issues: ImageIssue[];
  summary: {
    total_steps: number;
    done_steps: number;
    layers_built: number;
    layers_total: number;
    open_issues: number;
    blocking_issues: number;
  };
}

export interface MechanismResponse {
  cut_steps: any[];
  pipeline: any[];
}
