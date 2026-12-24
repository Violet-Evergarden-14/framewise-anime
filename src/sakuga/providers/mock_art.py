"""Deterministic placeholder art for the offline mock provider.

These drawings are **not** an attempt at real animation art — they let the
whole pipeline run end-to-end (including a watchable placeholder mp4) without
any API calls.  Shapes and palette colours are derived from the request meta so
different cuts / drawings look different.
"""

from __future__ import annotations

import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\Deng.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


@lru_cache(maxsize=64)
def font(size: int) -> ImageFont.ImageFont:
    for p in _FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:  # pragma: no cover - defensive
                pass
    try:
        return ImageFont.load_default(size=size)  # Pillow >= 10
    except TypeError:  # pragma: no cover
        return ImageFont.load_default()


def _rgb(hex_color: str, default: tuple[int, int, int]) -> tuple[int, int, int]:
    try:
        h = hex_color.lstrip("#")
        if len(h) != 6:
            return default
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return default


def _rgba(hex_color: str, default=(30, 30, 30), alpha=255) -> tuple[int, int, int, int]:
    r, g, b = _rgb(hex_color, default)
    return r, g, b, alpha


def _mix(c1, c2, t):
    return tuple(int(a + (b - a) * t) for a, b in zip(c1, c2))


def _default_palette(palette: dict[str, str] | None) -> dict[str, tuple[int, int, int]]:
    p = palette or {}
    return {
        "skin": _rgb(p.get("skin", "#F2D3BC"), (242, 211, 188)),
        "hair": _rgb(p.get("hair", "#3B5B92"), (59, 91, 146)),
        "eye": _rgb(p.get("eye", "#2D4A6B"), (45, 74, 107)),
        "outfit_main": _rgb(p.get("outfit_main", "#E8EEF6"), (232, 238, 246)),
        "outfit_secondary": _rgb(p.get("outfit_secondary", "#7BA7D7"), (123, 167, 215)),
        "line": _rgb(p.get("line", "#1A1A1A"), (26, 26, 26)),
    }


# --------------------------------------------------------------------------- #
# Figure primitives
# --------------------------------------------------------------------------- #


