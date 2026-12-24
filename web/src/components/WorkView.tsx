import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { GATE_BY_KEY } from "../pipeline";
import type { GatesMeta, Overview, ReviewRecord, ReviewTarget } from "../types";
import {
  STEP_BY_ID,
  STEP_STATUS_LABEL,
  WORK_STEPS,
  currentStepId,
  episodeRunnable,
  finalGateEffective,
  nextActionableStep,
  stepCounts,
  stepStatus,
  type StepId,
  type StepStatus,
} from "../workorder";
import { CutWorkspace } from "./CutWorkspace";
import { IconArrow, IconChat, IconStamp } from "./Icons";
import { DocPanel } from "./PreprodView";
import { Spinner, Tag } from "./ui";

type Tone = "muted" | "ok" | "warn" | "bad" | "blue" | "accent";

function statusTone(s: StepStatus): Tone {
  switch (s) {
    case "done":
    case "locked":
      return "ok";
    case "awaiting":
      return "accent";
    case "changes":
      return "bad";
    case "ready":
      return "blue";
    default:
      return "muted";
  }
}

/* ------------------------------------------------------------------ */
/* Sidebar: 工作顺序                                                    */
/* ------------------------------------------------------------------ */

export function WorkOrderNav({
  overview,
  step,
  view,
  valFailed,
  onSelectStep,
  onView,
}: {
  overview: Overview | null;
  step: StepId;
  view: string;
  valFailed: number;
  onSelectStep: (s: StepId) => void;
  onView: (v: "flow" | "logs") => void;
}) {
  const counts = overview ? stepCounts(overview.state.episode) : { total: 0, approved: 0, awaiting: 0, changes: 0 };
  return (
    <nav className="woside" aria-label="工作顺序">
      <div className="woside__head">
        <span>工作顺序</span>
        <span className="woside__head-en mono">WORK ORDER</span>
      </div>
      <ol className="woside__steps">
        {WORK_STEPS.map((s) => {
          const st: StepStatus = overview ? stepStatus(overview, s.id) : "blocked";
          const active = view === "work" && s.id === step;
          let label = STEP_STATUS_LABEL[st];
          if (s.id === "cuts") {
            if (st === "ready") label = counts.total ? "制作中" : "待开工";
            if (st === "awaiting") label = `待审 ${counts.awaiting}`;
            if (st === "done") label = `${counts.approved}/${counts.total}`;
          }
          if (st === "blocked" && overview) {
            const prevPending = WORK_STEPS.some(
              (p) => p.no < s.no && ["awaiting", "changes", "ready"].includes(stepStatus(overview, p.id)),
            );
            if (prevPending || s.id === "final") label = "未开始";
          }
          return (
            <li key={s.id}>
              <button
                className={`wostep is-${st} ${active ? "is-active" : ""}`}
                onClick={() => onSelectStep(s.id)}
                title={`第 ${s.no} 步 · ${s.title}（${s.subtitle}）`}
              >
                <span className="wostep__no">{s.no}</span>
                <span className="wostep__text">
                  <span className="wostep__title">{s.title}</span>
                  <span className="wostep__jp mono">{s.short}</span>
                </span>
                <span className={`wostep__st is-${st}`}>{label}</span>
              </button>
            </li>
          );
        })}
      </ol>
      <div className="woside__sec">其他视图</div>
      <button className={`wonav-link ${view === "flow" ? "is-active" : ""}`} onClick={() => onView("flow")}>
        <span>全局流程图</span>
        <span className="mono">节点图</span>
      </button>
      <button className={`wonav-link ${view === "logs" ? "is-active" : ""}`} onClick={() => onView("logs")}>
        <span>记录与校验</span>
        {valFailed > 0 ? (
          <span className="wonav-link__badge is-bad">{valFailed}</span>
        ) : (
          <span className="mono">报表</span>
        )}
      </button>
      <div className="woside__help">
        按 1 → 6 的顺序做。每一步先生成、再审阅通过，通过后进入下一步；打回会带着意见重做。
        右上角「AI 助手」可以随时让它修图、改分镜、改设定或上网查资料。
      </div>
    </nav>
  );
}

