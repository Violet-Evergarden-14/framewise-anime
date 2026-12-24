import type { CutState, EpisodeState, Overview } from "./types";

/** Visual / semantic status of a node in the flow graph. */
export type NStatus =
  | "pending"
  | "running"
  | "rework"
  | "done"
  | "awaiting"
  | "changes"
  | "approved"
  | "partial";

export interface FlowStageNode {
  key: string;
  kind: "stage";
  code: string;
  title: string;
  jp: string;
  x: number;
  y: number;
  w: number;
  h: number;
  scope: "episode" | "cut";
  /** episode stage id or cut stage id */
  stageId: string;
}

export interface FlowGateNode {
  key: string;
  kind: "gate";
  code: string;
  sym: string;
  title: string;
  jp: string;
  cx: number;
  cy: number;
  r: number;
  scope: "episode" | "cut";
  /** gate key used by the state machine (source / script / storyboard / …) */
  gate: string;
  labelPos?: "above" | "below";
}

export type FlowNode = FlowStageNode | FlowGateNode;

export const FLOW_STAGES: FlowStageNode[] = [
  { key: "p1", kind: "stage", code: "P1", title: "原作理解", jp: "读原作", x: 40, y: 72, w: 150, h: 64, scope: "episode", stageId: "source_analysis" },
  { key: "p2", kind: "stage", code: "P2", title: "改编 · 故事圣经", jp: "系列构成", x: 290, y: 72, w: 164, h: 64, scope: "episode", stageId: "adaptation" },
  { key: "p3", kind: "stage", code: "P3", title: "剧本", jp: "剧本", x: 486, y: 72, w: 132, h: 64, scope: "episode", stageId: "screenplay" },
  { key: "p4", kind: "stage", code: "P4", title: "分镜", jp: "分镜", x: 718, y: 46, w: 150, h: 58, scope: "episode", stageId: "storyboard" },
  { key: "p5", kind: "stage", code: "P5", title: "设定", jp: "角色设计 · 美术", x: 718, y: 116, w: 150, h: 58, scope: "episode", stageId: "design" },
  { key: "c1", kind: "stage", code: "C1", title: "Layout", jp: "构图", x: 40, y: 300, w: 150, h: 64, scope: "cut", stageId: "layout" },
  { key: "c2", kind: "stage", code: "C2", title: "原画 · 律表", jp: "原画 · 律表", x: 292, y: 300, w: 168, h: 64, scope: "cut", stageId: "genga" },
  { key: "c5", kind: "stage", code: "C5", title: "背景", jp: "美术", x: 292, y: 430, w: 168, h: 56, scope: "cut", stageId: "background" },
  { key: "c3", kind: "stage", code: "C3", title: "动画 · 中割", jp: "动画 · 中割", x: 562, y: 300, w: 136, h: 64, scope: "cut", stageId: "douga" },
  { key: "c4", kind: "stage", code: "C4", title: "上色", jp: "上色", x: 730, y: 300, w: 136, h: 64, scope: "cut", stageId: "finish" },
  { key: "c6", kind: "stage", code: "C6", title: "合成摄影", jp: "合成摄影", x: 898, y: 300, w: 150, h: 64, scope: "cut", stageId: "composite" },
  { key: "asm", kind: "stage", code: "Post", title: "编辑 · 全片 QC", jp: "定剪 · 全片 QC", x: 898, y: 640, w: 150, h: 62, scope: "episode", stageId: "assembly" },
];

export const FLOW_GATES: FlowGateNode[] = [
  { key: "g1", kind: "gate", code: "G1", sym: "1", title: "原作解读", jp: "原作理解", cx: 240, cy: 104, r: 21, scope: "episode", gate: "source" },
  { key: "g2", kind: "gate", code: "G2", sym: "2", title: "剧本", jp: "剧本 · 构成", cx: 668, cy: 104, r: 21, scope: "episode", gate: "script" },
  { key: "ga", kind: "gate", code: "Gate A", sym: "A", title: "分镜定稿", jp: "分镜", cx: 902, cy: 76, r: 20, scope: "episode", gate: "storyboard" },
  { key: "gb", kind: "gate", code: "Gate B", sym: "B", title: "设定定稿", jp: "设定", cx: 902, cy: 145, r: 20, scope: "episode", gate: "design" },
  { key: "gc", kind: "gate", code: "Gate C", sym: "C", title: "Layout 审", jp: "构图", cx: 240, cy: 332, r: 21, scope: "cut", gate: "layout" },
  { key: "gd", kind: "gate", code: "Gate D", sym: "D", title: "原画审", jp: "作画监督修正", cx: 510, cy: 332, r: 21, scope: "cut", gate: "genga" },
  { key: "ge", kind: "gate", code: "Gate E", sym: "E", title: "成片审", jp: "成片", cx: 1098, cy: 332, r: 21, scope: "cut", gate: "cut", labelPos: "below" },
  { key: "gf", kind: "gate", code: "Gate F", sym: "F", title: "全片审", jp: "定稿 · 交付", cx: 1098, cy: 671, r: 21, scope: "episode", gate: "final" },
];

