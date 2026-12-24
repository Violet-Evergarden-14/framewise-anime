import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, fileUrl } from "../api";
import { SHOT_SIZE_LABEL } from "../pipeline";
import { tc } from "../timesheet";
import type {
  BuildLayer,
  BuildResponse,
  BuildStep,
  CutSpec,
  ImageIssue,
  IssuesResponse,
} from "../types";
import { IconArrow, IconCheck, IconClose, IconPause, IconPlay, IconRefresh } from "./Icons";
import { Spinner } from "./ui";

/* ------------------------------------------------------------------ */
/* constants                                                           */
/* ------------------------------------------------------------------ */

/** bottom → top build order the "搭建进度" slider walks through */
const BUILD_ORDER = [
  "bg.far",
  "bg.mid",
  "bg.fg",
  "cel.color",
  "cel.shadow",
  "cel.highlight",
  "cel.fx",
  "cel.line",
  "result.frame",
];

const STAGE_CN: Record<string, string> = {
  layout: "构图",
  genga: "原画",
  douga: "动画中割",
  finish: "上色",
  background: "背景",
  composite: "合成",
};

const SOURCE_CN: Record<string, string> = {
  deterministic: "代码自检",
  vlm: "AI 视觉预检",
  human: "人工标注",
};

const FIX_CN: Record<string, string> = {
  fill: "一键补涂",
  recolor: "吸附回色指定",
  clip: "擦除溢色",
  rerender: "重新合成",
  retouch: "让 AI 重画",
  none: "",
};

const STATUS_CN: Record<string, string> = {
  pending: "未开始",
  running: "进行中",
  done: "已完成",
  rework: "待返工",
  skipped: "已跳过",
};

const LAYER_STEP_TITLE: Record<string, string> = {
  "bg.far": "背景 · 远景",
  "bg.mid": "背景 · 中景",
  "bg.fg": "背景 · 近景",
  "cel.color": "底色平涂",
  "cel.shadow": "阴影层",
  "cel.highlight": "高光层",
  "cel.fx": "特效层",
  "cel.line": "线稿描线层",
  "result.frame": "合成成片帧",
};

interface Props {
  pid: string;
  cutId: string;
  cut: CutSpec;
  frame: number;
  duration: number;
  fps: number;
  provider: string;
  busy: boolean;
  /** external revision (assistant edits, reviews, fixes) → refetch */
  revKey?: string | number;
  videoUrl?: string;
  playing: boolean;
  onTogglePlay: () => void;
  onFrame: (f: number) => void;
  onToast: (msg: string, kind?: "ok" | "err" | "info") => void;
  /** a fix / scan changed artifacts → parent should refresh detail + overview */
  onChanged: () => void;
  onSelectStep?: (stepId: string) => void;
}

function clamp01(v: number) {
  return Math.max(0, Math.min(1, v));
}

function appliesToFrame(issue: ImageIssue, b: BuildResponse | null): boolean {
  if (!b) return false;
  switch (issue.stage) {
    case "finish":
      return issue.drawing_ref === b.drawing_ref;
    case "genga":
      return !issue.drawing_ref || issue.drawing_ref === b.genga_ref || issue.drawing_ref === b.drawing_ref;
    case "douga":
      return !issue.drawing_ref || issue.drawing_ref === b.drawing_ref;
    default:
      return true;
  }
}

function statusTone(s: string): string {
  if (s === "done") return "ok";
  if (s === "rework") return "bad";
  if (s === "running") return "blue";
  return "muted";
}

/* ------------------------------------------------------------------ */
/* Main                                                                */
/* ------------------------------------------------------------------ */

