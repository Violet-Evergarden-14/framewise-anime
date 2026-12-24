"""Pure helpers for reading the frame-accurate timesheet (律表)."""

from __future__ import annotations

from .models import CameraKey, Timesheet, TimesheetLayer


def expand_layer(layer: TimesheetLayer) -> list[str]:
    """Return a per-frame list of drawing refs for a layer."""
    total = sum(c.hold for c in layer.cells)
    out: list[str] = []
    for cell in sorted(layer.cells, key=lambda c: c.start):
        out.extend([cell.drawing_ref] * cell.hold)
    if len(out) != total:  # pragma: no cover - defensive
        raise ValueError("timesheet layer cells overlap")
    return out


def find_layer(ts: Timesheet, layer_id: str | None = None) -> TimesheetLayer | None:
    if layer_id:
        for layer in ts.layers:
            if layer.layer_id == layer_id:
                return layer
        return None
    for layer in ts.layers:
        if layer.kind == "character":
            return layer
    return None


def expand_character(ts: Timesheet, layer_id: str | None = None) -> list[str]:
    layer = find_layer(ts, layer_id)
    if layer is None:
        return [""] * ts.duration_frames
    frames = expand_layer(layer)
    if len(frames) != ts.duration_frames:  # pragma: no cover - validated in model
        raise ValueError("character layer does not cover the cut duration")
    return frames


def default_camera_key(duration_frames: int) -> list[CameraKey]:
    return [CameraKey(frame=0, zoom=1.0), CameraKey(frame=max(0, duration_frames - 1), zoom=1.0)]


def camera_at(keys: list[CameraKey], frame: int) -> tuple[float, float, float]:
    """Linearly interpolate (zoom, x, y) at ``frame``."""
    if not keys:
        return 1.0, 0.0, 0.0
    ks = sorted(keys, key=lambda k: k.frame)
    if frame <= ks[0].frame:
        k = ks[0]
        return k.zoom, k.x, k.y
    if frame >= ks[-1].frame:
        k = ks[-1]
        return k.zoom, k.x, k.y
    for a, b in zip(ks, ks[1:]):
        if a.frame <= frame <= b.frame:
            if b.frame == a.frame:
                return b.zoom, b.x, b.y
            t = (frame - a.frame) / (b.frame - a.frame)
            return (
                a.zoom + (b.zoom - a.zoom) * t,
                a.x + (b.x - a.x) * t,
                a.y + (b.y - a.y) * t,
            )
    return ks[-1].zoom, ks[-1].x, ks[-1].y  # pragma: no cover


def summarise_cadence(layer: TimesheetLayer, fps: int) -> str:
    """Human-readable exposure summary, e.g. ``mostly 3-frame (3コマ打ち)``."""
    holds: dict[int, int] = {}
    for c in layer.cells:
        holds[c.hold] = holds.get(c.hold, 0) + 1
    if not holds:
        return ""
    main = max(holds, key=holds.get)
    cn = "一二三四五六七八"[main - 1] if 1 <= main <= 8 else str(main)
    return f"{main}-frame hold（一拍{cn}）, {fps} fps"


def frame_context(ts: Timesheet, frame: int) -> dict:
    """Everything that is active at ``frame``: drawing ref, camera, dialogue, SFX, BGM.

    This is what the web UI shows under a drawing / scrubbed frame — the same
    cut-level timing data is used for every frame instead of duplicating text
    onto each image.
    """
    if frame < 0 or frame >= ts.duration_frames:
        raise ValueError(f"frame {frame} out of range [0, {ts.duration_frames})")
    layer = find_layer(ts)
    drawing_ref = ""
    if layer is not None:
        frames = expand_layer(layer)
        if frame < len(frames):
            drawing_ref = frames[frame]
    zoom, x, y = camera_at(ts.camera_keys, frame)
    return {
        "frame": frame,
        "drawing_ref": drawing_ref,
        "camera": {"zoom": zoom, "x": x, "y": y},
        "dialogue": [
            d.model_dump(mode="json") for d in ts.dialogue if d.start_frame <= frame < d.end_frame
        ],
        "sfx": [
            c.model_dump(mode="json") for c in ts.sfx_cues if c.start_frame <= frame < c.end_frame
        ],
        "bgm": [
            c.model_dump(mode="json") for c in ts.bgm_cues if c.start_frame <= frame < c.end_frame
        ],
    }
