"""Deterministic pixel-level QA — the "referee #1" of AI self-check.

Zero model cost, objective numbers, and — most importantly for the workbench —
*regions* (bounding boxes) so a finding can be pinned onto the picture and
fixed at that spot.

Everything here works on plain Pillow images (no numpy dependency).

Checks implemented
------------------
* 塗り漏れ (fill holes)     — enclosed transparent regions inside the line-art
                               silhouette that no paint layer covers
* 色はみ出し (color bleed)  — paint pixels outside the line-art silhouette
* 色パカ (palette mismatch) — dominant base colours that are far (ΔE00) from
                               every colour slot of the colour design
* 重算一致 (recompose == combined) — the baked cel must equal the bottom-up
                               stack (color → shadow → highlight → fx → line)
* 序列稳定 (sequence)       — held frames must not flicker; unplanned black
                               frames are flagged
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Iterable, Sequence

from PIL import Image, ImageChops, ImageFilter, ImageStat

# --------------------------------------------------------------------------- #
# Colour maths (sRGB → CIELAB → CIEDE2000)
# --------------------------------------------------------------------------- #


def hex_to_rgb(hex_color: str, default: tuple[int, int, int] = (0, 0, 0)) -> tuple[int, int, int]:
    try:
        h = str(hex_color).lstrip("#")
        if len(h) != 6:
            return default
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return default


def rgb_to_hex(rgb: Sequence[int]) -> str:
    return "#%02X%02X%02X" % (int(rgb[0]), int(rgb[1]), int(rgb[2]))


def rgb_to_lab(rgb: Sequence[int]) -> tuple[float, float, float]:
    def lin(c: float) -> float:
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = lin(rgb[0]), lin(rgb[1]), lin(rgb[2])
    x = r * 0.4124564 + g * 0.3575761 + b * 0.1804375
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = r * 0.0193339 + g * 0.1191920 + b * 0.9503041
    xn, yn, zn = 0.95047, 1.0, 1.08883

    def f(t: float) -> float:
        return t ** (1 / 3) if t > 0.008856 else (7.787 * t + 16 / 116)

    fx, fy, fz = f(x / xn), f(y / yn), f(z / zn)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def ciede2000(lab1: Sequence[float], lab2: Sequence[float]) -> float:
    """Standard CIEDE2000 colour difference."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    Cb = (C1 + C2) / 2.0
    G = 0.5 * (1 - math.sqrt(Cb**7 / (Cb**7 + 25.0**7))) if Cb > 0 else 0.0
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)

    def hp(ap: float, b: float) -> float:
        if ap == 0 and b == 0:
            return 0.0
        h = math.degrees(math.atan2(b, ap))
        return h + 360 if h < 0 else h

    h1p, h2p = hp(a1p, b1), hp(a2p, b2)
    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    elif abs(h2p - h1p) <= 180:
        dhp = h2p - h1p
    elif h2p - h1p > 180:
        dhp = h2p - h1p - 360
    else:
        dhp = h2p - h1p + 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp / 2))
    Lbp = (L1 + L2) / 2
    Cbp = (C1p + C2p) / 2
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    elif h1p + h2p < 360:
        hbp = (h1p + h2p + 360) / 2
    else:
        hbp = (h1p + h2p - 360) / 2
    T = (
        1
        - 0.17 * math.cos(math.radians(hbp - 30))
        + 0.24 * math.cos(math.radians(2 * hbp))
        + 0.32 * math.cos(math.radians(3 * hbp + 6))
        - 0.20 * math.cos(math.radians(4 * hbp - 63))
    )
    dtheta = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cbp**7 / (Cbp**7 + 25.0**7)) if Cbp > 0 else 0.0
    Sl = 1 + (0.015 * (Lbp - 50) ** 2) / math.sqrt(20 + (Lbp - 50) ** 2)
    Sc = 1 + 0.045 * Cbp
    Sh = 1 + 0.015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt(
        (dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh)
    )


