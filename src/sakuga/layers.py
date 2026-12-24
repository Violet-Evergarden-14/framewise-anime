"""Finish (仕上) layer utilities.

A finished cel is built bottom-up::

    color (ベタ) → shadow (影) → highlight (ハイライト) → fx → line (主線) → combined

* The offline mock provider *draws* every layer separately and stacks them.
* A real image model returns one flat cel, so we "先合后拆": partition the
  baked pixels into line / base / shadow / highlight layers by colour, which
  makes the stack faithful by construction (recompose == combined).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from . import pixelqa
from .models import LAYER_Z, LayerFile

ROLE_TITLES: dict[str, str] = {
    "color": "底色平涂",
    "shadow": "阴影",
    "highlight": "高光",
    "fx": "特效",
    "line": "线稿",
    "combined": "上色成稿",
}
ROLE_TITLES_EN: dict[str, str] = {
    "color": "Base fill",
    "shadow": "Shadow",
    "highlight": "Highlight",
    "fx": "FX",
    "line": "Line art",
    "combined": "Combined cel",
}
ROLE_SUFFIX: dict[str, str] = {
    "line": "line",
    "color": "base",
    "shadow": "shadow",
    "highlight": "highlight",
    "fx": "fx",
}


def sibling_layer_paths(combined_path: str | Path) -> dict[str, Path]:
    """``v1_G2_color.png`` → {'line': v1_G2_line.png, 'color': v1_G2_base.png, ...}."""
    p = Path(combined_path)
    stem = p.stem
    base = stem[:-6] if stem.endswith("_color") else stem
    return {role: p.with_name(f"{base}_{suffix}.png") for role, suffix in ROLE_SUFFIX.items()}


def _is_shadow_slot(slot: str) -> bool:
    s = slot.lower()
    return "shadow" in s or "影" in s or s.startswith("shade")


def _is_highlight_slot(slot: str) -> bool:
    s = slot.lower()
    return "highlight" in s or "高光" in s or s == "light"


def decompose_combined(
    combined_path: str | Path,
    palette: dict[str, str],
    line_color: str = "#1A1A1A",
    out_paths: dict[str, Path] | None = None,
    *,
    line_luma: float = 78.0,
) -> dict[str, Path]:
    """Split a baked RGBA cel into line / color / shadow / highlight layers by colour."""
    src = Path(combined_path)
    with Image.open(src) as im:
        im.load()
        rgba = im.convert("RGBA")
    w, h = rgba.size
    raw = bytearray(rgba.tobytes())
    outs = out_paths or sibling_layer_paths(src)
    # buffers: start transparent; every opaque pixel goes to exactly one layer
    bufs: dict[str, bytearray] = {r: bytearray(w * h * 4) for r in ("line", "color", "shadow", "highlight")}
    line_rgb = pixelqa.hex_to_rgb(line_color, (26, 26, 26))
    line_lab = pixelqa.rgb_to_lab(line_rgb)
    slot_labs = {s: pixelqa.rgb_to_lab(pixelqa.hex_to_rgb(hx)) for s, hx in (palette or {}).items()}
    shadow_slots = [(s, lab) for s, lab in slot_labs.items() if _is_shadow_slot(s)]
    light_slots = [(s, lab) for s, lab in slot_labs.items() if _is_highlight_slot(s)]
    cache: dict[int, str] = {}
    for i in range(w * h):
        o = i * 4
        if raw[o + 3] == 0:
            continue
        r, g, b = raw[o], raw[o + 1], raw[o + 2]
        key = ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3)
        role = cache.get(key)
        if role is None:
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            if luma < line_luma or pixelqa.ciede2000(pixelqa.rgb_to_lab((r, g, b)), line_lab) < 10:
                role = "line"
            else:
                lab = pixelqa.rgb_to_lab((r, g, b))
                role = "color"
                if shadow_slots:
                    _, de = min(((s, pixelqa.ciede2000(lab, sl)) for s, sl in shadow_slots), key=lambda t: t[1])
                    if de < 14:
                        role = "shadow"
                if role == "color" and light_slots:
                    _, de = min(((s, pixelqa.ciede2000(lab, sl)) for s, sl in light_slots), key=lambda t: t[1])
                    if de < 14:
                        role = "highlight"
            cache[key] = role
        buf = bufs[role]
        buf[o] = raw[o]
        buf[o + 1] = raw[o + 1]
        buf[o + 2] = raw[o + 2]
        buf[o + 3] = raw[o + 3]
    result: dict[str, Path] = {}
    for role, buf in bufs.items():
        if not any(buf[3::4]):
            continue
        out = outs[role]
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.frombytes("RGBA", (w, h), bytes(buf)).save(out, "PNG")
        result[role] = out
    return result


def stack_to_combined(layer_paths: dict[str, Path], out_path: str | Path, *, opacity: dict[str, float] | None = None) -> Path:
    """Bottom-up stack of the given layer files → baked combined cel."""
    opacity = opacity or {}
    entries = [
        {"role": r, "file": str(p), "opacity": opacity.get(r, 1.0), "blend": "normal", "z": LAYER_Z.get(r, 0)}
        for r, p in layer_paths.items()
        if r != "combined" and r in LAYER_Z and Path(p).exists()
    ]
    combined = pixelqa.recompose_from_files(entries)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    combined.save(out, "PNG")
    return out


def collect_finish_layers(
    rel,
    out_path: str | Path,
    palette: dict[str, str],
    line_color: str,
    *,
    stacked_hint: bool = False,
) -> list[LayerFile]:
    """Build the ``FinishDrawing.files`` list for a freshly produced combined cel.

    ``files[0]`` is always the combined cel.  If the provider wrote sibling
    layer files next to it (mock does) they are used as-is; otherwise the
    combined image is decomposed ("先合后拆").
    """
    out = Path(out_path)
    out_rel = rel(out)
    siblings = sibling_layer_paths(out)
    present = {r: p for r, p in siblings.items() if p.exists()}
    method: str = "model"
    if "line" not in present or "color" not in present:
        present = {**decompose_combined(out, palette, line_color), **{k: v for k, v in present.items() if k not in ("line", "color")}}
        method = "hybrid"
    files: list[LayerFile] = [
        LayerFile(
            role="combined",
            file=out_rel,
            title=ROLE_TITLES["combined"],
            z=LAYER_Z["combined"],
            method=method,
        )
    ]
    for role in ("color", "shadow", "highlight", "fx", "line"):
        p = present.get(role)
        if p is None or not p.exists():
            continue
        files.append(
            LayerFile(
                role=role,  # type: ignore[arg-type]
                file=rel(p),
                title=ROLE_TITLES[role],
                z=LAYER_Z[role],
                method="code" if stacked_hint else method,
                note="由线稿逐层搭建" if stacked_hint else "由成稿按颜色拆分",
            )
        )
    return files


def layer_dicts(drawing: Any) -> list[dict[str, Any]]:
    files = drawing.files if hasattr(drawing, "files") else drawing.get("files", [])
    out = []
    for f in files:
        d = f.model_dump() if hasattr(f, "model_dump") else dict(f)
        d["file"] = d.get("file", "")
        out.append(d)
    return out