export function BuildStudio({
  pid,
  cutId,
  cut,
  frame,
  duration,
  fps,
  provider,
  busy,
  revKey,
  videoUrl,
  playing,
  onTogglePlay,
  onFrame,
  onToast,
  onChanged,
  onSelectStep,
}: Props) {
  const [build, setBuild] = useState<BuildResponse | null>(null);
  const [book, setBook] = useState<IssuesResponse | null>(null);
  const [loadErr, setLoadErr] = useState("");
  const initialQuery = useMemo(() => {
    try {
      return new URLSearchParams(window.location.search);
    } catch {
      return new URLSearchParams();
    }
  }, []);
  const initialReveal = (() => {
    const r = initialQuery.get("reveal");
    return r !== null && r !== "" && !Number.isNaN(Number(r)) ? Number(r) : null;
  })();
  const [reveal, setReveal] = useState<number | null>(initialReveal); // null = 全部显示
  const [overrides, setOverrides] = useState<Record<string, boolean>>({});
  const [onion, setOnion] = useState(false);
  const [selectedStep, setSelectedStep] = useState<string | null>(null);
  const [selectedIssue, setSelectedIssue] = useState<string | null>(() => initialQuery.get("issue") || null);
  const firstCutRef = useRef(true);
  const [showResolved, setShowResolved] = useState(false);
  const [showVideo, setShowVideo] = useState(false);
  const [fixing, setFixing] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [fixingAll, setFixingAll] = useState(false);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState<{ x: number; y: number; w: number; h: number } | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftDetail, setDraftDetail] = useState("");
  const [draftSeverity, setDraftSeverity] = useState<"S1" | "S2" | "S3">("S2");
  const [draftBusy, setDraftBusy] = useState(false);
  const [playingBuild, setPlayingBuild] = useState(false);
  const canvasRef = useRef<HTMLDivElement>(null);
  const tickRef = useRef<number | null>(null);
  const me = useRef(Math.random().toString(36).slice(2));

  const load = useCallback(async () => {
    try {
      const [b, bk] = await Promise.all([api.build(pid, cutId, frame), api.cutIssues(pid, cutId)]);
      setBuild(b);
      setBook(bk);
      setLoadErr("");
    } catch (e) {
      setLoadErr(e instanceof ApiError ? e.message : String(e));
    }
  }, [pid, cutId, frame]);

  useEffect(() => {
    load();
  }, [load, revKey]);

  // reset per cut (skip the first run so ?reveal=N / ?issue=I001 deep links survive mount)
  useEffect(() => {
    if (firstCutRef.current) {
      firstCutRef.current = false;
      return;
    }
    setReveal(null);
    setOverrides({});
    setSelectedIssue(null);
    setSelectedStep(null);
    setShowVideo(false);
    setAdding(false);
    setDraft(null);
    setOnion(false);
  }, [cutId]);

  // keep selection sane when frame / drawing changes
  useEffect(() => {
    if (!build) return;
    const open = build.issues.filter((i) => appliesToFrame(i, build));
    if (selectedIssue && !open.some((i) => i.issue_id === selectedIssue)) {
      // keep a resolved issue selectable for its note, otherwise clear
    }
  }, [build, selectedIssue]);

  const stack = build?.stack || [];
  const steps = build?.steps || [];
  const openIssues = useMemo(() => (book?.issues || []).filter((i) => i.status === "open"), [book]);
  const frameIssues = useMemo(() => openIssues.filter((i) => appliesToFrame(i, build)), [openIssues, build]);
  const resolvedIssues = useMemo(
    () => (book?.issues || []).filter((i) => i.status !== "open").slice().reverse(),
    [book],
  );

  const buildables = useMemo(
    () => BUILD_ORDER.map((id) => stack.find((e) => e.id === id)).filter(Boolean) as BuildLayer[],
    [stack],
  );
  const refs = useMemo(() => stack.filter((e) => e.group === "ref" && e.exists), [stack]);
  const primaryRef = useMemo(() => {
    const order = ["ref.douga", "ref.genga", "ref.layout"];
    for (const pre of order) {
      const hit = refs.find((r) => r.id.startsWith(pre));
      if (hit) return hit;
    }
    return refs[0] || null;
  }, [refs]);

  const totalBuild = buildables.length;
  const revealIdx = reveal === null ? totalBuild : Math.max(0, Math.min(totalBuild, reveal));
  const zeroReveal = reveal !== null && revealIdx === 0;

  const visibleOf = useCallback(
    (e: BuildLayer): boolean => {
      if (e.group === "ref") {
        if (e.id in overrides) return overrides[e.id];
        return zeroReveal && primaryRef?.id === e.id;
      }
      if (!e.exists) return false;
      if (e.id in overrides) return overrides[e.id];
      if (reveal === null) return true;
      const i = buildables.findIndex((b) => b.id === e.id);
      return i >= 0 && i < revealIdx;
    },
    [overrides, zeroReveal, primaryRef, reveal, buildables, revealIdx],
  );

  const visibleLayers = useMemo(
    () => stack.filter((e) => e.exists && e.file && visibleOf(e)),
    [stack, visibleOf],
  );

  // which buildable layer is the "top" one right now (for the progress label)
  const revealLabel = useMemo(() => {
    if (zeroReveal) return primaryRef ? `线稿底子 · ${primaryRef.title}` : "空画布";
    if (reveal === null || revealIdx >= totalBuild) return "全部图层（搭建完成）";
    if (revealIdx === 0) return "空画布";
    const e = buildables[revealIdx - 1];
    return `${revealIdx} / ${totalBuild} · ${LAYER_STEP_TITLE[e.id] || e.title}`;
  }, [zeroReveal, primaryRef, reveal, revealIdx, totalBuild, buildables]);

  // build-up animation
  useEffect(() => {
    if (playingBuild) {
      if (tickRef.current) window.clearInterval(tickRef.current);
      setOverrides({});
      let i = 0;
      setReveal(0);
      tickRef.current = window.setInterval(() => {
        i += 1;
        if (i > totalBuild) {
          if (tickRef.current) window.clearInterval(tickRef.current);
          setReveal(null);
          setPlayingBuild(false);
        } else {
          setReveal(i);
        }
      }, 520);
    }
    return () => {
      if (tickRef.current) {
        window.clearInterval(tickRef.current);
        tickRef.current = null;
      }
    };
  }, [playingBuild, totalBuild]);

  const setRevealTo = (v: number) => {
    setPlayingBuild(false);
    setOverrides({});
    setReveal(v >= totalBuild ? null : Math.max(0, v));
  };
  const toggleLayer = (e: BuildLayer) => {
    const cur = visibleOf(e);
    setOverrides((o) => ({ ...o, [e.id]: !cur }));
  };

  // ---------------- issue actions ----------------
  const selectIssue = (it: ImageIssue) => {
    setSelectedIssue(it.issue_id);
    setSelectedStep(null);
    // make sure the layer the issue lives on is on screen
    if (it.stage === "finish" && it.status === "open") {
      const idx = buildables.findIndex((b) => b.id === "cel.color");
      if (reveal !== null && idx >= 0 && revealIdx <= idx) setReveal(idx + 1);
    }
  };

  const doFix = async (it: ImageIssue, announce = true) => {
    if (fixing) return;
    setFixing(it.issue_id);
    try {
      const res = await api.fixIssue(pid, cutId, it.issue_id, provider);
      if (announce) {
        const extra = res.rerender_note ? ` · ${res.rerender_note}` : "";
        onToast(`${it.title}：${res.fix_note || "已修复"}${extra}`, "ok");
      }
      await load();
      onChanged();
      return true;
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
      return false;
    } finally {
      setFixing(null);
    }
  };

  const doFixAll = async () => {
    if (fixingAll) return;
    setFixingAll(true);
    try {
      const res = await api.fixAllIssues(pid, cutId, provider);
      const fixed = res.fixed || [];
      const errs = res.errors || [];
      if (fixed.length === 0 && errs.length === 0) {
        onToast("没有可以自动修复的问题", "info");
      } else {
        onToast(
          `已修复 ${fixed.length} 个问题${errs.length ? `，${errs.length} 个需要手动处理` : ""}`,
          errs.length ? "info" : "ok",
        );
        errs.slice(0, 2).forEach((x) => onToast(`${x.title}：${x.error}`, "err"));
      }
      await load();
      onChanged();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setFixingAll(false);
    }
  };

  const doScan = async () => {
    if (scanning) return;
    setScanning(true);
    try {
      const res = await api.scanIssues(pid, cutId, {});
      setBook(res);
      onToast(res.open_count > 0 ? `自检完成：发现 ${res.open_count} 个待处理问题` : "自检完成：没有发现问题", res.open_count > 0 ? "info" : "ok");
      await load();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setScanning(false);
    }
  };

  const doDismiss = async (it: ImageIssue) => {
    try {
      await api.dismissIssue(pid, cutId, it.issue_id);
      if (selectedIssue === it.issue_id) setSelectedIssue(null);
      await load();
      onChanged();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    }
  };

  // ---------------- human annotation (pin on the picture) ----------------
  const onCanvasClick = (ev: React.MouseEvent<HTMLDivElement>) => {
    if (!adding || !build || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const px = clamp01((ev.clientX - rect.left) / rect.width);
    const py = clamp01((ev.clientY - rect.top) / rect.height);
    const w = 0.14;
    const h = 0.14;
    setDraft({ x: clamp01(Math.min(px - w / 2, 1 - w)), y: clamp01(Math.min(py - h / 2, 1 - h)), w, h });
    setSelectedIssue(null);
    setSelectedStep(null);
  };

  const cancelDraft = () => {
    setDraft(null);
    setDraftTitle("");
    setDraftDetail("");
    setAdding(false);
  };

  const submitDraft = async (andFix: boolean) => {
    if (!draft || draftBusy) return;
    if (!draftTitle.trim() && !draftDetail.trim()) {
      onToast("请先写一句问题说明，例如「右手偏小」", "info");
      return;
    }
    setDraftBusy(true);
    try {
      const targetStage = draftTarget.stage;
      const targetFile = draftTarget.file;
      const targetRef = draftTarget.drawing_ref;
      const res = await api.addIssue(pid, cutId, {
        stage: targetStage,
        drawing_ref: targetRef,
        file: targetFile,
        region: draft,
        title: draftTitle.trim(),
        detail: draftDetail.trim(),
        instruction: draftDetail.trim() || draftTitle.trim(),
        severity: draftSeverity,
      });
      setBook(res);
      const created = res.issues[res.issues.length - 1];
      setDraft(null);
      setDraftTitle("");
      setDraftDetail("");
      setAdding(false);
      if (created) {
        setSelectedIssue(created.issue_id);
        if (andFix) {
          await doFix(created, false);
          onToast("已标注并让 AI 重画这个位置", "ok");
        } else {
          onToast("已把标注钉在图上", "ok");
        }
      }
      onChanged();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setDraftBusy(false);
    }
  };

  /** what a new annotation targets, based on the current build state */
  const draftTarget = useMemo(() => {
    if (!build) return { stage: "finish", file: "", drawing_ref: "" };
    const finLayer = stack.find((e) => e.id === "cel.color" && e.exists) || stack.find((e) => e.id === "cel.line" && e.exists);
    const finCombined = (build.steps.find((s) => s.id === "finish.combined")?.layers || [])[0];
    if (finLayer && build.drawing_ref) {
      return { stage: "finish", file: finLayer.file, drawing_ref: build.drawing_ref, combined: finCombined?.file || "" };
    }
    const g = stack.find((e) => e.group === "ref" && e.id.startsWith("ref.genga") && e.exists);
    if (g) return { stage: "genga", file: g.file, drawing_ref: build.genga_ref };
    const lay = stack.find((e) => e.group === "ref" && e.id.startsWith("ref.layout") && e.exists);
    if (lay) return { stage: "layout", file: lay.file, drawing_ref: "" };
    return { stage: "finish", file: "", drawing_ref: "" };
  }, [build, stack]);

  const selIssue = useMemo(
    () => (book?.issues || []).find((i) => i.issue_id === selectedIssue) || null,
    [book, selectedIssue],
  );
  const selStep: BuildStep | null = useMemo(() => {
    if (selectedStep) return steps.find((s) => s.id === selectedStep) || null;
    // default: step of the topmost revealed layer
    if (reveal !== null && revealIdx === 0) return steps.find((s) => s.id === "genga") || steps[0] || null;
    if (reveal !== null && revealIdx > 0) {
      const top = buildables[revealIdx - 1];
      if (top) return steps.find((s) => s.id === top.step_id) || null;
    }
    const lastDone = [...steps].reverse().find((s) => s.status === "done");
    return lastDone || steps[0] || null;
  }, [selectedStep, steps, reveal, revealIdx, buildables]);

  if (loadErr && !build) {
    return (
      <div className="studio studio--err">
        <div className="notice notice--bad">载入搭建数据失败：{loadErr}</div>
      </div>
    );
  }
  if (!build) {
    return (
      <div className="studio studio--loading">
        <Spinner size={16} /> 正在读取搭建图层…
      </div>
    );
  }

  const aspect = `${build.width} / ${build.height}`;
  const total = build.duration_frames || duration || 1;
  const hasVideo = !!videoUrl;

  return (
    <div className="studio">
      {/* ---------------- left: build flow (steps) ---------------- */}
      <aside className="studio__flow">
        <div className="studio__flow-head">
          <div>
            <div className="studio__eyebrow">搭建流程</div>
            <div className="studio__flow-title">从线稿往上搭</div>
          </div>
          <span className="studio__ring" title={`已完成 ${build.summary.done_steps} / ${build.summary.total_steps} 步`}>
            <b>{build.summary.done_steps}</b>/{build.summary.total_steps}
          </span>
        </div>
        <ol className="flowsteps">
          {steps.map((s) => {
            const active = selStep?.id === s.id;
            return (
              <li key={s.id}>
                <button
                  className={`flowstep ${active ? "is-active" : ""} is-${s.status}`}
                  onClick={() => {
                    setSelectedStep(s.id);
                    setSelectedIssue(null);
                    onSelectStep?.(s.id);
                  }}
                  title={s.subtitle}
                >
                  <span className="flowstep__rail">
                    <i className={`flowstep__dot tone-${statusTone(s.status)}`} />
                  </span>
                  <span className="flowstep__body">
                    <span className="flowstep__top">
                      <span className="flowstep__no mono">{s.step_no}</span>
                      <span className="flowstep__status">{STATUS_CN[s.status] || s.status}</span>
                    </span>
                    <span className="flowstep__title">{s.title}</span>
                    {s.parallel && <span className="flowstep__tag">与动画并行</span>}
                    {s.issues_open > 0 && <span className="flowstep__badge">{s.issues_open} 个问题</span>}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </aside>

      {/* ---------------- center: canvas + stack + build bar ---------------- */}
      <section className="studio__stage">
        <div className="studio__canvas-card">
          <div className="studio__canvas-top">
            <div className="studio__canvas-meta">
              <span className="chip chip--mono">f{String(frame).padStart(4, "0")}</span>
              {build.drawing_ref ? <span className="chip chip--accent mono">{build.drawing_ref}</span> : null}
              <span className="studio__reveal-label">{revealLabel}</span>
            </div>
            <div className="studio__canvas-tools">
              <button
                className={`tgl ${onion ? "is-on" : ""}`}
                disabled={!primaryRef}
                onClick={() => setOnion((v) => !v)}
                title="把线稿半透明叠在画面上，检查颜色有没有越出线稿"
              >
                叠线稿
              </button>
              <button
                className={`tgl ${adding ? "is-on is-add" : ""}`}
                onClick={() => {
                  setAdding((v) => !v);
                  setDraft(null);
                }}
                title="在画面上点一下，就把你的意见钉在那个位置，AI 会照着改"
              >
                {adding ? "点画面上的位置…" : "+ 图上标注"}
              </button>
              {hasVideo && (
                <button className={`tgl ${showVideo ? "is-on" : ""}`} onClick={() => setShowVideo((v) => !v)}>
                  {showVideo ? "回到图层" : "看成片"}
                </button>
              )}
            </div>
          </div>

          <div className="studio__canvas-outer">
            <div
              className={`studio__canvas ${adding ? "is-adding" : ""}`}
              ref={canvasRef}
              style={{ aspectRatio: aspect }}
              onClick={onCanvasClick}
            >
              {showVideo && videoUrl ? (
                <video className="studio__video" src={videoUrl} controls playsInline preload="metadata" />
              ) : visibleLayers.length === 0 && !draft ? (
                <div className="studio__empty">
                  <div className="studio__empty-mark">作画</div>
                  <div>这个 cut 还没有可显示的图层</div>
                  <div className="muted small">先点上方「开始生成」，从构图线稿开始往下搭</div>
                </div>
              ) : (
                visibleLayers.map((e) => (
                  <img
                    key={`${e.id}:${e.file}:${e.rev}`}
                    className={`studio__layer studio__layer--${e.group}`}
                    src={fileUrl(pid, e.file, e.rev)}
                    alt={e.title}
                    style={{ opacity: e.opacity }}
                    draggable={false}
                  />
                ))
              )}
              {!showVideo && onion && primaryRef && (
                <img
                  className="studio__onion"
                  src={fileUrl(pid, primaryRef.file, primaryRef.rev)}
                  alt="线稿叠图"
                  draggable={false}
                />
              )}
              {!showVideo &&
                frameIssues.map((it, idx) => {
                  if (!it.region) return null;
                  const r = it.region;
                  const sel = selectedIssue === it.issue_id;
                  return (
                    <button
                      key={it.issue_id}
                      className={`pin pin--${it.severity.toLowerCase()} ${sel ? "is-sel" : ""} ${fixing === it.issue_id ? "is-busy" : ""}`}
                      style={{ left: `${(r.x + r.w / 2) * 100}%`, top: `${(r.y + r.h / 2) * 100}%` }}
                      onClick={(ev) => {
                        ev.stopPropagation();
                        if (adding) return;
                        selectIssue(it);
                      }}
                      title={`${it.title} · ${it.detail}`}
                    >
                      {idx + 1}
                    </button>
                  );
                })}
              {!showVideo && selIssue?.region && (
                <div
                  className={`pinbox pinbox--${selIssue.severity.toLowerCase()}`}
                  style={{
                    left: `${selIssue.region.x * 100}%`,
                    top: `${selIssue.region.y * 100}%`,
                    width: `${selIssue.region.w * 100}%`,
                    height: `${selIssue.region.h * 100}%`,
                  }}
                />
              )}
              {!showVideo && draft && (
                <>
                  <div
                    className="pinbox pinbox--draft"
                    style={{
                      left: `${draft.x * 100}%`,
                      top: `${draft.y * 100}%`,
                      width: `${draft.w * 100}%`,
                      height: `${draft.h * 100}%`,
                    }}
                  />
                  <span
                    className="pin pin--draft"
                    style={{ left: `${(draft.x + draft.w / 2) * 100}%`, top: `${(draft.y + draft.h / 2) * 100}%` }}
                  >
                    +
                  </span>
                </>
              )}
              {adding && !draft && !showVideo && (
                <div className="studio__addhint">在画面上点一下问题所在的位置</div>
              )}
              {!showVideo && frameIssues.length > 0 && !adding && (
                <div className="studio__issue-count">
                  <i />
                  {frameIssues.length} 个问题钉在这张图上
                </div>
              )}
            </div>
          </div>

          {/* build-up slider */}
          <div className="buildbar">
            <button
              className="iconbtn"
              onClick={() => setPlayingBuild((p) => !p)}
              disabled={totalBuild === 0}
              title={playingBuild ? "暂停搭建演示" : "从线稿开始，一层层搭给你看"}
            >
              {playingBuild ? <IconPause size={14} /> : <IconPlay size={14} />}
            </button>
            <div className="buildbar__track">
              <div className="buildbar__label">
                <span>搭建进度</span>
                <span className="mono">{revealLabel}</span>
              </div>
              <input
                className="range range--build"
                type="range"
                min={0}
                max={totalBuild}
                step={1}
                value={revealIdx}
                disabled={totalBuild === 0}
                onChange={(e) => setRevealTo(Number(e.target.value))}
                aria-label="搭建进度"
              />
              <div className="buildbar__ticks">
                {buildables.map((e, i) => (
                  <button
                    key={e.id}
                    className={`buildbar__tick ${i < revealIdx ? "is-on" : ""} ${i === revealIdx - 1 ? "is-cur" : ""}`}
                    onClick={() => setRevealTo(i + 1)}
                    title={LAYER_STEP_TITLE[e.id] || e.title}
                  >
                    {LAYER_STEP_TITLE[e.id] || e.title}
                  </button>
                ))}
              </div>
            </div>
            <button className="tgl" onClick={() => setRevealTo(totalBuild)} disabled={reveal === null}>
              全部显示
            </button>
          </div>

          {/* frame transport */}
          <div className="transport transport--studio">
            <div className="transport__btns">
              <button className="iconbtn" onClick={() => onFrame(Math.max(0, frame - 1))} title="上一帧" disabled={showVideo}>
                ◀
              </button>
              <button className="iconbtn iconbtn--primary" onClick={onTogglePlay} title={playing ? "暂停" : "逐帧播放"} disabled={showVideo}>
                {playing ? <IconPause size={14} /> : <IconPlay size={14} />}
              </button>
              <button className="iconbtn" onClick={() => onFrame(Math.min(total - 1, frame + 1))} title="下一帧" disabled={showVideo}>
                ▶
              </button>
            </div>
            <input
              className="range transport__range"
              type="range"
              min={0}
              max={Math.max(0, total - 1)}
              step={1}
              value={frame}
              disabled={showVideo}
              onChange={(e) => onFrame(Number(e.target.value))}
              aria-label="逐帧拖动"
            />
            <div className="transport__readout mono">
              <span>
                {String(frame).padStart(3, "0")} / {total}
              </span>
              <span className="transport__tc">{tc(frame, fps)}</span>
            </div>
          </div>
        </div>

        {/* layer stack (top layer first, like a layers panel) */}
        <div className="stackpanel">
          <div className="stackpanel__head">
            <span className="studio__eyebrow">图层栈 · 自上而下</span>
            <span className="muted small">点眼睛可单独开关任意一层</span>
          </div>
          <div className="stacklist">
            {[...stack].reverse().map((e) => {
              const vis = e.exists && visibleOf(e);
              const isSelLayer = selIssue && (e.issue_ids || []).includes(selIssue.issue_id);
              const issueN = (e.issue_ids || []).length;
              return (
                <div
                  key={e.id}
                  className={`stackrow stackrow--${e.group} ${vis ? "is-vis" : ""} ${isSelLayer ? "is-sel" : ""} ${!e.exists ? "is-missing" : ""}`}
                >
                  <button
                    className="stackrow__eye"
                    disabled={!e.exists}
                    onClick={() => toggleLayer(e)}
                    title={vis ? "隐藏这一层" : "显示这一层"}
                  >
                    {vis ? "●" : "○"}
                  </button>
                  <span className={`stackrow__swatch sw--${e.role} sw--${e.group}`} />
                  <span className="stackrow__text">
                    <span className="stackrow__title">
                      {e.group === "result" ? e.title : e.group === "bg" ? e.title : `${e.role === "line" ? "" : ""}${e.title}`}
                      {issueN > 0 && <i className="stackrow__issues">{issueN}</i>}
                    </span>
                    <span className="stackrow__sub">
                      {e.exists ? e.subtitle || e.note : "未生成"}
                      {e.exists && e.source === "code" ? " · 代码" : e.exists ? " · 模型" : ""}
                    </span>
                  </span>
                  {e.group === "cel" && e.role !== "combined" && <span className="stackrow__z mono">z{e.z}</span>}
                  {e.group === "ref" && <span className="stackrow__ref">参照</span>}
                </div>
              );
            })}
          </div>
          {refs.length > 0 && (
            <div className="stackpanel__refs">
              <span className="muted small">参照线稿：</span>
              {refs.map((r) => (
                <button key={r.id} className={`chipbtn ${visibleOf(r) ? "is-on" : ""}`} onClick={() => toggleLayer(r)}>
                  {r.title}
                </button>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* ---------------- right: inspector (issues / mechanism / calibration) ---------------- */}
      <aside className="studio__inspector">
        {/* draft annotation editor */}
        {draft && (
          <section className="insp insp--draft">
            <div className="insp__head">
              <span className="severity severity--" />
              <h4>图上标注</h4>
              <button className="iconbtn iconbtn--ghost" onClick={cancelDraft} title="取消">
                <IconClose size={13} />
              </button>
            </div>
            <p className="insp__hint">
              钉在 {STAGE_CN[draftTarget.stage] || draftTarget.stage}
              {draftTarget.drawing_ref ? ` · ${draftTarget.drawing_ref}` : ""} 的
              <span className="mono"> x {draft.x.toFixed(2)}–{(draft.x + draft.w).toFixed(2)}、y {draft.y.toFixed(2)}–{(draft.y + draft.h).toFixed(2)}</span>
            </p>
            <input
              className="input"
              placeholder="问题标题，如：右手偏小"
              value={draftTitle}
              maxLength={40}
              onChange={(e) => setDraftTitle(e.target.value)}
            />
            <textarea
              className="textarea"
              rows={2}
              placeholder="对 AI 的具体说明，如：把右手放大到与左手对称，其余不变"
              value={draftDetail}
              maxLength={400}
              onChange={(e) => setDraftDetail(e.target.value)}
            />
            <div className="insp__row">
              {(["S1", "S2", "S3"] as const).map((s) => (
                <button key={s} className={`sevpick sevpick--${s.toLowerCase()} ${draftSeverity === s ? "is-on" : ""}`} onClick={() => setDraftSeverity(s)}>
                  {s}
                </button>
              ))}
              <span className="muted small">S1 必改 · S2 应修 · S3 小瑕</span>
            </div>
            <div className="insp__actions">
              <button className="btn btn--primary btn--sm" disabled={draftBusy} onClick={() => submitDraft(true)}>
                {draftBusy ? <Spinner size={12} /> : "标注并让 AI 修"}
              </button>
              <button className="btn btn--line btn--sm" disabled={draftBusy} onClick={() => submitDraft(false)}>
                仅保存标注
              </button>
            </div>
          </section>
        )}

        {/* selected issue detail */}
        {selIssue && !draft && (
          <section className={`insp insp--issue is-${selIssue.severity.toLowerCase()} is-${selIssue.status}`}>
            <div className="insp__head">
              <span className={`severity severity--${selIssue.severity.toLowerCase()}`}>{selIssue.severity}</span>
              <h4>{selIssue.title}</h4>
              <button className="iconbtn iconbtn--ghost" onClick={() => setSelectedIssue(null)} title="关闭">
                <IconClose size={13} />
              </button>
            </div>
            <p className="insp__detail">{selIssue.detail}</p>
            <dl className="insp__meta">
              <div>
                <dt>位置</dt>
                <dd>
                  {STAGE_CN[selIssue.stage] || selIssue.stage}
                  {selIssue.drawing_ref ? ` · ${selIssue.drawing_ref}` : ""}
                  {selIssue.region
                    ? ` · x ${selIssue.region.x.toFixed(2)}–${(selIssue.region.x + selIssue.region.w).toFixed(2)}，y ${selIssue.region.y.toFixed(2)}–${(selIssue.region.y + selIssue.region.h).toFixed(2)}`
                    : " · 整张"}
                </dd>
              </div>
              <div>
                <dt>发现</dt>
                <dd>{SOURCE_CN[selIssue.source] || selIssue.source}</dd>
              </div>
              {selIssue.fix_note && (
                <div>
                  <dt>处理</dt>
                  <dd>{selIssue.fix_note}</dd>
                </div>
              )}
            </dl>
            {selIssue.status === "open" && (
              <div className="insp__actions">
                {selIssue.fix_kind !== "none" ? (
                  <button className="btn btn--primary btn--sm" disabled={!!fixing} onClick={() => doFix(selIssue)}>
                    {fixing === selIssue.issue_id ? <Spinner size={12} /> : <IconCheck size={13} />}
                    {fixing === selIssue.issue_id ? "修复中…" : `${FIX_CN[selIssue.fix_kind] || "一键修复"}${selIssue.fix_kind === "retouch" ? `（${provider === "mock" ? "离线占位" : "真实模型"}）` : ""}`}
                  </button>
                ) : (
                  <span className="insp__nofix">这个问题没有自动修复动作，可手动处理后忽略</span>
                )}
                <button className="btn btn--line btn--sm" disabled={!!fixing} onClick={() => doDismiss(selIssue)}>
                  忽略
                </button>
              </div>
            )}
            {selIssue.status === "fixed" && <div className="insp__done">已修复 · {selIssue.fix_note || "已处理"}</div>}
          </section>
        )}

        {/* issue list */}
        <section className="insp insp--list">
          <div className="insp__head insp__head--plain">
            <h4>自检结果</h4>
            <span className={`countpill ${openIssues.length ? "is-warn" : "is-ok"}`}>
              {openIssues.length ? `${openIssues.length} 个待修` : "全部通过"}
            </span>
          </div>
          <div className="insp__actions insp__actions--tight">
            <button className="btn btn--line btn--sm" disabled={scanning} onClick={doScan} title="重新跑一遍代码自检（漏涂 / 溢色 / 色指定 / 叠层一致 / 闪烁）">
              {scanning ? <Spinner size={12} /> : <IconRefresh size={13} />} 重新自检
            </button>
            {openIssues.length > 0 && (
              <button className="btn btn--primary btn--sm" disabled={fixingAll || !!fixing} onClick={doFixAll}>
                {fixingAll ? <Spinner size={12} /> : null} 一键修复全部
              </button>
            )}
          </div>
          {openIssues.length === 0 ? (
            <div className="insp__empty">
              <span className="okdot" /> 这一话的这张图没有被自检发现问题。
              <div className="muted small">你仍然可以点「+ 图上标注」把自己的意见钉在图上让 AI 改。</div>
            </div>
          ) : (
            <ul className="issuelist">
              {openIssues.map((it) => {
                const onFrame = appliesToFrame(it, build);
                const sel = selectedIssue === it.issue_id;
                return (
                  <li key={it.issue_id}>
                    <button className={`issuecard is-${it.severity.toLowerCase()} ${sel ? "is-sel" : ""}`} onClick={() => selectIssue(it)}>
                      <span className={`severity severity--${it.severity.toLowerCase()}`}>{it.severity}</span>
                      <span className="issuecard__body">
                        <span className="issuecard__title">{it.title}</span>
                        <span className="issuecard__meta">
                          {STAGE_CN[it.stage] || it.stage}
                          {it.drawing_ref ? ` · ${it.drawing_ref}` : ""} · {SOURCE_CN[it.source] || it.source}
                          {!onFrame && it.stage === "finish" ? " · 其他画号" : ""}
                        </span>
                      </span>
                      {it.fix_kind !== "none" && <span className="issuecard__fix">{FIX_CN[it.fix_kind]}</span>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          {resolvedIssues.length > 0 && (
            <div className="resolved">
              <button className="resolved__toggle" onClick={() => setShowResolved((v) => !v)}>
                {showResolved ? "收起" : "查看"}已处理记录（{resolvedIssues.length}）
              </button>
              {showResolved && (
                <ul className="issuelist issuelist--resolved">
                  {resolvedIssues.map((it) => (
                    <li key={it.issue_id}>
                      <button className={`issuecard is-done ${selectedIssue === it.issue_id ? "is-sel" : ""}`} onClick={() => setSelectedIssue(it.issue_id)}>
                        <span className="issuecard__ok">{it.status === "fixed" ? "✓" : it.status === "dismissed" ? "—" : "↻"}</span>
                        <span className="issuecard__body">
                          <span className="issuecard__title">{it.title}</span>
                          <span className="issuecard__meta">
                            {it.status === "fixed" ? "已修复" : it.status === "dismissed" ? "已忽略" : "已过期"} · {it.fix_note || (STAGE_CN[it.stage] || it.stage)}
                          </span>
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {/* calibration strip */}
          {book?.calibration && (
            <div className="calib">
              <div className="calib__row">
                <span>自检校准</span>
                <span className="mono">
                  {book.calibration.total > 0
                    ? `人工打回 ${book.calibration.counts.agree_reject + book.calibration.counts.ai_pass_human_reject} 次 · 打回时自检漏检率 ${
                        book.calibration.missed_detection_rate === null ? "—" : `${Math.round(book.calibration.missed_detection_rate * 100)}%`
                      }`
                    : "还没有人工审稿记录"}
                </span>
              </div>
              <div className="calib__note">
                每次你通过 / 打回关口，系统都会把「当时的自检状态」和你的结论对照记录，用来校准自检（人审始终是终审）。
              </div>
            </div>
          )}
        </section>

        {/* mechanism card */}
        {selStep && (
          <section className="insp insp--mech">
            <div className="insp__head insp__head--plain">
              <h4>
                <span className="mono insp__stepno">{selStep.step_no}</span> {selStep.title}
              </h4>
              <span className={`statusdot tone-${statusTone(selStep.status)}`}>{STATUS_CN[selStep.status] || selStep.status}</span>
            </div>
            <p className="mech__sub">{selStep.subtitle}</p>
            <div className="mech__by">
              <span>谁来做</span>
              <b>{selStep.by}</b>
            </div>
            <div className="mech__grid">
              <div className="mech__block">
                <div className="mech__k">输入</div>
                <ul>
                  {selStep.inputs.map((x, i) => (
                    <li key={i}>{x}</li>
                  ))}
                </ul>
              </div>
              <div className="mech__block">
                <div className="mech__k">搭建动作</div>
                <p>{selStep.operation}</p>
              </div>
              <div className="mech__block">
                <div className="mech__k">产出</div>
                <p className="mono mech__out">{selStep.output}</p>
              </div>
              <div className="mech__block">
                <div className="mech__k">自检项</div>
                <div className="mech__checks">
                  {selStep.checks.map((c, i) => (
                    <span key={i} className="checkpill">
                      <i /> {c}
                    </span>
                  ))}
                </div>
              </div>
              <div className="mech__block">
                <div className="mech__k">不过怎么办</div>
                <p>{selStep.fallback}</p>
              </div>
            </div>
            {selStep.id === "composite" && (selStep.passes || []).length > 0 && (
              <div className="passes">
                <div className="mech__k">逐帧合成步骤（每一帧都按这个顺序）</div>
                <ol>
                  {(selStep.passes || []).map((p) => (
                    <li key={p.order}>
                      <span className="passes__no mono">{p.order}</span>
                      <span className="passes__body">
                        <b>{p.title}</b>
                        <span>{p.detail}</span>
                      </span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {selStep.id === "composite" && (selStep.passes || []).length === 0 && (
              <p className="muted small">合成尚未运行；跑完合成后这里会列出每一帧的叠加顺序。</p>
            )}
          </section>
        )}
      </aside>
    </div>
  );
}