def _draw_figure(
    d: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    h: float,
    palette: dict[str, tuple[int, int, int]],
    variant: int = 0,
    *,
    outline_only: bool = False,
    line_color=(40, 40, 40, 255),
    width: int = 3,
):
    """A simple stylised girl-in-dress figure; ``cy`` is the head centre."""
    hr = h * 0.11  # head radius
    skin = palette["skin"]
    hair = palette["hair"]
    main = palette["outfit_main"]
    sec = palette["outfit_secondary"]
    if outline_only:
        ink = line_color
        # head
        d.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], outline=ink, width=width)
        # hair outline
        d.arc([cx - hr * 1.15, cy - hr * 1.2, cx + hr * 1.15, cy + hr * 0.9],
              start=185, end=355, fill=ink, width=width)
        # torso
        top = cy + hr * 1.05
        d.polygon([(cx - hr * 0.7, top), (cx + hr * 0.7, top),
                   (cx + hr * 1.35, top + h * 0.34), (cx - hr * 1.35, top + h * 0.34)],
                  outline=ink, width=width)
        # legs
        d.line([(cx - hr * 0.45, top + h * 0.34), (cx - hr * 0.5, cy + h * 0.82)], fill=ink, width=width)
        d.line([(cx + hr * 0.45, top + h * 0.34), (cx + hr * 0.5, cy + h * 0.82)], fill=ink, width=width)
        # arms (pose varies)
        if variant % 3 == 1:  # one arm raised
            d.line([(cx + hr * 0.6, top + 4), (cx + hr * 1.7, top - h * 0.12)], fill=ink, width=width)
        elif variant % 3 == 2:  # reaching forward
            d.line([(cx + hr * 0.6, top + 4), (cx + hr * 2.1, top + h * 0.05)], fill=ink, width=width)
        else:
            d.line([(cx + hr * 0.6, top + 4), (cx + hr * 1.0, top + h * 0.28)], fill=ink, width=width)
        d.line([(cx - hr * 0.6, top + 4), (cx - hr * 1.0, top + h * 0.28)], fill=ink, width=width)
        return

    # filled (finish) version
    d.ellipse([cx - hr, cy - hr * 0.92, cx + hr, cy + hr * 1.02], fill=skin)
    # hair cap + side locks
    d.pieslice([cx - hr * 1.2, cy - hr * 1.35, cx + hr * 1.2, cy + hr * 0.85],
               start=180, end=360, fill=hair)
    d.polygon([(cx - hr * 1.18, cy - hr * 0.25), (cx - hr * 0.98, cy + hr * 1.25),
               (cx - hr * 0.62, cy + hr * 0.5), (cx - hr * 0.7, cy - hr * 0.35)], fill=hair)
    d.polygon([(cx + hr * 1.18, cy - hr * 0.25), (cx + hr * 0.98, cy + hr * 1.25),
               (cx + hr * 0.62, cy + hr * 0.5), (cx + hr * 0.7, cy - hr * 0.35)], fill=hair)
    # eyes
    ey = cy + hr * 0.12
    er = hr * 0.16
    for sx in (-1, 1):
        d.ellipse([cx + sx * hr * 0.42 - er, ey - er * 1.3, cx + sx * hr * 0.42 + er, ey + er * 1.3],
                  fill=palette["eye"])
        d.ellipse([cx + sx * hr * 0.42 - er * 0.35, ey - er * 0.9,
                   cx + sx * hr * 0.42, ey - er * 0.35], fill=(255, 255, 255))
    # mouth (variant changes expression a little)
    if variant % 2 == 0:
        d.arc([cx - hr * 0.28, cy + hr * 0.42, cx + hr * 0.28, cy + hr * 0.72],
              start=10, end=170, fill=(170, 90, 90), width=max(2, width - 1))
    else:
        d.line([cx - hr * 0.2, cy + hr * 0.58, cx + hr * 0.2, cy + hr * 0.58],
               fill=(170, 90, 90), width=max(2, width - 1))

    top = cy + hr * 1.05
    # dress
    d.polygon([(cx - hr * 0.75, top), (cx + hr * 0.75, top),
               (cx + hr * 1.45, top + h * 0.34), (cx - hr * 1.45, top + h * 0.34)], fill=main)
    d.polygon([(cx - hr * 0.75, top), (cx + hr * 0.75, top),
               (cx + hr * 0.9, top + h * 0.1), (cx - hr * 0.9, top + h * 0.1)], fill=sec)
    # legs
    leg_y0 = top + h * 0.34
    leg_y1 = cy + h * 0.82
    d.line([(cx - hr * 0.45, leg_y0), (cx - hr * 0.5, leg_y1)], fill=skin, width=max(4, int(hr * 0.5)))
    d.line([(cx + hr * 0.45, leg_y0), (cx + hr * 0.5, leg_y1)], fill=skin, width=max(4, int(hr * 0.5)))
    # shoes
    d.ellipse([cx - hr * 0.72, leg_y1 - 2, cx - hr * 0.24, leg_y1 + hr * 0.32], fill=palette["line"])
    d.ellipse([cx + hr * 0.24, leg_y1 - 2, cx + hr * 0.72, leg_y1 + hr * 0.32], fill=palette["line"])
    # arms
    arm_w = max(4, int(hr * 0.42))
    if variant % 3 == 1:
        d.line([(cx + hr * 0.55, top + 6), (cx + hr * 1.75, top - h * 0.12)], fill=skin, width=arm_w)
    elif variant % 3 == 2:
        d.line([(cx + hr * 0.55, top + 6), (cx + hr * 2.2, top + h * 0.05)], fill=skin, width=arm_w)
    else:
        d.line([(cx + hr * 0.55, top + 6), (cx + hr * 1.05, top + h * 0.28)], fill=skin, width=arm_w)
    d.line([(cx - hr * 0.55, top + 6), (cx - hr * 1.05, top + h * 0.28)], fill=skin, width=arm_w)