def delta_e(rgb1: Sequence[int], rgb2: Sequence[int]) -> float:
    return ciede2000(rgb_to_lab(rgb1), rgb_to_lab(rgb2))


def nearest_slot(rgb: Sequence[int], palette: dict[str, str]) -> tuple[str, float]:
    """Return the closest palette slot name and its ΔE00 ("" , inf when palette empty)."""
    best, best_de = "", float("inf")
    lab = rgb_to_lab(rgb)
    for slot, hx in palette.items():
        de = ciede2000(lab, rgb_to_lab(hex_to_rgb(hx)))
        if de < best_de:
            best, best_de = slot, de
    return best, best_de


# --------------------------------------------------------------------------- #
# Mask helpers (scanline flood fill — pure Python but row-wise, C-speed loops)
# --------------------------------------------------------------------------- #


def _alpha_bytes(img: Image.Image) -> bytes:
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    return img.getchannel("A").tobytes()


_LUT32 = bytes(1 if i >= 32 else 0 for i in range(256))
_LUT128 = bytes(1 if i >= 128 else 0 for i in range(256))


def _binarize(alpha: bytes, lut: bytes = _LUT128) -> bytearray:
    return bytearray(alpha.translate(lut))


def _flood(passable: bytearray, w: int, h: int, seeds: Iterable[tuple[int, int]]) -> bytearray:
    """Scanline flood fill over pixels where passable[i] == 1 (marked 0 once filled)."""
    filled = bytearray(w * h)
    stack = list(seeds)
    while stack:
        x, y = stack.pop()
        row = y * w
        if filled[row + x] or not passable[row + x]:
            continue
        l = x
        while l > 0 and passable[row + l - 1] and not filled[row + l - 1]:
            l -= 1
        r = x
        while r < w - 1 and passable[row + r + 1] and not filled[row + r + 1]:
            r += 1
        filled[row + l : row + r + 1] = b"\x01" * (r - l + 1)
        for ny in (y - 1, y + 1):
            if 0 <= ny < h:
                nrow = ny * w
                i = l
                while i <= r:
                    if passable[nrow + i] and not filled[nrow + i]:
                        stack.append((i, ny))
                        while i <= r and passable[nrow + i] and not filled[nrow + i]:
                            i += 1
                    i += 1
    return filled


def _components(mask: bytearray, w: int, h: int, min_area: int = 1) -> list[dict[str, Any]]:
    """Connected components (4-neighbour) of ``mask == 1`` → bbox + area + seed."""
    out: list[dict[str, Any]] = []
    seen = bytearray(w * h)
    for y in range(h):
        row = y * w
        for x in range(w):
            i = row + x
            if not mask[i] or seen[i]:
                continue
            # flood this component
            comp = _flood(mask, w, h, [(x, y)])
            area = 0
            x0, y0, x1, y1 = x, y, x, y
            for cy in range(h):
                crow = cy * w
                line = comp[crow : crow + w]
                if 1 not in line:
                    continue
                cnt = line.count(1)
                area += cnt
                if cnt:
                    lx = line.find(1)
                    rx = w - 1 - line[::-1].find(1)
                    if lx < x0:
                        x0 = lx
                    if rx > x1:
                        x1 = rx
                    if cy < y0:
                        y0 = cy
                    if cy > y1:
                        y1 = cy
            for k in range(w * h):
                if comp[k]:
                    seen[k] = 1
            if area >= min_area:
                out.append(
                    {
                        "bbox": [x0, y0, x1 - x0 + 1, y1 - y0 + 1],
                        "area": area,
                        "seed": [x, y],
                        "cx": (x0 + x1) / 2.0,
                        "cy": (y0 + y1) / 2.0,
                        "mask": comp,
                    }
                )
    return out


def _norm_box(bbox: Sequence[int], w: int, h: int, pad: int = 0) -> dict[str, float]:
    x, y, bw, bh = bbox
    x0 = max(0, x - pad)
    y0 = max(0, y - pad)
    x1 = min(w, x + bw + pad)
    y1 = min(h, y + bh + pad)
    return {
        "x": round(x0 / w, 4),
        "y": round(y0 / h, 4),
        "w": round(max(1, x1 - x0) / w, 4),
        "h": round(max(1, y1 - y0) / h, 4),
    }


