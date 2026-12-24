import { useMemo, useState } from "react";
import { cutStatusSummary, NSTATUS_LABEL, statusTone } from "../flow";
import type { CutState, GateStatus, GatesMeta, Overview, ReviewTarget, StageStatus } from "../types";
import { FlowGraph } from "./FlowGraph";
import { NodeDrawer } from "./NodeDrawer";

interface Props {
  overview: Overview;
  gatesMeta: GatesMeta | null;
  busy: boolean;
  initialSelected?: string | null;
  initialCut?: string | null;
  onReview: (target: ReviewTarget) => void;
  onOpenCut: (cutId: string) => void;
  onGotoPreprod: (tab: string) => void;
  onRun: () => void;
}

export function FlowView({
  overview,
  gatesMeta,
  busy,
  initialSelected,
  initialCut,
  onReview,
  onOpenCut,
  onGotoPreprod,
  onRun,
}: Props) {
  const [mode, setMode] = useState<"live" | "blueprint">("live");
  const [viewCut, setViewCut] = useState<string | null>(initialCut ?? null);
  const [selected, setSelected] = useState<string | null>(initialSelected ?? null);

  const ep = overview.state.episode;
  const cutIds = Object.keys(ep.cuts || {});

  // Blueprint mode strips all state so the chart reads as a clean work-flow sheet.
  const blueprintOverview: Overview = useMemo(() => {
    const stages = Object.fromEntries(
      Object.keys(ep.stages).map((k) => [k, "pending"]),
    ) as Record<string, StageStatus>;
    const gates = Object.fromEntries(Object.keys(ep.gates).map((k) => [k, "none"])) as Record<
      string,
      GateStatus
    >;
    const cuts: Record<string, CutState> = {};
    for (const [cid, c] of Object.entries(ep.cuts || {})) {
      cuts[cid] = {
        ...c,
        stages: Object.fromEntries(
          Object.keys(c.stages).map((k) => [k, "pending"]),
        ) as Record<string, StageStatus>,
        gates: Object.fromEntries(Object.keys(c.gates).map((k) => [k, "none"])) as Record<
          string,
          GateStatus
        >,
        approved: false,
        locked: false,
      };
    }
    return {
      ...overview,
      state: {
        ...overview.state,
        episode: { ...ep, stages, gates, cuts, cuts_instantiated: false },
      },
    };
  }, [overview, ep]);

  const graphOverview = mode === "blueprint" ? blueprintOverview : overview;
  const effViewCut = mode === "blueprint" ? null : viewCut;

  return (
    <div className="flow">
      <div className="flow__main">
        <div className="flow__bar">
          <div className="seg">
            <button
              className={`seg__btn ${mode === "live" ? "is-active" : ""}`}
              onClick={() => setMode("live")}
            >
              实时状态
            </button>
            <button
              className={`seg__btn ${mode === "blueprint" ? "is-active" : ""}`}
              onClick={() => setMode("blueprint")}
            >
              蓝图 · 无状态
            </button>
          </div>
          <span className="flow__hint">
            {mode === "live"
              ? "圆形印章 = 人工关口 · 方框 = 自动阶段 · 虚线 = 打回路径"
              : "干净的工序蓝图，适合打印 / 贴墙 / 给新 STAFF 讲解"}
          </span>
        </div>

        <div className="flow__pending">
          <span className="flow__pending-label">待审</span>
          {overview.pending.length > 0 ? (
            <div className="pending-chips">
              {overview.pending.map((p) => (
                <button
                  key={`${p.gate}-${p.cut_id || "ep"}`}
                  className="pending-chip"
                  disabled={busy || mode === "blueprint"}
                  onClick={() => onReview({ gate: p.gate, cutId: p.cut_id, mode: "review" })}
                  title="点击评审 / 签章"
                >
                  <span className="pending-chip__dot" />
                  {p.label}
                  <span className="pending-chip__cta">评审 →</span>
                </button>
              ))}
            </div>
          ) : (
            <span className="flow__pending-none">
              {overview.complete
                ? "无 · 全片已通过 Gate F 并锁定"
                : `无待审关口 · 下一动作：${overview.next || "—"}`}
            </span>
          )}
        </div>

        <div className="flow__canvas">
          <FlowGraph
            overview={graphOverview}
            viewCut={effViewCut}
            selected={selected}
            onSelect={setSelected}
          />
        </div>

        <div className="flow__strip">
          <div className="cutstrip">
            <span className="cutstrip__label">CUT 视图</span>
            <button
              className={`cutpill ${effViewCut === null ? "is-active" : ""}`}
              disabled={mode === "blueprint"}
              onClick={() => setViewCut(null)}
            >
              全部 CUT
              <span className="cutpill__n">{cutIds.length || overview.storyboard?.cut_count || 0}</span>
            </button>
            {(overview.storyboard?.cuts || []).map((c) => {
              const st = cutStatusSummary(overview, c.cut_id);
              const hasCutState = cutIds.includes(c.cut_id);
              return (
                <button
                  key={c.cut_id}
                  className={`cutpill cutpill--cut is-tone-${statusTone(st)} ${effViewCut === c.cut_id ? "is-active" : ""}`}
                  disabled={mode === "blueprint"}
                  onClick={() => {
                    setViewCut(c.cut_id);
                    // jump selection to Gate E of that cut? keep current selection
                  }}
                  title={
                    hasCutState
                      ? `${c.cut_id} · ${NSTATUS_LABEL[st]} · ${c.duration_frames}f · ${c.shot_size}`
                      : `${c.cut_id} · 尚未开工 · ${c.duration_frames}f`
                  }
                >
                  <span className={`cutpill__dot is-${st}`} />
                  <span className="mono">{c.cut_id}</span>
                  <span className="cutpill__meta">{c.duration_frames}f</span>
                </button>
              );
            })}
            {!overview.storyboard && <span className="cutstrip__none">分镜生成后显示各 cut 标签</span>}
          </div>
          <div className="legend">
            <span className="legend__item">
              <i className="legend__sw is-pending" /> 未到达
            </span>
            <span className="legend__item">
              <i className="legend__sw is-work" /> 运行中 / 返工
            </span>
            <span className="legend__item">
              <i className="legend__sw is-awaiting" /> 待审
            </span>
            <span className="legend__item">
              <i className="legend__sw is-done" /> 已通过 / 完成
            </span>
            <span className="legend__item">
              <i className="legend__sw is-changes" /> 已打回
            </span>
          </div>
        </div>
      </div>

      <NodeDrawer
        overview={overview}
        gatesMeta={gatesMeta}
        nodeKey={selected}
        viewCut={effViewCut}
        busy={busy}
        onReview={onReview}
        onOpenCut={onOpenCut}
        onGotoPreprod={onGotoPreprod}
        onRun={onRun}
      />
    </div>
  );
}
