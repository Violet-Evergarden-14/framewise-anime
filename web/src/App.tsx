import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { AssistantPanel, type AssistantSeed } from "./components/AssistantPanel";
import { FlowView } from "./components/FlowView";
import { IconArrow, IconChat, IconKey, IconMoon, IconPlus, IconSun } from "./components/Icons";
import { LogsView } from "./components/LogsView";
import { Modal } from "./components/Modal";
import { NewProjectDialog } from "./components/NewProjectDialog";
import { ProviderDialog } from "./components/ProviderDialog";
import { ReviewDialog, type Reviewer } from "./components/ReviewDialog";
import { Field, Spinner } from "./components/ui";
import { WorkOrderNav, WorkView } from "./components/WorkView";
import { GATE_BY_KEY, KIND_LABEL, TIER_LABEL } from "./pipeline";
import type {
  ChatContext,
  GatesMeta,
  Job,
  Overview,
  ProjectSummary,
  ProviderInfo,
  ReviewRecord,
  ReviewTarget,
} from "./types";
import {
  STEP_BY_ID,
  WORK_STEPS,
  currentStepId,
  stepCounts,
  stepForPreprodTab,
  type StepId,
} from "./workorder";

type View = "work" | "flow" | "logs";
type Theme = "light" | "dark";
type ToastKind = "ok" | "err" | "info";
interface Toast {
  id: number;
  msg: string;
  kind: ToastKind;
}
interface CutCtxState {
  cutId: string | null;
  stage: string;
  drawingRef: string;
  frame: number;
}

const STEP_IDS: string[] = WORK_STEPS.map((s) => s.id);
const STAGE_CN: Record<string, string> = {
  layout: "Layout",
  genga: "原画 · 律表",
  background: "背景",
  douga: "动画中割",
  finish: "上色",
  composite: "成片合成",
  character_sheet: "设定图",
};

function loadReviewer(): Reviewer {
  try {
    const raw = localStorage.getItem("sakuga-reviewer");
    if (raw) {
      const j = JSON.parse(raw);
      return { name: String(j.name || ""), role: String(j.role || "") };
    }
  } catch {
    /* ignore */
  }
  return { name: "", role: "" };
}

function resolveInitialTheme(): Theme {
  try {
    const t = localStorage.getItem("sakuga-theme");
    if (t === "light" || t === "dark") return t;
    return "dark"; // 默认夜间工作室（深色），浅色纸面可手动切换
  } catch {
    return "light";
  }
}

interface InitialParams {
  view: View;
  step: StepId | null;
  cut: string | null;
  node: string | null;
  theme: Theme | null;
  pid: string | null;
  dialog: string | null;
  gate: string | null;
  mode: string | null;
  edit: string | null;
  assistant: boolean;
}

function readInitialParams(): InitialParams {
  let q = new URLSearchParams();
  try {
    q = new URLSearchParams(window.location.search);
  } catch {
    /* ignore */
  }
  const rawView = (q.get("view") || "").toLowerCase();
  const rawTab = q.get("tab") || "";
  let view: View = "work";
  let step: StepId | null = null;
  if (rawView === "flow") view = "flow";
  else if (rawView === "logs") view = "logs";
  else if (rawView === "cuts") {
    view = "work";
    step = "cuts";
  } else if (rawView === "preprod") {
    view = "work";
    step = stepForPreprodTab(rawTab);
  }
  const qs = q.get("step");
  if (qs && STEP_IDS.includes(qs)) {
    step = qs as StepId;
    if (rawView !== "flow" && rawView !== "logs") view = "work";
  }
  const edit = q.get("edit");
  if (edit) {
    // ?edit=C001 opens the storyboard editor for that cut (Gate A edit window)
    step = "storyboard";
    if (rawView !== "flow" && rawView !== "logs") view = "work";
  }
  const th = q.get("theme");
  return {
    view,
    step,
    cut: q.get("cut"),
    node: q.get("node"),
    theme: th === "dark" ? "dark" : th === "light" ? "light" : null,
    pid: q.get("pid"),
    dialog: q.get("dialog"),
    gate: q.get("gate"),
    mode: q.get("mode"),
    edit,
    assistant: q.get("assistant") === "1",
  };
}

