import type { CameraKey, CutSpec, FrameContext, Timesheet } from "./types";

export function cameraAt(keys: CameraKey[], frame: number): { zoom: number; x: number; y: number } {
  if (!keys || keys.length === 0) return { zoom: 1, x: 0, y: 0 };
  const ks = [...keys].sort((a, b) => a.frame - b.frame);
  if (frame <= ks[0].frame) return { zoom: ks[0].zoom, x: ks[0].x, y: ks[0].y };
  const last = ks[ks.length - 1];
  if (frame >= last.frame) return { zoom: last.zoom, x: last.x, y: last.y };
  for (let i = 0; i < ks.length - 1; i++) {
    const a = ks[i];
    const b = ks[i + 1];
    if (a.frame <= frame && frame <= b.frame) {
      if (b.frame === a.frame) return { zoom: b.zoom, x: b.x, y: b.y };
      const t = (frame - a.frame) / (b.frame - a.frame);
      return {
        zoom: a.zoom + (b.zoom - a.zoom) * t,
        x: a.x + (b.x - a.x) * t,
        y: a.y + (b.y - a.y) * t,
      };
    }
  }
  return { zoom: last.zoom, x: last.x, y: last.y };
}

/** Everything active at `frame` — mirrors sakuga.timesheet.frame_context on the backend. */
export function frameContextAt(ts: Timesheet, cut: CutSpec | null, frame: number): FrameContext {
  const f = Math.max(0, Math.min(ts.duration_frames - 1, frame));
  const layer = ts.layers.find((l) => l.kind === "character") || ts.layers[0];
  let drawing_ref = "";
  if (layer) {
    const cells = [...layer.cells].sort((a, b) => a.start - b.start);
    for (const c of cells) {
      if (f >= c.start && f < c.start + c.hold) {
        drawing_ref = c.drawing_ref;
        break;
      }
    }
  }
  const cam = cameraAt(ts.camera_keys, f);
  return {
    frame: f,
    drawing_ref,
    camera: cam,
    dialogue: (ts.dialogue || []).filter((d) => d.start_frame <= f && f < d.end_frame),
    sfx: (ts.sfx_cues || []).filter((c) => c.start_frame <= f && f < c.end_frame),
    bgm: (ts.bgm_cues || []).filter((c) => c.start_frame <= f && f < c.end_frame),
    cut_id: ts.cut_id,
    fps: ts.fps,
    duration_frames: ts.duration_frames,
    atmosphere: cut?.atmosphere || "",
  };
}

export function pad4(n: number): string {
  return String(Math.trunc(n)).padStart(4, "0");
}

export function frameFile(framesDir: string, frame: number): string {
  return `${framesDir.replace(/\/+$/, "")}/f${pad4(frame)}.png`;
}

export function tc(frame: number, fps: number): string {
  const sec = Math.floor(frame / fps);
  const ff = frame % fps;
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}:${String(ff).padStart(2, "0")}`;
}
