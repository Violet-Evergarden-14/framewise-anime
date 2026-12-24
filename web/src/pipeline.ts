export interface StageInfo {
  id: string;
  code: string;
  title: string;
  jp: string;
  summary: string;
  inputs: string;
  outputs: string;
  roles: string;
  doc?: string;
  preprodTab?: string;
  cutStage?: string;
}

import type { GateStatus, Overview, StageStatus } from "./types";

export function episodeStageStatus(overview: Overview | null, stageId: string): StageStatus {
  return (overview?.state?.episode?.stages?.[stageId] as StageStatus) || "pending";
}

export function episodeGateStatus(overview: Overview | null, gate: string): GateStatus {
  return (overview?.state?.episode?.gates?.[gate] as GateStatus) || "none";
}

export function cutStageStatus(overview: Overview | null, cutId: string | null, stage: string): StageStatus {
  if (!cutId) return "pending";
  return (overview?.state?.episode?.cuts?.[cutId]?.stages?.[stage] as StageStatus) || "pending";
}

export function cutGateStatus(overview: Overview | null, cutId: string | null, gate: string): GateStatus {
  if (!cutId) return "none";
  return (overview?.state?.episode?.cuts?.[cutId]?.gates?.[gate] as GateStatus) || "none";
}

export const EPISODE_STAGES: StageInfo[] = [
  {
    id: "source_analysis",
    code: "P1",
    title: "原作理解",
    jp: "读原作",
    summary:
      "把原作（小说 / 漫画 / 剧本 / 原创）读成可回查的事实底座：角色、世界、时间线、名场面、不可改约束与改编风险。每条结论都带 source_id + locator + 原文引用。",
    inputs: "sources/ 中登记的原作素材（txt / md / docx 可离线提取；漫画页 / PDF 需页级 OCR/VLM 预处理）",
    outputs: "analysis/source_analysis.json",
    roles: "编剧 / 导演 / 设定（Gate G1 确认）",
    doc: "source_analysis",
    preprodTab: "analysis",
  },
  {
    id: "adaptation",
    code: "P2",
    title: "改编 · 故事圣经",
    jp: "系列构成 · 设定",
    summary:
      "定下“怎么改、每集讲什么”：改编方针（faithful / balanced / loose）、must_keep / forbidden、角色 must_match_features、连续性规则、风格指南；并给出系列构成。",
    inputs: "source_analysis.json + project.yaml",
    outputs: "bible/story_bible.json · bible/series_plan.json",
    roles: "系列构成 / 导演 / 编剧 / 制片人",
    doc: "story_bible",
    preprodTab: "bible",
  },
  {
    id: "screenplay",
    code: "P3",
    title: "剧本",
    jp: "剧本",
    summary:
      "动画剧本：场景头 → 动作描写（只写可见动作）→ 台词；心声 / 旁白 / 音效 / 转场分型。原作关键台词保留。Gate G2 与 P2 一起评审。",
    inputs: "source_analysis.json · story_bible.json · series_plan.json",
    outputs: "episodes/ep01/screenplay.json",
    roles: "编剧 / 导演（Gate G2）",
    doc: "screenplay",
    preprodTab: "screenplay",
  },
  {
    id: "storyboard",
    code: "P4",
    title: "分镜",
    jp: "分镜",
    summary:
      "拆成 cut 表——全片主键与施工图：时长（帧）、景别、机位、运镜、动作、角色与表情、台词、氛围与 BGM / SE 帧时机、转场、演出备注。Gate A 通过前可在线编辑。",
    inputs: "screenplay.json · story_bible.json · project.yaml（目标帧数硬约束）",
    outputs: "episodes/ep01/storyboard.json（按 cut 记录）",
    roles: "演出 / 导演（Gate A）",
    doc: "storyboard",
    preprodTab: "storyboard",
  },
  {
    id: "design",
    code: "P5",
    title: "设定",
    jp: "角色设计 · 美术 · 色彩",
    summary:
      "角色设定（三面图、表情集、色指定、consistency_anchors、avoid、固定 prompt）与美术设定 / 色彩剧本 / 美术板；登记资产库并在 Gate B 锁定。",
    inputs: "story_bible.json · source_analysis.json（与分镜并行）",
    outputs: "assets/characters/*/sheet.json · assets/art/art_bible.json · assets/registry.json",
    roles: "角色设计 / 总作监 / 美术监督 / 色彩设计（Gate B）",
    preprodTab: "design",
  },
  {
    id: "assembly",
    code: "Post",
    title: "编辑 · 拼接",
    jp: "定剪 · 全片 QC",
    summary:
      "全部 cut 通过 Gate E 后，按 EditList 拼接成 episode.mp4，产出全集绝对帧台词表 dialogue_timing.json 并做全片 QC（帧数、目标时长、分辨率、cut 顺序）。",
    inputs: "已通过 Gate E 的 cut 成片 · storyboard.json",
    outputs: "episodes/ep01/edit/edit_list.json · episode.mp4 · episode_qc.json · edit/dialogue_timing.json",
    roles: "剪辑 / 导演 / 制片人（Gate F）",
  },
];

