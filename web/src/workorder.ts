import type { CutState, EpisodeState, GateStatus, Overview, StageStatus } from "./types";

/**
 * 工顺（work order）模型：把人真正干活时的先后顺序、每一步谁审、下一步做什么
 * 从 state machine 的状态里推导出来。节点图/关卡编号退到次要位置。
 */

export type StepId = "source" | "script" | "storyboard" | "design" | "cuts" | "final";
export type StepStatus = "locked" | "done" | "awaiting" | "changes" | "ready" | "blocked";

export interface WorkStepDef {
  id: StepId;
  no: number;
  title: string;
  jp: string;
  short: string;
  subtitle: string;
  who: string;
  whatToDo: string;
  /** episode gate key, or null for the per-cut step */
  gate: string | null;
  gateLabel: string;
  stages: string[];
}

export const WORK_STEPS: WorkStepDef[] = [
  {
    id: "source",
    no: 1,
    title: "读原作",
    jp: "读原作",
    short: "读原作",
    subtitle: "原作理解 · 把原作读成能回到原文的事实",
    who: "编剧 / 导演 / 设定 审阅",
    whatToDo:
      "上传原作（小说、剧本、设定笔记或参考资料），让 AI 整理出角色、世界观、名场面、不能改的设定与改编风险；每条结论都要能回到原文出处。",
    gate: "source",
    gateLabel: "G1 原作解读",
    stages: ["source_analysis"],
  },
  {
    id: "script",
    no: 2,
    title: "定改编、写剧本",
    jp: "系列构成 · 剧本",
    short: "改编与剧本",
    subtitle: "故事圣经 · 系列构成 · 剧本",
    who: "导演 / 编剧 / 制片人 审阅",
    whatToDo:
      "先定「怎么改」（忠实度、必须保留与禁止改动、连续性规则、风格指南）和「每集讲什么」，再写成能直接分镜的动画剧本：场景头 → 只写看得见的动作 → 台词。",
    gate: "script",
    gateLabel: "G2 剧本",
    stages: ["adaptation", "screenplay"],
  },
  {
    id: "storyboard",
    no: 3,
    title: "画分镜",
    jp: "分镜",
    short: "分镜",
    subtitle: "分镜表 · 全片的施工图",
    who: "演出 / 导演 审阅",
    whatToDo:
      "把剧本拆成一个个 cut：时长（帧）、景别、机位、运镜、动作、台词、氛围，以及 SE / BGM 的帧时机。通过前可以直接在线改，也可以让 AI 帮你改。",
    gate: "storyboard",
    gateLabel: "Gate A 分镜定稿",
    stages: ["storyboard"],
  },
  {
    id: "design",
    no: 4,
    title: "定设定",
    jp: "角色设计 · 美术 · 色彩",
    short: "设定",
    subtitle: "角色设定 · 美术设定 · 色彩设计",
    who: "角色设计 / 总作监 / 美术监督 / 色彩设计 审阅",
    whatToDo:
      "定下角色的三面图、表情、色指定和「不能走形」的锚点，以及美术风格、色彩剧本和场景色板。设定通过后锁定，后面所有画都要照着它来。",
    gate: "design",
    gateLabel: "Gate B 设定定稿",
    stages: ["design"],
  },
  {
    id: "cuts",
    no: 5,
    title: "作画",
    jp: "作画工程",
    short: "作画",
    subtitle: "逐个 cut：构图 → 原画 · 律表 → 动画中割 → 上色 → 背景 → 成片",
    who: "作画监督 / 演出 / 美术监督 审阅",
    whatToDo:
      "按 cut 推进：先定构图（Layout），再画关键原画并排律表，然后中割、上色、画背景，最后合成成片。每个 cut 过三道关：Layout 审、原画审、成片审。",
    gate: null,
    gateLabel: "逐 cut 审核：Layout 审 · 原画审 · 成片审",
    stages: [],
  },
  {
    id: "final",
    no: 6,
    title: "编辑 · 终审",
    jp: "定剪 · 交付",
    short: "编辑终审",
    subtitle: "全片剪辑 · 全片 QC · 交付",
    who: "导演 / 制片人 终审",
    whatToDo:
      "全部 cut 通过后，按分镜顺序拼成整集，生成全片台词时间表并做全片 QC（帧数、总时长、分辨率、顺序）。终审通过即锁定交付。",
    gate: "final",
    gateLabel: "Gate F 全片审",
    stages: ["assembly"],
  },
];

export const STEP_BY_ID: Record<StepId, WorkStepDef> = Object.fromEntries(
  WORK_STEPS.map((s) => [s.id, s]),
) as Record<StepId, WorkStepDef>;