def _open_rgba(path: str | Path) -> Image.Image:
    with Image.open(path) as im:
        im.load()
        return im.convert("RGBA")


# --------------------------------------------------------------------------- #
# Finish (仕上) layer checks
# --------------------------------------------------------------------------- #


def hole_mask(line: Image.Image, fills: Sequence[Image.Image]) -> tuple[bytearray, int, int]:
    """Pixels enclosed by the line-art silhouette that no paint layer covers."""
    w, h = line.size
    line_bin = _binarize(_alpha_bytes(line), _LUT32)
    solid = bytearray(line_bin)
    for f in fills:
        if f.size != (w, h):
            f = f.resize((w, h), Image.BILINEAR)
        a = _binarize(_alpha_bytes(f), _LUT128)
        for i in range(w * h):
            if a[i]:
                solid[i] = 1
    # outside = transparent region connected to the image border
    border: list[tuple[int, int]] = []
    for x in range(w):
        border.append((x, 0))
        border.append((x, h - 1))
    for y in range(h):
        border.append((0, y))
        border.append((w - 1, y))
    passable = bytearray(w * h)
    for i in range(w * h):
        passable[i] = 0 if solid[i] else 1
    outside = _flood(passable, w, h, border)
    holes = bytearray(w * h)
    n = 0
    for i in range(w * h):
        if not solid[i] and not outside[i]:
            holes[i] = 1
            n += 1
    return holes, w, h