export const CUT_STAGES: StageInfo[] = [
  {
    id: "layout",
    code: "C1",
    title: "Layout",
    jp: "构图",
    summary:
      "在便宜的阶段定死构图：画框、透视、机位、人物站位与比例、背景关系、运镜余量。LLM 规划 → 图像模型出线稿 → 视觉预检 → 作监 Gate C 审。",
    inputs: "分镜 cut · 角色设定图（refs）· 故事圣经（风格 / 连续性）",
    outputs: "cuts/C001/layout/layout_v{n}.png · layout.json · layout_qa.json",
    roles: "图像模型出稿 · 作画监督 / 演出（Gate C）",
    cutStage: "layout",
  },
  {
    id: "genga",
    code: "C2",
    title: "原画 · 律表",
    jp: "原画 · 律表",
    summary:
      "关键姿态（表演节点）+ 帧精确律表：一拍节奏、关键帧、中割占位、台词区间、相机 keys、SE / BGM 行。作监在 Gate D 审稿，可逐条给 corrections。",
    inputs: "已通过 Layout · cut · 角色设定 · 故事圣经",
    outputs: "cuts/C001/genga/v{n}_G{i}.png · genga.json · timesheet.json · genga_qa.json",
    roles: "图像模型出稿 · 作画监督（Gate D）",
    cutStage: "genga",
  },
  {
    id: "background",
    code: "C5",
    title: "背景",
    jp: "美术",
    summary:
      "按已通过 Layout（refs + background_notes）与美术设定生成 far / mid / fg 三层背景，视差合成；支持 palette_by_time 分时调色与 reuse_of 背景复用。",
    inputs: "已通过 Layout（图 + 版本）· art_bible（调色板 / 美术板）· cut.time_of_day",
    outputs: "cuts/C001/background/v{n}_{far,mid,fg}.png · background.json · background_qa.json",
    roles: "图像模型出稿 · 美术监督",
    cutStage: "background",
  },
  {
    id: "douga",
    code: "C3",
    title: "动画 · 中割",
    jp: "动画 · 中割",
    summary:
      "按律表展开成逐帧线稿：G* 复用原画；原画之间补中割（I*）。插值失败记入 interp_failures，可回退 C2 补关键帧。",
    inputs: "genga.json（refs 含 layout 图 / 设定图）· timesheet.json",
    outputs: "cuts/C001/douga/v{n}_{ref}.png · douga.json · douga_qa.json",
    roles: "插值 / 模型补画 · 抽查",
    cutStage: "douga",
  },
  {
    id: "finish",
    code: "C4",
    title: "上色",
    jp: "上色",
    summary:
      "按色指定与美术风格把线稿变成彩色合成层：色板、线色、氛围注入提示词；分层字段（line / color / shadow）已建。",
    inputs: "douga.json · 角色 palette / line_color · art_bible.style_guide",
    outputs: "cuts/C001/finish/v{n}_{ref}_color.png · finish.json · finish_qa.json",
    roles: "上色 / 模型 · 抽查",
    cutStage: "finish",
  },
  {
    id: "composite",
    code: "C6",
    title: "合成摄影",
    jp: "合成摄影",
    summary:
      "确定性渲染：律表展开 → 背景三层 + 角色层按相机 keys 合成 → 字幕 / fade → 逐帧 PNG → ffmpeg 编码。输出层、版本化 cut_v{n}.mp4 与合成 QA；Gate E 审成片。",
    inputs: "timesheet.json · finish.json · background.json · cut 转场 / 运镜",
    outputs: "cuts/C001/composite/frames/f*.png · cut_v{n}.mp4 · composite.json · composite_qa.json",
    roles: "确定性渲染（Pillow + ffmpeg）· 演出 / 作画监督（Gate E）",
    cutStage: "composite",
  },
];