/* ------------------------------------------------------------------ */
/* Step header                                                         */
/* ------------------------------------------------------------------ */

function ctaLabelFor(step: StepId): string {
  switch (step) {
    case "source":
      return "生成原作解读";
    case "script":
      return "生成改编与剧本";
    case "storyboard":
      return "生成分镜";
    case "design":
      return "生成设定";
    case "final":
      return "生成成片";
    default:
      return "开始生成";
  }
}

function StepHeader({
  step,
  overview,
  busy,
  onRun,
  onGotoStep,
  onAskAI,
  aiPrefill,
  extra,
}: {
  step: StepId;
  overview: Overview;
  busy: boolean;
  onRun: () => void;
  onGotoStep: (s: StepId) => void;
  onAskAI: (prefill: string) => void;
  aiPrefill: string;
  extra?: React.ReactNode;
}) {
  const def = STEP_BY_ID[step];
  const st = stepStatus(overview, step);
  const hintStep = useMemo(() => {
    const order = WORK_STEPS.map((s) => s.id);
    for (const id of order) {
      if (id === step) continue;
      const s = stepStatus(overview, id);
      if (s === "awaiting" || s === "changes" || s === "ready") return id;
    }
    return null;
  }, [overview, step]);

  const counts = stepCounts(overview.state.episode);

  return (
    <header className="step-head">
      <div className="step-head__top">
        <div className="step-head__no">
          <span className="step-head__n mono">STEP {def.no} / 6</span>
          <span className="step-head__crumb">工作顺序 · 第 {def.no} 步</span>
        </div>
        <div className="step-head__right">
          <Tag tone={statusTone(st)}>{STEP_STATUS_LABEL[st]}</Tag>
          {step === "cuts" && counts.total > 0 && (
            <span className="mono small muted">
              已通过 {counts.approved}/{counts.total}
              {counts.awaiting ? ` · 待审 ${counts.awaiting}` : ""}
            </span>
          )}
          {st === "ready" && step !== "cuts" && (
            <button className="btn btn--primary" disabled={busy} onClick={onRun}>
              {busy ? <Spinner /> : <IconArrow size={14} />} {ctaLabelFor(step)}
            </button>
          )}
          {st === "ready" && step === "cuts" && !overview.state.episode.cuts_instantiated && (
            <button className="btn btn--primary" disabled={busy} onClick={onRun}>
              {busy ? <Spinner /> : <IconArrow size={14} />} 开始作画
            </button>
          )}
          {st === "blocked" && hintStep && hintStep !== step && (
            <button className="btn btn--line btn--sm" onClick={() => onGotoStep(hintStep)}>
              先去「{STEP_BY_ID[hintStep].short}」 →
            </button>
          )}
          {step !== "cuts" && (
            <button
              className="btn btn--line btn--sm"
              onClick={() => onAskAI(aiPrefill)}
              title="打开 AI 助手，让它帮你改这一步或查资料"
            >
              <IconChat size={14} /> 问 AI
            </button>
          )}
        </div>
      </div>
      <h1 className="step-head__title">
        {def.title}
        <span className="step-head__jp">{def.jp}</span>
      </h1>
      <div className="step-head__sub">{def.subtitle}</div>
      <div className="step-head__info">
        <span className="step-head__who">
          <b>谁来看</b>
          {def.who}
        </span>
        <span className="step-head__what">{def.whatToDo}</span>
      </div>
      {extra}
    </header>
  );
}

/* ------------------------------------------------------------------ */
/* Inline gate dock (episode-level gates)                              */
/* ------------------------------------------------------------------ */