def _guess_slot(
    comp_mask: bytearray,
    bbox: Sequence[int],
    fill_raws: Sequence[bytes],
    w: int,
    h: int,
    palette: dict[str, str],
) -> tuple[str, str]:
    """Majority colour of the *paint layers touching the hole boundary* → nearest palette slot.

    Only pixels directly adjacent to the hole count, so a big nearby region of a
    different colour does not bias the guess (e.g. skin legs near an unpainted skirt).
    """
    x, y, bw, bh = bbox
    buckets: dict[tuple[int, int, int], list[int]] = {}
    for yy in range(max(0, y - 1), min(h, y + bh + 1)):
        row = yy * w
        for xx in range(max(0, x - 1), min(w, x + bw + 1)):
            i = row + xx
            if not comp_mask[i]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = xx + dx, yy + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                j = ny * w + nx
                if comp_mask[j]:
                    continue
                for raw in fill_raws:
                    o = j * 4
                    if raw[o + 3] >= 128:
                        r, g, b = raw[o], raw[o + 1], raw[o + 2]
                        key = (r >> 4, g >> 4, b >> 4)
                        acc = buckets.setdefault(key, [0, 0, 0, 0])
                        acc[0] += r
                        acc[1] += g
                        acc[2] += b
                        acc[3] += 1
                        break
    if not buckets or not palette:
        return "", ""
    top = max(buckets.values(), key=lambda a: a[3])
    rgb = (top[0] // top[3], top[1] // top[3], top[2] // top[3])
    slot, _ = nearest_slot(rgb, palette)
    return slot, rgb_to_hex(rgb)


def find_fill_holes(
    line_path: str | Path,
    fill_paths: Sequence[str | Path],
    palette: dict[str, str] | None = None,
    *,
    min_area_frac: float = 0.00012,
    min_area_px: int = 10,
) -> list[dict[str, Any]]:
    """塗り漏れ: enclosed transparent areas inside the line-art silhouette."""
    line = _open_rgba(line_path)
    fills = [_open_rgba(p) for p in fill_paths if Path(p).exists()]
    holes, w, h = hole_mask(line, fills)
    raws = [f.tobytes() if f.size == (w, h) else b"" for f in fills]
    min_area = max(min_area_px, int(w * h * min_area_frac))
    comps = _components(holes, w, h, min_area=min_area)
    out: list[dict[str, Any]] = []
    for c in comps:
        slot, hx = _guess_slot(c["mask"], c["bbox"], raws, w, h, palette or {})
        out.append(
            {
                "bbox": c["bbox"],
                "area": c["area"],
                "region": _norm_box(c["bbox"], w, h, pad=max(2, int(min(w, h) * 0.008))),
                "slot": slot,
                "hex": hx,
            }
        )
    return out


def fill_holes_inplace(
    base_path: str | Path,
    line_path: str | Path,
    fill_paths: Sequence[str | Path],
    palette: dict[str, str],
    *,
    region_bbox: Sequence[int] | None = None,
) -> tuple[int, list[tuple[int, int]]]:
    """Paint every hole (optionally only the one overlapping ``region_bbox``) with its slot colour.

    Returns (painted pixel count, filled pixels).  Only the base (color) layer is
    modified; callers re-stack *combined* afterwards.
    """
    line = _open_rgba(line_path)
    fills = [_open_rgba(p) for p in fill_paths if Path(p).exists()]
    holes, w, h = hole_mask(line, fills)
    raws = [f.tobytes() if f.size == (w, h) else b"" for f in fills]
    base = _open_rgba(base_path)
    px = base.load()
    painted = 0
    pixels: list[tuple[int, int]] = []
    if region_bbox is not None:
        rx, ry, rw, rh = region_bbox
        xa, ya = max(0, rx - 2), max(0, ry - 2)
        xb, yb = min(w, rx + rw + 2), min(h, ry + rh + 2)
    else:
        xa, ya, xb, yb = 0, 0, w, h
    comps = _components(holes, w, h, min_area=1)
    for c in comps:
        cx, cy, cw, ch = c["bbox"]
        if region_bbox is not None and (cx + cw <= xa or cx >= xb or cy + ch <= ya or cy >= yb):
            continue
        slot, hx = _guess_slot(c["mask"], c["bbox"], raws, w, h, palette)
        color = hex_to_rgb(palette.get(slot, ""), hex_to_rgb(hx)) if hx or slot else (128, 128, 128)
        if slot and slot in palette:
            color = hex_to_rgb(palette[slot])
        elif hx:
            color = hex_to_rgb(hx)
        for yy in range(cy, cy + ch):
            row = yy * w
            for xx in range(cx, cx + cw):
                if holes[row + xx]:
                    px[xx, yy] = (color[0], color[1], color[2], 255)
                    painted += 1
                    pixels.append((xx, yy))
    if painted:
        base.save(base_path)
    return painted, pixels


def _silhouette(line: Image.Image) -> tuple[bytearray, int, int]:
    """1 = inside or on the line-art silhouette (not reachable from the border)."""
    w, h = line.size
    line_bin = _binarize(_alpha_bytes(line), _LUT32)
    passable = bytearray(w * h)
    for i in range(w * h):
        passable[i] = 0 if line_bin[i] else 1
    border: list[tuple[int, int]] = []
    for x in range(w):
        border += [(x, 0), (x, h - 1)]
    for y in range(h):
        border += [(0, y), (w - 1, y)]
    outside = _flood(passable, w, h, border)
    sil = bytearray(w * h)
    for i in range(w * h):
        sil[i] = 0 if outside[i] else 1
    return sil, w, h


def find_color_bleed(
    line_path: str | Path,
    paint_paths: Sequence[str | Path],
    *,
    tolerance_frac: float = 0.0012,
    min_area_px: int = 10,
) -> list[dict[str, Any]]:
    """色はみ出し: paint pixels lying outside the line-art silhouette."""
    line = _open_rgba(line_path)
    sil, w, h = _silhouette(line)
    near_img = Image.frombytes("L", (w, h), bytes(sil)).filter(ImageFilter.MaxFilter(3))
    near = near_img.tobytes()
    bleed = bytearray(w * h)
    for p in paint_paths:
        if not Path(p).exists():
            continue
        im = _open_rgba(p)
        if im.size != (w, h):
            im = im.resize((w, h), Image.BILINEAR)
        a = _binarize(_alpha_bytes(im), _LUT128)
        for i in range(w * h):
            if a[i] and not sil[i] and not near[i]:
                bleed[i] = 1
    total = sum(bleed)
    if total == 0 or total < max(min_area_px, int(tolerance_frac * w * h)):
        return []
    comps = _components(bleed, w, h, min_area=min_area_px)
    return [
        {
            "bbox": c["bbox"],
            "area": c["area"],
            "region": _norm_box(c["bbox"], w, h, pad=max(2, int(min(w, h) * 0.008))),
        }
        for c in comps
    ]


def clip_bleed_inplace(layer_paths: Sequence[str | Path], line_path: str | Path) -> int:
    """Erase paint pixels outside the line-art silhouette; returns number of pixels cleared."""
    line = _open_rgba(line_path)
    sil, w, h = _silhouette(line)
    near = Image.frombytes("L", (w, h), bytes(sil)).filter(ImageFilter.MaxFilter(3)).tobytes()
    cleared = 0
    for p in layer_paths:
        if not Path(p).exists():
            continue
        im = _open_rgba(p)
        if im.size != (w, h):
            continue
        px = im.load()
        changed = False
        for i in range(w * h):
            if not sil[i] and not near[i]:
                x, y = i % w, i // w
                if px[x, y][3] > 0:
                    px[x, y] = (0, 0, 0, 0)
                    cleared += 1
                    changed = True
        if changed:
            im.save(p)
    return cleared


def color_clusters(image_path: str | Path, *, alpha_min: int = 128, top: int = 8) -> list[dict[str, Any]]:
    """Dominant opaque colours of an image, bucketed in 4-bit RGB cells."""
    im = _open_rgba(image_path)
    w, h = im.size
    raw = im.tobytes()
    buckets: dict[int, list[int]] = {}  # key → [count, r, g, b, x0, y0, x1, y1]
    for i in range(0, w * h):
        o = i * 4
        a = raw[o + 3]
        if a < alpha_min:
            continue
        r, g, b = raw[o], raw[o + 1], raw[o + 2]
        key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
        acc = buckets.get(key)
        if acc is None:
            x, y = i % w, i // w
            buckets[key] = [1, r, g, b, x, y, x, y]
        else:
            acc[0] += 1
            acc[1] += r
            acc[2] += g
            acc[3] += b
            x, y = i % w, i // w
            if x < acc[4]:
                acc[4] = x
            if y < acc[5]:
                acc[5] = y
            if x > acc[6]:
                acc[6] = x
            if y > acc[7]:
                acc[7] = y
    total = sum(a[0] for a in buckets.values()) or 1
    out = []
    for acc in sorted(buckets.values(), key=lambda a: -a[0])[:top]:
        cnt = acc[0]
        rgb = (acc[1] // cnt, acc[2] // cnt, acc[3] // cnt)
        x0, y0, x1, y1 = acc[4], acc[5], acc[6], acc[7]
        out.append(
            {
                "rgb": rgb,
                "hex": rgb_to_hex(rgb),
                "share": round(cnt / total, 4),
                "bbox": [x0, y0, x1 - x0 + 1, y1 - y0 + 1],
                "region": _norm_box([x0, y0, x1 - x0 + 1, y1 - y0 + 1], w, h, pad=max(2, int(min(w, h) * 0.008))),
            }
        )
    return out


def find_palette_mismatch(
    image_path: str | Path,
    palette: dict[str, str],
    *,
    threshold: float = 12.0,
    min_share: float = 0.008,
) -> list[dict[str, Any]]:
    """色パカ: dominant colours whose ΔE00 to the closest colour-design slot exceeds ``threshold``."""
    if not palette:
        return []
    out = []
    for c in color_clusters(image_path, top=10):
        if c["share"] < min_share:
            continue
        slot, de = nearest_slot(c["rgb"], palette)
        if de > threshold:
            out.append({**c, "nearest_slot": slot, "nearest_hex": palette.get(slot, ""), "delta_e": round(de, 2)})
    return out


def snap_colors_to_palette(image_path: str | Path, palette: dict[str, str], *, threshold: float = 12.0) -> int:
    """Map every opaque pixel whose colour is > threshold from the palette to its closest slot colour."""
    if not palette:
        return 0
    im = _open_rgba(image_path)
    w, h = im.size
    raw = bytearray(im.tobytes())
    slot_rgb = {k: hex_to_rgb(v) for k, v in palette.items()}
    cache: dict[int, tuple[int, int, int]] = {}
    changed = 0
    for i in range(w * h):
        o = i * 4
        if raw[o + 3] < 128:
            continue
        r, g, b = raw[o], raw[o + 1], raw[o + 2]
        key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
        hit = cache.get(key)
        if hit is None:
            slot, de = nearest_slot((r, g, b), palette)
            hit = slot_rgb[slot] if de > threshold and slot else (-1, -1, -1)
            cache[key] = hit
        if hit[0] >= 0:
            raw[o], raw[o + 1], raw[o + 2] = hit[0], hit[1], hit[2]
            changed += 1
    if changed:
        im = Image.frombytes("RGBA", (w, h), bytes(raw))
        im.save(image_path)
    return changed


# --------------------------------------------------------------------------- #
# Layer stack: recompose & compare
# --------------------------------------------------------------------------- #

STACK_ORDER: tuple[str, ...] = ("color", "shadow", "highlight", "fx", "line")


def sort_stack_entries(entries: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Bottom → top: (z, role order).  ``combined`` is never stacked."""
    role_rank = {r: i for i, r in enumerate(STACK_ORDER)}

    def key(e: dict[str, Any]):
        role = e.get("role", "")
        z = int(e.get("z", 0) or 0)
        return (z if z else role_rank.get(role, 50), role_rank.get(role, 50))

    return sorted([e for e in entries if e.get("role") != "combined"], key=key)


def recompose_layers(
    layers: Sequence[tuple[Image.Image, float, str]],
    size: tuple[int, int] | None = None,
) -> Image.Image:
    """Stack RGBA layers bottom → top.  Each entry is (image, opacity, blend)."""
    if size is None:
        if not layers:
            return Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        size = layers[0][0].size
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    for img, opacity, blend in layers:
        layer = img.convert("RGBA")
        if layer.size != size:
            layer = layer.resize(size, Image.BILINEAR)
        op = max(0.0, min(1.0, float(opacity)))
        if op < 0.999:
            a = layer.getchannel("A").point(lambda v, k=op: int(v * k))
            layer = Image.merge("RGBA", (*layer.split()[:3], a))
        if blend and blend != "normal":
            base_rgb = out.convert("RGB")
            lay_rgb = layer.convert("RGB")
            if blend == "multiply":
                mixed = ImageChops.multiply(base_rgb, lay_rgb)
            elif blend == "screen":
                mixed = ImageChops.screen(base_rgb, lay_rgb)
            else:  # overlay
                mixed = ImageChops.overlay(base_rgb, lay_rgb)
            base_copy = out.copy()
            base_copy.paste(mixed, (0, 0), layer.getchannel("A"))
            out = base_copy
        else:
            out = Image.alpha_composite(out, layer)
    return out


def recompose_from_files(layer_entries: Sequence[dict[str, Any]], base_dir: Path | None = None) -> Image.Image:
    """Recompose from artifact LayerFile-like dicts [{role,file,opacity,blend,z}]."""
    entries = sort_stack_entries(layer_entries)
    layers: list[tuple[Image.Image, float, str]] = []
    for e in entries:
        p = Path(e["file"])
        if base_dir is not None and not p.is_absolute():
            p = base_dir / p
        if not p.exists():
            continue
        layers.append((_open_rgba(p), float(e.get("opacity", 1.0) or 1.0), str(e.get("blend", "normal") or "normal")))
    return recompose_layers(layers)


def diff_stats(a: Image.Image, b: Image.Image) -> dict[str, float]:
    """Compare two RGBA images (premultiplied) — returns mean abs diff and changed ratio."""
    if a.size != b.size:
        b = b.resize(a.size, Image.BILINEAR)
    a = a.convert("RGBA")
    b = b.convert("RGBA")
    # premultiply so transparent pixels' hidden RGB does not count
    pa = Image.merge("RGBA", _premultiply(a))
    pb = Image.merge("RGBA", _premultiply(b))
    diff = ImageChops.difference(pa, pb)
    stat = ImageStat.Stat(diff)
    mean_abs = sum(stat.mean) / 4.0
    gray = diff.convert("L")
    hist = gray.histogram()
    total = a.size[0] * a.size[1] or 1
    changed = sum(hist[25:]) / total
    return {"mean_abs_diff": round(mean_abs, 3), "changed_ratio": round(changed, 5)}


def _premultiply(img: Image.Image) -> list[Image.Image]:
    r, g, b, a = img.split()
    out = []
    for ch in (r, g, b):
        out.append(ImageChops.multiply(ch, a))
    out.append(a)
    return out


def compare_to_combined(
    layer_entries: Sequence[dict[str, Any]],
    combined_path: str | Path,
    *,
    base_dir: Path | None = None,
    max_mean_diff: float = 3.0,
    max_changed_ratio: float = 0.01,
) -> dict[str, Any]:
    """Does the bottom-up stack reproduce the baked combined cel?"""
    stacked = recompose_from_files(layer_entries, base_dir=base_dir)
    combined = _open_rgba(combined_path)
    stats = diff_stats(stacked, combined)
    ok = stats["mean_abs_diff"] <= max_mean_diff and stats["changed_ratio"] <= max_changed_ratio
    return {"passed": ok, **stats}


# --------------------------------------------------------------------------- #
# Sequence checks (composite frames / douga line art)
# --------------------------------------------------------------------------- #


def frame_luma(path: str | Path) -> float:
    with Image.open(path) as im:
        return float(ImageStat.Stat(im.convert("L")).mean[0])


def check_frame_sequence(
    frames_dir: str | Path,
    frame_refs: Sequence[str],
    *,
    fade_frames: Iterable[int] = (),
    flicker_threshold: float = 4.0,
    black_threshold: float = 3.0,
) -> dict[str, Any]:
    """Held frames (same drawing_ref) must be stable; unplanned black frames are flagged."""
    d = Path(frames_dir)
    fade = set(int(f) for f in fade_frames)
    n = len(frame_refs)
    lumas: dict[int, float] = {}
    for f in range(n):
        p = d / f"f{f:04d}.png"
        if p.exists():
            lumas[f] = frame_luma(p)
    flicker: list[dict[str, Any]] = []
    black: list[int] = []
    for f, lv in lumas.items():
        if lv < black_threshold and f not in fade:
            black.append(f)
    pairs = 0
    for f in range(1, n):
        if f in fade or (f - 1) in fade:
            continue
        if f not in lumas or (f - 1) not in lumas:
            continue
        if (frame_refs[f] or "") != (frame_refs[f - 1] or ""):
            continue  # a drawing change is legitimate motion
        pairs += 1
        if abs(lumas[f] - lumas[f - 1]) > flicker_threshold:
            flicker.append({"frame": f, "delta": round(abs(lumas[f] - lumas[f - 1]), 2)})
    return {
        "frames_checked": len(lumas),
        "hold_pairs": pairs,
        "flicker": flicker,
        "black_frames": black,
        "passed": not flicker and not black,
    }


def ink_coverage(path: str | Path) -> float:
    """Fraction of pixels that carry ink (non-transparent / non-white) — blank-drawing guard."""
    with Image.open(path) as im:
        rgba = im.convert("RGBA")
    w, h = rgba.size
    total = w * h or 1
    colors = rgba.getcolors(maxcolors=total)
    if colors is None:  # more unique colours than pixels cannot happen; defensive
        return 0.5
    n = 0
    for cnt, (r, g, b, a) in colors:
        if a >= 32 and (r < 240 or g < 240 or b < 240):
            n += cnt
    return n / total
