import { Fragment, useMemo, useRef } from "react";
import type { Timesheet } from "../types";

interface Props {
  ts: Timesheet;
  frame: number;
  onScrub: (frame: number) => void;
}

const DIALOGUE_KIND_LABEL: Record<string, string> = {
  dialogue: "",
  monologue: "心声",
  narration: "旁白",
  sfx: "人声",
};

const BAR_TOP = 4;
const BAR_H = 17;
const BAR_STEP = 20;

/** Greedy lane packing so overlapping bars stack instead of covering each other. */
function packLanes<T>(items: T[], startOf: (t: T) => number, endOf: (t: T) => number) {
  const rowEnds: number[] = [];
  const placed = items.map((item) => {
    const s = startOf(item);
    let row = rowEnds.findIndex((end) => end <= s);
    if (row === -1) {
      row = rowEnds.length;
      rowEnds.push(-Infinity);
    }
    rowEnds[row] = Math.max(rowEnds[row], endOf(item));
    return { item, row };
  });
  const rows = Math.max(1, rowEnds.length);
  return { rows, placed };
}

function laneHeight(rows: number): number {
  return BAR_TOP * 2 + rows * BAR_H + (rows - 1) * (BAR_STEP - BAR_H);
}

export function TimesheetGrid({ ts, frame, onScrub }: Props) {
  const N = Math.max(1, ts.duration_frames);
  const lanesRef = useRef<HTMLDivElement>(null);
  const dragging = useRef(false);

  const step = N <= 48 ? 6 : N <= 144 ? 12 : 24;
  const ticks: number[] = [];
  for (let f = 0; f <= N; f += step) ticks.push(f);
  if (ticks[ticks.length - 1] !== N) ticks.push(N);

  const layer = useMemo(
    () => ts.layers.find((l) => l.kind === "character") || ts.layers[0] || null,
    [ts],
  );
  const cells = useMemo(
    () => (layer ? [...layer.cells].sort((a, b) => a.start - b.start) : []),
    [layer],
  );

  const pct = (f: number) => `${(f / N) * 100}%`;

  const frameFromX = (clientX: number): number => {
    const el = lanesRef.current;
    if (!el) return frame;
    const gridRect = el.getBoundingClientRect();
    const firstLane = el.querySelector(".ts__lane--action") as HTMLElement | null;
    const laneRect = firstLane ? firstLane.getBoundingClientRect() : null;
    const left = laneRect ? laneRect.left : gridRect.left + 84;
    const width = laneRect ? laneRect.width : gridRect.width - 84;
    if (width <= 0) return frame;
    const ratio = (clientX - left) / width;
    return Math.max(0, Math.min(N - 1, Math.floor(ratio * N)));
  };

  const onDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    dragging.current = true;
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
    onScrub(frameFromX(e.clientX));
  };
  const onMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging.current) return;
    onScrub(frameFromX(e.clientX));
  };
  const onUp = (e: React.PointerEvent<HTMLDivElement>) => {
    dragging.current = false;
    try {
      e.currentTarget.releasePointerCapture(e.pointerId);
    } catch {
      /* ignore */
    }
  };

  const cellsOut: React.ReactNode[] = [];
  cells.forEach((c, i) => {
    const isKey = !c.drawing_ref.startsWith("I");
    // In-between refs look like "I000-031-07"; only the tail index fits in a
    // 3-frame cell, the full ref stays in the tooltip.
    const label = isKey ? c.drawing_ref : `I${c.drawing_ref.split("-").pop() || ""}`;
    cellsOut.push(
      <div
        key={i}
        className={`ts__cell ${isKey ? "ts__cell--key" : "ts__cell--inb"} ${
          frame >= c.start && frame < c.start + c.hold ? "is-active" : ""
        }`}
        style={{ left: pct(c.start), width: pct(c.hold) }}
        title={`${c.drawing_ref} · 第 ${c.start} 帧起，保持 ${c.hold} 帧${c.note ? " · " + c.note : ""}`}
      >
        {label}
      </div>,
    );
  });

  const dialoguePack = packLanes(ts.dialogue || [], (d) => d.start_frame, (d) => d.end_frame);
  const sfxPack = packLanes(ts.sfx_cues || [], (c) => c.start_frame, (c) => c.end_frame);
  const bgmPack = packLanes(ts.bgm_cues || [], (c) => c.start_frame, (c) => c.end_frame);

  const barStyle = (start: number, end: number, row: number) => ({
    left: pct(start),
    width: pct(end - start),
    top: BAR_TOP + row * BAR_STEP,
    height: BAR_H,
  });

  const dialogueBars = dialoguePack.placed.map(({ item: d, row }, i) => {
    const cls = d.kind === "dialogue" ? "ts__bar--dialogue" : "ts__bar--monologue";
    const active = d.start_frame <= frame && frame < d.end_frame;
    return (
      <div
        key={i}
        className={`ts__bar ${cls} ${active ? "is-active" : ""}`}
        style={barStyle(d.start_frame, d.end_frame, row)}
        title={`${d.character_id || (d.kind === "narration" ? "旁白" : "")}：「${d.line}」\n${d.start_frame}–${d.end_frame} 帧 · ${d.kind}${d.on_screen ? "" : " · OFF-screen"}`}
      >
        <span className="ts__bar-text">
          {DIALOGUE_KIND_LABEL[d.kind] ? `［${DIALOGUE_KIND_LABEL[d.kind]}］` : ""}
          {d.line}
        </span>
      </div>
    );
  });

  const sfxBars = sfxPack.placed.map(({ item: c, row }, i) => {
    const active = c.start_frame <= frame && frame < c.end_frame;
    return (
      <div
        key={i}
        className={`ts__bar ts__bar--sfx ${active ? "is-active" : ""}`}
        style={barStyle(c.start_frame, c.end_frame, row)}
        title={`SE ${c.name} · ${c.start_frame}–${c.end_frame} 帧${c.note ? " · " + c.note : ""}`}
      >
        <span className="ts__bar-text">{c.name}</span>
      </div>
    );
  });

  const bgmBars = bgmPack.placed.map(({ item: c, row }, i) => {
    const active = c.start_frame <= frame && frame < c.end_frame;
    return (
      <div
        key={i}
        className={`ts__bar ts__bar--bgm ${active ? "is-active" : ""}`}
        style={barStyle(c.start_frame, c.end_frame, row)}
        title={`BGM ${c.cue_id}「${c.name}」· ${c.start_frame}–${c.end_frame} 帧\n氛围：${c.mood}${c.intensity ? " · 强度 " + c.intensity : ""}${c.note ? "\n" + c.note : ""}`}
      >
        <span className="ts__bar-text">
          <b className="mono">{c.cue_id}</b> {c.name}
        </span>
      </div>
    );
  });

  const camText = (ts.camera_keys || [])
    .map((k) => `f${k.frame} · ×${Number(k.zoom).toFixed(2)}${k.x || k.y ? ` (${k.x},${k.y})` : ""}`)
    .join("   →   ");

  const has = (arr: unknown[] | undefined | null) => !!arr && arr.length > 0;

  return (
    <div className="ts">
      <div className="ts__head">
        <div className="ts__title">
          <span className="ts__title-cn">律表</span>
          <span className="ts__title-en mono">TIMESHEET · {ts.cut_id}</span>
          <span className="ts__ver mono">v{ts.version}</span>
        </div>
        <div className="ts__sub">
          {ts.exposure_summary || `${N} 帧 · ${ts.fps} fps`}
          <span className="ts__sub-sep">·</span>
          点击或拖动表体可逐帧查看
        </div>
      </div>

      <div
        className="ts__grid"
        ref={lanesRef}
        style={{ ["--pct" as string]: (frame + 0.5) / N }}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
      >
        {/* ruler */}
        <div className="ts__label ts__label--ruler">FRAME</div>
        <div className="ts__lane ts__lane--ruler">
          <div className="ts__ticks">
            {ticks.map((t) => (
              <span key={t} className="ts__tick" style={{ left: pct(t) }}>
                <i />
                <em className="mono">{t}</em>
              </span>
            ))}
          </div>
        </div>

        {/* action / drawings */}
        <div className="ts__label">
          <span className="ts__label-cn">原画 · 动画</span>
          <span className="ts__label-en mono">{layer?.layer_id || "A"}</span>
        </div>
        <div className="ts__lane ts__lane--action">{cellsOut}</div>

        {/* dialogue */}
        <div className="ts__label">
          <span className="ts__label-cn">台词</span>
          <span className="ts__label-en mono">LINE</span>
        </div>
        <div className="ts__lane ts__lane--dialogue" style={{ height: laneHeight(dialoguePack.rows) }}>
          {has(dialogueBars) ? dialogueBars : <span className="ts__none">（本 cut 无台词）</span>}
        </div>

        {/* SE */}
        <div className="ts__label">
          <span className="ts__label-cn">効果音</span>
          <span className="ts__label-en mono">SE</span>
        </div>
        <div className="ts__lane ts__lane--sfx" style={{ height: laneHeight(sfxPack.rows) }}>
          {has(sfxBars) ? sfxBars : <span className="ts__none">—</span>}
        </div>

        {/* BGM */}
        <div className="ts__label">
          <span className="ts__label-cn">音楽</span>
          <span className="ts__label-en mono">BGM</span>
        </div>
        <div className="ts__lane ts__lane--bgm" style={{ height: laneHeight(bgmPack.rows) }}>
          {has(bgmBars) ? bgmBars : <span className="ts__none">—</span>}
        </div>

        {/* camera */}
        <div className="ts__label">
          <span className="ts__label-cn">相机</span>
          <span className="ts__label-en mono">CAM</span>
        </div>
        <div className="ts__lane ts__lane--camera">
          {(ts.camera_keys || []).map((k, i) => (
            <span
              key={i}
              className={`ts__camkey ${frame >= k.frame ? "is-past" : ""}`}
              style={{ left: pct(Math.min(N, k.frame)) }}
              title={`第 ${k.frame} 帧 · zoom ${k.zoom}${k.note ? " · " + k.note : ""}`}
            />
          ))}
          <span className="ts__camtext mono">{camText || "固定"}</span>
        </div>

        {/* playhead overlay */}
        <div className="ts__playhead">
          <span className="ts__playhead-flag mono">{frame}</span>
        </div>
      </div>

      <div className="ts__foot">
        <span className="ts__legend">
          <i className="ts__lg ts__lg--key" /> 原画 G*
          <i className="ts__lg ts__lg--inb" /> 中割 I*
          <i className="ts__lg ts__lg--dlg" /> 台词
          <i className="ts__lg ts__lg--sfx" /> SE
          <i className="ts__lg ts__lg--bgm" /> BGM
        </span>
      </div>
    </div>
  );
}