export const STEP_STATUS_LABEL: Record<StepStatus, string> = {
  locked: "已锁定",
  done: "已完成",
  awaiting: "待审",
  changes: "已打回",
  ready: "待生成",
  blocked: "未开始",
};

/** Which work-order step owns a gate key. */
export function stepForGate(gate: string): StepId {
  if (gate === "source") return "source";
  if (gate === "script") return "script";
  if (gate === "storyboard") return "storyboard";
  if (gate === "design") return "design";
  if (gate === "layout" || gate === "genga" || gate === "cut") return "cuts";
  return "final";
}

/** Old `?view=preprod&tab=…` deep links → work-order step. */
export function stepForPreprodTab(tab: string): StepId {
  switch (tab) {
    case "analysis":
    case "source":
      return "source";
    case "bible":
    case "screenplay":
      return "script";
    case "storyboard":
      return "storyboard";
    case "design":
      return "design";
    case "edit":
      return "final";
    default:
      return "source";
  }
}

function isOpen(s: StageStatus | undefined): boolean {
  return !s || s === "pending" || s === "rework";
}

/** Automatic episode-level stages the engine could run right now (mirrors state.episode_runnable). */
export function episodeRunnable(ep: EpisodeState): string[] {
  const st = ep.stages || {};
  const g = ep.gates || {};
  const out: string[] = [];
  if (isOpen(st.source_analysis)) out.push("source_analysis");
  if (isOpen(st.adaptation) && g.source === "approved") out.push("adaptation");
  if (isOpen(st.screenplay) && st.adaptation === "done") out.push("screenplay");
  if (isOpen(st.storyboard) && g.script === "approved") out.push("storyboard");
  if (isOpen(st.design) && g.script === "approved") out.push("design");
  if (isOpen(st.assembly) && ep.cuts_instantiated && ep.cuts && Object.keys(ep.cuts).length > 0) {
    if (Object.values(ep.cuts).every((c) => c.approved)) out.push("assembly");
  }
  return out;
}

/** Cut stages that can run now for a given cut (mirrors state.cut_runnable). */
export function cutRunnable(cut: CutState | null | undefined): string[] {
  if (!cut || cut.locked) return [];
  const st = cut.stages || {};
  const g = cut.gates || {};
  const out: string[] = [];
  if (isOpen(st.layout)) out.push("layout");
  if (isOpen(st.genga) && st.layout === "done" && g.layout === "approved") out.push("genga");
  if (isOpen(st.background) && st.layout === "done" && g.layout === "approved") out.push("background");
  if (isOpen(st.douga) && st.genga === "done" && g.genga === "approved") out.push("douga");
  if (isOpen(st.finish) && st.douga === "done") out.push("finish");
  if (isOpen(st.composite) && st.finish === "done" && st.background === "done") out.push("composite");
  return out;
}

export function cutsCanRun(ep: EpisodeState): boolean {
  return !!(
    ep.cuts_instantiated &&
    ep.cuts &&
    Object.keys(ep.cuts).length > 0 &&
    ep.gates.storyboard === "approved" &&
    ep.gates.design === "approved"
  );
}

/** All stages the next engine run would execute first (for honest CTA hints). */
export function nextRunnable(overview: Overview): { scope: "episode" | "cut"; stage: string; cutId?: string }[] {
  const ep = overview.state.episode;
  const out: { scope: "episode" | "cut"; stage: string; cutId?: string }[] = [];
  for (const s of episodeRunnable(ep)) out.push({ scope: "episode", stage: s });
  if (!ep.cuts_instantiated && ep.gates.storyboard === "approved" && ep.gates.design === "approved") {
    out.push({ scope: "episode", stage: "instantiate_cuts" });
  }
  if (cutsCanRun(ep)) {
    for (const [cid, cut] of Object.entries(ep.cuts || {})) {
      const r = cutRunnable(cut);
      if (r.length) out.push({ scope: "cut", stage: r[0], cutId: cid });
    }
  }
  return out;
}

export const REWORK_STAGE_LABEL: Record<string, string> = {
  layout: "Layout",
  genga: "原画 · 律表",
  douga: "动画中割",
  finish: "上色",
  background: "背景",
  composite: "成片合成",
};

/** The stage a rejected / reopened cut has to redo (Gate E picks it via target_stage). */
export function cutReworkStage(cut: CutState | null | undefined): string | null {
  if (!cut) return null;
  const g = cut.gates || {};
  const s = cut.stages || {};
  if (g.layout === "changes_requested" || s.layout === "rework") return "layout";
  if (g.genga === "changes_requested" || s.genga === "rework") return "genga";
  if (g.cut === "changes_requested" || s.composite === "rework") {
    // composite is only "pending" downstream of the stage Gate E actually sent back
    for (const st of ["composite", "finish", "douga", "background", "genga", "layout"]) {
      if (s[st] === "rework") return st;
    }
  }
  for (const st of ["layout", "genga", "background", "finish", "composite"]) {
    if (s[st] === "rework") return st;
  }
  return null;
}