def _paste_center_label(d: ImageDraw.ImageDraw, w: int, text: str, h: int, color, size=None):
    size = size or max(14, h // 36)
    d.text((w // 2, max(8, h // 28)), text, fill=color, font=font(size), anchor="mt")


# --------------------------------------------------------------------------- #
# Public drawing entry points
# --------------------------------------------------------------------------- #


def draw_character_sheet(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    palette = _default_palette(meta.get("palette"))
    label = meta.get("label", "character")
    variant = int(meta.get("variant", 0))
    img = Image.new("RGB", (w, h), (250, 247, 240))
    d = ImageDraw.Draw(img)
    _paste_center_label(d, w, f"CHARACTER SHEET · {label} · v{meta.get('version', 1)}", h, (60, 55, 50))
    n = 3
    panel_w = w // n
    cy = h * 0.38
    for i in range(n):
        cx = panel_w * i + panel_w // 2
        d.rectangle([panel_w * i + 8, h * 0.12, panel_w * (i + 1) - 8, h * 0.86],
                    outline=(205, 198, 186), width=2)
        _draw_figure(d, cx, cy, h * 0.52, palette, variant + i, outline_only=False)
        d.text((cx, h * 0.89), ["FRONT", "SIDE", "BACK"][i], fill=(90, 85, 78),
               font=font(max(12, h // 46)), anchor="mt")
    img.save(path)


def draw_art_board(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    img, d = _paint_scene(w, h, meta, with_actor=False)
    d.text((w // 2, h * 0.92), f"ART BOARD · {meta.get('label', '')}",
           fill=(255, 250, 240), font=font(max(14, h // 40)), anchor="mm")
    img.convert("RGB").save(path)


def _instruction_hour(instr: str) -> str:
    """Offline mock: let a few common edit-instruction words visibly change the picture."""
    t = (instr or "").lower()
    if any(k in t for k in ("夜", "月", "night")):
        return "night"
    if any(k in t for k in ("黄昏", "夕阳", "落日", "傍晚", "dusk", "sunset")):
        return "dusk"
    return ""


def _paint_scene(w: int, h: int, meta: dict[str, Any], with_actor: bool = False):
    palette = _default_palette(meta.get("palette"))
    hour = str(meta.get("time_of_day", "afternoon"))
    instr = str(meta.get("edit_instruction", ""))
    ih = _instruction_hour(instr)
    if ih:
        hour = ih
    if "night" in hour or "夜" in hour:
        top, bottom = (28, 38, 78), (86, 92, 140)
    elif "dusk" in hour or "sunset" in hour or "黄昏" in hour or "傍晚" in hour:
        top, bottom = (250, 178, 120), (255, 226, 190)
    else:
        top, bottom = (127, 183, 232), (226, 242, 250)
    img = Image.new("RGB", (w, h), bottom)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=_mix(top, bottom, t))
    # sun
    d.ellipse([w * 0.74, h * 0.12, w * 0.74 + h * 0.16, h * 0.12 + h * 0.16],
              fill=(255, 245, 205) if "night" not in hour else (238, 238, 220))
    # far hills
    hill = _mix(bottom, (70, 110, 90), 0.45)
    pts = [(0, h * 0.72)]
    for i in range(9):
        pts.append((w * i / 8, h * (0.58 + 0.07 * math.sin(i * 1.7))))
    pts += [(w, h * 0.72), (w, 0), (0, 0)]
    # only fill below the ridge
    d.polygon([(0, h * 0.72)] + [(w * i / 8, h * (0.58 + 0.06 * math.sin(i * 1.7))) for i in range(9)]
              + [(w, h * 0.72), (w, h), (0, h)], fill=hill)
    if with_actor:
        _draw_figure(d, w * 0.5, h * 0.43, h * 0.5, palette, 0, outline_only=False)
    return img, d


def draw_background_layer(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    """meta['layer'] in {'far','mid','fg'}."""
    layer = meta.get("layer", "far")
    palette = _default_palette(meta.get("palette"))
    if layer == "far":
        img, _ = _paint_scene(w, h, meta, with_actor=False)
        img.save(path)
        return
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    roof = _rgba(meta.get("roof_hex", "#8A5A44"))
    wood = _rgba(meta.get("wood_hex", "#A97B5B"))
    ground = _rgba(meta.get("ground_hex", "#B49A7A"))
    ih = _instruction_hour(str(meta.get("edit_instruction", "")))
    if ih == "dusk":
        roof, wood, ground = (150, 88, 62, 255), (158, 104, 70, 255), (198, 152, 108, 255)
    elif ih == "night":
        roof, wood, ground = (46, 48, 76, 255), (66, 62, 92, 255), (78, 80, 108, 255)
    if layer == "mid":
        # platform
        d.rectangle([0, h * 0.78, w, h], fill=ground)
        d.line([(0, h * 0.78), (w, h * 0.78)], fill=_rgba("#6F5844"), width=max(2, h // 200))
        # station canopy: roof + pillars
        d.polygon([(w * 0.05, h * 0.2), (w * 0.95, h * 0.2), (w * 0.98, h * 0.29), (w * 0.02, h * 0.29)], fill=roof)
        for px in (0.08, 0.36, 0.64, 0.92):
            d.rectangle([w * px - w * 0.012, h * 0.29, w * px + w * 0.012, h * 0.78], fill=wood)
        # signboard
        d.rectangle([w * 0.58, h * 0.34, w * 0.8, h * 0.44], fill=_rgba("#F4EBD8"), outline=_rgba("#6B513E"), width=max(2, h // 220))
        d.text((w * 0.69, h * 0.39), str(meta.get("location_name", "旧车站")), fill=(80, 62, 48),
               font=font(max(12, h // 34)), anchor="mm")
    else:  # fg
        # hanging wind chime / foreground frame
        d.line([(w * 0.14, 0), (w * 0.14, h * 0.16)], fill=_rgba("#5E4A3A"), width=max(2, h // 200))
        cx, cy, r = w * 0.14, h * 0.2, h * 0.055
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba("#F2E3B8", (242, 227, 184), 235),
                  outline=_rgba("#B79A62"), width=max(2, h // 240))
        d.line([(cx, cy + r), (cx + r * 0.2, cy + r * 2.2)], fill=_rgba("#D8C49A"), width=max(2, h // 260))
        d.rectangle([cx + r * 0.1, cy + r * 2.2, cx + r * 0.55, cy + r * 3.1], fill=_rgba("#F7E9C4", (247, 233, 196), 235))
    img.save(path)


def draw_layout(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    paper = (246, 242, 232)
    ink = (46, 104, 176)
    img = Image.new("RGB", (w, h), paper)
    d = ImageDraw.Draw(img)
    m = int(h * 0.05)
    frame = [m, m, w - m, h - m]
    d.rectangle(frame, outline=(90, 90, 90), width=max(2, h // 300))
    d.rectangle([frame[0] + 6, frame[1] + 6, frame[2] - 6, frame[3] - 6], outline=(200, 195, 185), width=1)
    # horizon + perspective
    hy = h * 0.5
    d.line([(frame[0], hy), (frame[2], hy)], fill=ink, width=max(1, h // 400))
    for t in (0.0, 0.33, 0.66, 1.0):
        d.line([(w * (0.1 + 0.8 * t), hy), (w * (0.5 + (t - 0.5) * 2.4), frame[3])], fill=(170, 196, 226), width=1)
    # subjects
    subjects = meta.get("subjects") or []
    for i, s in enumerate(subjects):
        cx = w * float(s.get("x", 0.5)) if "x" in s else w * (0.3 + 0.4 * (i % 2))
        cy = h * float(s.get("y", 0.42)) if "y" in s else h * 0.42
        fh = h * float(s.get("height_ratio", 0.46))
        _draw_figure(d, cx, cy, fh, _default_palette(None), i, outline_only=True,
                     line_color=(*ink, 255), width=max(2, h // 260))
        d.rectangle([cx - fh * 0.14, cy + fh * 0.82, cx + fh * 0.14, cy + fh * 0.82 + h * 0.035],
                    outline=ink, width=1)
        d.text((cx, cy + fh * 0.82 + h * 0.05), str(s.get("character_id", "CH-001")),
               fill=ink, font=font(max(11, h // 48)), anchor="mt")
    # title block
    tb_h = h * 0.12
    d.rectangle([frame[0], frame[3] - tb_h, frame[2], frame[3]], fill=(255, 255, 252), outline=(90, 90, 90))
    d.text((frame[0] + 12, frame[3] - tb_h + 6),
           f"LAYOUT · {meta.get('cut_id', 'C000')} · v{meta.get('version', 1)}",
           fill=(30, 30, 30), font=font(max(14, h // 38)))
    d.text((frame[0] + 12, frame[3] - tb_h * 0.45),
           f"{meta.get('shot_size', 'MS')} / {meta.get('character_id', '')} {meta.get('camera_move', 'LOCKED')}",
           fill=(70, 70, 70), font=font(max(12, h // 52)))
    d.text((frame[2] - 12, frame[3] - tb_h * 0.5), str(meta.get("action", ""))[:60], fill=(90, 90, 90),
           font=font(max(11, h // 56)), anchor="rm")
    img.save(path)


def draw_genga(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    img = Image.new("RGB", (w, h), (252, 251, 247))
    d = ImageDraw.Draw(img)
    ink = (28, 28, 28, 255)
    m = int(h * 0.05)
    d.rectangle([m, m, w - m, h - m], outline=(150, 150, 150), width=1)
    # motion / timing notes
    d.text((m + 10, m + 8), f"GENGA · {meta.get('cut_id', 'C000')} · {meta.get('drawing_ref', 'G1')}",
           fill=(60, 60, 60), font=font(max(14, h // 38)))
    d.text((w - m - 10, m + 8), str(meta.get("pose", ""))[:46], fill=(90, 90, 90),
           font=font(max(12, h // 48)), anchor="rt")
    variant = int(meta.get("variant", 0))
    _draw_figure(d, w * 0.52, h * 0.4, h * 0.56, _default_palette(None), variant,
                 outline_only=True, line_color=ink, width=max(3, h // 180))
    # annotation: timing numbers
    d.line([(w * 0.12, h * 0.88), (w * 0.88, h * 0.88)], fill=(120, 150, 190), width=2)
    d.text((w * 0.12, h * 0.9), f"CADENCE {meta.get('cadence', 3)}-frame  ·  hold {meta.get('hold_hint', '')}",
           fill=(90, 110, 140), font=font(max(11, h // 50)))
    img.save(path)


def draw_douga(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    img = Image.new("RGB", (w, h), (253, 252, 249))
    d = ImageDraw.Draw(img)
    ink = (40, 40, 40, 255)
    m = int(h * 0.05)
    d.text((m + 10, m + 8), f"DOUGA · {meta.get('cut_id', 'C000')} · {meta.get('drawing_ref', 'D1')}",
           fill=(70, 70, 70), font=font(max(14, h // 40)))
    variant = int(meta.get("variant", 0))
    _draw_figure(d, w * 0.52, h * 0.4, h * 0.56, _default_palette(None), variant,
                 outline_only=True, line_color=ink, width=max(2, h // 220))
    img.save(path)


def draw_finish(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    palette = _default_palette(meta.get("palette"))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    variant = int(meta.get("variant", 0))
    _draw_figure(d, w * 0.5, h * 0.38, h * 0.52, palette, variant, outline_only=False)
    img.save(path, "PNG")


# --------------------------------------------------------------------------- #
# Layered finish (仕上): the offline mock *really* builds a cel bottom-up
#   color (ベタ) → shadow (影) → highlight (ハイライト) → line (主線) → combined
# Each layer is its own RGBA file; ``combined`` is the deterministic stack.
# --------------------------------------------------------------------------- #


def _quad(a: tuple[float, float], b: tuple[float, float], width: float) -> list[tuple[float, float]]:
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * width / 2.0, dx / ln * width / 2.0
    return [(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)]


def _warm(c, t: float = 0.16):
    return _mix(c, (255, 176, 118), t)


def finish_layer_paths(out_path: Path) -> dict[str, Path]:
    """v1_G2_color.png → {'color': v1_G2_base.png, 'shadow': ..., 'line': ..., 'highlight': ..., 'combined': out}."""
    stem = out_path.stem
    base = stem[:-6] if stem.endswith("_color") else stem
    return {
        "color": out_path.with_name(f"{base}_base.png"),
        "shadow": out_path.with_name(f"{base}_shadow.png"),
        "highlight": out_path.with_name(f"{base}_highlight.png"),
        "line": out_path.with_name(f"{base}_line.png"),
        "combined": out_path,
    }


def draw_finish_layered(out_path: Path, w: int, h: int, meta: dict[str, Any]) -> dict[str, Path]:
    """Build a cel from the line art up; write every layer + the stacked combined cel.

    ``meta['inject_defect']`` (used by the offline demo) leaves the skirt's base
    fill undone — a real 塗り漏れ the deterministic self-check will find, pin on
    the picture, and the one-click fix will paint.
    """
    from .. import pixelqa  # local import: pixelqa only needs Pillow

    out_path = Path(out_path)
    palette = _default_palette(meta.get("palette"))
    variant = int(meta.get("variant", 0))
    instr = str(meta.get("edit_instruction", ""))
    warm = any(k in instr for k in ("暖", "暖色", "warm", "温"))
    skin, hair, eye = palette["skin"], palette["hair"], palette["eye"]
    main, sec = palette["outfit_main"], palette["outfit_secondary"]
    if warm:
        skin, main, sec = _warm(skin), _warm(main, 0.22), _warm(sec, 0.22)
    line_rgb = _rgb(str(meta.get("line_color") or "#1A1A1A"), (26, 26, 26))
    ink = (*line_rgb, 255)
    lw = max(2, h // 200)
    cx, cy, fh = w * 0.5, h * 0.38, h * 0.52
    hr = fh * 0.11
    top = cy + hr * 1.2
    hem = top + fh * 0.34

    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    high = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    line = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    db, ds, dh, dl = ImageDraw.Draw(base), ImageDraw.Draw(shadow), ImageDraw.Draw(high), ImageDraw.Draw(line)

    c_skin = (*skin, 255)
    c_hair = (*hair, 255)
    c_eye = (*eye, 255)
    c_main = (*main, 255)
    c_sec = (*sec, 255)
    c_sh_main = (*_mix(main, (46, 52, 96), 0.34), 255)
    c_sh_hair = (*_mix(hair, (40, 44, 86), 0.32), 255)
    c_sh_skin = (*_mix(skin, (120, 84, 84), 0.30), 255)
    c_hl_hair = (*_mix(hair, (255, 255, 255), 0.46), 255)

    # ---- geometry ---------------------------------------------------------
    head_box = [cx - hr, cy - hr * 0.92, cx + hr, cy + hr * 1.02]
    cap_box = [cx - hr * 1.2, cy - hr * 1.35, cx + hr * 1.2, cy + hr * 0.85]
    lock_l = [(cx - hr * 1.2, cy - hr * 0.25), (cx - hr * 0.98, cy + hr * 1.25), (cx - hr * 0.62, cy + hr * 0.5), (cx - hr * 0.7, cy - hr * 0.35)]
    lock_r = [(cx + hr * 1.2, cy - hr * 0.25), (cx + hr * 0.98, cy + hr * 1.25), (cx + hr * 0.62, cy + hr * 0.5), (cx + hr * 0.7, cy - hr * 0.35)]
    trim = [(cx - hr * 0.75, top), (cx + hr * 0.75, top), (cx + hr * 0.9, top + fh * 0.085), (cx - hr * 0.9, top + fh * 0.085)]
    bodice = [(cx - hr * 0.9, top + fh * 0.085), (cx + hr * 0.9, top + fh * 0.085), (cx + hr * 1.1, top + fh * 0.17), (cx - hr * 1.1, top + fh * 0.17)]
    skirt = [(cx - hr * 1.1, top + fh * 0.17), (cx + hr * 1.1, top + fh * 0.17), (cx + hr * 1.5, hem), (cx - hr * 1.5, hem)]
    dress_outline = [(cx - hr * 0.9, top + fh * 0.085), (cx + hr * 0.9, top + fh * 0.085), (cx + hr * 1.1, top + fh * 0.17), (cx + hr * 1.5, hem), (cx - hr * 1.5, hem), (cx - hr * 1.1, top + fh * 0.17)]
    aw = max(4, int(hr * 0.42))
    leg_w = max(4, int(hr * 0.5))
    leg_y1 = cy + fh * 0.82
    legs = [
        ((cx - hr * 0.45, hem - 1), (cx - hr * 0.5, leg_y1)),
        ((cx + hr * 0.45, hem - 1), (cx + hr * 0.5, leg_y1)),
    ]
    sh_y = top + fh * 0.05
    if variant % 3 == 1:
        arm_r = ((cx + hr * 0.62, sh_y), (cx + hr * 1.95, top - fh * 0.12))
    elif variant % 3 == 2:
        arm_r = ((cx + hr * 0.62, sh_y), (cx + hr * 2.3, top + fh * 0.03))
    else:
        arm_r = ((cx + hr * 0.62, sh_y), (cx + hr * 1.85, top + fh * 0.22))
    arm_l = ((cx - hr * 0.62, sh_y), (cx - hr * 1.85, top + fh * 0.22))
    arms = [arm_l, arm_r]
    shoes = [
        [cx - hr * 0.74, leg_y1 - 2, cx - hr * 0.22, leg_y1 + hr * 0.34],
        [cx + hr * 0.22, leg_y1 - 2, cx + hr * 0.74, leg_y1 + hr * 0.34],
    ]
    ey = cy + hr * 0.12
    er = hr * 0.16
    eyes = [cx + sx * hr * 0.42 for sx in (-1, 1)]

    defect = bool(meta.get("inject_defect"))

    # ---- base (ベタ) -------------------------------------------------------
    db.ellipse(head_box, fill=c_skin)
    db.pieslice(cap_box, start=180, end=360, fill=c_hair)
    db.polygon(lock_l, fill=c_hair)
    db.polygon(lock_r, fill=c_hair)
    for ex in eyes:
        db.ellipse([ex - er, ey - er * 1.3, ex + er, ey + er * 1.3], fill=c_eye)
    for a, b in arms:
        db.polygon(_quad(a, b, aw), fill=c_skin)
    db.polygon(bodice, fill=c_main)
    db.polygon(trim, fill=c_sec)
    if not defect:
        db.polygon(skirt, fill=c_main)
    for a, b in legs:
        db.polygon(_quad(a, b, leg_w), fill=c_skin)
    for sb in shoes:
        db.ellipse(sb, fill=(*line_rgb, 255))

    # ---- shadow (影) -------------------------------------------------------
    ds.pieslice([cx, cap_box[1], cap_box[2], cap_box[3]], start=270, end=360, fill=c_sh_hair)
    ds.polygon([(cx - hr * 0.42, top), (cx + hr * 0.42, top), (cx + hr * 0.3, top + fh * 0.045), (cx - hr * 0.3, top + fh * 0.045)], fill=c_sh_skin)
    ds.polygon([(cx + hr * 0.25, top + fh * 0.085), (cx + hr * 0.9, top + fh * 0.085), (cx + hr * 1.1, top + fh * 0.17), (cx + hr * 0.35, top + fh * 0.17)], fill=c_sh_main)
    if not defect:
        ds.polygon([(cx + hr * 0.1, top + fh * 0.17), (cx + hr * 1.1, top + fh * 0.17), (cx + hr * 1.5, hem), (cx + hr * 0.42, hem)], fill=c_sh_main)
    # leg shadow: right half of the right leg
    lr = _quad(*legs[1], leg_w)
    ds.polygon([(cx + hr * 0.47, hem + 4), (lr[1][0] if False else cx + hr * 0.57, hem + 4), (cx + hr * 0.62, leg_y1 - 4), (cx + hr * 0.52, leg_y1 - 4)], fill=c_sh_skin)

    # ---- highlight (ハイライト) ---------------------------------------------
    dh.ellipse([cx - hr * 0.86, cy - hr * 1.0, cx - hr * 0.18, cy - hr * 0.76], fill=c_hl_hair)
    dh.ellipse([cx + hr * 0.14, cy - hr * 0.98, cx + hr * 0.8, cy - hr * 0.8], fill=c_hl_hair)
    for ex in eyes:
        dh.ellipse([ex - er * 0.38, ey - er * 0.95, ex, ey - er * 0.35], fill=(255, 255, 255, 255))
    dh.line([(cx - hr * 0.82, top + fh * 0.03), (cx + hr * 0.1, top + fh * 0.03)], fill=(*_mix(sec, (255, 255, 255), 0.5), 255), width=max(2, lw - 1))

    # ---- line (主線 / 色トレス線) --------------------------------------------
    dl.ellipse(head_box, outline=ink, width=lw)
    dl.arc(cap_box, start=180, end=360, fill=ink, width=lw)
    dl.line([(lock_l[0][0], lock_l[0][1]), (lock_l[1][0], lock_l[1][1]), (lock_l[2][0], lock_l[2][1])], fill=ink, width=lw, joint="curve")
    dl.line([(lock_r[0][0], lock_r[0][1]), (lock_r[1][0], lock_r[1][1]), (lock_r[2][0], lock_r[2][1])], fill=ink, width=lw, joint="curve")
    dl.line(lock_l + [lock_l[0]], fill=ink, width=max(1, lw - 1))
    dl.line(lock_r + [lock_r[0]], fill=ink, width=max(1, lw - 1))
    for ex in eyes:
        dl.ellipse([ex - er, ey - er * 1.3, ex + er, ey + er * 1.3], outline=ink, width=max(1, lw - 1))
    for a, b in arms:
        dl.polygon(_quad(a, b, aw), outline=ink, width=lw)
    dl.polygon(dress_outline, outline=ink, width=lw)
    dl.polygon(trim, outline=ink, width=max(1, lw - 1))
    for a, b in legs:
        dl.polygon(_quad(a, b, leg_w), outline=ink, width=lw)
    for sb in shoes:
        dl.ellipse(sb, outline=ink, width=lw)
    if variant % 2 == 0:
        dl.arc([cx - hr * 0.28, cy + hr * 0.42, cx + hr * 0.28, cy + hr * 0.72], start=10, end=170, fill=(150, 84, 84, 255), width=max(2, lw - 1))
    else:
        dl.line([cx - hr * 0.2, cy + hr * 0.58, cx + hr * 0.2, cy + hr * 0.58], fill=(150, 84, 84, 255), width=max(2, lw - 1))

    paths = finish_layer_paths(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(paths["color"], "PNG")
    shadow.save(paths["shadow"], "PNG")
    high.save(paths["highlight"], "PNG")
    # save the full line layer: character lines only (used for silhouette / build-up preview)
    line.save(paths["line"], "PNG")
    combined = pixelqa.recompose_layers(
        [(base, 1.0, "normal"), (shadow, 1.0, "normal"), (high, 1.0, "normal"), (line, 1.0, "normal")]
    )
    combined.save(paths["combined"], "PNG")
    return paths


def draw_character_pose(path: Path, w: int, h: int, meta: dict[str, Any]) -> None:
    palette = _default_palette(meta.get("palette"))
    img = Image.new("RGB", (w, h), (250, 247, 240))
    d = ImageDraw.Draw(img)
    d.text((w // 2, max(8, h // 32)), f"{meta.get('label', '')}", fill=(60, 55, 50),
           font=font(max(12, h // 40)), anchor="mt")
    _draw_figure(d, w * 0.5, h * 0.42, h * 0.58, palette, int(meta.get("variant", 0)), outline_only=False)
    img.save(path)