function CheckListMini({ gate, gatesMeta }: { gate: string; gatesMeta: GatesMeta | null }) {
  const def = gatesMeta?.gates?.[gate];
  if (!def?.checklist?.length && !def?.red_lines?.length) return null;
  return (
    <div className="dock__check">
      {def.checklist?.length ? (
        <div>
          <div className="sec-label">通过前确认这几件事</div>
          <ul className="checklist checklist--compact">
            {def.checklist.map((c, i) => (
              <li key={i}>
                <span className="checklist__box" />
                <span>{c}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {def.red_lines?.length ? (
        <div>
          <div className="sec-label sec-label--bad">出现这些情况必须打回</div>
          <ul className="checklist checklist--compact checklist--red">
            {def.red_lines.map((c, i) => (
              <li key={i}>
                <span className="checklist__dash" />
                <span>{c}</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

function GateDock({
  pid,
  gate,
  overview,
  gatesMeta,
  busy,
  onQuickApprove,
  onReview,
  onRun,
  onGotoStep,
  onAskAI,
  aiPrefill,
  nextStep,
  reviewerName,
}: {
  pid: string;
  gate: string;
  overview: Overview;
  gatesMeta: GatesMeta | null;
  busy: boolean;
  reviewerName: string;
  onQuickApprove: (gate: string, advance: boolean) => void;
  onReview: (t: ReviewTarget) => void;
  onRun: () => void;
  onGotoStep: (s: StepId) => void;
  onAskAI: (prefill: string) => void;
  aiPrefill: string;
  nextStep: StepId | null;
}) {
  const ep = overview.state.episode;
  const raw = ep.gates?.[gate] || "none";
  // Gate F rejection clears gates.final → "none" and sends assembly to rework; surface it as rejected
  const g = gate === "final" && raw === "none" ? finalGateEffective(ep) : raw;
  const info = GATE_BY_KEY[gate];
  const [lastReject, setLastReject] = useState<ReviewRecord | null>(null);

  useEffect(() => {
    let alive = true;
    if (g !== "changes_requested") {
      setLastReject(null);
      return;
    }
    api
      .reviews(pid)
      .then((r) => {
        if (!alive) return;
        const rows = (r.reviews || []).filter(
          (x) => x.gate === gate && x.target_type === "episode" && x.decision === "request_changes",
        );
        setLastReject(rows.length ? rows[rows.length - 1] : null);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [pid, gate, g, overview.state.updated_at]);

  if (g === "awaiting_review") {
    return (
      <section className="dock dock--awaiting">
        <div className="dock__head">
          <span className="dock__badge">待审</span>
          <div className="dock__headtext">
            <div className="dock__title">
              {info?.code} {info?.title} · 看完上面的内容，没问题就签章通过
            </div>
            <div className="dock__sub">
              通过后这一步就定稿锁定；有问题点「打回」写明意见，AI 会带着意见重做。
            </div>
          </div>
        </div>
        <CheckListMini gate={gate} gatesMeta={gatesMeta} />
        <div className="dock__actions">
          <button className="btn btn--primary" disabled={busy} onClick={() => onQuickApprove(gate, true)}>
            {busy ? <Spinner /> : <IconStamp size={15} />} 通过，并进入下一步
          </button>
          <button className="btn btn--line" disabled={busy} onClick={() => onQuickApprove(gate, false)}>
            仅通过
          </button>
          <button
            className="btn btn--line dock__reject"
            disabled={busy}
            onClick={() => onReview({ gate, mode: "review", initialDecision: "request_changes" })}
          >
            打回并写修改意见…
          </button>
          <span className="dock__hint">当前评审人：{reviewerName} · 可在右上角修改署名</span>
        </div>
      </section>
    );
  }

  if (g === "changes_requested") {
    return (
      <section className="dock dock--changes">
        <div className="dock__head">
          <span className="dock__badge">已打回</span>
          <div className="dock__headtext">
            <div className="dock__title">这一步被打回了 —— 按评审意见改好后重新送审</div>
            <div className="dock__sub">
              {gate === "storyboard"
                ? "可以直接在上面的分镜表里改，或让 AI 帮你改；改完点「完成修订 · 提交复审」回到待审。"
                : gate === "design"
                  ? "可以让 AI 帮你改设定（应用修改后会自动重新送审），也可以点「重新生成」带着评审意见重做整份设定。"
                  : gate === "final"
                    ? "点「重新生成」让 AI 带着评审意见重新剪辑整集、重做全片 QC。"
                    : "点「重新生成」让 AI 带着评审意见把这一步重做一遍。"}
            </div>
          </div>
        </div>
        {lastReject && (
          <div className="dock__rejectbox">
            <div className="dock__rejectmeta">
              <b>{lastReject.reviewer || "评审人"}</b>
              {lastReject.reviewer_role ? ` · ${lastReject.reviewer_role}` : ""}
              {lastReject.target_stage ? ` · 打回目标：${lastReject.target_stage}` : ""}
            </div>
            {lastReject.notes && <div className="dock__rejectnote">{lastReject.notes}</div>}
            {lastReject.corrections?.length > 0 && (
              <ul className="dock__corr">
                {lastReject.corrections.map((c, i) => (
                  <li key={i}>
                    <b>{c.severity === "red" ? "赤" : "黄"}</b>
                    {c.instruction}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="dock__actions">
          <button className="btn btn--primary" disabled={busy} onClick={onRun}>
            {busy ? <Spinner /> : <IconArrow size={14} />} 重新生成（带评审意见）
          </button>
          {(gate === "storyboard" || gate === "design") && (
            <button className="btn btn--line" onClick={() => onAskAI(aiPrefill)}>
              <IconChat size={14} /> 让 AI 帮我改
            </button>
          )}
        </div>
      </section>
    );
  }

  if (g === "approved") {
    const locked = overview.complete;
    return (
      <section className="dock dock--done">
        <div className="dock__done-row">
          <span className="dock__tick">✓</span>
          <div className="dock__headtext">
            <div className="dock__title">
              {info?.code} {info?.title} 已通过{locked ? " · 全片已锁定交付" : ""}
            </div>
            <div className="dock__sub">已通过的步骤会锁定；确实要改时可以重新打开（下游会作废并需要重新审核）。</div>
          </div>
          <div className="dock__actions dock__actions--inline">
            {nextStep ? (
              <button className="btn btn--primary btn--sm" onClick={() => onGotoStep(nextStep)}>
                下一步：{STEP_BY_ID[nextStep].short} →
              </button>
            ) : null}
            <button
              className="btn btn--line btn--sm"
              disabled={busy}
              onClick={() => onReview({ gate, mode: "reopen" })}
              title="重新打开这个审核点并打回"
            >
              重新打开…
            </button>
          </div>
        </div>
      </section>
    );
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* WorkView                                                            */
/* ------------------------------------------------------------------ */

function BlockedStep({
  step,
  overview,
  onGotoStep,
}: {
  step: StepId;
  overview: Overview;
  onGotoStep: (s: StepId) => void;
}) {
  const ep = overview.state.episode;
  const deps: { ok: boolean; id: StepId; label: string }[] =
    step === "script"
      ? [{ ok: ep.gates.source === "approved", id: "source", label: "原作解读（G1）" }]
      : [
          { ok: ep.gates.source === "approved", id: "source", label: "原作解读（G1）" },
          { ok: ep.gates.script === "approved", id: "script", label: "定改编、写剧本（G2）" },
        ];
  const first = deps.find((d) => !d.ok);
  const go = first?.id || currentStepId(overview);
  return (
    <div className="step-wait">
      <div className="step-wait__seal">待</div>
      <h3>还没有到「{STEP_BY_ID[step].short}」这一步</h3>
      <p>
        工作顺序是固定的：{deps.map((d) => d.label).join(" → ")} 通过后，才轮到这一步。
        <button className="btn btn--line btn--sm" onClick={() => onGotoStep(go)}>
          去「{STEP_BY_ID[go].short}」→
        </button>
      </p>
    </div>
  );
}

export interface WorkViewProps {
  pid: string;
  overview: Overview;
  gatesMeta: GatesMeta | null;
  step: StepId;
  busy: boolean;
  selectedCut: string | null;
  initialEditCut?: string | null;
  rev?: number;
  reviewerName?: string;
  provider?: string;
  onSelectCut: (cutId: string) => void;
  onRun: () => void;
  onReview: (target: ReviewTarget) => void;
  onQuickApprove: (gate: string, cutId: string | null, advance: boolean) => void;
  onGotoStep: (s: StepId) => void;
  onAskAI: (prefill: string, ctxPatch?: Record<string, unknown>) => void;
  onRefresh: () => void;
  onToast: (msg: string, kind?: "ok" | "err" | "info") => void;
  onCutContext?: (ctx: { cutId: string | null; stage: string; drawingRef: string; frame: number }) => void;
  /** the ?edit=C001 storyboard-editor deep link has been consumed → forget it */
  onEditConsumed?: () => void;
}

export function WorkView({
  pid,
  overview,
  gatesMeta,
  step,
  busy,
  selectedCut,
  initialEditCut,
  rev,
  reviewerName,
  provider,
  onSelectCut,
  onRun,
  onReview,
  onQuickApprove,
  onGotoStep,
  onAskAI,
  onRefresh,
  onToast,
  onCutContext,
  onEditConsumed,
}: WorkViewProps) {
  const def = STEP_BY_ID[step];
  const [scriptSub, setScriptSub] = useState<"bible" | "screenplay">("bible");
  const firstCutId = overview.storyboard?.cuts?.[0]?.cut_id || "C001";
  const st = stepStatus(overview, step);
  const nextStep = nextActionableStep(overview, step);

  const aiPrefill =
    step === "storyboard"
      ? overview.storyboard_editable
        ? `把 ${firstCutId} 的氛围改成：`
        : ""
      : step === "design"
        ? overview.design_editable
          ? "把角色的服装改成："
          : ""
        : "";

  const siblingHint =
    step === "storyboard" && stepStatus(overview, "design") === "awaiting"
      ? { id: "design" as StepId, text: "「定设定」也已经生成、等待审核 —— 分镜与设定都通过后，各个 cut 就能开画" }
      : step === "design" && stepStatus(overview, "storyboard") === "awaiting"
        ? { id: "storyboard" as StepId, text: "「画分镜」也已经生成、等待审核 —— 分镜与设定都通过后，各个 cut 就能开画" }
        : null;
  const parallelEl = siblingHint ? (
    <div className="step-parallel">
      <span>
        <span className="step-parallel__mark">∥</span>
        {siblingHint.text}
      </span>
      <button className="btn btn--line btn--sm" onClick={() => onGotoStep(siblingHint.id)}>
        去「{STEP_BY_ID[siblingHint.id].short}」→
      </button>
    </div>
  ) : undefined;

  const dock = (gate: string) =>
    stepStatus(overview, step) === "ready" || stepStatus(overview, step) === "blocked" ? null : (
      <GateDock
        pid={pid}
        gate={gate}
        overview={overview}
        gatesMeta={gatesMeta}
        busy={busy}
        onQuickApprove={(g, advance) => onQuickApprove(g, null, advance)}
        onReview={onReview}
        onRun={onRun}
        onGotoStep={onGotoStep}
        onAskAI={onAskAI}
        aiPrefill={aiPrefill}
        nextStep={nextStep}
        reviewerName={reviewerName || "未设置"}
      />
    );

  /* ---- step bodies ---- */

  if (step === "cuts") {
    const readyBlocked = st === "blocked";
    return (
      <div className="workpage workpage--cuts">
        <StepHeader
          step={step}
          overview={overview}
          busy={busy}
          onRun={onRun}
          onGotoStep={onGotoStep}
          onAskAI={onAskAI}
          aiPrefill=""
        />
        {readyBlocked ? (
          <div className="step-wait">
            <div className="step-wait__seal">待</div>
            <h3>还没有到作画这一步</h3>
            <p>
              要先通过 <b>分镜定稿（Gate A）</b> 和 <b>设定定稿（Gate B）</b>，每个 cut 才能开工。
              当前还差：
              {overview.state.episode.gates.storyboard !== "approved" && (
                <button className="btn btn--line btn--sm" onClick={() => onGotoStep("storyboard")}>
                  去「画分镜」→
                </button>
              )}
              {overview.state.episode.gates.design !== "approved" && (
                <button className="btn btn--line btn--sm" onClick={() => onGotoStep("design")}>
                  去「定设定」→
                </button>
              )}
            </p>
          </div>
        ) : (
          <CutWorkspace
            key={`cuts-${pid}`}
            pid={pid}
            overview={overview}
            gatesMeta={gatesMeta}
            selectedCut={selectedCut}
            busy={busy}
            provider={provider || "mock"}
            externalRev={rev}
            onSelectCut={onSelectCut}
            onReview={onReview}
            onQuickApprove={onQuickApprove}
            onRun={onRun}
            onGotoStep={onGotoStep}
            onAskAI={onAskAI}
            onRefresh={onRefresh}
            onToast={onToast}
            onContextChange={onCutContext}
          />
        )}
      </div>
    );
  }

  if (step === "source") {
    return (
      <div className="workpage">
        <StepHeader
          step={step}
          overview={overview}
          busy={busy}
          onRun={onRun}
          onGotoStep={onGotoStep}
          onAskAI={onAskAI}
          aiPrefill=""
        />
        {dock("source")}
        <div className="step-stack">
          <div className="step-block">
            <div className="step-block__label">
              <span className="step-block__k">A</span> 原作素材 — 小说 / 剧本 / 设定笔记 / 参考资料
            </div>
            <DocPanel
              pid={pid}
              overview={overview}
              tab="source"
              busy={busy}
              externalRev={rev}
              onRun={onRun}
              onRefresh={onRefresh}
              onToast={onToast}
            />
          </div>
          <div className="step-block">
            <div className="step-block__label">
              <span className="step-block__k">B</span> 原作解读 — AI 整理，你来审
            </div>
            {episodeRunnable(overview.state.episode).includes("source_analysis") && !overview.storyboard && st !== "awaiting" && st !== "changes" && (
              <div className="step-cta-inline">
                <div>
                  <b>素材准备好后，先让 AI 读一遍。</b>
                  <span> 会整理出角色、世界观、名场面、不能改的设定和改编风险，每条都能回到原文。</span>
                </div>
                <button className="btn btn--primary btn--sm" disabled={busy} onClick={onRun}>
                  {busy ? <Spinner /> : <IconArrow size={13} />} 生成原作解读
                </button>
              </div>
            )}
            <DocPanel
              pid={pid}
              overview={overview}
              tab="analysis"
              busy={busy}
              externalRev={rev}
              onRun={onRun}
              onRefresh={onRefresh}
              onToast={onToast}
            />
          </div>
        </div>
      </div>
    );
  }

  if (step === "script") {
    return (
      <div className="workpage">
        <StepHeader
          step={step}
          overview={overview}
          busy={busy}
          onRun={onRun}
          onGotoStep={onGotoStep}
          onAskAI={onAskAI}
          aiPrefill=""
        />
        {dock("script")}
        {st === "blocked" ? (
          <BlockedStep step={step} overview={overview} onGotoStep={onGotoStep} />
        ) : (
          <>
        <div className="step-subtabs">
          <div className="seg">
            <button
              className={`seg__btn ${scriptSub === "bible" ? "is-active" : ""}`}
              onClick={() => setScriptSub("bible")}
            >
              ① 故事圣经 · 系列构成
            </button>
            <button
              className={`seg__btn ${scriptSub === "screenplay" ? "is-active" : ""}`}
              onClick={() => setScriptSub("screenplay")}
            >
              ② 剧本（脚本）
            </button>
          </div>
          <span className="step-subtabs__hint">
            先定「怎么改、每集讲什么」，再写成剧本；两个一起在 G2 审。
          </span>
        </div>
        {scriptSub === "bible" ? (
          <DocPanel
            pid={pid}
            overview={overview}
            tab="bible"
            busy={busy}
            externalRev={rev}
            onRun={onRun}
            onRefresh={onRefresh}
            onToast={onToast}
          />
        ) : (
          <DocPanel
            pid={pid}
            overview={overview}
            tab="screenplay"
            busy={busy}
            externalRev={rev}
            onRun={onRun}
            onRefresh={onRefresh}
            onToast={onToast}
          />
        )}
          </>
        )}
      </div>
    );
  }

  if (step === "storyboard") {
    return (
      <div className="workpage">
        <StepHeader
          step={step}
          overview={overview}
          busy={busy}
          onRun={onRun}
          onGotoStep={onGotoStep}
          onAskAI={onAskAI}
          aiPrefill={aiPrefill}
          extra={parallelEl}
        />
        {dock("storyboard")}
        {st === "blocked" ? (
          <BlockedStep step={step} overview={overview} onGotoStep={onGotoStep} />
        ) : (
          <DocPanel
            pid={pid}
            overview={overview}
            tab="storyboard"
            busy={busy}
            externalRev={rev}
            initialEditCut={initialEditCut}
            onEditConsumed={onEditConsumed}
            onRun={onRun}
            onRefresh={onRefresh}
            onToast={onToast}
          />
        )}
      </div>
    );
  }

  if (step === "design") {
    return (
      <div className="workpage">
        <StepHeader
          step={step}
          overview={overview}
          busy={busy}
          onRun={onRun}
          onGotoStep={onGotoStep}
          onAskAI={onAskAI}
          aiPrefill={aiPrefill}
          extra={parallelEl}
        />
        {dock("design")}
        {st === "blocked" ? (
          <BlockedStep step={step} overview={overview} onGotoStep={onGotoStep} />
        ) : (
          <DocPanel
            pid={pid}
            overview={overview}
            tab="design"
            busy={busy}
            externalRev={rev}
            onRun={onRun}
            onRefresh={onRefresh}
            onToast={onToast}
          />
        )}
      </div>
    );
  }

  /* step === "final" */
  const cuts = overview.state.episode.cuts_instantiated ? Object.values(overview.state.episode.cuts || {}) : [];
  const allApproved = cuts.length > 0 && cuts.every((c) => c.approved);
  const pendingCuts = cuts.filter((c) => !c.approved);
  return (
    <div className="workpage">
      <StepHeader
        step={step}
        overview={overview}
        busy={busy}
        onRun={onRun}
        onGotoStep={onGotoStep}
        onAskAI={onAskAI}
        aiPrefill=""
      />
      {dock("final")}
      {!allApproved && st !== "awaiting" && st !== "changes" ? (
        <div className="step-wait">
          <div className="step-wait__seal">待</div>
          <h3>还有 cut 没过成片审</h3>
          <p>
            {cuts.length === 0
              ? "分镜和设定通过、进入作画后，全部 cut 都过了成片审，才能拼成全片。"
              : `还有 ${pendingCuts.length} 个 cut 没过：${pendingCuts.map((c) => c.cut_id).join("、")}。`}
            <button className="btn btn--line btn--sm" onClick={() => onGotoStep("cuts")}>
              去「作画」→
            </button>
          </p>
        </div>
      ) : st === "ready" || allApproved ? (
        <>
          {st === "ready" && (
            <div className="step-cta-inline">
              <div>
                <b>全部 cut 都通过了。</b>
                <span> 现在按剪辑表把各 cut 拼成整集，生成全片台词时间表并做全片 QC。</span>
              </div>
              <button className="btn btn--primary btn--sm" disabled={busy} onClick={onRun}>
                {busy ? <Spinner /> : <IconArrow size={13} />} 生成成片
              </button>
            </div>
          )}
          <DocPanel
            pid={pid}
            overview={overview}
            tab="edit"
            busy={busy}
            externalRev={rev}
            onRun={onRun}
            onRefresh={onRefresh}
            onToast={onToast}
          />
          {stepStatus(overview, "final") === "awaiting" && !overview.complete && (
            <div className="muted small" style={{ marginTop: 10 }}>
              提示：在上方签章通过 Gate F 后，全片进入锁定状态（已通过 · 可交付）。
            </div>
          )}
        </>
      ) : (
        <div className="step-wait">
          <div className="step-wait__seal">待</div>
          <h3>终审尚未到达</h3>
          <p>
            当前步骤：{STEP_BY_ID[currentStepId(overview)].title}。
            <button className="btn btn--line btn--sm" onClick={() => onGotoStep(currentStepId(overview))}>
              去「{STEP_BY_ID[currentStepId(overview)].short}」→
            </button>
          </p>
        </div>
      )}
    </div>
  );
}
