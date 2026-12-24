import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, fileUrl } from "../api";
import { ANGLE_LABEL, CUT_STAGE_BY_ID, GATE_BY_KEY, SHOT_SIZE_LABEL, STAGE_STATUS_LABEL } from "../pipeline";
import { frameContextAt, frameFile, tc } from "../timesheet";
import type {
  CutDetailResponse,
  CutListEntry,
  CutListResponse,
  CutSpec,
  FrameContext,
  GateStatus,
  GatesMeta,
  Overview,
  ReviewRecord,
  ReviewTarget,
  StageStatus,
  Timesheet,
} from "../types";
import { REWORK_STAGE_LABEL, cutAwaitingGate, cutProgress, cutReworkStage, cutRunnable } from "../workorder";
import { BuildStudio } from "./BuildStudio";
import { IconArrow, IconChat, IconPause, IconPlay, IconStamp } from "./Icons";
import { TimesheetGrid } from "./TimesheetGrid";
import { Empty, QaBlock, Spinner, Tag } from "./ui";

interface Props {
  pid: string;
  overview: Overview;
  gatesMeta: GatesMeta | null;
  selectedCut: string | null;
  busy: boolean;
  provider?: string;
  /** external revision (e.g. AI assistant changed images) → refetch artifacts */
  externalRev?: number;
  onSelectCut: (cutId: string) => void;
  onReview: (target: ReviewTarget) => void;
  onQuickApprove: (gate: string, cutId: string | null, advance: boolean) => void;
  onRun: () => void;
  onGotoStep: (step: "final" | "cuts") => void;
  onAskAI: (prefill: string, ctxPatch?: Record<string, unknown>) => void;
  onRefresh: () => void;
  onToast: (msg: string, kind?: "ok" | "err" | "info") => void;
  onContextChange?: (ctx: { cutId: string | null; stage: string; drawingRef: string; frame: number }) => void;
}

const CHAIN_STAGES = ["layout", "genga", "douga", "finish", "composite"] as const;
const GATE_ROW_DEFS: { gate: string; label: string }[] = [
  { gate: "layout", label: "Layout 审" },
  { gate: "genga", label: "原画审" },
  { gate: "cut", label: "成片审" },
];

function stageTagTone(s: StageStatus): "muted" | "ok" | "warn" | "bad" | "blue" {
  if (s === "done") return "ok";
  if (s === "running") return "blue";
  if (s === "rework") return "bad";
  return "muted";
}

function gateTagTone(g: GateStatus): "muted" | "ok" | "accent" | "bad" {
  if (g === "approved") return "ok";
  if (g === "awaiting_review") return "accent";
  if (g === "changes_requested") return "bad";
  return "muted";
}

function Figure({ src, caption, sub, pid }: { src: string; caption: string; sub?: string; pid: string }) {
  const [err, setErr] = useState(false);
  const url = /^https?:|^\/api/.test(src) ? src : fileUrl(pid, src);
  return (
    <figure className="art-fig">
      {err ? (
        <div className="art-fig__err">图片加载失败</div>
      ) : (
        <img src={url} alt={caption} loading="lazy" onError={() => setErr(true)} />
      )}
      <figcaption>
        <span className="mono">{caption}</span>
        {sub && <span className="art-fig__sub">{sub}</span>}
      </figcaption>
    </figure>
  );
}

/* ------------------------------------------------------------------ */
/* Chain                                                               */
/* ------------------------------------------------------------------ */