/**
 * Rejecting Gate F clears `gates.final` (→ none) and sends assembly to rework.
 * Surface that state as "changes_requested" while all cuts are still approved;
 * if a cut was reopened instead, the final step is simply waiting on that cut.
 */
export function finalGateEffective(ep: EpisodeState): GateStatus {
  const raw = (ep.gates?.final || "none") as GateStatus;
  if (raw !== "none") return raw;
  const cuts = ep.cuts_instantiated ? Object.values(ep.cuts || {}) : [];
  const allApproved = cuts.length > 0 && cuts.every((c) => c.approved);
  if (allApproved && ep.stages?.assembly === "rework" && (ep.reworks?.final || 0) > 0) return "changes_requested";
  return "none";
}

function episodeGateStatus(ep: EpisodeState, gate: string): StepStatus {
  const g = ep.gates?.[gate] || "none";
  if (g === "awaiting_review") return "awaiting";
  if (g === "approved") return "done";
  if (g === "changes_requested") return "changes";
  return "blocked";
}

export function stepStatus(overview: Overview | null, stepId: StepId): StepStatus {
  if (!overview) return "blocked";
  const ep = overview.state.episode;
  const st = ep.stages || {};
  const g = ep.gates || {};
  const runnable = episodeRunnable(ep);

  if (stepId === "cuts") {
    const cuts = ep.cuts_instantiated ? Object.values(ep.cuts || {}) : [];
    if (!ep.cuts_instantiated || cuts.length === 0) {
      if (g.storyboard === "approved" && g.design === "approved") return "ready";
      return "blocked";
    }
    if (cuts.every((c) => c.approved)) return "done";
    const gates: GateStatus[] = cuts.flatMap((c) => [c.gates.layout, c.gates.genga, c.gates.cut]);
    if (gates.includes("awaiting_review")) return "awaiting";
    if (gates.includes("changes_requested")) return "changes";
    if (cuts.some((c) => cutRunnable(c).length > 0)) return "ready";
    if (cuts.some((c) => Object.values(c.stages || {}).includes("running"))) return "ready";
    return "blocked";
  }

  if (stepId === "final") {
    if (overview.complete) return "locked";
    const s = episodeGateStatus(ep, "final");
    if (s !== "blocked") return s;
    if (finalGateEffective(ep) === "changes_requested") return "changes";
    if (runnable.includes("assembly") || st.assembly === "running") return "ready";
    return "blocked";
  }

  const gate = STEP_BY_ID[stepId].gate as string;
  const s = episodeGateStatus(ep, gate);
  if (s !== "blocked") return s;
  const stageIds = STEP_BY_ID[stepId].stages;
  if (stageIds.some((id) => runnable.includes(id))) return "ready";
  const anyRework = stageIds.some((id) => st[id] === "rework");
  if (anyRework) return "changes";
  const allDone = stageIds.every((id) => st[id] === "done");
  if (allDone) return "done";
  if (stageIds.some((id) => st[id] === "running")) return "ready";
  return "blocked";
}

/** The step a human should look at right now. */
export function currentStepId(overview: Overview | null): StepId {
  if (!overview) return "source";
  if (overview.pending.length > 0) return stepForGate(overview.pending[0].gate);
  if (overview.complete) return "final";
  const order: StepId[] = ["source", "script", "storyboard", "design", "cuts", "final"];
  for (const id of order) {
    if (stepStatus(overview, id) === "changes") return id;
  }
  for (const id of order) {
    if (stepStatus(overview, id) === "ready") return id;
  }
  for (const id of order) {
    const s = stepStatus(overview, id);
    if (s !== "done" && s !== "locked") return id;
  }
  return "final";
}

