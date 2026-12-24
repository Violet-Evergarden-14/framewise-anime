import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  FLOW_GATES,
  FLOW_NODES,
  FLOW_STAGES,
  NSTATUS_LABEL,
  edgeMarker,
  edgeToneClass,
  nodeStatus,
  type FlowGateNode,
  type FlowStageNode,
  type NStatus,
} from "../flow";
import type { Overview } from "../types";
import { IconFit, IconMinus, IconPlus } from "./Icons";

const VB_W = 1400;
const VB_H = 780;
const K_MIN = 0.6;
const K_MAX = 2.6;

interface Props {
  overview: Overview;
  viewCut: string | null;
  selected: string | null;
  onSelect: (key: string | null) => void;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function corners(x: number, y: number, w: number, h: number): string {
  const o = 4;
  const l = 8;
  return [
    `M ${x - o} ${y - o + l} V ${y - o} H ${x - o + l}`,
    `M ${x + w + o - l} ${y - o} H ${x + w + o} V ${y - o + l}`,
    `M ${x + w + o} ${y + h + o - l} V ${y + h + o} H ${x + w + o - l}`,
    `M ${x + o + l} ${y + h + o} H ${x + o} V ${y + h + o - l}`,
  ].join(" ");
}

function Edge({
  d,
  status = "pending",
  kind = "main",
}: {
  d: string;
  status?: NStatus;
  kind?: "main" | "rework" | "bare";
}) {
  if (kind === "bare") {
    return <path className={`fg-edge ${edgeToneClass(status)} fg-edge--bare`} d={d} />;
  }
  if (kind === "rework") {
    const active = status === "changes";
    return (
      <path
        className={`fg-edge fg-edge--rework ${active ? "is-active" : "is-idle"}`}
        d={d}
        markerEnd={active ? "url(#arr-bad)" : "url(#arr)"}
      />
    );
  }
  return <path className={`fg-edge ${edgeToneClass(status)}`} d={d} markerEnd={edgeMarker(status)} />;
}

function StageNodeView({
  n,
  status,
  selected,
  onSelect,
}: {
  n: FlowStageNode;
  status: NStatus;
  selected: boolean;
  onSelect: (key: string) => void;
}) {
  const compact = n.h < 62;
  const codeY = n.y + (compact ? 16 : 18);
  const titleY = n.y + (compact ? 34 : 38);
  const jpY = n.y + (compact ? 48 : 54);
  return (
    <g
      className={`fg-node is-${status} ${selected ? "is-selected" : ""}`}
      role="button"
      tabIndex={0}
      aria-label={`${n.code} ${n.title} · ${NSTATUS_LABEL[status]}`}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(n.key);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(n.key);
        }
      }}
    >
      <rect className="fg-node__box" x={n.x} y={n.y} width={n.w} height={n.h} rx={3} />
      <rect className="fg-node__strip" x={n.x} y={n.y + 3} width={3.5} height={n.h - 6} rx={1.5} />
      <text className="fg-t-code" x={n.x + 14} y={codeY}>
        {n.code}
      </text>
      <text className="fg-t-status" x={n.x + n.w - 10} y={codeY} textAnchor="end">
        {NSTATUS_LABEL[status]}
      </text>
      <text className="fg-t-title" x={n.x + 14} y={titleY}>
        {n.title}
      </text>
      <text className="fg-t-jp" x={n.x + 14} y={jpY}>
        {n.jp}
      </text>
      {selected && <path className="fg-sel" d={corners(n.x, n.y, n.w, n.h)} />}
    </g>
  );
}