export interface GateInfo {
  key: string;
  code: string;
  title: string;
  jp: string;
  level: "episode" | "cut";
  stage: string;
}

export const GATES: GateInfo[] = [
  { key: "source", code: "G1", title: "原作解读", jp: "原作理解", level: "episode", stage: "source_analysis" },
  { key: "script", code: "G2", title: "剧本", jp: "剧本 · 构成", level: "episode", stage: "screenplay" },
  { key: "storyboard", code: "Gate A", title: "分镜定稿", jp: "分镜", level: "episode", stage: "storyboard" },
  { key: "design", code: "Gate B", title: "设定定稿", jp: "设定", level: "episode", stage: "design" },
  { key: "layout", code: "Gate C", title: "Layout 审", jp: "构图", level: "cut", stage: "layout" },
  { key: "genga", code: "Gate D", title: "原画审", jp: "作画监督修正", level: "cut", stage: "genga" },
  { key: "cut", code: "Gate E", title: "成片审", jp: "成片", level: "cut", stage: "composite" },
  { key: "final", code: "Gate F", title: "全片审", jp: "定稿 · 交付", level: "episode", stage: "assembly" },
];

export const GATE_BY_KEY: Record<string, GateInfo> = Object.fromEntries(GATES.map((g) => [g.key, g]));
export const EPISODE_STAGE_BY_ID: Record<string, StageInfo> = Object.fromEntries(EPISODE_STAGES.map((s) => [s.id, s]));
export const CUT_STAGE_BY_ID: Record<string, StageInfo> = Object.fromEntries(CUT_STAGES.map((s) => [s.id, s]));

export const STAGE_STATUS_LABEL: Record<string, string> = {
  pending: "未开始",
  running: "运行中",
  done: "已完成",
  rework: "返工中",
  skipped: "已跳过",
};

export const GATE_STATUS_LABEL: Record<string, string> = {
  none: "未到达",
  awaiting_review: "待审",
  approved: "已通过",
  changes_requested: "已打回",
};

export const KIND_LABEL: Record<string, string> = {
  original: "原创",
  novel_adaptation: "小说改编",
  manga_adaptation: "漫画改编",
  game_adaptation: "游戏改编",
  other: "其他",
};

export const TIER_LABEL: Record<string, string> = {
  limited: "有限动画",
  standard: "标准",
  full: "作画重视",
};

export const SHOT_SIZE_LABEL: Record<string, string> = {
  ECU: "大特写",
  CU: "特写",
  MCU: "中特写",
  MS: "中景",
  MLS: "中远景",
  WS: "全景",
  EWS: "大远景",
  INSERT: "插入镜",
  OTS: "过肩镜",
  POV: "主观镜",
};

export const ANGLE_LABEL: Record<string, string> = {
  eye_level: "平视",
  high: "俯视",
  low: "仰视",
  dutch: "倾斜",
  overhead: "顶视",
  worm: "极仰",
};

export function targetStageOptions(gate: string): { value: string; label: string }[] {
  if (gate === "script") {
    return [
      { value: "", label: "默认：只重写剧本 screenplay" },
      { value: "adaptation", label: "回溯：改编 / 故事圣经 adaptation" },
    ];
  }
  if (gate === "genga") {
    return [
      { value: "", label: "默认：重做原画 genga" },
      { value: "layout", label: "回溯：Layout（重过 Gate C）" },
    ];
  }
  if (gate === "cut") {
    return [
      { value: "", label: "默认：只重合成 composite" },
      { value: "finish", label: "重做上色 finish → 合成" },
      { value: "background", label: "重做背景 background → 合成" },
      { value: "douga", label: "重做动画中割 douga → 上色 → 合成" },
      { value: "genga", label: "重做原画 genga（重过 Gate D）" },
      { value: "layout", label: "回溯 Layout（重过 Gate C）" },
    ];
  }
  return [];
}

export function fmtFrames(frames: number, fps: number): string {
  const sec = frames / fps;
  return `${frames}f / ${sec.toFixed(2)}s`;
}

export function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

export function fmtTime(iso: string): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    if (isNaN(d.getTime())) return iso;
    return d.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  } catch {
    return iso;
  }
}