/** The next step in human order that still needs attention (for "下一步" buttons). */
export function nextActionableStep(overview: Overview, from: StepId): StepId | null {
  const order: StepId[] = ["source", "script", "storyboard", "design", "cuts", "final"];
  const start = order.indexOf(from);
  for (let i = start + 1; i < order.length; i++) {
    const s = stepStatus(overview, order[i]);
    if (s === "awaiting" || s === "changes" || s === "ready") return order[i];
  }
  for (let i = 0; i < start; i++) {
    const s = stepStatus(overview, order[i]);
    if (s === "awaiting" || s === "changes" || s === "ready") return order[i];
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* Per-cut progress in human words                                    */
/* ------------------------------------------------------------------ */

export type CutPhaseKey = "not_started" | "layout" | "genga" | "finishing" | "composite" | "approved" | "locked";

export interface CutProgress {
  key: CutPhaseKey;
  label: string;
  tone: "muted" | "work" | "await" | "bad" | "ok";
  /** gate that is awaiting_review / changes_requested right now, if any */
  gate: string | null;
  gateStatus: GateStatus | null;
  /** human name of the current stage */
  stageLabel: string;
  /** what to do next for this cut */
  todo: string;
}

const GATE_STAGE_LABEL: Record<string, string> = {
  layout: "Layout",
  genga: "原画 · 律表",
  cut: "成片",
};

/** First cut gate awaiting review in canonical order. */
export function cutAwaitingGate(cut: CutState | null | undefined): string | null {
  if (!cut) return null;
  for (const g of ["layout", "genga", "cut"]) {
    if (cut.gates?.[g] === "awaiting_review") return g;
  }
  return null;
}

export function cutGateStatusOf(cut: CutState | null | undefined, gate: string): GateStatus {
  return (cut?.gates?.[gate] as GateStatus) || "none";
}

export function cutProgress(overview: Overview, cutId: string): CutProgress {
  const cut = overview.state.episode.cuts?.[cutId];
  if (!cut) {
    return { key: "not_started", label: "未开工", tone: "muted", gate: null, gateStatus: null, stageLabel: "", todo: "等待分镜与设定通过" };
  }
  if (cut.locked) {
    return { key: "locked", label: "已锁定", tone: "ok", gate: null, gateStatus: null, stageLabel: "全片完成", todo: "已锁定交付" };
  }
  if (cut.approved) {
    return { key: "approved", label: "已通过", tone: "ok", gate: null, gateStatus: null, stageLabel: "成片", todo: "等待全片编辑" };
  }
  const g = cut.gates || {};
  const s = cut.stages || {};
  for (const gate of ["layout", "genga", "cut"]) {
    if (g[gate] === "awaiting_review") {
      return {
        key: gate === "layout" ? "layout" : gate === "genga" ? "genga" : "composite",
        label: `待审：${GATE_STAGE_LABEL[gate]}`,
        tone: "await",
        gate,
        gateStatus: "awaiting_review",
        stageLabel: GATE_STAGE_LABEL[gate],
        todo: gate === "cut" ? "看成片并签章" : gate === "genga" ? "审原画与律表并签章" : "审构图并签章",
      };
    }
  }
  for (const gate of ["layout", "genga", "cut"]) {
    if (g[gate] === "changes_requested") {
      let stageLabel = GATE_STAGE_LABEL[gate];
      if (gate === "cut") {
        // Gate E can send back finish / background / composite / … — say which one
        const rs = cutReworkStage(cut);
        if (rs && REWORK_STAGE_LABEL[rs]) stageLabel = REWORK_STAGE_LABEL[rs];
      }
      return {
        key: gate === "layout" ? "layout" : gate === "genga" ? "genga" : "composite",
        label: `打回：${stageLabel}`,
        tone: "bad",
        gate,
        gateStatus: "changes_requested",
        stageLabel,
        todo: `按评审意见重做 ${stageLabel}`,
      };
    }
  }
  if (cutRunnable(cut).length > 0) {
    const next = cutRunnable(cut)[0];
    const label =
      next === "layout"
        ? "待做：Layout"
        : next === "genga" || next === "background"
          ? "制作中：原画 · 背景"
          : next === "douga" || next === "finish"
            ? "制作中：动画中割 · 上色"
            : "待做：成片合成";
    return {
      key: next === "layout" ? "layout" : next === "genga" || next === "background" ? "genga" : next === "composite" ? "composite" : "finishing",
      label,
      tone: "work",
      gate: null,
      gateStatus: null,
      stageLabel: next === "layout" ? "Layout" : next === "composite" ? "成片" : "原画 · 律表",
      todo: next === "layout" ? "生成 Layout" : next === "composite" ? "合成成片" : "继续制作",
    };
  }
  if (s.composite === "running" || s.finish === "running" || s.douga === "running") {
    return { key: "composite", label: "制作中", tone: "work", gate: null, gateStatus: null, stageLabel: "合成", todo: "生成中…" };
  }
  return { key: "finishing", label: "制作中", tone: "work", gate: null, gateStatus: null, stageLabel: "", todo: "继续制作" };
}

export function stepCounts(ep: EpisodeState): { total: number; approved: number; awaiting: number; changes: number } {
  const cuts = ep.cuts_instantiated ? Object.values(ep.cuts || {}) : [];
  return {
    total: cuts.length,
    approved: cuts.filter((c) => c.approved).length,
    awaiting: cuts.filter((c) => ["layout", "genga", "cut"].some((g) => c.gates?.[g] === "awaiting_review")).length,
    changes: cuts.filter((c) => ["layout", "genga", "cut"].some((g) => c.gates?.[g] === "changes_requested")).length,
  };
}