function Chain({
  detail,
  viewStage,
  onViewStage,
  onReview,
}: {
  detail: CutDetailResponse;
  viewStage: string | null;
  onViewStage: (s: string) => void;
  onReview: (t: ReviewTarget) => void;
}) {
  const cutId = detail.cut.cut_id;
  const state = detail.state;
  const stage = (id: string): StageStatus => (state?.stages?.[id] as StageStatus) || "pending";
  const gate = (id: string): GateStatus => (state?.gates?.[id] as GateStatus) || "none";

  const StageBtn = ({ id, compact }: { id: string; compact?: boolean }) => {
    const info = CUT_STAGE_BY_ID[id];
    const st = stage(id);
    const has = !!detail.artifacts?.[id]?.artifact;
    return (
      <button
        className={`chain__step is-${st} ${viewStage === id ? "is-active" : ""} ${compact ? "chain__step--compact" : ""}`}
        onClick={() => onViewStage(id)}
        title={`${info?.code} ${info?.title} · ${STAGE_STATUS_LABEL[st] || st}`}
      >
        <span className="chain__code mono">{info?.code}</span>
        <span className="chain__name">{info?.title}</span>
        <i className="chain__dot" />
        {has && <span className="chain__has" title="已有产物" />}
      </button>
    );
  };

  const GateBtn = ({ id }: { id: string }) => {
    const g = gate(id);
    const info = GATE_BY_KEY[id];
    const letter = (info?.code || "").replace("Gate ", "");
    return (
      <button
        className={`chain__gate is-${g}`}
        disabled={g !== "awaiting_review"}
        onClick={() => onReview({ gate: id, cutId, mode: "review" })}
        title={`${info?.code} ${info?.title} — ${g === "awaiting_review" ? "点击评审 / 签章" : g === "approved" ? "已通过（右侧可重新打开）" : g === "changes_requested" ? "已打回，待重新推进" : "未到达"}`}
      >
        <span className="chain__gate-sym">{letter}</span>
      </button>
    );
  };

  return (
    <div className="chain">
      <div className="chain__row">
        <StageBtn id="layout" />
        <GateBtn id="layout" />
        <StageBtn id="genga" />
        <GateBtn id="genga" />
        <StageBtn id="douga" />
        <span className="chain__arrow">→</span>
        <StageBtn id="finish" />
        <span className="chain__arrow">→</span>
        <StageBtn id="composite" />
        <GateBtn id="cut" />
      </div>
      <div className="chain__row chain__row--bg">
        <span className="chain__branch">
          <span className="chain__branch-line" />
          与 C2 并行
        </span>
        <StageBtn id="background" compact />
        <span className="chain__branch-note">背景与上色一起汇入 C6 合成</span>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Stage artifact panel                                                */
/* ------------------------------------------------------------------ */

function StagePanel({
  pid,
  detail,
  viewStage,
  rev,
}: {
  pid: string;
  detail: CutDetailResponse;
  viewStage: string | null;
  rev?: string | number;
}) {
  const stageId = viewStage || "layout";
  const info = CUT_STAGE_BY_ID[stageId];
  const art = detail.artifacts?.[stageId] || {};
  const artifact = art.artifact;
  const qa = art.qa;
  const st: StageStatus = (detail.state?.stages?.[stageId] as StageStatus) || "pending";
  const attempts = detail.state?.attempts?.[stageId] ?? 0;

  return (
    <div className="stagepanel">
      <div className="stagepanel__head">
        <div className="stagepanel__title">
          <span className="mono stagepanel__code">{info?.code}</span>
          <h3>{info?.title}</h3>
          <span className="muted small">{info?.jp}</span>
        </div>
        <div className="stagepanel__tags">
          <Tag tone={stageTagTone(st)}>{STAGE_STATUS_LABEL[st] || st}</Tag>
          {attempts > 0 && <Tag tone="muted">第 {attempts} 次产出</Tag>}
          {artifact?.version != null && <Tag tone="muted">v{artifact.version}</Tag>}
          {artifact?.provenance?.generator && (
            <span className="mono small muted">{artifact.provenance.generator}</span>
          )}
        </div>
      </div>

      {!artifact && (
        <Empty>
          该阶段产物尚未生成。
          {detail.state ? " 点上方「开始生成 / 继续生成」让 AI 产出这一阶段。" : " 需先通过分镜定稿与设定定稿，进入作画后才会生成。"}
        </Empty>
      )}

      {artifact && stageId === "layout" && (
        <>
          <div className="art-grid art-grid--wide">
            {(art.files || []).map((f: string, i: number) => (
              <Figure key={f} pid={pid} src={f} caption={`layout v${artifact.version ?? 1}${i ? ` · ${i + 1}` : ""}`} />
            ))}
          </div>
          <div className="art-meta">
            <dl className="kv">
              <div className="kv__row">
                <dt className="kv__k">画幅 / 视平线</dt>
                <dd className="kv__v">
                  {artifact.camera?.frame} · 视平线 {artifact.camera?.horizon} · {artifact.camera?.perspective}
                </dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">运镜</dt>
                <dd className="kv__v">{artifact.camera?.move}</dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">构图指示</dt>
                <dd className="kv__v">{artifact.background_notes}</dd>
              </div>
              {(artifact.subjects || []).map((s: any, i: number) => (
                <div className="kv__row" key={i}>
                  <dt className="kv__k">{s.character_id}</dt>
                  <dd className="kv__v">
                    {s.position} · {s.scale} · {s.facing}
                  </dd>
                </div>
              ))}
            </dl>
            <QaBlock qa={qa} />
          </div>
        </>
      )}

      {artifact && stageId === "genga" && (
        <>
          <div className="art-grid">
            {(artifact.drawings || []).map((d: any) => (
              <Figure
                key={d.drawing_ref + d.file}
                pid={pid}
                src={d.file}
                caption={d.drawing_ref}
                sub={[d.expression, d.pose].filter(Boolean).join(" · ")}
              />
            ))}
          </div>
          <div className="art-meta">
            <dl className="kv">
              <div className="kv__row">
                <dt className="kv__k">关键原画</dt>
                <dd className="kv__v">{(artifact.drawings || []).length} 张 · 基于 Layout v{artifact.layout_version}</dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">律表</dt>
                <dd className="kv__v mono small">{artifact.timesheet_file}</dd>
              </div>
            </dl>
            <QaBlock qa={qa} />
          </div>
        </>
      )}

      {artifact && stageId === "background" && (
        <>
          <div className="art-grid">
            {(artifact.layers || []).map((l: any) => (
              <Figure
                key={l.name + l.file}
                pid={pid}
                src={l.file}
                caption={`${l.name} · ${l.file.split("/").pop()}`}
                sub={`视差 ${l.parallax}`}
              />
            ))}
          </div>
          <div className="art-meta">
            <dl className="kv">
              <div className="kv__row">
                <dt className="kv__k">场景</dt>
                <dd className="kv__v">
                  {artifact.location_id} · {artifact.time_of_day}
                </dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">背景复用</dt>
                <dd className="kv__v">{artifact.reuse_of || "—（独立绘制）"}</dd>
              </div>
            </dl>
            <QaBlock qa={qa} />
          </div>
        </>
      )}

      {artifact && stageId === "douga" && (
        <>
          <div className="art-stat">
            <span>
              <b className="mono">{(artifact.drawings || []).length}</b> drawings
            </span>
            <span>
              原画{" "}
              <b className="mono">
                {(artifact.drawings || []).filter((d: any) => d.source === "genga").length}
              </b>
            </span>
            <span>
              中割{" "}
              <b className="mono">
                {(artifact.drawings || []).filter((d: any) => d.source !== "genga").length}
              </b>
            </span>
          </div>
          <div className="art-grid art-grid--dense">
            {(artifact.drawings || []).slice(0, 12).map((d: any) => (
              <Figure key={d.drawing_ref} pid={pid} src={d.file} caption={d.drawing_ref} sub={d.source === "genga" ? "原画" : "中割"} />
            ))}
          </div>
          <div className="art-meta">
            <QaBlock qa={qa} />
          </div>
        </>
      )}

      {artifact && stageId === "finish" && (
        <>
          <div className="art-grid art-grid--dense">
            {(artifact.drawings || []).slice(0, 12).map((d: any) => (
              <Figure
                key={d.drawing_ref}
                pid={pid}
                src={(d.files && d.files[0] && d.files[0].file) || ""}
                caption={d.drawing_ref}
                sub={d.palette_checked ? "色指定 ✓" : ""}
              />
            ))}
          </div>
          <div className="art-meta">
            <dl className="kv">
              <div className="kv__row">
                <dt className="kv__k">色指定</dt>
                <dd className="kv__v mono small">{artifact.color_design_ref}</dd>
              </div>
            </dl>
            <QaBlock qa={qa} />
          </div>
        </>
      )}

      {artifact && stageId === "composite" && (
        <>
          {artifact.output_video && (
            <video
              className="art-video"
              controls
              preload="metadata"
              poster={
                artifact.render_plan?.frames_dir
                  ? fileUrl(
                      pid,
                      frameFile(
                        artifact.render_plan.frames_dir,
                        Math.floor((artifact.render_plan.duration_frames || 1) * 0.3),
                      ),
                      rev,
                    )
                  : undefined
              }
              src={fileUrl(pid, artifact.output_video, rev)}
            />
          )}
          <div className="art-meta">
            <dl className="kv">
              <div className="kv__row">
                <dt className="kv__k">渲染规格</dt>
                <dd className="kv__v">
                  {artifact.render_plan?.width}×{artifact.render_plan?.height} · {artifact.render_plan?.fps} fps ·{" "}
                  {artifact.render_plan?.duration_frames} 帧
                </dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">转场 / 字幕</dt>
                <dd className="kv__v">
                  {artifact.render_plan?.transition_in} → {artifact.render_plan?.transition_out} · 字幕{" "}
                  {artifact.render_plan?.subtitle_mode}
                </dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">成片</dt>
                <dd className="kv__v mono small">{artifact.output_video}</dd>
              </div>
              <div className="kv__row">
                <dt className="kv__k">逐帧 PNG</dt>
                <dd className="kv__v mono small">{artifact.render_plan?.frames_dir}</dd>
              </div>
            </dl>
            <QaBlock qa={qa} />
          </div>
        </>
      )}

      {viewStage !== stageId && null}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Frame context panel                                                 */
/* ------------------------------------------------------------------ */

const KIND_LABEL: Record<string, string> = {
  dialogue: "台词",
  monologue: "心声",
  narration: "旁白",
  sfx: "人声 / 效果",
};

function ContextPanel({
  ctx,
  cut,
  hasTimesheet,
  frame,
  fps,
}: {
  ctx: FrameContext | null;
  cut: CutSpec;
  hasTimesheet: boolean;
  frame: number;
  fps: number;
}) {
  return (
    <div className="ctx">
      <div className="ctx__head">
        <div className="ctx__title">此帧信息</div>
        <span className="ctx__frame mono">f{String(frame).padStart(4, "0")}</span>
      </div>

      {cut.atmosphere && (
        <div className="ctx__atmo">
          <span className="ctx__k">氛围</span>
          <span className="ctx__atmo-text">{cut.atmosphere}</span>
        </div>
      )}

      {ctx ? (
        <>
          <div className="ctx__row2">
            <div className="ctx__mini">
              <span className="ctx__k">原画 · 动画</span>
              <span className="mono">{ctx.drawing_ref || "—"}</span>
            </div>
            <div className="ctx__mini" title={`zoom ${ctx.camera.zoom.toFixed(3)} · x ${ctx.camera.x.toFixed(2)} · y ${ctx.camera.y.toFixed(2)}`}>
              <span className="ctx__k">相机</span>
              <span className="mono">×{ctx.camera.zoom.toFixed(2)}</span>
              {(Math.abs(ctx.camera.x) > 0.005 || Math.abs(ctx.camera.y) > 0.005) && (
                <span className="mono ctx__mini-sub">
                  x {ctx.camera.x.toFixed(1)} · y {ctx.camera.y.toFixed(1)}
                </span>
              )}
            </div>
          </div>

          <div className="ctx__block">
            <div className="ctx__k">台词</div>
            {ctx.dialogue.length === 0 ? (
              <div className="ctx__none">此帧无台词</div>
            ) : (
              ctx.dialogue.map((d, i) => (
                <div className={`ctx-line ctx-line--${d.kind}`} key={i}>
                  <div className="ctx-line__meta">
                    <span className="mono">{d.character_id || (d.kind === "narration" ? "旁白" : "—")}</span>
                    <span className="ctx-line__kind">{KIND_LABEL[d.kind] || d.kind}{!d.on_screen ? " · OFF" : ""}</span>
                  </div>
                  <div className="ctx-line__text">「{d.line}」</div>
                  {d.note && <div className="ctx-line__note">{d.note}</div>}
                </div>
              ))
            )}
          </div>

          <div className="ctx__block">
            <div className="ctx__k">SE · 效果音</div>
            {ctx.sfx.length === 0 ? (
              <div className="ctx__none">此帧无效果音</div>
            ) : (
              <div className="ctx__chips">
                {ctx.sfx.map((c, i) => (
                  <span className="cue-chip cue-chip--sfx" key={i} title={c.note}>
                    {c.name}
                    <i className="mono">
                      {c.start_frame}–{c.end_frame}f
                    </i>
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="ctx__block">
            <div className="ctx__k">BGM · 音乐</div>
            {ctx.bgm.length === 0 ? (
              <div className="ctx__none">此帧无 BGM</div>
            ) : (
              ctx.bgm.map((c, i) => (
                <div className="bgm-card" key={i}>
                  <div className="bgm-card__top">
                    <span className="mono bgm-card__id">{c.cue_id}</span>
                    <span className="bgm-card__name">{c.name || "（未命名）"}</span>
                    {c.intensity && <span className="bgm-card__int">{c.intensity}</span>}
                  </div>
                  <div className="bgm-card__mood">{c.mood || "—"}</div>
                  <div className="bgm-card__frames mono">
                    {c.start_frame}–{c.end_frame}f · {tc(c.start_frame, fps)} → {tc(c.end_frame, fps)}
                  </div>
                </div>
              ))
            )}
          </div>
        </>
      ) : (
        <>
          <div className="notice notice--quiet small">
            律表（timesheet）尚未生成 — 以下为分镜里的静态设定，不随帧变化。
          </div>
          {cut.dialogue.length > 0 && (
            <div className="ctx__block">
              <div className="ctx__k">台词</div>
              {cut.dialogue.map((d, i) => (
                <div className={`ctx-line ctx-line--${d.kind}`} key={i}>
                  <div className="ctx-line__meta">
                    <span className="mono">{d.character_id || (d.kind === "narration" ? "旁白" : "—")}</span>
                    <span className="ctx-line__kind">{KIND_LABEL[d.kind] || d.kind}{!d.on_screen ? " · OFF" : ""}</span>
                  </div>
                  <div className="ctx-line__text">「{d.line}」</div>
                  {d.emotion && <div className="ctx-line__note">{d.emotion}</div>}
                </div>
              ))}
            </div>
          )}
          {cut.sfx_cues.length > 0 && (
            <div className="ctx__block">
              <div className="ctx__k">SE · 效果音</div>
              <div className="ctx__chips">
                {cut.sfx_cues.map((c, i) => (
                  <span className="cue-chip cue-chip--sfx" key={i}>
                    {c.name}
                    <i className="mono">
                      {c.start_frame}–{c.end_frame}f
                    </i>
                  </span>
                ))}
              </div>
            </div>
          )}
          {cut.bgm_cues.length > 0 && (
            <div className="ctx__block">
              <div className="ctx__k">BGM · 音乐</div>
              {cut.bgm_cues.map((c, i) => (
                <div className="bgm-card" key={i}>
                  <div className="bgm-card__top">
                    <span className="mono bgm-card__id">{c.cue_id}</span>
                    <span className="bgm-card__name">{c.name || "（未命名）"}</span>
                  </div>
                  <div className="bgm-card__mood">{c.mood || "—"}</div>
                </div>
              ))}
            </div>
          )}
          {cut.dialogue.length === 0 && cut.sfx_cues.length === 0 && cut.bgm_cues.length === 0 && (
            <div className="ctx__none">分镜里没有台词 / SE / BGM 记录。</div>
          )}
        </>
      )}

      {hasTimesheet && (
        <div className="ctx__hint">逐帧信息来自律表 · 拖动下方时间轴或点击表体可查看任意一帧</div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Rail: reviews + production + spec                                   */
/* ------------------------------------------------------------------ */

function ReviewItem({ r }: { r: ReviewRecord }) {
  const info = GATE_BY_KEY[r.gate];
  return (
    <div className={`rev-item ${r.decision === "approve" ? "is-ok" : "is-bad"}`}>
      <div className="rev-item__top">
        <span className="mono rev-item__id">{r.review_id}</span>
        <Tag tone={r.decision === "approve" ? "ok" : "bad"}>
          {r.decision === "approve" ? "通过" : "打回"}
        </Tag>
        <span className="rev-item__gate">{info?.code || r.gate}</span>
        <span className="rev-item__time mono">{r.created_at?.replace("T", " ").slice(5, 16)}</span>
      </div>
      <div className="rev-item__who">
        {r.reviewer || "—"}
        {r.reviewer_role ? ` · ${r.reviewer_role}` : ""}
        {r.target_stage ? <span className="rev-item__target"> → {r.target_stage}</span> : null}
      </div>
      {r.notes && <div className="rev-item__notes">{r.notes}</div>}
      {r.corrections?.length > 0 && (
        <ul className="rev-item__corr">
          {r.corrections.map((c, i) => (
            <li key={i} className={c.severity === "red" ? "is-red" : "is-yellow"}>
              <b>{c.severity === "red" ? "赤" : "黄"}</b>
              {c.drawing_ref && <span className="mono">{c.drawing_ref}</span>}
              <span>{c.instruction}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* 当前工序 bar: what a human should do right now for this cut         */
/* ------------------------------------------------------------------ */

const GATE_STEP_INDEX: Record<string, string> = {
  layout: "第 1 关 / 共 3 关",
  genga: "第 2 关 / 共 3 关",
  cut: "第 3 关 / 共 3 关",
};
const GATE_STAGE_NAME: Record<string, string> = {
  layout: "Layout（构图）",
  genga: "原画 · 律表",
  cut: "成片（合成）",
};

function aiActionFor(
  stage: string,
  cutId: string,
  drawingRef: string,
): { prefill: string; label: string; enabled: boolean } {
  switch (stage) {
    case "layout":
      return { prefill: "把这张 Layout 改成：", label: `让 AI 改 ${cutId} · Layout`, enabled: true };
    case "genga":
      return {
        prefill: `把 ${drawingRef || "G2"} 改成：`,
        label: `让 AI 修 ${cutId} · ${drawingRef || "原画"}`,
        enabled: true,
      };
    case "finish":
      return { prefill: "把人物颜色改得：", label: `让 AI 改 ${cutId} · 上色`, enabled: true };
    case "background":
      return { prefill: "把背景改成：", label: `让 AI 改 ${cutId} · 背景`, enabled: true };
    case "composite":
      return { prefill: "重新合成成片", label: `让 AI 重新合成 ${cutId}`, enabled: true };
    default:
      // 動画（中割）不是可以直接「修一张图」的工序，只能重新生成
      return { prefill: "", label: "", enabled: false };
  }
}

function CutNowBar({
  overview,
  cutId,
  gatesMeta,
  busy,
  drawingRef,
  onQuickApprove,
  onReview,
  onRun,
  onGotoStep,
  onAskAI,
  onSelectCut,
}: {
  pid: string;
  overview: Overview;
  cutId: string;
  gatesMeta: GatesMeta | null;
  busy: boolean;
  drawingRef: string;
  onQuickApprove: (gate: string, cutId: string | null, advance: boolean) => void;
  onReview: (t: ReviewTarget) => void;
  onRun: () => void;
  onGotoStep: (s: "final" | "cuts") => void;
  onAskAI: (prefill: string) => void;
  onSelectCut: (cutId: string) => void;
}) {
  const ep = overview.state.episode;
  const cs = ep.cuts?.[cutId];
  const prog = cutProgress(overview, cutId);
  if (!cs) {
    const gatesOk = ep.gates.storyboard === "approved" && ep.gates.design === "approved";
    return (
      <section className={`nowbar ${gatesOk ? "nowbar--ready" : "nowbar--blocked"}`}>
        <div className="nowbar__main">
          <div className="nowbar__eyebrow">{gatesOk ? "可以开画了" : "还没开工"}</div>
          <div className="nowbar__title">
            {gatesOk
              ? `${cutId} 可以开画了 —— 点「开始作画」创建各个 cut 并生成第一版 Layout`
              : `${cutId} 要等分镜定稿与设定定稿都通过后，才会开始作画。`}
          </div>
        </div>
        {gatesOk ? (
          <div className="nowbar__actions">
            <button className="btn btn--primary" disabled={busy} onClick={onRun}>
              {busy ? <Spinner /> : <IconArrow size={14} />} 开始作画
            </button>
          </div>
        ) : null}
      </section>
    );
  }
  if (cs.locked) {
    return (
      <section className="nowbar nowbar--done">
        <div className="nowbar__main">
          <div className="nowbar__eyebrow">已锁定</div>
          <div className="nowbar__title">{cutId} 已通过全部审核，全片已锁定交付。</div>
        </div>
      </section>
    );
  }
  if (cs.approved) {
    const all = Object.values(ep.cuts || {});
    const nextUnapproved = all.find((c) => !c.approved) || null;
    return (
      <section className="nowbar nowbar--done">
        <div className="nowbar__main">
          <div className="nowbar__eyebrow">已通过 · 这个 cut 做完了</div>
          <div className="nowbar__title">{cutId} 已通过成片审。</div>
        </div>
        <div className="nowbar__actions">
          {nextUnapproved ? (
            <button className="btn btn--primary btn--sm" onClick={() => onSelectCut(nextUnapproved.cut_id)}>
              下一个 cut：{nextUnapproved.cut_id} →
            </button>
          ) : (
            <button className="btn btn--primary btn--sm" onClick={() => onGotoStep("final")}>
              全部 cut 已通过 → 去「编辑 · 终审」
            </button>
          )}
        </div>
      </section>
    );
  }
  const awaiting = cutAwaitingGate(cs);
  if (awaiting) {
    const def = gatesMeta?.gates?.[awaiting];
    const stageName = GATE_STAGE_NAME[awaiting] || awaiting;
    const prefill =
      awaiting === "genga"
        ? `把 ${drawingRef || "G2"} 改成：`
        : awaiting === "layout"
          ? "把这张 Layout 改成："
          : "把人物颜色改得：";
    const aiObject =
      awaiting === "genga" ? `${cutId} · ${drawingRef || "原画"}` : awaiting === "layout" ? `${cutId} · Layout` : `${cutId} · 成片`;
    return (
      <section className="nowbar nowbar--awaiting">
        <div className="nowbar__main">
          <div className="nowbar__eyebrow">
            <span className="nowbar__step">{GATE_STEP_INDEX[awaiting]}</span>
            <span>现在在审：{stageName}</span>
          </div>
          <div className="nowbar__title">
            审阅 {cutId} 的 {stageName} —— 看下面的产物，没问题就通过
          </div>
          <div className="nowbar__sub">
            通过后会自动继续下一个工序，直到下一个要审的地方；有问题点「打回并写修改意见」，或直接让 AI 帮你改。
          </div>
          {def?.checklist?.length ? (
            <details className="nowbar__check">
              <summary>通过前确认这几件事（{def.checklist.length} 项）</summary>
              <ul className="checklist checklist--compact">
                {def.checklist.map((c, i) => (
                  <li key={i}>
                    <span className="checklist__box" />
                    <span>{c}</span>
                  </li>
                ))}
              </ul>
              {def.red_lines?.length ? (
                <ul className="checklist checklist--compact checklist--red" style={{ marginTop: 6 }}>
                  {def.red_lines.map((c, i) => (
                    <li key={i}>
                      <span className="checklist__dash" />
                      <span>红线：{c}</span>
                    </li>
                  ))}
                </ul>
              ) : null}
            </details>
          ) : null}
        </div>
        <div className="nowbar__actions">
          <button className="btn btn--primary" disabled={busy} onClick={() => onQuickApprove(awaiting, cutId, true)}>
            {busy ? <Spinner /> : <IconStamp size={15} />} 通过，并继续下一步
          </button>
          <button className="btn btn--line" disabled={busy} onClick={() => onQuickApprove(awaiting, cutId, false)}>
            仅通过
          </button>
          <button
            className="btn btn--line dock__reject"
            disabled={busy}
            onClick={() => onReview({ gate: awaiting, cutId, mode: "review", initialDecision: "request_changes" })}
          >
            打回并写修改意见…
          </button>
          <button
            className="btn btn--line"
            disabled={busy}
            onClick={() => onAskAI(prefill)}
            title="让 AI 按你的说明修这张图 / 这一幕（会先打开 AI 助手）"
          >
            <IconChat size={14} /> {awaiting === "genga" ? "让 AI 修" : "让 AI 改"} {aiObject}
          </button>
        </div>
      </section>
    );
  }
  let changes: string | null = null;
  for (const g of ["layout", "genga", "cut"]) {
    if (cs.gates?.[g] === "changes_requested") {
      changes = g;
      break;
    }
  }
  if (changes) {
    // Gate E can send back finish / background / composite / … — point the AI at the right artifact
    const rework = changes === "cut" ? cutReworkStage(cs) || "composite" : changes;
    const gateName = GATE_STAGE_NAME[changes] || changes;
    const reworkName = REWORK_STAGE_LABEL[rework] || rework;
    const ai = aiActionFor(rework, cutId, drawingRef);
    return (
      <section className="nowbar nowbar--changes">
        <div className="nowbar__main">
          <div className="nowbar__eyebrow">
            <span className="nowbar__step">已打回</span>
            <span>
              {cutId} · {gateName}
            </span>
          </div>
          <div className="nowbar__title">
            {changes === "cut"
              ? `成片审被打回了 —— 要重做的是「${reworkName}」，改好后重新合成并回到成片审`
              : `${gateName} 被打回了 —— 按评审意见重做，再送审`}
          </div>
          <div className="nowbar__sub">
            具体意见在右下角「评审记录」里；
            {ai.enabled
              ? `可以直接重新生成，也可以让 AI 帮你改${rework === "genga" ? "某一张原画" : rework === "background" ? "背景" : "这一阶段"}。`
              : "动画中割请直接重新生成。"}
          </div>
        </div>
        <div className="nowbar__actions">
          <button className="btn btn--primary" disabled={busy} onClick={onRun}>
            {busy ? <Spinner /> : <IconArrow size={14} />} 重新生成（带评审意见）
          </button>
          {ai.enabled && (
            <button className="btn btn--line" disabled={busy} onClick={() => onAskAI(ai.prefill)}>
              <IconChat size={14} /> {ai.label}
            </button>
          )}
        </div>
      </section>
    );
  }
  const runnable = cutRunnable(cs);
  if (runnable.length > 0) {
    const next = runnable[0];
    const nextLabel: Record<string, string> = {
      layout: "生成 Layout（构图线稿）",
      genga: "生成原画 · 律表（同时画背景）",
      background: "生成背景",
      douga: "生成动画中割",
      finish: "生成上色",
      composite: "合成成片",
    };
    return (
      <section className="nowbar nowbar--ready">
        <div className="nowbar__main">
          <div className="nowbar__eyebrow">
            <span className="nowbar__step">下一步</span>
            <span>
              {cutId} · {prog.label}
            </span>
          </div>
          <div className="nowbar__title">下一步：{nextLabel[next] || next}</div>
          <div className="nowbar__sub">AI 会按分镜、设定与已通过的 Layout / 原画生成；完成后停在下个要审的地方。</div>
        </div>
        <div className="nowbar__actions">
          <button className="btn btn--primary" disabled={busy} onClick={onRun}>
            {busy ? <Spinner /> : <IconArrow size={14} />} {next === "composite" ? "合成成片" : "开始生成"}
          </button>
        </div>
      </section>
    );
  }
  return null;
}

/* ------------------------------------------------------------------ */
/* Main                                                                */
/* ------------------------------------------------------------------ */

export function CutWorkspace({
  pid,
  overview,
  gatesMeta,
  selectedCut,
  busy,
  provider,
  externalRev,
  onSelectCut,
  onReview,
  onQuickApprove,
  onRun,
  onGotoStep,
  onAskAI,
  onRefresh,
  onToast,
  onContextChange,
}: Props) {
  const [cutList, setCutList] = useState<CutListResponse | null>(null);
  const [detail, setDetail] = useState<CutDetailResponse | null>(null);
  const [detailErr, setDetailErr] = useState("");
  const [viewStage, setViewStage] = useState<string | null>(null);
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [showVideo, setShowVideo] = useState(false);
  const [imgErr, setImgErr] = useState(false);
  const [localRev, setLocalRev] = useState(0);

  // production fields
  const [assignee, setAssignee] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [prodNotes, setProdNotes] = useState("");
  const [savingProd, setSavingProd] = useState(false);

  const cuts: CutListEntry[] = cutList?.cuts || [];
  // no explicit selection → open the cut that needs attention (awaiting review / rework / not approved)
  const defaultCut =
    cuts.find((c) => c.state && cutAwaitingGate(c.state)) ||
    cuts.find((c) => c.state && cutReworkStage(c.state)) ||
    cuts.find((c) => c.state && !c.state.approved) ||
    cuts[0];
  const cutId =
    selectedCut && cuts.some((c) => c.cut.cut_id === selectedCut)
      ? selectedCut
      : defaultCut?.cut.cut_id || null;
  const cutEntry = cuts.find((c) => c.cut.cut_id === cutId) || null;

  useEffect(() => {
    let alive = true;
    api
      .cuts(pid)
      .then((r) => {
        if (alive) setCutList(r);
      })
      .catch((e) => {
        if (alive) onToast(e instanceof ApiError ? e.message : String(e), "err");
      });
    return () => {
      alive = false;
    };
  }, [pid, overview.state.updated_at, externalRev, localRev, onToast]);

  useEffect(() => {
    if (!cutId) {
      setDetail(null);
      return;
    }
    let alive = true;
    setDetailErr("");
    api
      .cutDetail(pid, cutId)
      .then((d) => {
        if (alive) setDetail(d);
      })
      .catch((e) => {
        if (!alive) return;
        setDetail(null);
        setDetailErr(e instanceof ApiError ? e.message : String(e));
      });
    return () => {
      alive = false;
    };
  }, [pid, cutId, overview.state.updated_at, externalRev, localRev]);

  const autoStageRef = useRef<string | null>(null);
  useEffect(() => {
    setDetail(null);
    setFrame(0);
    setViewStage(null);
    setShowVideo(false);
    setImgErr(false);
    setPlaying(false);
    autoStageRef.current = null;
  }, [cutId]);

  const cutDuration = detail?.cut.duration_frames || 1;

  // First time a cut's detail arrives: start ~30% in (skips fade-in blacks and
  // usually lands on an interesting drawing); later refreshes just clamp.
  const framedCut = useRef<string | null>(null);
  useEffect(() => {
    if (!detail) return;
    const dur = detail.cut.duration_frames;
    const cid = detail.cut.cut_id;
    if (framedCut.current !== cid) {
      framedCut.current = cid;
      setFrame(Math.max(0, Math.min(dur - 1, Math.floor(dur * 0.3))));
      // if the self-check pinned an open issue on a specific drawing, open on that drawing's first frame
      const tsRaw = detail.artifacts?.genga?.timesheet as Timesheet | undefined;
      const layer = tsRaw?.layers?.find((l) => l.kind === "character") || tsRaw?.layers?.[0];
      api
        .cutIssues(pid, cid)
        .then((book) => {
          if (framedCut.current !== cid) return;
          const it = book.issues.find((i) => i.status === "open" && i.stage === "finish" && i.drawing_ref);
          if (!it) return;
          const cell = layer?.cells.find((c) => c.drawing_ref === it.drawing_ref);
          // middle of the drawing's hold → skips fade-in blacks and lands on a representative frame
          if (cell) setFrame(Math.max(0, Math.min(dur - 1, cell.start + Math.floor(cell.hold / 2))));
        })
        .catch(() => undefined);
    } else {
      setFrame((f) => Math.max(0, Math.min(dur - 1, f)));
    }
    setViewStage((prev) => {
      if (prev) return prev;
      const arts = detail.artifacts || {};
      for (const s of ["composite", "finish", "background", "douga", "genga", "layout"]) {
        if (arts[s]?.artifact) return s;
      }
      return "layout";
    });
    // When a cut gate becomes awaiting review (or moves to the next gate), show the
    // artifact that is under review so the reviewer sees the right panel first.  The same
    // goes for a rejected gate / rework stage (e.g. Gate E targeted 仕上 or 背景).
    const cs = detail.state;
    const ag = cs ? cutAwaitingGate(cs) : null;
    const rw = !ag && cs ? cutReworkStage(cs) : null;
    const autoKey = ag ? `await:${ag}` : rw ? `rework:${rw}` : "";
    const autoStage = ag ? (ag === "layout" ? "layout" : ag === "genga" ? "genga" : "composite") : rw || "";
    if (autoKey && autoStage && autoStageRef.current !== autoKey) {
      autoStageRef.current = autoKey;
      setViewStage(autoStage);
    }
  }, [detail, pid]);

  // sync production draft from loaded state
  const st = detail?.state || null;
  useEffect(() => {
    setAssignee(st?.assignee || "");
    setDueDate(st?.due_date || "");
    setProdNotes(st?.production_notes || "");
  }, [st?.cut_id, st?.assignee, st?.due_date, st?.production_notes]);

  useEffect(() => setImgErr(false), [frame, showVideo, cutId]);

  const ts = (detail?.artifacts?.genga?.timesheet || null) as Timesheet | null;
  const composite = detail?.artifacts?.composite || null;
  const hasComposite = !!composite?.artifact;
  const hasFrames = hasComposite && !!composite?.frames_dir;
  const fps = ts?.fps || overview.format.fps;
  const ctx = useMemo(
    () => (ts && detail ? frameContextAt(ts, detail.cut, frame) : null),
    [ts, detail, frame],
  );
  // nearest key drawing (G*) at or before the current frame — what "修这张原画" refers to
  const activeKeyRef = useMemo(() => {
    const layer = ts?.layers?.find((l) => l.kind === "character") || ts?.layers?.[0];
    if (!layer) return "";
    const keys = [...layer.cells].sort((a, b) => a.start - b.start).filter((c) => !c.drawing_ref.startsWith("I"));
    let pick = keys[0]?.drawing_ref || "";
    for (const k of keys) {
      if (k.start <= frame) pick = k.drawing_ref;
      else break;
    }
    return pick;
  }, [ts, frame]);
  const activeStage = viewStage || "composite";
  const ctxCut = cutId;
  useEffect(() => {
    onContextChange?.({
      cutId: ctxCut,
      stage: activeStage,
      // the selected drawing only identifies a genga sheet; finish edits target all drawings unless a G-ref is typed
      drawingRef: activeStage === "genga" ? activeKeyRef : "",
      frame,
    });
  }, [ctxCut, activeStage, activeKeyRef, frame, onContextChange]);
  // frames/f0000.png and cut_v{n}.mp4 keep stable names across re-renders → bust the browser cache
  const compRev = `${composite?.artifact?.version ?? 0}-${overview.state.updated_at || ""}`;
  const frameUrl = hasFrames ? fileUrl(pid, frameFile(composite.frames_dir, frame), compRev) : "";
  const videoUrl = composite?.output_video ? fileUrl(pid, composite.output_video, compRev) : "";
  const stillUrl = cutEntry?.thumb ? fileUrl(pid, cutEntry.thumb, overview.state.updated_at) : "";

  // frame player
  useEffect(() => {
    if (!playing || !hasFrames || showVideo) return;
    const interval = Math.max(33, Math.round(1000 / (fps || 24)));
    const id = window.setInterval(() => setFrame((f) => (f + 1) % cutDuration), interval);
    return () => window.clearInterval(id);
  }, [playing, hasFrames, showVideo, fps, cutDuration]);

  useEffect(() => {
    if (!hasFrames) setPlaying(false);
  }, [hasFrames]);

  const scrub = (f: number) => {
    setPlaying(false);
    setFrame(Math.max(0, Math.min(cutDuration - 1, f)));
  };

  const prodDirty =
    !!st &&
    (assignee !== (st.assignee || "") ||
      dueDate !== (st.due_date || "") ||
      prodNotes !== (st.production_notes || ""));

  const saveProduction = async () => {
    if (!cutId || !st) return;
    setSavingProd(true);
    try {
      const newState = await api.patchProduction(pid, cutId, {
        assignee,
        due_date: dueDate,
        production_notes: prodNotes,
      });
      setDetail((d) => (d ? { ...d, state: newState } : d));
      onToast("已保存制作信息", "ok");
      onRefresh();
    } catch (e) {
      onToast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setSavingProd(false);
    }
  };

  if (!cutList) {
    return (
      <div className="work work--loading">
        <Spinner size={18} /> 载入 cut 列表…
      </div>
    );
  }

  if (cuts.length === 0) {
    return (
      <div className="work-empty">
        <div className="work-empty__seal">分镜</div>
        <h2>还没有 cut</h2>
        <p>分镜和设定都定稿通过后，各个 cut 就会在这里出现，然后逐 cut 开工。</p>
        <button className="btn btn--line" disabled={busy} onClick={onRun}>
          {busy && <Spinner />} 继续生成 <IconArrow size={14} />
        </button>
      </div>
    );
  }

  const gateStatusOf = (g: string): GateStatus => (st?.gates?.[g] as GateStatus) || "none";
  const reviews = [...(detail?.reviews || [])].reverse();
  const reworkStage = st ? cutReworkStage(st) : null;

  return (
    <div className="work">
      {/* ---------------- left: cut list ---------------- */}
      <aside className="work__list">
        <div className="work__list-head">
          <span className="sec-label">CUT 列表 · {cuts.length}</span>
          <span className="mono small muted">逐 cut 推进</span>
        </div>
        <div className="cutlist">
          {cuts.map((c) => {
            const prog = cutProgress(overview, c.cut.cut_id);
            const stLabel = prog.label;
            const stCls =
              prog.tone === "ok"
                ? "is-ok"
                : prog.tone === "await"
                  ? "is-warn"
                  : prog.tone === "bad"
                    ? "is-bad"
                    : prog.tone === "work"
                      ? "is-work"
                      : "is-none";
            return (
              <button
                key={c.cut.cut_id}
                className={`cutcard ${cutId === c.cut.cut_id ? "is-active" : ""}`}
                onClick={() => onSelectCut(c.cut.cut_id)}
              >
                <div className="cutcard__thumb">
                  {c.thumb ? (
                    <img src={fileUrl(pid, c.thumb, overview.state.updated_at)} alt={c.cut.cut_id} loading="lazy" />
                  ) : (
                    <span className="cutcard__ph mono">{c.cut.cut_id}</span>
                  )}
                  <span className={`cutcard__status ${stCls}`}>{stLabel}</span>
                </div>
                <div className="cutcard__body">
                  <div className="cutcard__top">
                    <span className="mono cutcard__id">{c.cut.cut_id}</span>
                    <span className="mono cutcard__dur">{c.cut.duration_frames}f</span>
                  </div>
                  <div className="cutcard__meta">
                    {c.cut.shot_size} {SHOT_SIZE_LABEL[c.cut.shot_size] || ""} · {c.cut.camera_move}
                  </div>
                  <div className="cutcard__atmo">{c.cut.atmosphere || "—"}</div>
                </div>
              </button>
            );
          })}
        </div>
        <div className="work__list-foot">
          <span className="muted small">分镜已定稿；如需改分镜，请到「画分镜」重新打开 Gate A。</span>
        </div>
      </aside>

      {/* ---------------- center: main ---------------- */}
      <section className="work__main">
        {detailErr && <div className="notice notice--bad">载入 cut 详情失败：{detailErr}</div>}
        {!detail ? (
          <div className="work__loading">
            <Spinner size={18} /> 载入 {cutId}…
          </div>
        ) : (
          <>
            <div className="work-head">
              <div className="work-head__left">
                <div className="work-head__id">
                  <span className="mono work-head__cut">{detail.cut.cut_id}</span>
                  <span className="work-head__order">
                    Cut {detail.cut.order} / {cuts.length}
                  </span>
                  {st?.locked && <Tag tone="ok">已锁定</Tag>}
                  {st?.approved && !st?.locked && <Tag tone="ok">已通过</Tag>}
                </div>
                <div className="work-head__meta">
                  <span className="mono">
                    {detail.cut.duration_frames}f / {(detail.cut.duration_frames / overview.format.fps).toFixed(2)}s
                  </span>
                  <span>
                    {detail.cut.shot_size} · {SHOT_SIZE_LABEL[detail.cut.shot_size] || ""}
                  </span>
                  <span>
                    {ANGLE_LABEL[detail.cut.camera_angle] || detail.cut.camera_angle} · {detail.cut.camera_move}
                  </span>
                  <span>{detail.cut.time_of_day || "—"}</span>
                  <span className="mono">{overview.format.width}×{overview.format.height}</span>
                </div>
                {detail.cut.atmosphere && (
                  <div className="work-head__atmo">
                    <span className="work-head__atmo-k">氛围</span>
                    {detail.cut.atmosphere}
                  </div>
                )}
              </div>
            </div>

            <CutNowBar
              pid={pid}
              overview={overview}
              cutId={cutId || detail.cut.cut_id}
              gatesMeta={gatesMeta}
              busy={busy}
              drawingRef={activeKeyRef}
              onQuickApprove={onQuickApprove}
              onReview={onReview}
              onRun={onRun}
              onGotoStep={onGotoStep}
              onAskAI={onAskAI}
              onSelectCut={onSelectCut}
            />

            <Chain
              detail={detail}
              viewStage={viewStage}
              onViewStage={(s) => setViewStage(s)}
              onReview={onReview}
            />

            {/* 搭建工作台：图层栈 + 搭建进度 + 图上标注 / 自检修复 */}
            <BuildStudio
              pid={pid}
              cutId={detail.cut.cut_id}
              cut={detail.cut}
              frame={frame}
              duration={cutDuration}
              fps={fps}
              provider={provider || "mock"}
              busy={busy}
              revKey={`${compRev}-${localRev}-${detail.artifacts?.finish?.artifact?.version ?? 0}-${detail.artifacts?.genga?.artifact?.version ?? 0}`}
              videoUrl={videoUrl}
              playing={playing}
              onTogglePlay={() => setPlaying((p) => !p)}
              onFrame={scrub}
              onToast={onToast}
              onChanged={() => {
                setLocalRev((r) => r + 1);
                onRefresh();
              }}
              onSelectStep={(sid) => setViewStage(sid === "finish.color" || sid === "finish.shadow" || sid === "finish.highlight" || sid === "finish.line" || sid === "finish.combined" ? "finish" : sid)}
            />

            {ts && <TimesheetGrid ts={ts} frame={frame} onScrub={scrub} />}

            <details className="more-art">
              <summary>
                <span>此帧信息 · 全部产物大图</span>
                <span className="muted small">台词 / 效果音 / 音乐 · 各阶段原图与预检</span>
              </summary>
              <div className="more-art__body">
                <ContextPanel
                  ctx={ctx}
                  cut={detail.cut}
                  hasTimesheet={!!ts}
                  frame={ctx ? ctx.frame : frame}
                  fps={ts?.fps || overview.format.fps}
                />
                <StagePanel pid={pid} detail={detail} viewStage={viewStage} rev={compRev} />
              </div>
            </details>
          </>
        )}
      </section>

      {/* ---------------- right rail ---------------- */}
      {detail && (
        <aside className="work__rail">
          {/* review */}
          <section className="railsec">
            <div className="railsec__title">
              <span className="sec-label">审核点与评审记录</span>
              {st && (
                <span className="mono small muted">
                  {cutId} · {st.approved ? "approved" : "in production"}
                </span>
              )}
            </div>
            {!st ? (
              <div className="notice notice--quiet small">
                这个 cut 还没开工：先通过分镜定稿与设定定稿，进入作画后就能开工。
              </div>
            ) : (
              <>
                <div className="gaterows">
                  {GATE_ROW_DEFS.map(({ gate, label }) => {
                    const g = gateStatusOf(gate);
                    const info = GATE_BY_KEY[gate];
                    return (
                      <div className={`gaterow is-${g}`} key={gate}>
                        <span className="gaterow__badge">{(info?.code || "").replace("Gate ", "")}</span>
                        <div className="gaterow__text">
                          <span className="gaterow__name">{info?.code} · {label}</span>
                          <span className="gaterow__state">
                            {g === "none"
                              ? "未到达"
                              : g === "awaiting_review"
                                ? "待审"
                                : g === "approved"
                                  ? "已通过"
                                  : `已打回${gate === "cut" && reworkStage ? `（重做：${REWORK_STAGE_LABEL[reworkStage] || reworkStage}）` : ""}`}
                            {st.reworks?.[gate] ? ` · 已返工 ${st.reworks[gate]} 次` : ""}
                          </span>
                        </div>
                        <div className="gaterow__act">
                          {g === "awaiting_review" && (
                            <button
                              className="btn btn--primary btn--sm"
                              disabled={busy}
                              onClick={() => onReview({ gate, cutId: cutId!, mode: "review" })}
                            >
                              <IconStamp size={13} /> 评审
                            </button>
                          )}
                          {g === "approved" && (
                            <button
                              className="btn btn--line btn--sm"
                              disabled={busy || st.locked}
                              title={st.locked ? "全片已锁定；请先重新打开 Gate F" : "重新打开此关口并打回"}
                              onClick={() => onReview({ gate, cutId: cutId!, mode: "reopen" })}
                            >
                              重新打开
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
                {st.locked && (
                  <div className="hint" style={{ marginTop: 8 }}>
                    全片已通过 Gate F 并锁定；如需修改，请先在「编辑 · 终审」重新打开 Gate F。
                  </div>
                )}
              </>
            )}

            <div className="railsec__sub">
              <span className="sec-label">评审记录 · {reviews.length}</span>
            </div>
            {reviews.length === 0 ? (
              <div className="muted small">尚无评审记录。</div>
            ) : (
              <div className="revlist">
                {reviews.map((r) => (
                  <ReviewItem r={r} key={r.review_id} />
                ))}
              </div>
            )}
          </section>

          {/* production metadata */}
          <section className="railsec">
            <div className="railsec__title">
              <span className="sec-label">制作管理 · 香盤</span>
              {prodDirty && <span className="railsec__dirty">未保存</span>}
            </div>
            {!st && <div className="notice notice--quiet small">cut 开工后可以在这里记录负责人、截止日与制作备注。</div>}
            <div className="prodform">
              <label className="field">
                <span className="field__label">担当 · 负责人</span>
                <input
                  className="input"
                  value={assignee}
                  disabled={!st}
                  onChange={(e) => setAssignee(e.target.value)}
                  placeholder="如：原画 小林"
                  maxLength={80}
                />
              </label>
              <label className="field">
                <span className="field__label">截止日 · 入稿</span>
                <input
                  className="input"
                  value={dueDate}
                  disabled={!st}
                  onChange={(e) => setDueDate(e.target.value)}
                  placeholder="如：2026-12-30"
                  maxLength={40}
                />
              </label>
              <label className="field">
                <span className="field__label">制作备注</span>
                <textarea
                  className="textarea"
                  rows={2}
                  value={prodNotes}
                  disabled={!st}
                  onChange={(e) => setProdNotes(e.target.value)}
                  placeholder="交接、外包、注意事项…"
                  maxLength={2000}
                />
              </label>
              <button
                className="btn btn--line btn--sm"
                disabled={!st || !prodDirty || savingProd}
                onClick={saveProduction}
              >
                {savingProd && <Spinner />} 保存制作信息
              </button>
            </div>
          </section>

          {/* storyboard spec summary */}
          <section className="railsec">
            <div className="railsec__title">
              <span className="sec-label">分镜设定</span>
            </div>
            <p className="spec-action">{detail.cut.action || "—"}</p>

            {detail.cut.characters.length > 0 && (
              <div className="spec-chars">
                {detail.cut.characters.map((c, i) => (
                  <span className="char-chip" key={i} title={[c.action, c.note].filter(Boolean).join(" · ")}>
                    <b className="mono">{c.character_id}</b>
                    {c.expression && <span>{c.expression}</span>}
                  </span>
                ))}
              </div>
            )}

            {detail.cut.dialogue.length > 0 && (
              <div className="spec-sec">
                <div className="sec-label">台词</div>
                {detail.cut.dialogue.map((d, i) => (
                  <div className="spec-line" key={i}>
                    <span className="spec-line__kind">{KIND_LABEL[d.kind] || d.kind}</span>
                    <span className="mono">{d.character_id || "—"}</span>
                    <span className="spec-line__text">「{d.line}」</span>
                    {d.emotion && <span className="spec-line__em">{d.emotion}</span>}
                  </div>
                ))}
              </div>
            )}

            {(detail.cut.sfx_cues.length > 0 || detail.cut.bgm_cues.length > 0) && (
              <div className="spec-sec">
                <div className="sec-label">声音线索</div>
                {detail.cut.sfx_cues.map((c, i) => (
                  <div className="cue-chip cue-chip--sfx spec-cue" key={`s${i}`}>
                    SE · {c.name}
                    <i className="mono">
                      {c.start_frame}–{c.end_frame}f
                    </i>
                  </div>
                ))}
                {detail.cut.bgm_cues.map((c, i) => (
                  <div className="bgm-card bgm-card--sm" key={`b${i}`}>
                    <div className="bgm-card__top">
                      <span className="mono bgm-card__id">{c.cue_id}</span>
                      <span className="bgm-card__name">{c.name}</span>
                      <span className="bgm-card__frames mono">
                        {c.start_frame}–{c.end_frame}f
                      </span>
                    </div>
                    <div className="bgm-card__mood">{c.mood}</div>
                  </div>
                ))}
              </div>
            )}

            <dl className="kv spec-kv">
              {detail.cut.camera_notes && (
                <div className="kv__row">
                  <dt className="kv__k">运镜</dt>
                  <dd className="kv__v">{detail.cut.camera_notes}</dd>
                </div>
              )}
              {detail.cut.layout_notes && (
                <div className="kv__row">
                  <dt className="kv__k">Layout</dt>
                  <dd className="kv__v">{detail.cut.layout_notes}</dd>
                </div>
              )}
              {detail.cut.performance_notes && (
                <div className="kv__row">
                  <dt className="kv__k">表演</dt>
                  <dd className="kv__v">{detail.cut.performance_notes}</dd>
                </div>
              )}
              {detail.cut.props.length > 0 && (
                <div className="kv__row">
                  <dt className="kv__k">道具</dt>
                  <dd className="kv__v">{detail.cut.props.join("、")}</dd>
                </div>
              )}
              <div className="kv__row">
                <dt className="kv__k">转场</dt>
                <dd className="kv__v mono small">
                  {detail.cut.transition_in} → {detail.cut.transition_out}
                </dd>
              </div>
              {detail.cut.reuse_of && (
                <div className="kv__row">
                  <dt className="kv__k">兼用</dt>
                  <dd className="kv__v mono">{detail.cut.reuse_of}</dd>
                </div>
              )}
              {detail.cut.notes && (
                <div className="kv__row">
                  <dt className="kv__k">备注</dt>
                  <dd className="kv__v">{detail.cut.notes}</dd>
                </div>
              )}
            </dl>
          </section>
        </aside>
      )}
    </div>
  );
}