export const FLOW_NODES: FlowNode[] = [...FLOW_STAGES, ...FLOW_GATES];
export const FLOW_NODE_BY_KEY: Record<string, FlowNode> = Object.fromEntries(
  FLOW_NODES.map((n) => [n.key, n]),
);

export const NSTATUS_LABEL: Record<NStatus, string> = {
  pending: "未到达",
  running: "运行中",
  rework: "返工中",
  done: "已完成",
  awaiting: "待审",
  changes: "已打回",
  approved: "已通过",
  partial: "部分完成",
};

export function statusTone(s: NStatus): "muted" | "ok" | "warn" | "bad" | "blue" | "accent" {
  switch (s) {
    case "done":
    case "approved":
      return "ok";
    case "awaiting":
      return "accent";
    case "changes":
      return "bad";
    case "running":
    case "rework":
    case "partial":
      return "blue";
    default:
      return "muted";
  }
}

/** Cuts visible in the graph for the current view (all, one, or none). */
export function cutsInView(ep: EpisodeState, viewCut: string | null): CutState[] {
  if (!ep.cuts_instantiated || !ep.cuts) return [];
  if (viewCut) return ep.cuts[viewCut] ? [ep.cuts[viewCut]] : [];
  return Object.values(ep.cuts);
}

function aggCutStage(cuts: CutState[], stage: string): NStatus {
  if (!cuts.length) return "pending";
  const vs = cuts.map((c) => c.stages?.[stage] || "pending");
  if (vs.every((v) => v === "pending")) return "pending";
  if (vs.some((v) => v === "running")) return "running";
  if (vs.some((v) => v === "rework")) return "rework";
  if (vs.every((v) => v === "done")) return "done";
  return "partial";
}

function aggCutGate(cuts: CutState[], gate: string): NStatus {
  if (!cuts.length) return "pending";
  const vs = cuts.map((c) => c.gates?.[gate] || "none");
  if (vs.every((v) => v === "none")) return "pending";
  if (vs.some((v) => v === "changes_requested")) return "changes";
  if (vs.some((v) => v === "awaiting_review")) return "awaiting";
  if (vs.every((v) => v === "approved")) return "approved";
  return "partial";
}

export function nodeStatus(ep: EpisodeState, viewCut: string | null, node: FlowNode): NStatus {
  if (node.kind === "stage") {
    if (node.scope === "episode") {
      const v = ep.stages?.[node.stageId] || "pending";
      if (v === "skipped") return "done";
      return v as NStatus;
    }
    return aggCutStage(cutsInView(ep, viewCut), node.stageId);
  }
  if (node.scope === "episode") {
    const v = ep.gates?.[node.gate] || "none";
    if (v === "awaiting_review") return "awaiting";
    if (v === "approved") return "approved";
    if (v === "changes_requested") return "changes";
    return "pending";
  }
  return aggCutGate(cutsInView(ep, viewCut), node.gate);
}

/** Status of a specific cut's gate (used by the drawer / cut strip). */
export function singleCutGateStatus(cut: CutState | null | undefined, gate: string): NStatus {
  if (!cut) return "pending";
  const v = cut.gates?.[gate] || "none";
  if (v === "awaiting_review") return "awaiting";
  if (v === "approved") return "approved";
  if (v === "changes_requested") return "changes";
  return "pending";
}

export function edgeToneClass(s: NStatus): string {
  if (s === "done" || s === "approved") return "is-done";
  if (s === "awaiting") return "is-awaiting";
  if (s === "changes") return "is-changes";
  if (s === "running" || s === "rework" || s === "partial") return "is-work";
  return "";
}

export function edgeMarker(s: NStatus): string {
  if (s === "done" || s === "approved") return "url(#arr-ok)";
  if (s === "awaiting") return "url(#arr-acc)";
  if (s === "changes") return "url(#arr-bad)";
  if (s === "running" || s === "rework" || s === "partial") return "url(#arr-blue)";
  return "url(#arr)";
}

/** Short summary used in the cuts strip and drawer. */
export function cutStatusSummary(overview: Overview, cutId: string): NStatus {
  const cut = overview.state.episode.cuts?.[cutId];
  if (!cut) return "pending";
  if (cut.locked) return "approved";
  if (cut.approved) return "approved";
  if (["layout", "genga", "cut"].some((g) => cut.gates?.[g] === "awaiting_review")) return "awaiting";
  if (["layout", "genga", "cut"].some((g) => cut.gates?.[g] === "changes_requested")) return "changes";
  if (Object.values(cut.stages || {}).some((s) => s === "running")) return "running";
  if (Object.values(cut.stages || {}).some((s) => s === "rework")) return "rework";
  if (Object.values(cut.stages || {}).some((s) => s === "done")) return "partial";
  return "pending";
}