function GateNodeView({
  g,
  status,
  selected,
  onSelect,
}: {
  g: FlowGateNode;
  status: NStatus;
  selected: boolean;
  onSelect: (key: string) => void;
}) {
  const labelY = g.labelPos === "below" ? g.cy + g.r + 14 : g.cy - g.r - 8;
  return (
    <g
      className={`fg-gate is-${status} ${selected ? "is-selected" : ""}`}
      role="button"
      tabIndex={0}
      aria-label={`${g.code} ${g.title} · ${NSTATUS_LABEL[status]}`}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(g.key);
      }}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(g.key);
        }
      }}
    >
      <circle className="fg-gate__pulse" cx={g.cx} cy={g.cy} r={g.r + 6} />
      <circle className="fg-gate__disc" cx={g.cx} cy={g.cy} r={g.r} />
      <circle className="fg-gate__inner" cx={g.cx} cy={g.cy} r={g.r - 5} />
      <text className="fg-gate__sym" x={g.cx} y={g.cy + 5.5} textAnchor="middle">
        {g.sym}
      </text>
      <text className="fg-gate__label" x={g.cx} y={labelY} textAnchor="middle">
        {g.code}
      </text>
      {selected && <circle className="fg-gate__sel" cx={g.cx} cy={g.cy} r={g.r + 4.5} />}
    </g>
  );
}

function NoteBox({
  x,
  y,
  w,
  h,
  title,
  sub,
  status,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
  sub: string;
  status: NStatus;
}) {
  return (
    <g className={`fg-note is-${status}`}>
      <rect className="fg-note__box" x={x} y={y} width={w} height={h} rx={2} />
      <text className="fg-note__title" x={x + 12} y={y + 23}>
        {title}
      </text>
      <text className="fg-note__sub" x={x + 12} y={y + 41}>
        {sub}
      </text>
    </g>
  );
}

