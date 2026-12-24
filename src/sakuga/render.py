"""Deterministic local renderer (Pillow + ffmpeg) — the 撮影/合成/編集 backend.

The renderer is intentionally *dumb and deterministic*: everything about
timing lives in the timesheet, every drawing file comes from the finish
artifacts, camera motion comes from ``CameraKey`` interpolation.  No model is
involved.  ffmpeg is optional: without it, frames are still written and the
video step is reported as a warning.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from .models import (
    BackgroundArtifact,
    CameraKey,
    CompositeArtifact,
    DougaArtifact,
    FinishArtifact,
    RenderPlan,
    Timesheet,
)
from .project import Project, read_json
from .providers.mock_art import font
from .timesheet import camera_at, expand_character


@dataclass
class RenderResult:
    frames_dir: Path
    frame_count: int = 0
    video_path: Path | None = None
    encoded: bool = False
    warnings: list[str] = field(default_factory=list)


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def _camera_view(img: Image.Image, zoom: float, dx: float, dy: float, w: int, h: int) -> Image.Image:
    zoom = max(1.0, float(zoom))
    if abs(zoom - 1.0) < 1e-4 and abs(dx) < 1e-4 and abs(dy) < 1e-4:
        return img if img.size == (w, h) else img.resize((w, h), Image.BILINEAR)
    sw = max(w, int(round(w * zoom)))
    sh = max(h, int(round(h * zoom)))
    scaled = img.resize((sw, sh), Image.BILINEAR) if (sw, sh) != img.size else img
    left = int(round((sw - w) / 2 + dx))
    top = int(round((sh - h) / 2 + dy))
    left = min(max(left, 0), sw - w)
    top = min(max(top, 0), sh - h)
    return scaled.crop((left, top, left + w, top + h))


def _load_finish_files(project: Project, cut_dir: Path) -> dict[str, Path]:
    path = cut_dir / "finish" / "finish.json"
    if not path.exists():
        return {}
    art = FinishArtifact.model_validate(read_json(path))
    out: dict[str, Path] = {}
    for d in art.drawings:
        files = {f.role: f.file for f in d.files}
        rel = files.get("combined") or files.get("color") or (d.files[0].file if d.files else "")
        if rel:
            out[d.drawing_ref] = project.abs(rel)
    return out


def _load_bg_layers(project: Project, cut_dir: Path) -> list[tuple[Image.Image, float]]:
    path = cut_dir / "background" / "background.json"
    if not path.exists():
        return []
    art = BackgroundArtifact.model_validate(read_json(path))
    layers: list[tuple[Image.Image, float]] = []
    for ly in art.layers:
        if not ly.file:
            continue
        p = project.abs(ly.file)
        if not p.exists():
            continue
        im = Image.open(p)
        im.load()
        layers.append((im.convert("RGBA"), float(ly.parallax)))
    return layers


def render_cut(
    project: Project,
    cut_id: str,
    plan: RenderPlan,
    *,
    episode_id: str = "ep01",
    encode: bool = True,
) -> RenderResult:
    """Render one cut's frames (and optionally encode ``cut.mp4``)."""
    cut_dir = project.cut_dir(cut_id, episode_id)
    ts_path = cut_dir / "genga" / "timesheet.json"
    ts = Timesheet.model_validate(read_json(ts_path))
    w, h, fps = plan.width, plan.height, plan.fps
    duration = plan.duration_frames or ts.duration_frames

    frames_dir = cut_dir / "composite" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    for old in frames_dir.glob("f*.png"):
        old.unlink()

    finish_files = _load_finish_files(project, cut_dir)
    bg_layers = _load_bg_layers(project, cut_dir)
    warnings: list[str] = []
    if not finish_files:
        warnings.append("no finish drawings found; character layer will be empty")
    if not bg_layers:
        warnings.append("no background layers found; using plain backdrop")

    char_frames = expand_character(ts, plan.character_layer_id)
    keys: list[CameraKey] = plan.camera_keys or ts.camera_keys or [CameraKey(frame=0, zoom=1.0)]

    fade_in = min(12, duration // 4) if plan.transition_in == "fade_in" else 0
    fade_out = min(12, duration // 4) if plan.transition_out == "fade_out" else 0

    # cache opened character images (RGBA)
    char_cache: dict[str, Image.Image] = {}
    bg_imgs: list[tuple[Image.Image, float]] = []
    for im, par in bg_layers:
        if im.size != (w, h):
            im = im.resize((w, h), Image.BILINEAR)
        bg_imgs.append((im, par))

    for f in range(duration):
        zoom, dx, dy = camera_at(keys, f)
        frame = Image.new("RGBA", (w, h), (246, 240, 228, 255))
        for im, par in bg_imgs:
            view = _camera_view(im, zoom, dx * (1.0 + par), dy * (1.0 + par), w, h)
            frame.alpha_composite(view, (0, 0))
        ref = char_frames[f] if f < len(char_frames) else ""
        if ref:
            if ref not in char_cache:
                p = finish_files.get(ref)
                if p is not None and p.exists():
                    cim = Image.open(p)
                    cim.load()
                    char_cache[ref] = cim.convert("RGBA")
                else:
                    char_cache[ref] = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            cim = char_cache[ref]
            if cim.size != (w, h):
                cim = cim.resize((w, h), Image.BILINEAR)
            view = _camera_view(cim, zoom, dx, dy, w, h)
            frame.alpha_composite(view, (0, 0))

        rgb = frame.convert("RGB")
        # dialogue subtitle (preview burn-in only; masters should use subtitle_mode="none")
        if plan.subtitle_mode == "burn_in":
            active = [
                d for d in ts.dialogue
                if d.start_frame <= f < d.end_frame and d.line and d.kind != "sfx"
            ]
            if active:
                draw = ImageDraw.Draw(rgb)
                fs = max(18, h // 26)
                for i, d in enumerate(active[:3]):
                    draw.text(
                        (w // 2, int(h * 0.9) - i * int(fs * 1.35)),
                        d.line,
                        fill=(255, 255, 255),
                        font=font(fs),
                        anchor="mm",
                        stroke_width=max(2, fs // 12),
                        stroke_fill=(20, 20, 20),
                    )
        # fades
        factor = None
        if fade_in and f < fade_in:
            factor = (f + 1) / fade_in
        if fade_out:
            remaining = duration - 1 - f
            if remaining < fade_out:
                factor = min(factor if factor is not None else 1.0, (remaining + 1) / fade_out)
        if factor is not None and factor < 1.0:
            black = Image.new("RGB", (w, h), (0, 0, 0))
            rgb = Image.blend(black, rgb, max(0.0, factor))
        rgb.save(frames_dir / f"f{f:04d}.png")

    result = RenderResult(frames_dir=frames_dir, frame_count=duration, warnings=warnings)

    if encode:
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            warnings.append("ffmpeg not found: frames written, cut.mp4 skipped")
        else:
            out = cut_dir / "composite" / "cut.mp4"
            # Never leave a stale video behind if this encode fails.
            if out.exists():
                out.unlink()
            cmd = [
                ffmpeg, "-y", "-loglevel", "error",
                "-framerate", str(fps),
                "-i", str(frames_dir / "f%04d.png"),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                str(out),
            ]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
                if proc.returncode == 0 and out.exists():
                    result.video_path = out
                    result.encoded = True
                else:
                    warnings.append(f"ffmpeg encode failed: {proc.stderr.strip()[:300]}")
            except Exception as e:  # pragma: no cover - env dependent
                warnings.append(f"ffmpeg encode error: {e}")
    return result


def concat_videos(videos: list[Path], out_path: Path, fps: int = 24) -> tuple[bool, str]:
    """Concatenate cut videos into an episode file via ffmpeg (re-encode)."""
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return False, "ffmpeg not found"
    if not videos:
        return False, "no videos to concat"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lst = out_path.parent / "concat.txt"
    lines = []
    for v in videos:
        p = str(Path(v).resolve()).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{p}'")
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cmd = [
        ffmpeg, "-y", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(lst),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-r", str(fps),
        str(out_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1200)
        if proc.returncode == 0 and out_path.exists():
            return True, ""
        return False, (proc.stderr or "")[:300]
    except Exception as e:  # pragma: no cover - env dependent
        return False, str(e)


def probe_video(path: Path) -> dict:
    """Return basic info via ffprobe if available."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.exists():
        return {}
    cmd = [
        ffprobe, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration",
        "-of", "json", str(path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            return {}
        import json

        streams = json.loads(proc.stdout).get("streams") or []
        return streams[0] if streams else {}
    except Exception:  # pragma: no cover
        return {}
