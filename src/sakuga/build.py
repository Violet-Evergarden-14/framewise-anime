"""CUT build stack ("从线稿往上搭") + the mechanism catalogue for the whole pipeline.

Every step of a cut — from the layout line drawing, to the genga / douga line
art, to the finish layers stacked bottom-up (底色 → 阴影 → 高光 → 线稿 → 成稿)
and the deterministic composite passes — is described here with:

* what goes in (inputs)        * what it does (operation)
* what comes out (outputs)     * how it is self-checked and how it rolls back

``cut_build`` reads the real artifacts on disk and returns the build manifest
for the selected frame: the ordered production steps *and* the bottom→top layer
stack the workbench uses to build the picture up from the line art.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .models import (
    BackgroundArtifact,
    CompositeArtifact,
    DougaArtifact,
    FinishArtifact,
    GengaArtifact,
    LayoutArtifact,
    ProjectState,
    Storyboard,
    Timesheet,
)
from .project import Project, read_json
from .timesheet import expand_layer, find_layer

# --------------------------------------------------------------------------- #
# Mechanism catalogue (per cut step) — pure Chinese UI copy
# --------------------------------------------------------------------------- #

MECHANISMS: dict[str, dict[str, Any]] = {
    "layout": {
        "id": "layout",
        "stage": "layout",
        "order": 1,
        "step_no": "C1",
        "title": "构图线稿",
        "subtitle": "整个 cut 的地基：机位、透视、站位先在线稿上定死",
        "kind": "line",
        "by": "LLM 规划 + 图像模型",
        "inputs": ["分镜里这个 cut 的景别 / 机位 / 运镜 / 动作 / 氛围", "角色设定三面图", "美术设定里的场景与色调"],
        "operation": "语言模型产出构图方案（相机、人物站位、比例、提示词）→ 图像模型画蓝铅笔构图线稿 → 视觉预检逐项核对分镜",
        "output": "构图线稿 layout_v{n}.png + layout.json（相机 / 站位 / 背景说明）",
        "checks": ["构图与机位符合分镜", "透视与视平线一致", "人物比例与站位合理"],
        "fallback": "构图审（Gate C）打回 → 重出 v+1，原画、背景、动画、上色、合成全部作废重来",
        "prompt_ref": "prompts/layout.md",
    },
    "genga": {
        "id": "genga",
        "stage": "genga",
        "order": 2,
        "step_no": "C2",
        "title": "原画线稿 + 律表",
        "subtitle": "关键姿态决定表演；律表决定每一张画停几帧",
        "kind": "line",
        "by": "LLM 出姿态 + 图像模型画线稿 + 代码生成律表",
        "inputs": ["已通过的构图线稿", "角色设定（在型锚点）", "已知作画帧数 / 帧率"],
        "operation": "语言模型给出关键姿态与节奏（第几秒、什么姿势、什么表情）→ 每张关键姿态由图像模型画成干净线稿 → 代码按“帧号 = 时间 × 帧率”展开成律表（每张停 N 帧，中间留中割格）",
        "output": "原画线稿 G1…Gn（genga/v{n}_G*.png）+ genga.json + 律表 timesheet.json",
        "checks": ["遵循已通过的构图", "角色在型（脸 / 发型 / 服装 / 比例）", "线稿干净闭合、能进入中割", "关键帧有序且落在时长内、律表无空隙"],
        "fallback": "原画审（Gate D）打回 → 重出 v+1；方向性错误可退回重做构图",
        "prompt_ref": "prompts/genga.md",
    },
    "douga": {
        "id": "douga",
        "stage": "douga",
        "order": 3,
        "step_no": "C3",
        "title": "动画中割线稿",
        "subtitle": "把律表展开成逐帧可用的线稿序列",
        "kind": "line",
        "by": "代码（展开）+ 图像模型 / 插值（中割）",
        "inputs": ["原画线稿 G1…Gn", "律表"],
        "operation": "按律表：画到原画格时直接复用原画；两张原画之间的中割格逐张生成中间姿态线稿（离线为占位插值）",
        "output": "逐张线稿（原画复用 + 中割 I*）+ douga.json",
        "checks": ["每一帧都有对应的画", "每张画都能读取", "线稿不是空白 / 没涂满"],
        "fallback": "合成审（Gate E）指定重做动画 → 只重跑这一阶段",
        "prompt_ref": "—",
    },
    "finish.color": {
        "id": "finish.color",
        "stage": "finish",
        "role": "color",
        "order": 4,
        "step_no": "C4 · 1",
        "title": "底色平涂",
        "subtitle": "最底下的一层颜色：按色指定把线稿围出的区域逐块填满",
        "kind": "paint",
        "by": "图像模型 / 代码填色",
        "inputs": ["动画线稿（轮廓）", "角色色指定（皮肤 / 头发 / 服装主色 / 辅色…）"],
        "operation": "以线稿为边界，按色指定给每个闭合区域铺上平涂底色。自检会找“线稿围住了却没涂色”的洞（漏涂），并判断洞周围应该用哪个色指定",
        "output": "底色层 v{n}_{画号}_base.png",
        "checks": ["没有漏涂（闭合区域内无透明洞）", "主色都在色指定范围内（色差 ΔE00 ≤ 12）"],
        "fallback": "一键修复：按判断出的色指定自动补涂，然后从底向上重算成稿",
        "prompt_ref": "—",
    },
    "finish.shadow": {
        "id": "finish.shadow",
        "stage": "finish",
        "role": "shadow",
        "order": 5,
        "step_no": "C4 · 2",
        "title": "阴影层",
        "subtitle": "在底色之上叠第二层：统一光源方向的暗部",
        "kind": "paint",
        "by": "图像模型 / 代码",
        "inputs": ["底色层", "光源方向（按分镜氛围 / 时间带）"],
        "operation": "在底色之上画暗部色块（头发右侧、衣服右半、腿的内侧等），颜色由底色压暗 / 偏冷得到，覆盖在底色层之上",
        "output": "阴影层 v{n}_{画号}_shadow.png",
        "checks": ["阴影不越出线稿轮廓", "重算图层栈与成稿一致"],
        "fallback": "与底色一同由 AI 局部重画",
        "prompt_ref": "—",
    },
    "finish.highlight": {
        "id": "finish.highlight",
        "stage": "finish",
        "role": "highlight",
        "order": 6,
        "step_no": "C4 · 3",
        "title": "高光层",
        "subtitle": "第三层：头发光泽、眼睛高光等亮部",
        "kind": "paint",
        "by": "图像模型 / 代码",
        "inputs": ["底色层 + 阴影层"],
        "operation": "在头发、眼睛、饰品等位置提亮（发丝高光带、眼睛反光点），叠在阴影层之上",
        "output": "高光层 v{n}_{画号}_highlight.png",
        "checks": ["高光不越出线稿轮廓"],
        "fallback": "与底色一同由 AI 局部重画",
        "prompt_ref": "—",
    },
    "finish.line": {
        "id": "finish.line",
        "stage": "finish",
        "role": "line",
        "order": 7,
        "step_no": "C4 · 4",
        "title": "线稿描线层",
        "subtitle": "把动画线稿清线（必要时换线色）后压在所有颜色层最上面",
        "kind": "line",
        "by": "图像模型 / 代码描线",
        "inputs": ["动画线稿", "线色指定"],
        "operation": "清掉草线、统一线宽，用线色把轮廓重新描在最上层，压住颜色层的边缘毛刺",
        "output": "线稿层 v{n}_{画号}_line.png",
        "checks": ["线稿闭合（作为漏涂 / 溢色判断的轮廓依据）"],
        "fallback": "由 AI 重画该张",
        "prompt_ref": "—",
    },
    "finish.combined": {
        "id": "finish.combined",
        "stage": "finish",
        "role": "combined",
        "order": 8,
        "step_no": "C4 · 5",
        "title": "上色成稿",
        "subtitle": "由下往上叠出来的最终画格：底色 → 阴影 → 高光 → 线稿",
        "kind": "paint",
        "by": "代码叠加（确定性）",
        "inputs": ["底色层", "阴影层", "高光层", "线稿层"],
        "operation": "按 z 序自下而上透明叠加，得到最终成稿；再用同一组层重算一遍，验证“图层栈 == 成稿”",
        "output": "成稿 v{n}_{画号}_color.png",
        "checks": ["重算图层栈与成稿一致", "视觉预检：上色服从线稿、符合色指定"],
        "fallback": "任何一层修好后自动重算成稿并重新合成",
        "prompt_ref": "prompts/qa_precheck.md",
    },
    "background": {
        "id": "background",
        "stage": "background",
        "order": 9,
        "step_no": "C5",
        "title": "背景三层",
        "subtitle": "与动画并行的一条线：从构图直接起稿，分远 / 中 / 近三层",
        "kind": "bg",
        "by": "图像模型",
        "inputs": ["已通过的构图线稿", "美术设定（场景调色板、时间带）", "氛围"],
        "operation": "按远 / 中 / 近三层分别出图（远层视差 0、中层 0.25、近层 0.6），合成时按视差跟随镜头移动",
        "output": "背景 far / mid / fg 三层 + background.json",
        "checks": ["背景符合美术设定", "分层干净（三层无人物残留）", "三层齐全、文件存在"],
        "fallback": "合成审打回指定背景 → 只重跑背景并重新合成",
        "prompt_ref": "prompts/qa_precheck.md",
    },
    "composite": {
        "id": "composite",
        "stage": "composite",
        "order": 10,
        "step_no": "C6",
        "title": "合成（逐帧构建）",
        "subtitle": "纯代码、可复现：每一帧都按固定顺序把上面所有层叠成成片",
        "kind": "comp",
        "by": "代码（确定性渲染）",
        "inputs": ["律表（每帧用哪张画）", "上色成稿", "背景三层", "相机关键帧 / 转场 / 台词"],
        "operation": "逐帧：背景 far → mid → fg（各自按视差做相机变换）→ 角色成稿（同一相机变换）→ 台词字幕 → 转场渐变 → 写 PNG → 编码 mp4",
        "output": "frames/f0000.png… + cut_v{n}.mp4 + composite.json（含每个合成步骤）",
        "checks": ["全部帧已渲染", "停顿帧之间无闪烁", "无计划外黑帧", "视频已编码"],
        "fallback": "成片审（Gate E）必须指定最小重做范围，只重跑被打回的那一步",
        "prompt_ref": "—",
    },
}

# Production order of the per-cut steps shown in the build panel
STEP_ORDER: list[str] = [
    "layout",
    "genga",
    "douga",
    "finish.color",
    "finish.shadow",
    "finish.highlight",
    "finish.line",
    "finish.combined",
    "background",
    "composite",
]

STAGE_LAYERS: dict[str, list[str]] = {
    "finish.color": ["color"],
    "finish.shadow": ["shadow"],
    "finish.highlight": ["highlight"],
    "finish.line": ["line"],
    "finish.combined": ["combined"],
}

# --------------------------------------------------------------------------- #
# Whole-pipeline mechanism summary (P0–Post) for the overview / tooltips
# --------------------------------------------------------------------------- #

PIPELINE_STAGES: list[dict[str, Any]] = [
    {"id": "source", "no": 1, "code": "P1", "title": "读原作", "by": "语言模型（+ 视觉模型读图）", "what": "把原作读成可回查的事实底座（角色 / 世界 / 名场面 / 不可改约束），每条结论带出处。", "gate": "Gate G1 原作解读"},
    {"id": "script", "no": 2, "code": "P2–P3", "title": "定改编、写剧本", "by": "语言模型", "what": "定改编方针与故事圣经 → 写分集剧本（场景头 / 动作描写 / 台词）。", "gate": "Gate G2 剧本"},
    {"id": "storyboard", "no": 3, "code": "P4", "title": "画分镜", "by": "语言模型", "what": "把剧本拆成 cut 表：景别、机位、运镜、动作、台词时间、氛围、音效帧区间，总帧数必须等于目标时长。", "gate": "Gate A 分镜定稿"},
    {"id": "design", "no": 4, "code": "P5", "title": "定设定", "by": "语言模型 + 图像模型", "what": "角色三面图 + 表情集 + 色指定；美术设定（场景调色板、美术板）。通过后锁定为资产。", "gate": "Gate B 设定定稿"},
    {"id": "cuts", "no": 5, "code": "C1–C6", "title": "作画", "by": "图像模型 + 确定性代码 + AI 自检", "what": "每个 cut 从构图线稿起，依次搭原画线稿、中割线稿、上色分层（底色→阴影→高光→线稿→成稿）、背景三层，最后逐帧合成。", "gate": "Gate C 构图 / Gate D 原画 / Gate E 成片"},
    {"id": "final", "no": 6, "code": "Post", "title": "编辑 · 终审", "by": "代码（ffmpeg）", "what": "按剪辑表拼接全部 cut 成片，全片 QC（帧数 / 分辨率 / 时长），终审定稿锁定。", "gate": "Gate F 全片"},
]


def mechanisms() -> dict[str, Any]:
    return {
        "cut_steps": [MECHANISMS[k] for k in STEP_ORDER],
        "pipeline": PIPELINE_STAGES,
    }


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _j(path: Path) -> Any:
    if not path.exists():
        return None
    try:
        return read_json(path)
    except Exception:
        return None


def _rev(project: Project, rel: str) -> str:
    p = project.abs(rel) if rel else None
    if p is None or not p.exists():
        return ""
    try:
        return str(int(p.stat().st_mtime))
    except Exception:
        return ""


def _layer_entry(
    project: Project,
    *,
    lid: str,
    group: str,
    stage: str,
    step_id: str,
    title: str,
    subtitle: str = "",
    role: str = "",
    rel: str = "",
    z: int = 0,
    opacity: float = 1.0,
    blend: str = "normal",
    visible: bool = True,
    note: str = "",
    source: str = "model",
) -> dict[str, Any]:
    exists = bool(rel) and project.abs(rel).exists()
    return {
        "id": lid,
        "group": group,  # ref / bg / cel / result
        "stage": stage,
        "step_id": step_id,
        "role": role,
        "title": title,
        "subtitle": subtitle,
        "file": rel if exists else "",
        "exists": exists,
        "rev": _rev(project, rel) if exists else "",
        "z": z,
        "opacity": opacity,
        "blend": blend,
        "default_visible": visible,
        "note": note,
        "source": source,
    }


# --------------------------------------------------------------------------- #
# Build manifest for one cut at one frame
# --------------------------------------------------------------------------- #


def cut_build(
    project: Project,
    cut_id: str,
    frame: int | None = None,
    *,
    state: ProjectState | None = None,
    episode_id: str | None = None,
) -> dict[str, Any]:
    state = state or project.load_state()
    ep = state.episode
    ep_id = episode_id or ep.episode_id
    sb = Storyboard.model_validate(read_json(project.storyboard_path(ep_id)))
    spec = next((c for c in sb.cuts if c.cut_id == cut_id), None)
    if spec is None:
        raise KeyError(f"cut {cut_id!r} not found in storyboard")
    cdir = project.cut_dir(cut_id, ep_id)
    layout = _j(cdir / "layout" / "layout.json")
    genga = _j(cdir / "genga" / "genga.json")
    ts_raw = _j(cdir / "genga" / "timesheet.json")
    douga = _j(cdir / "douga" / "douga.json")
    finish = _j(cdir / "finish" / "finish.json")
    background = _j(cdir / "background" / "background.json")
    composite = _j(cdir / "composite" / "composite.json")
    cstate = ep.cuts.get(cut_id)
    stages: dict[str, str] = dict(cstate.stages) if cstate is not None else {}
    fps = int(spec_fps(sb, project, ts_raw))
    dur = int(spec.duration_frames)
    if frame is None:
        frame = max(0, min(dur - 1, int(dur * 0.3)))
    frame = max(0, min(dur - 1, int(frame)))

    # ---- which drawing is on screen at this frame --------------------------
    drawing_ref = ""
    genga_ref = ""
    douga_file = ""
    ts = None
    if ts_raw:
        try:
            ts = Timesheet.model_validate(ts_raw)
            layer = find_layer(ts)
            if layer is not None:
                refs = expand_layer(layer)
                if 0 <= frame < len(refs):
                    drawing_ref = refs[frame]
        except Exception:
            ts = None
    genga_by_ref: dict[str, dict] = {}
    if genga:
        for d in genga.get("drawings", []):
            genga_by_ref[d["drawing_ref"]] = d
    if drawing_ref:
        genga_ref = drawing_ref if drawing_ref in genga_by_ref else ""
    if not genga_ref and drawing_ref and ts is not None and douga:
        # in-between → the key drawing it belongs to
        try:
            layer = find_layer(ts)
            for cell in sorted(layer.cells, key=lambda c: c.start):
                if cell.drawing_ref == drawing_ref:
                    # previous key cell
                    keys = [c.drawing_ref for c in sorted(layer.cells, key=lambda c: c.start) if c.drawing_ref.startswith("G") and c.start <= cell.start]
                    if keys:
                        genga_ref = keys[-1]
                    break
        except Exception:
            pass
    if douga and drawing_ref:
        for d in douga.get("drawings", []):
            if d.get("drawing_ref") == drawing_ref:
                douga_file = d.get("file", "")
                break

    # ---- finish layers of the current drawing --------------------------------
    fin_drawing = None
    if finish:
        fin_drawing = next((d for d in finish.get("drawings", []) if d.get("drawing_ref") == drawing_ref), None)
    fin_files: dict[str, dict] = {}
    if fin_drawing:
        for f in fin_drawing.get("files", []):
            fin_files[f.get("role", "")] = f

    # ---- stack (bottom → top) ------------------------------------------------
    stack: list[dict[str, Any]] = []
    # references (not composited; they are the guides the picture was built from)
    if layout and layout.get("files"):
        for i, f in enumerate(layout["files"][:1]):
            stack.append(
                _layer_entry(
                    project, lid=f"ref.layout.{i}", group="ref", stage="layout", step_id="layout",
                    title="构图线稿", subtitle="参照 · 整个 cut 的地基", rel=f, z=0, visible=False,
                )
            )
    if genga_ref and genga_by_ref.get(genga_ref, {}).get("file"):
        stack.append(
            _layer_entry(project, lid=f"ref.genga.{genga_ref}", group="ref", stage="genga", step_id="genga", title=f"原画线稿 {genga_ref}", subtitle="参照 · 关键姿态", rel=genga_by_ref[genga_ref]["file"], visible=False)
        )
    if douga_file and drawing_ref and drawing_ref != genga_ref:
        stack.append(
            _layer_entry(project, lid=f"ref.douga.{drawing_ref}", group="ref", stage="douga", step_id="douga", title=f"动画线稿 {drawing_ref}", subtitle="参照 · 中割", rel=douga_file, visible=False)
        )

    # background layers
    if background:
        for ly in background.get("layers", []):
            name = ly.get("name", "")
            stack.append(
                _layer_entry(
                    project,
                    lid=f"bg.{name}",
                    group="bg",
                    stage="background",
                    step_id="background",
                    title=f"背景 · { {'far': '远景', 'mid': '中景', 'fg': '近景'}.get(name, name)}",
                    subtitle=f"视差 {ly.get('parallax', 0)}",
                    role="bg",
                    rel=ly.get("file", ""),
                    z={"far": 100, "mid": 110, "fg": 120}.get(name, 110),
                    note="合成时按视差跟随镜头",
                    source="model",
                )
            )

    # cel layers (bottom-up)
    cel_roles = [("color", 200, "底色平涂", "finish.color", "最底层颜色：按色指定平涂"),
                 ("shadow", 210, "阴影层", "finish.shadow", "统一光源方向的暗部"),
                 ("highlight", 220, "高光层", "finish.highlight", "头发 / 眼睛的亮部"),
                 ("fx", 230, "特效层", "finish.highlight", "叠加特效"),
                 ("line", 240, "线稿描线层", "finish.line", "压在最上面的轮廓线")]
    for role, z, title, step_id, note in cel_roles:
        f = fin_files.get(role)
        if f is not None or role in ("color", "shadow", "highlight", "line"):
            stack.append(
                _layer_entry(
                    project,
                    lid=f"cel.{role}",
                    group="cel",
                    stage="finish",
                    step_id=step_id,
                    role=role,
                    title=title,
                    subtitle=(drawing_ref or "—") + (" · 已生成" if f else " · 未生成"),
                    rel=(f or {}).get("file", ""),
                    z=z,
                    opacity=float((f or {}).get("opacity", 1.0) or 1.0),
                    blend=str((f or {}).get("blend", "normal") or "normal"),
                    note=(f or {}).get("note", "") or note,
                    source=str((f or {}).get("method", "model") or "model"),
                )
            )

    # the rendered composite frame (final result)
    if composite:
        rp = composite.get("render_plan") or {}
        fdir = rp.get("frames_dir", "")
        frame_rel = f"{fdir}/f{frame:04d}.png" if fdir else ""
        if frame_rel and project.abs(frame_rel).exists():
            stack.append(
                _layer_entry(
                    project,
                    lid="result.frame",
                    group="result",
                    stage="composite",
                    step_id="composite",
                    role="combined",
                    title="合成成片帧",
                    subtitle=f"f{frame:04d} · 由上面所有层逐帧叠加",
                    rel=frame_rel,
                    z=300,
                    note="背景三层 → 角色成稿 → 字幕 → 转场",
                    source="code",
                )
            )

    # ---- production steps ------------------------------------------------------
    by_stage: dict[str, list[dict[str, Any]]] = {}
    for e in stack:
        if e["group"] == "cel":
            by_stage.setdefault(e["stage"], []).append(e)
    open_issues = []
    try:
        from . import issues as issue_book

        book = issue_book.load_book(project, cut_id, ep_id)
        open_issues = [i.model_dump(mode="json") for i in book.issues if i.status == "open"]
    except Exception:
        book = None

    def mk_step(mid: str, **extra: Any) -> dict[str, Any]:
        m = dict(MECHANISMS[mid])
        return {
            **m,
            "status": extra.get("status", "pending"),
            "artifact_version": extra.get("artifact_version"),
            "layers": extra.get("layers", []),
            "issues_open": extra.get("issues_open", 0),
            "parallel": extra.get("parallel", False),
            "prompt_ref": m.get("prompt_ref", ""),
            "gate": extra.get("gate", ""),
        }

    def _layer_brief(e: dict[str, Any]) -> dict[str, Any]:
        return {k: e[k] for k in ("id", "role", "title", "file", "exists", "rev", "z", "opacity", "blend", "source", "note", "subtitle")}

    steps: list[dict[str, Any]] = []
    # C1 layout
    steps.append(
        mk_step(
            "layout",
            status=stages.get("layout", "pending"),
            artifact_version=(layout or {}).get("version"),
            layers=[
                {"id": "layout", "role": "line", "title": "构图线稿", "file": (layout or {}).get("files", [""])[0] if layout and layout.get("files") else "", "exists": bool(layout and layout.get("files") and project.abs(layout["files"][0]).exists()), "rev": _rev(project, layout["files"][0]) if layout and layout.get("files") else "", "z": 10, "opacity": 1.0, "blend": "normal", "source": "model", "note": "蓝铅笔构图线稿", "subtitle": "C1"},
            ],
            gate="Gate C",
        )
    )
    # C2 genga
    g_files = [{"id": f"genga.{d['drawing_ref']}", "role": "line", "title": d["drawing_ref"], "file": d.get("file", ""), "exists": bool(d.get("file") and project.abs(d["file"]).exists()), "rev": _rev(project, d.get("file", "")), "z": 20, "opacity": 1.0, "blend": "normal", "source": "model", "note": (d.get("pose") or "")[:60], "subtitle": "原画线稿"} for d in (genga or {}).get("drawings", [])]
    steps.append(mk_step("genga", status=stages.get("genga", "pending"), artifact_version=(genga or {}).get("version"), layers=g_files, gate="Gate D"))
    # C3 douga
    d_files = [{"id": f"douga.{d['drawing_ref']}", "role": "line", "title": d["drawing_ref"], "file": d.get("file", ""), "exists": bool(d.get("file") and project.abs(d["file"]).exists()), "rev": _rev(project, d.get("file", "")), "z": 30, "opacity": 1.0, "blend": "normal", "source": "code" if d.get("source") == "genga" else "model", "note": "原画复用" if d.get("source") == "genga" else "中割", "subtitle": "动画线稿"} for d in (douga or {}).get("drawings", [])[:24]]
    steps.append(mk_step("douga", status=stages.get("douga", "pending"), artifact_version=(douga or {}).get("version"), layers=d_files))
    # C4 finish layers
    cel_entries = {e["role"]: e for e in stack if e["group"] == "cel"}
    fin_issue_by_step: dict[str, int] = {}
    role_step = {"color": "finish.color", "shadow": "finish.shadow", "highlight": "finish.highlight", "fx": "finish.highlight", "line": "finish.line"}
    for it in open_issues:
        if it.get("stage") == "finish" and it.get("drawing_ref") == drawing_ref:
            sid = "finish.combined" if it.get("code") == "stack_mismatch" else role_step.get(str((it.get("fix_params") or {}).get("role", "")), "")
            if not sid:
                # map by code family: fill/recolor→color, clip→clip layer, vlm→combined
                c = it.get("code", "")
                sid = "finish.color" if c in ("fill_hole", "color_mismatch") else "finish.combined"
            fin_issue_by_step[sid] = fin_issue_by_step.get(sid, 0) + 1
    for role, z, title, sid in (("color", 200, "底色平涂", "finish.color"), ("shadow", 210, "阴影层", "finish.shadow"), ("highlight", 220, "高光层", "finish.highlight"), ("line", 240, "线稿描线层", "finish.line")):
        e = cel_entries.get(role)
        steps.append(
            mk_step(
                sid,
                status=("done" if e and e["exists"] else stages.get("finish", "pending")),
                artifact_version=(finish or {}).get("version"),
                layers=[_layer_brief(e)] if e else [],
                issues_open=fin_issue_by_step.get(sid, 0),
            )
        )
    combined_entry = None
    if fin_files.get("combined"):
        f = fin_files["combined"]
        combined_entry = {
            "id": "cel.combined",
            "role": "combined",
            "title": "上色成稿",
            "file": f.get("file", ""),
            "exists": bool(f.get("file") and project.abs(f["file"]).exists()),
            "rev": _rev(project, f.get("file", "")),
            "z": 250,
            "opacity": 1.0,
            "blend": "normal",
            "source": "code" if fin_drawing and fin_drawing.get("stacked") else "model",
            "note": "由底色→阴影→高光→线稿 自下而上叠出" if fin_drawing and fin_drawing.get("stacked") else "图像模型直接出稿后拆分图层",
            "subtitle": drawing_ref,
        }
    steps.append(
        mk_step(
            "finish.combined",
            status=stages.get("finish", "pending"),
            artifact_version=(finish or {}).get("version"),
            layers=[combined_entry] if combined_entry else [],
            issues_open=fin_issue_by_step.get("finish.combined", 0),
        )
    )
    # C5 background
    bg_entries = [_layer_brief(e) for e in stack if e["group"] == "bg"]
    steps.append(mk_step("background", status=stages.get("background", "pending"), artifact_version=(background or {}).get("version"), layers=bg_entries, parallel=True))
    # C6 composite
    rp = (composite or {}).get("render_plan") or {}
    passes = rp.get("passes") or []
    result_entry = next((e for e in stack if e["group"] == "result"), None)
    steps.append(
        mk_step(
            "composite",
            status=stages.get("composite", "pending"),
            artifact_version=(composite or {}).get("version"),
            layers=[_layer_brief(result_entry)] if result_entry else [],
            gate="Gate E",
        )
    )
    for k, st in enumerate(steps):
        st["order"] = k + 1

    # attach the composite passes to the composite step + top-level
    comp_passes = [dict(p) for p in passes if isinstance(p, dict)]
    steps[-1]["passes"] = comp_passes

    # anchor issues to the layer they live on
    def _roles_of(issue: dict[str, Any]) -> list[str]:
        code = issue.get("code", "")
        if code in ("fill_hole", "color_mismatch", "recolor"):
            return ["color"]
        if code == "color_bleed":
            return ["color", "shadow", "highlight", "fx"]
        return ["color", "shadow", "highlight", "fx", "line"]

    for e in stack:
        if e["group"] == "cel":
            e["issue_ids"] = [
                i["issue_id"]
                for i in open_issues
                if i.get("stage") == "finish" and i.get("drawing_ref") == drawing_ref and e["role"] in _roles_of(i)
            ]
    for e in stack:
        if e["group"] in ("bg", "result"):
            e["issue_ids"] = [i["issue_id"] for i in open_issues if i.get("stage") == e["stage"]]

    built = sum(1 for e in stack if e["group"] in ("bg", "cel") and e["exists"])
    total = sum(1 for e in stack if e["group"] in ("bg", "cel"))
    return {
        "cut_id": cut_id,
        "episode_id": ep_id,
        "frame": frame,
        "fps": fps,
        "duration_frames": dur,
        "width": int(rp.get("width") or project.spec.format.width),
        "height": int(rp.get("height") or project.spec.format.height),
        "drawing_ref": drawing_ref,
        "genga_ref": genga_ref,
        "cut": {
            "cut_id": spec.cut_id,
            "order": spec.order,
            "shot_size": spec.shot_size,
            "camera_angle": spec.camera_angle,
            "camera_move": spec.camera_move,
            "action": spec.action,
            "atmosphere": spec.atmosphere,
            "time_of_day": spec.time_of_day,
            "duration_frames": spec.duration_frames,
            "characters": [c.character_id for c in spec.characters],
        },
        "stack": stack,
        "steps": steps,
        "comp_passes": comp_passes,
        "issues": open_issues,
        "summary": {
            "total_steps": len(steps),
            "done_steps": sum(1 for s in steps if s["status"] == "done"),
            "layers_built": built,
            "layers_total": total,
            "open_issues": len(open_issues),
            "blocking_issues": sum(1 for i in open_issues if i.get("severity") == "S1"),
        },
    }


def spec_fps(sb: Storyboard, project: Project, ts_raw: Any = None) -> int:
    if isinstance(ts_raw, dict) and ts_raw.get("fps"):
        return int(ts_raw["fps"])
    try:
        return int(sb.fps or project.spec.format.fps)
    except Exception:
        return 24