export function FlowGraph({ overview, viewCut, selected, onSelect }: Props) {
  const ep = overview.state.episode;
  const svgRef = useRef<SVGSVGElement>(null);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ px: number; py: number; vx: number; vy: number; moved: boolean } | null>(null);
  const movedRef = useRef(false);

  const statuses = useMemo(() => {
    const out: Record<string, NStatus> = {};
    for (const n of FLOW_NODES) out[n.key] = nodeStatus(ep, viewCut, n);
    return out;
  }, [ep, viewCut]);

  const s = (key: string): NStatus => statuses[key] || "pending";
  const allCuts = ep.cuts_instantiated ? Object.values(ep.cuts || {}) : [];
  const allCutsApproved = allCuts.length > 0 && allCuts.every((c) => c.approved);

  // Join of Gate A + Gate B → instantiate note
  const abJoin: NStatus = (() => {
    const a = s("ga");
    const b = s("gb");
    if (a === "changes" || b === "changes") return "changes";
    if (a === "awaiting" || b === "awaiting") return "awaiting";
    if (a === "approved" && b === "approved") return "done";
    return "pending";
  })();
  const instantiateNoteStatus: NStatus = ep.cuts_instantiated
    ? "done"
    : abJoin === "done"
      ? "awaiting"
      : abJoin;

  const toVB = useCallback((clientX: number, clientY: number) => {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const r = svg.getBoundingClientRect();
    const scale = Math.min(r.width / VB_W, r.height / VB_H);
    const offX = (r.width - VB_W * scale) / 2;
    const offY = (r.height - VB_H * scale) / 2;
    return { x: (clientX - r.left - offX) / scale, y: (clientY - r.top - offY) / scale };
  }, []);

  // native wheel listener so preventDefault works (non-passive)
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const p = toVB(e.clientX, e.clientY);
      setView((v) => {
        const nk = clamp(v.k * Math.exp(-e.deltaY * 0.0012), K_MIN, K_MAX);
        const fx = (p.x - v.x) / v.k;
        const fy = (p.y - v.y) / v.k;
        return { k: nk, x: p.x - fx * nk, y: p.y - fy * nk };
      });
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [toVB]);

  const onPointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return;
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
    drag.current = { px: e.clientX, py: e.clientY, vx: view.x, vy: view.y, moved: false };
    movedRef.current = false;
  };

  const onPointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.px;
    const dy = e.clientY - d.py;
    if (!d.moved && Math.abs(dx) + Math.abs(dy) > 4) {
      d.moved = true;
      setDragging(true);
    }
    if (!d.moved) return;
    const r = svgRef.current?.getBoundingClientRect();
    if (!r) return;
    const scale = Math.min(r.width / VB_W, r.height / VB_H);
    setView((v) => ({ ...v, x: d.vx + dx / scale, y: d.vy + dy / scale }));
  };

  const endDrag = (e: React.PointerEvent<SVGSVGElement>) => {
    const d = drag.current;
    if (d?.moved) {
      movedRef.current = true;
      setDragging(false);
    }
    drag.current = null;
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
  };

  const zoomBy = (factor: number) => {
    setView((v) => {
      const nk = clamp(v.k * factor, K_MIN, K_MAX);
      const cx = VB_W / 2;
      const cy = VB_H / 2;
      const fx = (cx - v.x) / v.k;
      const fy = (cy - v.y) / v.k;
      return { k: nk, x: cx - fx * nk, y: cy - fy * nk };
    });
  };

  const handleSelect = (key: string | null) => {
    if (movedRef.current) {
      movedRef.current = false;
      return;
    }
    onSelect(key);
  };

  const loopGc = s("gc");
  const loopGd = s("gd");
  const loopGe = s("ge");

  return (
    <div className="fg-wrap">
      <svg
        ref={svgRef}
        className={`fg-svg ${dragging ? "is-dragging" : ""}`}
        viewBox={`0 0 ${VB_W} ${VB_H}`}
        preserveAspectRatio="xMidYMid meet"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onClick={() => handleSelect(null)}
      >
        <defs>
          <pattern id="fg-dots" width="26" height="26" patternUnits="userSpaceOnUse">
            <circle className="fg-dot" cx="2" cy="2" r="1.1" />
          </pattern>
          {(
            [
              ["arr", "n"],
              ["arr-ok", "ok"],
              ["arr-acc", "acc"],
              ["arr-bad", "bad"],
              ["arr-blue", "blue"],
            ] as const
          ).map(([id, tone]) => (
            <marker
              key={id}
              id={id}
              viewBox="0 0 10 10"
              refX="8.2"
              refY="5"
              markerWidth="6.5"
              markerHeight="6.5"
              orient="auto-start-reverse"
            >
              <path className={`mk mk--${tone}`} d="M 0.8 1.4 L 8.4 5 L 0.8 8.6" />
            </marker>
          ))}
        </defs>

        {/* drafting-paper dot grid (fixed while the graph pans) */}
        <rect x="0" y="0" width={VB_W} height={VB_H} fill="url(#fg-dots)" />

        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {/* band captions & rules */}
          <text className="fg-band" x={28} y={37}>
            01 · 前期制作 PRE-PRODUCTION
          </text>
          <line className="fg-rule" x1={24} y1={232} x2={1376} y2={232} />
          <text className="fg-band" x={28} y={254}>
            02 · 作画 CUT PRODUCTION
          </text>
          <line className="fg-rule" x1={24} y1={568} x2={1376} y2={568} />
          <text className="fg-band" x={28} y={592}>
            03 · 编辑 POST
          </text>

          {/* ---------------- edges: pre-production ---------------- */}
          <Edge d="M 190 104 H 219" status={s("p1")} />
          <Edge d="M 261 104 H 290" status={s("g1")} />
          <Edge d="M 454 104 H 486" status={s("p2")} />
          <Edge d="M 618 104 H 647" status={s("p3")} />
          <Edge d="M 689 104 H 704 V 75 H 718" status={s("g2")} />
          <Edge d="M 689 104 H 704 V 145 H 718" status={s("g2")} />
          <Edge d="M 868 75 H 882" status={s("p4")} />
          <Edge d="M 868 145 H 882" status={s("p5")} />
          <Edge d="M 922 76 H 944 V 112" status={s("ga")} kind="bare" />
          <Edge d="M 922 145 H 944 V 112" status={s("gb")} kind="bare" />
          <Edge d="M 944 112 H 958" status={abJoin} />

          {/* ---------------- edges: cut production ---------------- */}
          <Edge d="M 190 332 H 219" status={s("c1")} />
          <Edge d="M 261 332 H 292" status={s("gc")} />
          <Edge d="M 460 332 H 489" status={s("c2")} />
          <Edge d="M 531 332 H 562" status={s("gd")} />
          <Edge d="M 698 332 H 730" status={s("c3")} />
          <Edge d="M 866 332 H 898" status={s("c4")} />
          <Edge d="M 1048 332 H 1077" status={s("c6")} />
          <Edge d="M 1119 332 H 1130" status={s("ge")} />
          <Edge d="M 276 332 V 458 H 292" status={s("gc")} />
          <Edge d="M 460 458 H 973 V 364" status={s("c5")} />

          {/* rework loops */}
          <Edge d="M 240 353 V 386 H 115 V 364" status={loopGc} kind="rework" />
          <Edge d="M 510 353 V 386 H 376 V 364" status={loopGd} kind="rework" />
          <Edge d="M 1098 311 V 280 H 376 V 300" status={loopGe} kind="rework" />
          <text className="fg-t-elabel" x={177} y={381} textAnchor="middle">
            打回
          </text>
          <text className="fg-t-elabel" x={443} y={381} textAnchor="middle">
            打回
          </text>
          <text className="fg-t-elabel" x={737} y={274} textAnchor="middle">
            打回 · 按 target_stage 回退（默认仅重做合成）
          </text>

          {/* ---------------- edges: post ---------------- */}
          <Edge d="M 1246 360 V 600 H 973 V 640" status={allCutsApproved ? "approved" : "pending"} />
          <text className="fg-t-elabel" x={1110} y={593} textAnchor="middle">
            全部 cut 通过 Gate E → 全片编辑
          </text>
          <Edge d="M 1048 671 H 1077" status={s("asm")} />
          <Edge d="M 1119 671 H 1130" status={s("gf")} />

          {/* ---------------- note boxes ---------------- */}
          <NoteBox
            x={958}
            y={84}
            w={206}
            h={56}
            title="分镜 + 设定通过 → cut 开工"
            sub="「继续生成」时创建 cut 并解锁作画"
            status={instantiateNoteStatus}
          />
          <NoteBox
            x={1130}
            y={304}
            w={236}
            h={56}
            title="Gate E 通过 → cut 完成"
            sub="approved · 等待全部 cut 进入全片编辑"
            status={s("ge")}
          />
          <NoteBox
            x={1130}
            y={643}
            w={236}
            h={56}
            title="Gate F 通过 → 全片锁定"
            sub="episode.mp4 · dialogue_timing · 全片 QC 归档"
            status={s("gf")}
          />

          {/* ---------------- nodes ---------------- */}
          {FLOW_STAGES.map((n) => (
            <StageNodeView
              key={n.key}
              n={n}
              status={s(n.key)}
              selected={selected === n.key}
              onSelect={(k) => handleSelect(k)}
            />
          ))}
          {FLOW_GATES.map((g) => (
            <GateNodeView
              key={g.key}
              g={g}
              status={s(g.key)}
              selected={selected === g.key}
              onSelect={(k) => handleSelect(k)}
            />
          ))}
        </g>
      </svg>

      <div className="fg-zoom">
        <button className="btn btn--ghost btn--icon" onClick={() => zoomBy(1.25)} title="放大" aria-label="放大">
          <IconPlus size={15} />
        </button>
        <button className="btn btn--ghost btn--icon" onClick={() => zoomBy(0.8)} title="缩小" aria-label="缩小">
          <IconMinus size={15} />
        </button>
        <button
          className="btn btn--ghost btn--icon"
          onClick={() => setView({ x: 0, y: 0, k: 1 })}
          title="复位视图"
          aria-label="复位视图"
        >
          <IconFit size={15} />
        </button>
        <span className="fg-zoom__pct mono">{Math.round(view.k * 100)}%</span>
      </div>
    </div>
  );
}