function writeParams(p: { view: View; step: StepId | null; cut: string | null; pid?: string | null }) {
  try {
    const q = new URLSearchParams();
    if (p.pid) q.set("pid", p.pid);
    if (p.view === "work") {
      if (p.step) q.set("step", p.step);
    } else {
      q.set("view", p.view);
    }
    if (p.cut) q.set("cut", p.cut);
    const qs = q.toString();
    window.history.replaceState(null, "", window.location.pathname + (qs ? `?${qs}` : ""));
  } catch {
    /* ignore */
  }
}

export default function App() {
  const initial = useRef<InitialParams>(readInitialParams()).current;
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [pid, setPid] = useState("");
  const pidRef = useRef("");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [gatesMeta, setGatesMeta] = useState<GatesMeta | null>(null);
  const [booted, setBooted] = useState(false);
  const [loadErr, setLoadErr] = useState("");

  const [view, setViewState] = useState<View>(initial.view);
  const [stepState, setStepState] = useState<StepId | null>(initial.step);
  // ?edit=C001 → one-shot storyboard-editor deep link (consumed after the storyboard step renders)
  const [editTarget, setEditTarget] = useState<string | null>(initial.edit);
  const [selectedCut, setSelectedCutState] = useState<string | null>(initial.cut);
  const [cutCtx, setCutCtx] = useState<CutCtxState>({ cutId: null, stage: "", drawingRef: "", frame: 0 });
  const [dataRev, setDataRev] = useState(0);

  const [theme, setTheme] = useState<Theme>(() => initial.theme || resolveInitialTheme());
  const dialogApplied = useRef(false);
  const [provider, setProvider] = useState<string>(() => {
    try {
      return localStorage.getItem("sakuga-provider") || "mock";
    } catch {
      return "mock";
    }
  });
  const [reviewer, setReviewer] = useState<Reviewer>(loadReviewer);
  const [reviewerOpen, setReviewerOpen] = useState(false);
  const [newOpen, setNewOpen] = useState(false);
  const [reviewTarget, setReviewTarget] = useState<ReviewTarget | null>(null);
  // model provider settings（「API 接入」）
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [settingsFile, setSettingsFile] = useState("");
  const [providerDialogOpen, setProviderDialogOpen] = useState(false);

  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  // a quick "approve" request is in flight (prevents double submits / project switching)
  const [acting, setActing] = useState(false);
  const actingRef = useRef(false);
  const [job, setJob] = useState<Job | null>(null);
  const timer = useRef<number | null>(null);

  const [assistantOpen, setAssistantOpen] = useState<boolean>(() => {
    if (initial.assistant) return true;
    try {
      return localStorage.getItem("sakuga-assistant-open") === "1";
    } catch {
      return false;
    }
  });
  const [assistantSeed, setAssistantSeed] = useState<AssistantSeed | null>(null);

  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastId = useRef(0);
  const pushToast = useCallback((msg: string, kind: ToastKind = "info") => {
    const id = ++toastId.current;
    setToasts((ts) => [...ts.slice(-3), { id, msg, kind }]);
    window.setTimeout(() => {
      setToasts((ts) => ts.filter((t) => t.id !== id));
    }, kind === "err" ? 6000 : 3800);
  }, []);

  // ---------------------------------------------------------------- theme
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  // deep-link prefs (?theme=dark&assistant=1) should stick for the next visit too
  useEffect(() => {
    try {
      if (initial.theme) localStorage.setItem("sakuga-theme", initial.theme);
      if (initial.assistant) localStorage.setItem("sakuga-assistant-open", "1");
    } catch {
      /* ignore */
    }
  }, [initial]);

  useEffect(() => {
    document.title = overview ? `${overview.title} · 逐格 FRAMEWISE` : "逐格 FRAMEWISE";
  }, [overview]);

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    try {
      localStorage.setItem("sakuga-theme", next);
    } catch {
      /* ignore */
    }
  };

  const saveReviewer = (r: Reviewer) => {
    setReviewer(r);
    try {
      localStorage.setItem("sakuga-reviewer", JSON.stringify(r));
    } catch {
      /* ignore */
    }
  };

  const changeProvider = (p: string) => {
    setProvider(p);
    try {
      localStorage.setItem("sakuga-provider", p);
    } catch {
      /* ignore */
    }
  };

  const setAssistant = (open: boolean) => {
    setAssistantOpen(open);
    try {
      localStorage.setItem("sakuga-assistant-open", open ? "1" : "0");
    } catch {
      /* ignore */
    }
  };

  // ---------------------------------------------------------------- data
  const refresh = useCallback(async (target?: string): Promise<Overview | null> => {
    const t = target || pidRef.current;
    try {
      const list = await api.projects();
      setProjects(list.projects);
    } catch {
      /* non-fatal */
    }
    if (!t) return null;
    try {
      const ov = await api.overview(t);
      if (pidRef.current === t) {
        setOverview(ov);
        setLoadErr("");
      }
      return ov;
    } catch (e) {
      if (pidRef.current === t) {
        setOverview(null);
        setLoadErr(e instanceof ApiError ? e.message : String(e));
      }
      return null;
    }
  }, []);

  const refreshProviders = useCallback(async () => {
    try {
      const r = await api.providers();
      setProviders(r.providers || []);
      if (r.settings_file) setSettingsFile(r.settings_file);
    } catch {
      /* non-fatal: the 「API 接入」 dialog fetches the state itself when opened */
    }
  }, []);

  const onProviderSaved = (info: ProviderInfo, activate: boolean, file?: string) => {
    setProviders((list) => [...list.filter((p) => p.name !== info.name), info]);
    if (file) setSettingsFile(file);
    if (activate && info.configured) {
      changeProvider(info.name);
      pushToast(`已保存 API 接入设置，Provider 已切到 ${info.name}`, "ok");
    } else if (info.configured) {
      pushToast("已保存 API 接入设置", "ok");
    } else {
      pushToast("已保存；但还没有可用的 API Key，openai 暂时无法调用", "info");
    }
    setProviderDialogOpen(false);
    refreshProviders();
  };

  useEffect(() => {
    (async () => {
      try {
        const [meta, list] = await Promise.all([api.gatesMeta(), api.projects()]);
        refreshProviders();
        setGatesMeta(meta);
        setProjects(list.projects);
        let saved = "";
        try {
          saved = localStorage.getItem("sakuga-pid") || "";
        } catch {
          /* ignore */
        }
        const wanted = initial.pid || saved;
        const pick =
          list.projects.find((p) => p.id === wanted)?.id ||
          list.projects.find((p) => p.id === "demo-short")?.id ||
          list.projects[0]?.id ||
          "";
        if (pick) {
          pidRef.current = pick;
          setPid(pick);
        }
      } catch (e) {
        setLoadErr(e instanceof ApiError ? e.message : String(e));
      } finally {
        setBooted(true);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // project change → load overview
  useEffect(() => {
    if (!pid) return;
    pidRef.current = pid;
    try {
      localStorage.setItem("sakuga-pid", pid);
    } catch {
      /* ignore */
    }
    setOverview(null);
    setLoadErr("");
    setCutCtx({ cutId: null, stage: "", drawingRef: "", frame: 0 });
    refresh(pid);
  }, [pid, refresh]);

  // deep-link dialog (?dialog=review&gate=…&cut=… | ?dialog=new | ?dialog=provider)
  useEffect(() => {
    if (!booted || dialogApplied.current) return;
    if (initial.dialog === "new") {
      // 新建作品 does not need an existing overview
      dialogApplied.current = true;
      setNewOpen(true);
      return;
    }
    if (initial.dialog === "provider") {
      // 「API 接入」 dialog: also works without a project
      dialogApplied.current = true;
      setProviderDialogOpen(true);
      return;
    }
    if (initial.dialog === "review") {
      if (!overview) return; // wait for the project to load
      dialogApplied.current = true;
      const gate = initial.gate || "";
      if (!GATE_BY_KEY[gate]) return;
      const isCutGate = gate === "layout" || gate === "genga" || gate === "cut";
      if (isCutGate && !initial.cut) return; // a cut-level review needs a cut id
      setReviewTarget({
        gate,
        cutId: isCutGate ? initial.cut : null,
        mode: initial.mode === "reopen" ? "reopen" : "review",
      });
    }
  }, [overview, initial, booted]);

  useEffect(() => {
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, []);

  // ---------------------------------------------------------------- navigation
  const effStep: StepId = stepState ?? (overview ? currentStepId(overview) : "source");

  // ?edit=C001 is one-shot: cleared when the editor opens (onEditConsumed) or when leaving the storyboard step,
  // so revisiting the step later doesn't pop the editor open again.
  useEffect(() => {
    if (editTarget && (view !== "work" || effStep !== "storyboard")) setEditTarget(null);
  }, [editTarget, view, effStep]);

  const gotoView = (v: View) => {
    setViewState(v);
    writeParams({ view: v, step: effStep, cut: selectedCut, pid: pidRef.current });
  };
  const gotoStep = (s: StepId) => {
    setStepState(s);
    setViewState("work");
    writeParams({ view: "work", step: s, cut: selectedCut, pid: pidRef.current });
  };
  const selectCut = (cid: string) => {
    setSelectedCutState(cid);
    writeParams({ view: "work", step: effStep, cut: cid, pid: pidRef.current });
  };

  const switchProject = (next: string) => {
    if (!next || next === pid) return;
    if (busyRef.current || actingRef.current) {
      pushToast("正在生成或签章中，请等这次完成后再切换项目", "info");
      return;
    }
    setSelectedCutState(null);
    setStepState(null);
    setReviewTarget(null);
    setAssistantSeed(null);
    setCutCtx({ cutId: null, stage: "", drawingRef: "", frame: 0 });
    pidRef.current = next;
    setPid(next);
    writeParams({ view, step: null, cut: null, pid: next });
  };

  const handleProjectCreated = (p: ProjectSummary) => {
    setNewOpen(false);
    setProjects((list) => [p, ...list.filter((x) => x.id !== p.id)]);
    setSelectedCutState(null);
    setStepState(null);
    setReviewTarget(null);
    setAssistantSeed(null);
    setCutCtx({ cutId: null, stage: "", drawingRef: "", frame: 0 });
    setViewState("work");
    pidRef.current = p.id;
    setPid(p.id);
    writeParams({ view: "work", step: null, cut: null, pid: p.id });
    pushToast(`已创建项目 ${p.id} — 先上传原作素材，再生成原作解读`, "ok");
  };

  // ---------------------------------------------------------------- run jobs
  const runJob = async (
    opts?: { auto?: boolean; silent?: boolean },
  ): Promise<{ ok: boolean; overview?: Overview | null; result?: any; error?: string }> => {
    const target = pidRef.current;
    if (!target) return { ok: false, error: "没有项目" };
    if (busyRef.current) {
      pushToast("正在生成中，请稍候…", "info");
      return { ok: false, error: "busy" };
    }
    const auto = !!opts?.auto;
    if (auto && provider !== "mock") {
      pushToast("「自动演示」仅在 mock provider 下可用", "err");
      return { ok: false, error: "provider" };
    }
    busyRef.current = true;
    setBusy(true);
    try {
      const j = await api.run(target, {
        provider,
        auto_approve: auto,
        reviewer: reviewer.name || "web-director",
      });
      setJob(j);
      return await new Promise((resolve) => {
        const poll = async () => {
          try {
            const cur = await api.job(j.id);
            if (target === pidRef.current) setJob(cur);
            if (cur.status === "done" || cur.status === "error") {
              busyRef.current = false;
              setBusy(false);
              setJob(null);
              const ov = await refresh(target);
              if (cur.status === "done") {
                const r = cur.result || {};
                if (!opts?.silent) {
                  pushToast(
                    auto
                      ? `自动演示完成：执行 ${r.steps_this_run ?? 0} 步 · ${r.complete ? "全片完成" : r.next || "—"}`
                      : `生成完成：执行 ${r.steps_this_run ?? 0} 步 · ${r.next || "—"}`,
                    "ok",
                  );
                }
                resolve({ ok: true, overview: ov, result: r });
              } else {
                pushToast(`生成出错：${cur.error || "unknown"}`, "err");
                resolve({ ok: false, overview: ov, error: cur.error || "error" });
              }
              return;
            }
            timer.current = window.setTimeout(poll, 420);
          } catch (e) {
            busyRef.current = false;
            setBusy(false);
            setJob(null);
            const msg = e instanceof Error ? e.message : String(e);
            pushToast(`无法获取任务状态：${msg}`, "err");
            resolve({ ok: false, error: msg });
          }
        };
        timer.current = window.setTimeout(poll, 240);
      });
    } catch (e) {
      busyRef.current = false;
      setBusy(false);
      const msg = e instanceof ApiError ? e.message : String(e);
      pushToast(msg, "err");
      return { ok: false, error: msg };
    }
  };

  // ---------------------------------------------------------------- reviews
  const quickApprove = async (gate: string, cutId: string | null, advance: boolean) => {
    const target = pidRef.current;
    if (!target || busyRef.current || actingRef.current) return;
    const info = GATE_BY_KEY[gate];
    const label = `${info?.code || gate} ${info?.title || ""}`.trim();
    const extra = cutId ? ` · ${cutId}` : "";
    actingRef.current = true;
    setActing(true);
    try {
      await api.review(target, {
        gate,
        cut_id: cutId || null,
        decision: "approve",
        reviewer: reviewer.name || "web-director",
        role: reviewer.role || "",
        notes: "",
      });
      setDataRev((r) => r + 1);
      if (pidRef.current !== target) return; // project was switched while signing
      if (advance) {
        const res = await runJob({ silent: true });
        const ov = res.overview || (await refresh(target));
        if (ov && target === pidRef.current) {
          setOverview(ov);
          setDataRev((r) => r + 1);
          const next = currentStepId(ov);
          if (res.ok) {
            setViewState("work");
            setStepState(next);
            writeParams({ view: "work", step: next, cut: selectedCut, pid: target });
            if (cutId && cutCtx.cutId !== cutId) selectCut(cutId);
            pushToast(
              `已通过「${label}${extra}」，已继续下一步${ov.complete ? " · 全片完成" : ""}`,
              "ok",
            );
          } else {
            pushToast(`已通过「${label}${extra}」，但继续下一步时出错`, "err");
          }
        }
      } else {
        await refresh(target);
        pushToast(`已通过：${label}${extra}`, "ok");
      }
    } catch (e) {
      pushToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      actingRef.current = false;
      setActing(false);
    }
  };

  const handleReviewDone = (rec: ReviewRecord) => {
    setReviewTarget(null);
    const gate = GATE_BY_KEY[rec.gate];
    const label = `${gate?.code || rec.gate} ${gate?.title || ""}`.trim();
    const target = rec.target_type === "cut" ? ` · ${rec.target_id}` : "";
    pushToast(
      rec.decision === "approve"
        ? `已签章通过：${label}${target}`
        : `已打回：${label}${target}${rec.target_stage ? ` → ${rec.target_stage}` : ""}`,
      rec.decision === "approve" ? "ok" : "info",
    );
    setDataRev((r) => r + 1);
    refresh();
  };

  // ---------------------------------------------------------------- assistant
  const openAssistant = (prefill = "") => {
    setAssistant(true);
    if (prefill) setAssistantSeed({ text: prefill, nonce: Date.now() });
  };
  const onCutContext = useCallback((c: { cutId: string | null; stage: string; drawingRef: string; frame: number }) => {
    setCutCtx((prev) =>
      prev.cutId === c.cutId && prev.stage === c.stage && prev.drawingRef === c.drawingRef && prev.frame === c.frame
        ? prev
        : c,
    );
  }, []);
  const onAssistantApplied = () => {
    refresh();
    setDataRev((r) => r + 1);
  };

  const chatContext: ChatContext = useMemo(() => {
    if (effStep === "cuts") {
      return {
        step: "cuts",
        cut_id: cutCtx.cutId || selectedCut || undefined,
        stage: cutCtx.stage || undefined,
        drawing_ref: cutCtx.drawingRef || undefined,
        frame: cutCtx.frame,
      };
    }
    return { step: effStep };
  }, [effStep, cutCtx, selectedCut]);

  const chatLabel = overview
    ? effStep === "cuts"
      ? `作画 · ${cutCtx.cutId || selectedCut || "—"}${cutCtx.stage ? " · " + (STAGE_CN[cutCtx.stage] || cutCtx.stage) : ""}${
          cutCtx.drawingRef ? " " + cutCtx.drawingRef : ""
        }${cutCtx.frame ? ` · f${cutCtx.frame}` : ""}`
      : `第 ${STEP_BY_ID[effStep].no} 步 · ${STEP_BY_ID[effStep].title}`
    : "当前项目";

  const openCut = (cutId: string) => {
    setSelectedCutState(cutId);
    setStepState("cuts");
    setViewState("work");
    writeParams({ view: "work", step: "cuts", cut: cutId, pid: pidRef.current });
  };

  // ---------------------------------------------------------------- derived
  const ep = overview?.state.episode;
  const counts = ep ? stepCounts(ep) : { total: 0, approved: 0, awaiting: 0, changes: 0 };
  const valFailed = overview?.validation?.failed || 0;
  const fmt = overview?.format;
  const openaiInfo = providers.find((p) => p.name === "openai") || null;
  const openaiReady = !!openaiInfo?.configured;

  if (!booted) {
    return (
      <div className="boot">
        <div className="boot__seal">格</div>
        <div className="boot__name">逐格 FRAMEWISE</div>
        <Spinner size={16} />
      </div>
    );
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="topbar__brand">
          <span className="seal seal--brand" aria-hidden="true">
            格
          </span>
          <div className="brandtext">
            <div className="brandtext__name">
              逐格 <span className="brandtext__jp">FRAMEWISE</span>
            </div>
            <div className="brandtext__sub">AI 动漫制作框架 · 从线稿往上搭的工作台</div>
          </div>
        </div>

        <div className="topbar__proj">
          <div className="projsel">
            <select
              className="projsel__select"
              value={pid}
              onChange={(e) => switchProject(e.target.value)}
              aria-label="切换项目"
            >
              {projects.length === 0 && <option value="">（暂无项目）</option>}
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title} · {p.id}
                  {p.complete ? " ✓" : p.pending_count ? ` · 待审 ${p.pending_count}` : ""}
                </option>
              ))}
            </select>
          </div>
          <button className="btn btn--ghost btn--sm" onClick={() => setNewOpen(true)} title="新建作品">
            <IconPlus size={13} /> 新建
          </button>
          {overview && fmt && (
            <div
              className="specline"
              title={`${KIND_LABEL[overview.kind] || overview.kind} · ${TIER_LABEL[fmt.animation_tier] || fmt.animation_tier}`}
            >
              <span>{KIND_LABEL[overview.kind] || overview.kind}</span>
              <span className="mono">
                {fmt.width}×{fmt.height}
              </span>
              <span className="mono">{fmt.fps}fps</span>
              <span className="mono">{fmt.target_runtime_sec}s</span>
              <span>{TIER_LABEL[fmt.animation_tier] || fmt.animation_tier}</span>
            </div>
          )}
        </div>

        <div className="topbar__actions">
          <div className="prov-ctl">
            <label
              className="topbar__sel"
              title="引擎 Provider：mock 为离线确定性占位 + 离线规则助手；openai 为真实模型（点右侧钥匙图标「API 接入」填 Key）"
            >
              <span className="topbar__sel-label">Provider</span>
              <select
                className="select select--sm"
                value={provider}
                disabled={busy}
                onChange={(e) => {
                  const next = e.target.value;
                  if (next === "openai" && !openaiReady) {
                    // not configured yet → guide the user through 「API 接入」; keep the current provider until saved
                    setProviderDialogOpen(true);
                    pushToast("openai 还没有配置 API Key —— 先在这里填好，保存后会自动切换", "info");
                    return;
                  }
                  changeProvider(next);
                }}
              >
                <option value="mock">mock · 离线</option>
                <option value="openai">
                  openai · 实模{openaiInfo ? (openaiInfo.configured ? " ✓" : " · 未配置 Key") : ""}
                </option>
              </select>
            </label>
            <button
              type="button"
              className={`prov-keybtn ${openaiReady ? "is-ok" : ""} ${
                provider !== "mock" && openaiInfo && !openaiReady ? "is-warn" : ""
              }`}
              onClick={() => setProviderDialogOpen(true)}
              title={
                openaiReady
                  ? `API 接入：openai 已配置（${openaiInfo?.api_key_masked || ""}）—— 点此修改 Key / Base URL / 模型名`
                  : "API 接入：在这里填写 openai 的 API Key / Base URL / 模型名（也可用环境变量 OPENAI_API_KEY）"
              }
              aria-label="API 接入"
            >
              <IconKey size={14} />
              <i className="prov-keybtn__dot" />
            </button>
          </div>
          <button
            className="reviewer-btn"
            onClick={() => setReviewerOpen(true)}
            title="评审人署名（写入 reviews.jsonl）"
          >
            <span className="reviewer-btn__avatar">{(reviewer.name || "评").slice(0, 1)}</span>
            <span className="reviewer-btn__text">
              <span className="reviewer-btn__name">{reviewer.name || "设置评审人"}</span>
              <span className="reviewer-btn__role">{reviewer.role || "导演 / 作画监督 / 演出"}</span>
            </span>
          </button>
          <button
            className={`btn btn--line btn--sm ai-toggle ${assistantOpen ? "is-on" : ""}`}
            onClick={() => setAssistant(!assistantOpen)}
            title="AI 助手（对话端口）：修图、改分镜 / 设定、上网搜索"
          >
            <IconChat size={15} /> AI 助手
          </button>
          <button
            className="btn btn--ghost btn--icon theme-btn"
            onClick={toggleTheme}
            title={theme === "dark" ? "切换到浅色（纸面）" : "切换到深色（夜间工作室）"}
            aria-label="切换主题"
          >
            {theme === "dark" ? <IconSun size={16} /> : <IconMoon size={16} />}
          </button>
          <button
            className="btn btn--ghost btn--sm auto-demo-btn"
            disabled={busy || !overview || provider !== "mock"}
            title="自动演示：自动模拟评审，一路生成到全片完成（仅 mock）"
            onClick={() => {
              if (window.confirm("自动演示会自动模拟通过所有审核点，一路生成到全片完成（记录会标为自动模拟）。确定继续？")) {
                runJob({ auto: true });
              }
            }}
          >
            自动演示
          </button>
          <button
            className="btn btn--line topbar__run"
            disabled={busy || acting || !overview || overview.complete}
            onClick={() => runJob()}
            title={
              overview?.complete
                ? "全片已完成并锁定"
                : "不用一步步点：直接生成所有能生成的工序，直到下一个要审的地方"
            }
          >
            {busy ? <Spinner size={14} /> : <IconArrow size={14} />}
            {busy ? "生成中…" : "继续生成"}
          </button>
        </div>
      </header>

      {busy && (
        <div className="jobbar">
          <Spinner size={13} />
          <span>
            AI 正在生成 · {pid}
            {job?.status === "queued" ? " · 排队中" : " · 正在按工作顺序往下做"}
          </span>
          <span className="jobbar__hint">做完会自动停到下一个要审的地方；期间该项目其他写操作会稍等。</span>
        </div>
      )}

      <div className="shell">
        <aside className="shell__side">
          <WorkOrderNav
            overview={overview}
            step={effStep}
            view={view}
            valFailed={valFailed}
            onSelectStep={gotoStep}
            onView={gotoView}
          />
        </aside>
        <main className="shell__main">
          {loadErr && !overview && (
            <div className="notice notice--bad" style={{ margin: 24 }}>
              无法打开项目 {pid}：{loadErr}
              <button className="btn btn--line btn--sm" style={{ marginLeft: 10 }} onClick={() => refresh(pid)}>
                重试
              </button>
            </div>
          )}
          {!pid && !loadErr && (
            <div className="welcome">
              <div className="welcome__seal">格</div>
              <h1>逐格 FRAMEWISE</h1>
              <p>还没有项目。新建一个作品，按工作顺序从「读原作」开始，一步步做到「编辑 · 终审」。</p>
              <button className="btn btn--primary" onClick={() => setNewOpen(true)}>
                <IconPlus size={14} /> 新建作品
              </button>
              <div className="welcome__hint muted small">
                也可以把已有项目目录放进 <span className="mono">examples/</span> 或{" "}
                <span className="mono">projects/</span> 后刷新。
              </div>
            </div>
          )}
          {pid && !overview && !loadErr && (
            <div className="view-loading">
              <Spinner size={18} /> 正在读取项目 {pid}…
            </div>
          )}
          {overview && pid && (
            <>
              {view === "work" && (
                <WorkView
                  key={`work-${pid}`}
                  pid={pid}
                  overview={overview}
                  gatesMeta={gatesMeta}
                  step={effStep}
                  busy={busy || acting}
                  selectedCut={selectedCut}
                  initialEditCut={editTarget}
                  rev={dataRev}
                  reviewerName={reviewer.name || "未设置"}
                  provider={provider}
                  onSelectCut={selectCut}
                  onRun={() => {
                    runJob();
                  }}
                  onReview={setReviewTarget}
                  onQuickApprove={quickApprove}
                  onGotoStep={gotoStep}
                  onAskAI={openAssistant}
                  onRefresh={() => {
                    setDataRev((r) => r + 1);
                    refresh();
                  }}
                  onToast={pushToast}
                  onCutContext={onCutContext}
                  onEditConsumed={() => setEditTarget(null)}
                />
              )}
              {view === "flow" && (
                <FlowView
                  key={`flow-${pid}`}
                  overview={overview}
                  gatesMeta={gatesMeta}
                  busy={busy}
                  initialSelected={initial.node}
                  initialCut={initial.cut}
                  onReview={setReviewTarget}
                  onOpenCut={openCut}
                  onGotoPreprod={(tab) => gotoStep(stepForPreprodTab(tab))}
                  onRun={() => {
                    runJob();
                  }}
                />
              )}
              {view === "logs" && (
                <LogsView
                  key={`logs-${pid}`}
                  pid={pid}
                  overview={overview}
                  onRefresh={() => {
                    refresh();
                  }}
                />
              )}
            </>
          )}
        </main>
      </div>

      <footer className="foot">
        <span>逐格 FRAMEWISE</span>
        <span className="foot__sep">·</span>
        <span>本地运行 127.0.0.1 · 数据即项目目录内的文件（JSON / PNG / MP4）</span>
        <span className="foot__sep">·</span>
        <span className="mono">工作顺序：读原作 → 改编与剧本 → 分镜 → 设定 → 作画 → 编辑终审</span>
      </footer>

      {/* dialogs */}
      {reviewTarget && overview && (
        <ReviewDialog
          pid={pid}
          target={reviewTarget}
          overview={overview}
          gatesMeta={gatesMeta}
          reviewer={reviewer}
          onSaveReviewer={saveReviewer}
          onClose={() => setReviewTarget(null)}
          onDone={handleReviewDone}
        />
      )}
      {newOpen && <NewProjectDialog onClose={() => setNewOpen(false)} onDone={handleProjectCreated} />}
      {providerDialogOpen && (
        <ProviderDialog
          info={openaiInfo}
          settingsFile={settingsFile}
          currentProvider={provider}
          onClose={() => setProviderDialogOpen(false)}
          onSaved={onProviderSaved}
          onToast={pushToast}
        />
      )}
      {reviewerOpen && (
        <ReviewerDialog
          reviewer={reviewer}
          onClose={() => setReviewerOpen(false)}
          onSave={(r) => {
            saveReviewer(r);
            setReviewerOpen(false);
            pushToast("已保存评审人署名", "ok");
          }}
        />
      )}

      {pid && overview && (
        <AssistantPanel
          pid={pid}
          provider={provider}
          context={chatContext}
          contextLabel={chatLabel}
          open={assistantOpen}
          seed={assistantSeed}
          onOpen={() => setAssistant(true)}
          onClose={() => setAssistant(false)}
          onApplied={onAssistantApplied}
          onToast={pushToast}
        />
      )}

      {/* toasts */}
      <div className={`toast-wrap ${assistantOpen ? "toast-wrap--chat" : ""}`} aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast--${t.kind}`}>
            <span className="toast__mark">{t.kind === "ok" ? "✓" : t.kind === "err" ? "!" : "i"}</span>
            <span className="toast__msg">{t.msg}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ReviewerDialog({
  reviewer,
  onClose,
  onSave,
}: {
  reviewer: Reviewer;
  onClose: () => void;
  onSave: (r: Reviewer) => void;
}) {
  const [name, setName] = useState(reviewer.name);
  const [role, setRole] = useState(reviewer.role);
  return (
    <Modal
      title="评审人署名"
      sub="评审记录（reviews.jsonl）会写入评审人姓名与职位；保存在本机浏览器。"
      onClose={onClose}
      footer={
        <>
          <button className="btn btn--line" onClick={onClose}>
            取消
          </button>
          <button
            className="btn btn--primary"
            onClick={() => onSave({ name: name.trim() || "director", role: role.trim() })}
          >
            保存
          </button>
        </>
      }
    >
      <div className="form-grid">
        <Field label="姓名 / 署名">
          <input
            className="input"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="如：林导演"
            maxLength={60}
            autoFocus
          />
        </Field>
        <Field label="职位 / 角色">
          <input
            className="input"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            placeholder="导演 / 作画监督 / 演出 / 制片人"
            maxLength={60}
          />
        </Field>
      </div>
    </Modal>
  );
}
