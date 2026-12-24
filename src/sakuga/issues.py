"""Per-cut issue book: AI self-check findings pinned on pictures + one-click fixes + calibration.

Flow
----
1. Every stage writes its findings into ``episodes/<ep>/cuts/<cut>/qa/issues.json``.
   Each :class:`ImageIssue` carries a normalised ``region`` (0..1 of the frame),
   the picture it lives on, a ``code`` (what is wrong) and a ``fix_kind``
   (how it can be repaired).
2. Users see the findings pinned at the exact spot on the image and can fix
   them: deterministic repairs (``fill`` / ``recolor`` / ``clip``) run locally
   with Pillow; model repairs (``retouch``) reuse the existing editing
   primitives (per-drawing genga retouch, finish retouch, layout / background
   regeneration, composite rerender).
3. Every human gate verdict is joined with the AI state at that moment and
   appended to ``logs/calibration.jsonl`` → the system measures its own
   miss-rate and the thresholds / prompts get calibrated from it.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from PIL import Image

from . import layers as layer_utils
from . import pixelqa
from .models import (
    AutoQAReport,
    CalibrationRecord,
    CompositeArtifact,
    CutSpec,
    DougaArtifact,
    FinishArtifact,
    ImageIssue,
    IssueBook,
    IssueHistoryEntry,
    IssueRegion,
    ProjectState,
    QACheck,
    Storyboard,
    Timesheet,
)
from .project import Project, append_jsonl, read_json, read_jsonl, write_json
from .qa import check, image_readable, make_report
from .state import utc_now
from .timesheet import expand_layer, find_layer

FIXABLE_STAGES = ("layout", "genga", "finish", "background", "composite")
STAGE_TITLES = {
    "layout": "构图（Layout）",
    "genga": "原画",
    "douga": "动画中割",
    "finish": "上色",
    "background": "背景",
    "composite": "合成成片",
}
SLOT_TITLES = {
    "skin": "肤色",
    "hair": "发色",
    "eye": "瞳色",
    "outfit_main": "服装主色",
    "outfit_secondary": "服装辅色",
    "line": "线色",
    "sky_top": "天空",
    "ground": "地面",
    "roof": "屋檐",
    "wood": "木柱",
    "accent": "点缀",
}


class IssueError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# --------------------------------------------------------------------------- #
# Book persistence
# --------------------------------------------------------------------------- #


def issues_path(project: Project, cut_id: str, episode_id: str = "ep01") -> Path:
    return project.cut_stage_dir(cut_id, "qa", episode_id) / "issues.json"


def load_book(project: Project, cut_id: str, episode_id: str = "ep01") -> IssueBook:
    p = issues_path(project, cut_id, episode_id)
    if p.exists():
        try:
            return IssueBook.model_validate(read_json(p))
        except Exception:
            pass
    return IssueBook(cut_id=cut_id, episode_id=episode_id)


def save_book(project: Project, book: IssueBook) -> None:
    book.updated_at = utc_now()
    write_json(issues_path(project, book.cut_id, book.episode_id), book)


def _fingerprint(issue: ImageIssue) -> str:
    key = "|".join([issue.stage, issue.drawing_ref, issue.code, issue.source])
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _next_issue_id(book: IssueBook) -> str:
    n = 0
    for it in book.issues:
        if it.issue_id.startswith("I") and it.issue_id[1:].isdigit():
            n = max(n, int(it.issue_id[1:]))
    return f"I{n + 1:03d}"


def _log(book: IssueBook, action: str, issue_id: str, detail: str = "") -> None:
    book.history.append(IssueHistoryEntry(at=utc_now(), action=action, issue_id=issue_id, detail=detail[:300]))
    if len(book.history) > 240:
        book.history = book.history[-240:]


def _prune(book: IssueBook) -> None:
    resolved = [i for i in book.issues if i.status in ("fixed", "dismissed", "superseded")]
    if len(resolved) > 80:
        drop = set(id(i) for i in resolved[: len(resolved) - 80])
        book.issues = [i for i in book.issues if id(i) not in drop]


def sync_issues(
    project: Project,
    cut_id: str,
    stage: str,
    new_issues: list[ImageIssue],
    *,
    drawings: set[str] | None = None,
    artifact_version: int = 1,
    episode_id: str = "ep01",
) -> IssueBook:
    """Merge a fresh self-check result for ``stage`` into the cut's issue book.

    Scope = the given ``drawings`` (or the whole stage when ``drawings`` is None):
    previously open machine-found issues in that scope that are not reported
    again become ``superseded``; human-added issues are never auto-superseded.
    """
    book = load_book(project, cut_id, episode_id)
    scope = None if drawings is None else {d or "" for d in drawings}
    for it in new_issues:
        it.stage = it.stage or stage
        if it.drawing_ref is None:
            it.drawing_ref = ""
        it.fingerprint = _fingerprint(it)
        it.artifact_version = artifact_version or 1
        if not it.created_at:
            it.created_at = utc_now()

    fresh_by_fp = {i.fingerprint: i for i in new_issues}
    # supersede stale machine issues in scope
    for old in book.issues:
        if old.status != "open" or old.stage != stage or old.source == "human":
            continue
        if scope is not None and (old.drawing_ref or "") not in scope:
            continue
        if old.fingerprint not in fresh_by_fp:
            old.status = "superseded"
            old.resolved_at = utc_now()
            _log(book, "superseded", old.issue_id, old.title)

    existing_open = {i.fingerprint: i for i in book.issues if i.status == "open" and i.source != "human"}
    for fp, it in fresh_by_fp.items():
        prev = existing_open.get(fp)
        if prev is not None:
            prev.title = it.title or prev.title
            prev.detail = it.detail or prev.detail
            prev.severity = it.severity
            prev.region = it.region or prev.region
            prev.file = it.file or prev.file
            prev.fix_kind = it.fix_kind
            prev.fix_params = it.fix_params
            prev.artifact_version = it.artifact_version
            continue
        it.issue_id = _next_issue_id(book)
        book.issues.append(it)
        _log(book, "found", it.issue_id, f"{it.title} {it.detail}".strip())
    _prune(book)
    save_book(project, book)
    return book


# --------------------------------------------------------------------------- #
# Deterministic checks (referee #1) — produce QAChecks + pinned issues
# --------------------------------------------------------------------------- #


def cut_spec(project: Project, cut_id: str, episode_id: str = "ep01") -> CutSpec | None:
    p = project.storyboard_path(episode_id)
    if not p.exists():
        return None
    try:
        sb = Storyboard.model_validate(read_json(p))
    except Exception:
        return None
    return next((c for c in sb.cuts if c.cut_id == cut_id), None)


def palette_for_cut(project: Project, cut: CutSpec | None) -> tuple[dict[str, str], str]:
    """(palette dict, line colour) of the first character sheet used by the cut."""
    from .stages_episode import load_character_sheets

    try:
        sheets = load_character_sheets(project)
    except Exception:
        sheets = {}
    primary = None
    if cut is not None:
        for cc in cut.characters:
            if cc.character_id in sheets:
                primary = sheets[cc.character_id]
                break
    if primary is None and sheets:
        primary = next(iter(sheets.values()))
    if primary is None:
        return {}, "#1A1A1A"
    return {c.slot: c.hex for c in primary.palette}, primary.line_color or "#1A1A1A"


def finish_drawing_checks(
    project: Project,
    drawing: Any,
    palette: dict[str, str],
    *,
    version: int = 1,
) -> tuple[list[QACheck], list[ImageIssue]]:
    """Deterministic QA for one finished drawing (layered cel)."""
    ref = drawing.drawing_ref
    checks: list[QACheck] = []
    issues: list[ImageIssue] = []
    by_role = {f.role: project.abs(f.file) for f in drawing.files if f.file}
    combined = by_role.get("combined")
    line = by_role.get("line")
    color = by_role.get("color")
    if line is None or color is None or combined is None or not line.exists() or not color.exists():
        checks.append(check("finish_layers_present", False, "缺少线稿 / 底色 / 成稿图层（旧版单层上色）", severity="warning"))
        return checks, issues
    paints = [by_role[r] for r in ("color", "shadow", "highlight", "fx") if r in by_role and by_role[r].exists()]
    stack_paints = [by_role[r] for r in ("color", "shadow", "highlight", "fx") if r in by_role and by_role[r].exists()]

    # 1) 漏涂（闭合区域未上色）
    try:
        holes = pixelqa.find_fill_holes(line, stack_paints, palette)
    except Exception as exc:  # pragma: no cover - defensive
        holes = []
        checks.append(check("no_fill_holes", False, f"检测失败: {exc}"))
    else:
        checks.append(check("no_fill_holes", not holes, f"{len(holes)} 处未上色" if holes else "0 处"))
    for h in holes:
        slot = h.get("slot") or ""
        slot_cn = SLOT_TITLES.get(slot, slot or "未识别色块")
        issues.append(
            ImageIssue(
                stage="finish",
                drawing_ref=ref,
                file=project.rel(color),
                artifact_version=version,
                code="fill_hole",
                source="deterministic",
                title=f"底色漏涂：{slot_cn}",
                detail=(
                    f"线稿围出的闭合区域里没有涂色（面积 {h['area']} px）。"
                    f"按周围颜色判断应填色指定「{slot}」{h.get('hex') or ''}。"
                ),
                severity="S2",
                region=IssueRegion(**h["region"]),
                fix_kind="fill",
                fix_params={"slot": slot, "hex": h.get("hex", ""), "bbox_px": h["bbox"]},
            )
        )

    # 2) 溢色（颜色越出线稿轮廓）
    try:
        bleeds = pixelqa.find_color_bleed(line, paints)
    except Exception as exc:  # pragma: no cover
        bleeds = []
        checks.append(check("no_color_bleed", False, f"检测失败: {exc}"))
    else:
        checks.append(check("no_color_bleed", not bleeds, f"{len(bleeds)} 处颜色越界" if bleeds else "0 处"))
    for b in bleeds:
        issues.append(
            ImageIssue(
                stage="finish",
                drawing_ref=ref,
                file=project.rel(color),
                artifact_version=version,
                code="color_bleed",
                source="deterministic",
                title="颜色越出线稿轮廓",
                detail=f"有 {b['area']} px 的颜色落在人物轮廓之外，应擦除。",
                severity="S2",
                region=IssueRegion(**b["region"]),
                fix_kind="clip",
                fix_params={"bbox_px": b["bbox"]},
            )
        )

    # 3) 色指定（主色偏离色板）
    if palette:
        try:
            mism = pixelqa.find_palette_mismatch(color, palette)
        except Exception as exc:  # pragma: no cover
            mism = []
            checks.append(check("colors_match_palette", False, f"检测失败: {exc}"))
        else:
            checks.append(
                check(
                    "colors_match_palette",
                    not mism,
                    f"{len(mism)} 个主色偏离色指定" if mism else "主色均在色指定内",
                )
            )
        for m in mism:
            issues.append(
                ImageIssue(
                    stage="finish",
                    drawing_ref=ref,
                    file=project.rel(color),
                    artifact_version=version,
                    code="color_mismatch",
                    source="deterministic",
                    title=f"颜色偏离色指定：{m['hex']}",
                    detail=(
                        f"底色主色 {m['hex']}（占 {m['share'] * 100:.1f}%）与最近的色指定"
                        f"「{m['nearest_slot']}」{m['nearest_hex']} 相差 ΔE00={m['delta_e']}（阈值 12）。"
                    ),
                    severity="S2",
                    region=IssueRegion(x=m["region"]["x"], y=m["region"]["y"], w=m["region"]["w"], h=m["region"]["h"]),
                    fix_kind="recolor",
                    fix_params={"hex": m["hex"], "nearest_slot": m["nearest_slot"]},
                )
            )
    else:
        checks.append(check("colors_match_palette", True, "无角色色指定，跳过", severity="warning"))

    # 4) 重算一致：由下往上重算的图层栈必须等于成稿
    try:
        cmp_res = pixelqa.compare_to_combined(
            [f.model_dump() for f in drawing.files if f.role != "combined"], combined, base_dir=project.root
        )
    except Exception as exc:  # pragma: no cover
        cmp_res = {"passed": False, "mean_abs_diff": -1, "changed_ratio": -1, "error": str(exc)}
    checks.append(
        check(
            "stack_recompose_matches_combined",
            bool(cmp_res.get("passed")),
            f"平均差 {cmp_res.get('mean_abs_diff')} · 变化像素 {float(cmp_res.get('changed_ratio', 0)) * 100:.2f}%",
        )
    )
    if not cmp_res.get("passed"):
        issues.append(
            ImageIssue(
                stage="finish",
                drawing_ref=ref,
                file=project.rel(combined),
                artifact_version=version,
                code="stack_mismatch",
                source="deterministic",
                title="图层叠加结果与成稿不一致",
                detail=(
                    f"从线稿往上重新叠加图层后与成稿不同（平均差 {cmp_res.get('mean_abs_diff')}）。"
                    "可能是图层被单独改过但成稿没有重算。"
                ),
                severity="S2",
                fix_kind="none",
            )
        )
    return checks, issues


def composite_checks(project: Project, cut_id: str, episode_id: str = "ep01") -> tuple[list[QACheck], list[ImageIssue]]:
    """Deterministic QA on rendered composite frames (holds must not flicker, no unplanned black frames)."""
    comp_dir = project.cut_stage_dir(cut_id, "composite", episode_id)
    comp_path = comp_dir / "composite.json"
    ts_path = project.cut_stage_dir(cut_id, "genga", episode_id) / "timesheet.json"
    checks: list[QACheck] = []
    issues: list[ImageIssue] = []
    if not comp_path.exists() or not ts_path.exists():
        return checks, issues
    comp = CompositeArtifact.model_validate(read_json(comp_path))
    ts = Timesheet.model_validate(read_json(ts_path))
    layer = find_layer(ts)
    refs = expand_layer(layer) if layer is not None else []
    dur = ts.duration_frames
    fade_in = set(range(min(12, dur // 4))) if comp.render_plan.transition_in == "fade_in" else set()
    fade_out = set(range(dur - min(12, dur // 4), dur)) if comp.render_plan.transition_out == "fade_out" else set()
    frames_dir = project.abs(comp.render_plan.frames_dir) if comp.render_plan.frames_dir else comp_dir / "frames"
    try:
        res = pixelqa.check_frame_sequence(frames_dir, refs, fade_frames=fade_in | fade_out)
    except Exception as exc:  # pragma: no cover
        checks.append(check("no_flicker_on_holds", False, f"检测失败: {exc}", severity="warning"))
        return checks, issues
    checks.append(
        check(
            "no_flicker_on_holds",
            not res["flicker"],
            f"{len(res['flicker'])} 处停顿帧亮度跳变" if res["flicker"] else f"{res['hold_pairs']} 对停顿帧稳定",
        )
    )
    checks.append(
        check("no_unplanned_black_frames", not res["black_frames"], f"{len(res['black_frames'])} 帧异常黑帧" if res["black_frames"] else "无")
    )
    if res["flicker"]:
        frames = ", ".join(f"f{x['frame']:04d}" for x in res["flicker"][:8])
        issues.append(
            ImageIssue(
                stage="composite",
                drawing_ref="",
                file=project.rel(frames_dir / f"f{res['flicker'][0]['frame']:04d}.png"),
                artifact_version=comp.version,
                code="flicker",
                source="deterministic",
                title="停顿帧之间出现闪烁",
                detail=f"同一张画维持期间亮度发生变化：{frames}（阈值 {4.0}/255）。",
                severity="S2",
                fix_kind="rerender",
            )
        )
    if res["black_frames"]:
        frames = ", ".join(f"f{x:04d}" for x in res["black_frames"][:8])
        issues.append(
            ImageIssue(
                stage="composite",
                drawing_ref="",
                file=project.rel(frames_dir / f"f{res['black_frames'][0]:04d}.png"),
                artifact_version=comp.version,
                code="black_frame",
                source="deterministic",
                title="出现计划外黑帧",
                detail=f"不在渐入 / 渐出区间却接近全黑的帧：{frames}。",
                severity="S1",
                fix_kind="rerender",
            )
        )
    return checks, issues


def douga_checks(project: Project, cut_id: str, episode_id: str = "ep01") -> tuple[list[QACheck], list[ImageIssue]]:
    d_path = project.cut_stage_dir(cut_id, "douga", episode_id) / "douga.json"
    if not d_path.exists():
        return [], []
    art = DougaArtifact.model_validate(read_json(d_path))
    checks: list[QACheck] = []
    issues: list[ImageIssue] = []
    blank: list[str] = []
    for d in art.drawings:
        p = project.abs(d.file)
        if not p.exists():
            blank.append(d.drawing_ref)
            continue
        try:
            cov = pixelqa.ink_coverage(p)
        except Exception:
            cov = 0.0
        if cov < 0.002 or cov > 0.75:
            blank.append(d.drawing_ref)
            issues.append(
                ImageIssue(
                    stage="douga",
                    drawing_ref=d.drawing_ref,
                    file=d.file,
                    artifact_version=art.version,
                    code="blank_drawing",
                    source="deterministic",
                    title="线条缺失或异常（空白 / 涂满）",
                    detail=f"{d.drawing_ref} 的墨线覆盖率 {cov * 100:.2f}%，不属于正常线稿范围（0.2%–75%）。",
                    severity="S1",
                    fix_kind="none",
                )
            )
    checks.append(check("douga_lineart_not_blank", not blank, ", ".join(blank[:8]) if blank else f"{len(art.drawings)} 张正常"))
    return checks, issues


def record_finish_issues(project: Project, draw_checks: dict[str, list[QACheck]], issues: list[ImageIssue], *, version: int, episode_id: str = "ep01", cut_id: str) -> None:
    """Helper used by run_finish: write the aggregate QA report and sync the issue book."""
    flat: list[QACheck] = []
    for ref, cs in draw_checks.items():
        for c in cs:
            flat.append(QACheck(name=c.name, passed=c.passed, detail=f"[{ref}] {c.detail}" if c.detail else f"[{ref}]", severity=c.severity))
    report = AutoQAReport(
        target=f"finish:{cut_id}",
        passed=all(c.passed for c in flat if c.severity == "error"),
        checks=flat,
        issues=issues,
    )
    write_json(project.cut_stage_dir(cut_id, "finish", episode_id) / "finish_qa.json", report)
    sync_issues(project, cut_id, "finish", issues, drawings=set(draw_checks.keys()), artifact_version=version, episode_id=episode_id)


# --------------------------------------------------------------------------- #
# Scan (re-run deterministic self-check on existing artifacts)
# --------------------------------------------------------------------------- #


def scan(project: Project, cut_id: str, stage: str | None = None, *, drawing_ref: str | None = None) -> dict[str, Any]:
    """Re-run deterministic self-check for one cut (all finished stages or just ``stage``)."""
    state = project.load_state()
    ep_id = state.episode.episode_id
    spec = cut_spec(project, cut_id, ep_id)
    if spec is None:
        raise IssueError(404, f"分镜里没有 cut: {cut_id}")
    stages = [stage] if stage else ["finish", "douga", "composite"]
    scanned: list[str] = []
    found = 0
    for st in stages:
        if st == "finish":
            fpath = project.cut_stage_dir(cut_id, "finish", ep_id) / "finish.json"
            if not fpath.exists():
                continue
            fin = FinishArtifact.model_validate(read_json(fpath))
            palette, _ = palette_for_cut(project, spec)
            targets = [d for d in fin.drawings if not drawing_ref or d.drawing_ref == drawing_ref]
            if not targets:
                continue
            checks_by: dict[str, list[QACheck]] = {}
            issues: list[ImageIssue] = []
            for d in targets:
                cs, iss = finish_drawing_checks(project, d, palette, version=fin.version)
                checks_by[d.drawing_ref] = cs
                issues.extend(iss)
            # keep checks of drawings that were not rescanned
            qa_path = project.cut_stage_dir(cut_id, "finish", ep_id) / "finish_qa.json"
            if drawing_ref and qa_path.exists():
                old = read_json(qa_path)
                for c in old.get("checks", []):
                    ref = (c.get("detail", "").split("]")[0].lstrip("[")) if c.get("detail", "").startswith("[") else ""
                    if ref and ref not in checks_by:
                        checks_by.setdefault(ref, []).append(QACheck(**c))
            record_finish_issues(project, checks_by, _merge_open_issues(project, cut_id, ep_id, "finish", issues, set(checks_by.keys())), version=fin.version, episode_id=ep_id, cut_id=cut_id)
            scanned.append("finish")
            found += len(issues)
        elif st == "douga":
            if not (project.cut_stage_dir(cut_id, "douga", ep_id) / "douga.json").exists():
                continue
            cs, iss = douga_checks(project, cut_id, ep_id)
            ddir = project.cut_stage_dir(cut_id, "douga", ep_id)
            report = make_report(f"douga:{cut_id}", cs)
            write_json(ddir / "douga_qa.json", report)
            sync_issues(project, cut_id, "douga", iss, artifact_version=1, episode_id=ep_id)
            scanned.append("douga")
            found += len(iss)
        elif st == "composite":
            cpath = project.cut_stage_dir(cut_id, "composite", ep_id) / "composite.json"
            if not cpath.exists():
                continue
            cs, iss = composite_checks(project, cut_id, ep_id)
            comp = read_json(cpath)
            ver = int(comp.get("version", 1))
            qa_path = project.cut_stage_dir(cut_id, "composite", ep_id) / "composite_qa.json"
            base_report = read_json(qa_path) if qa_path.exists() else {"target": f"cut:{cut_id}", "checks": []}
            base_checks = [c for c in base_report.get("checks", []) if c.get("name") not in {"no_flicker_on_holds", "no_unplanned_black_frames"}]
            all_checks = [QACheck(**c) for c in base_checks] + cs
            report = AutoQAReport(target=f"cut:{cut_id}", passed=all(c.passed for c in all_checks if c.severity == "error"), checks=all_checks, issues=iss)
            write_json(qa_path, report)
            sync_issues(project, cut_id, "composite", iss, artifact_version=ver, episode_id=ep_id)
            scanned.append("composite")
            found += len(iss)
    book = load_book(project, cut_id, ep_id)
    return _book_payload(project, book, state)


def _merge_open_issues(project: Project, cut_id: str, ep_id: str, stage: str, fresh: list[ImageIssue], drawings: set[str]) -> list[ImageIssue]:
    """For partial rescans (one drawing): keep fresh issues + open machine issues of other drawings of the stage."""
    if not drawings:
        return fresh
    book = load_book(project, cut_id, ep_id)
    out = list(fresh)
    fresh_fp = {_fingerprint(i) for i in fresh}
    for old in book.issues:
        if old.stage == stage and old.status == "open" and old.source != "human":
            if (old.drawing_ref or "") not in drawings and old.fingerprint not in fresh_fp:
                out.append(old)
    return out


def _book_payload(project: Project, book: IssueBook, state: ProjectState | None = None) -> dict[str, Any]:
    open_issues = [i for i in book.issues if i.status == "open"]
    return {
        "cut_id": book.cut_id,
        "updated_at": book.updated_at,
        "issues": [i.model_dump(mode="json") for i in book.issues],
        "open_count": len(open_issues),
        "blocking_count": sum(1 for i in open_issues if i.severity == "S1"),
        "history": [h.model_dump(mode="json") for h in book.history[-40:]],
    }


def get_issues(project: Project, cut_id: str, episode_id: str | None = None) -> dict[str, Any]:
    ep_id = episode_id or project.load_state().episode.episode_id
    book = load_book(project, cut_id, ep_id)
    payload = _book_payload(project, book)
    payload["calibration"] = calibration_stats(project)
    return payload


# --------------------------------------------------------------------------- #
# Human annotations
# --------------------------------------------------------------------------- #


def add_human_issue(project: Project, cut_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    state = project.load_state()
    ep_id = state.episode.episode_id
    spec = cut_spec(project, cut_id, ep_id)
    if spec is None:
        raise IssueError(404, f"分镜里没有 cut: {cut_id}")
    stage = str(payload.get("stage") or "").strip()
    if stage not in FIXABLE_STAGES:
        raise IssueError(422, "stage 必须是 layout / genga / finish / background / composite 之一")
    title = str(payload.get("title") or "").strip()[:80]
    detail = str(payload.get("detail") or "").strip()[:600]
    if not title and not detail:
        raise IssueError(422, "请至少填写标题或说明")
    severity = str(payload.get("severity") or "S2").upper()
    if severity not in ("S1", "S2", "S3"):
        severity = "S2"
    region = None
    raw_region = payload.get("region")
    if isinstance(raw_region, dict):
        try:
            x = max(0.0, min(0.999, float(raw_region.get("x", 0))))
            y = max(0.0, min(0.999, float(raw_region.get("y", 0))))
            w = max(0.004, min(1.0 - x, float(raw_region.get("w", 0.1))))
            h = max(0.004, min(1.0 - y, float(raw_region.get("h", 0.1))))
            region = IssueRegion(x=round(x, 4), y=round(y, 4), w=round(w, 4), h=round(h, 4))
        except (TypeError, ValueError):
            raise IssueError(422, "region 必须是 {x,y,w,h}（0–1 归一化坐标）")
    file = str(payload.get("file") or "").strip()
    if file:
        try:
            target = project.abs(file).resolve()
            target.relative_to(project.root.resolve())
            if not target.exists() or not target.is_file():
                raise IssueError(422, "指定的图片文件不存在")
            if not image_readable(target):
                raise IssueError(422, "指定的文件不是可读图片")
        except ValueError:
            raise IssueError(403, "文件路径越界")
    drawing_ref = str(payload.get("drawing_ref") or "").strip().upper()[:40]
    instruction = str(payload.get("instruction") or detail or title).strip()
    book = load_book(project, cut_id, ep_id)
    issue = ImageIssue(
        issue_id=_next_issue_id(book),
        stage=stage,
        drawing_ref=drawing_ref,
        file=file,
        artifact_version=0,
        code="human_note",
        source="human",
        title=title or "人工标注",
        detail=detail,
        severity=severity,  # type: ignore[arg-type]
        region=region,
        fix_kind="retouch" if file else "none",
        fix_params={"instruction": instruction},
        status="open",
        created_at=utc_now(),
    )
    issue.fingerprint = _fingerprint(issue)
    book.issues.append(issue)
    _log(book, "human_added", issue.issue_id, f"{issue.title}")
    save_book(project, book)
    return {"issue": issue.model_dump(mode="json"), **_book_payload(project, book, state)}


def dismiss_issue(project: Project, cut_id: str, issue_id: str) -> dict[str, Any]:
    state = project.load_state()
    ep_id = state.episode.episode_id
    book = load_book(project, cut_id, ep_id)
    it = next((i for i in book.issues if i.issue_id == issue_id), None)
    if it is None:
        raise IssueError(404, f"找不到问题 {issue_id}")
    if it.status == "open":
        it.status = "dismissed"
        it.resolved_at = utc_now()
        _log(book, "dismissed", it.issue_id, it.title)
        save_book(project, book)
    return {"issue": it.model_dump(mode="json"), **_book_payload(project, book, state)}


# --------------------------------------------------------------------------- #
# Fixes
# --------------------------------------------------------------------------- #


def _next_fix_index(finish_dir: Path, prefix: str) -> int:
    k = 1
    while list(finish_dir.glob(f"{prefix}_fix{k}_*")):
        k += 1
    return k


def _guard_finish_editable(cut_state: Any) -> None:
    if cut_state.locked:
        raise IssueError(409, "全片已锁定（已通过终审）；如需修复请先重新打开终审（Gate F）")
    if cut_state.gates.get("cut") == "approved":
        raise IssueError(409, "成片审已通过；如需修上色请先打回成片审")
    if cut_state.gates.get("genga") != "approved":
        raise IssueError(409, "原画审还没通过，上色尚未定稿，暂时不能修")
    if cut_state.stages.get("finish") not in ("done", "rework"):
        raise IssueError(409, "上色还没有就绪（可能正被打回）；请先生成上色")
    if cut_state.gates.get("cut") == "changes_requested":
        if cut_state.stages.get("finish") == "pending" or cut_state.stages.get("background") != "done":
            raise IssueError(409, "成片审这次打回的不是上色 / 合成；请先处理被打回的工序")


def _rerender_after_fix(project: Project, state: ProjectState, cut_id: str, provider: Any) -> tuple[bool, str]:
    from . import editing

    try:
        res = editing.rerender_composite(project, state, cut_id, provider)
        return True, f"已重新合成（v{res.get('version', '?')}）"
    except editing.EditingError as exc:
        return False, f"未自动重新合成：{exc.detail}"
    except Exception as exc:  # pragma: no cover
        return False, f"未自动重新合成：{exc}"


def _update_finish_qa_file(project: Project, cut_id: str, ep_id: str, version: int, book_issues: list[ImageIssue]) -> None:
    path = project.cut_stage_dir(cut_id, "finish", ep_id) / "finish_qa.json"
    if path.exists():
        try:
            report = AutoQAReport.model_validate(read_json(path))
            report.issues = [i for i in book_issues if i.stage == "finish" and i.status == "open"]
            report.passed = all(c.passed for c in report.checks if c.severity == "error")
            write_json(path, report)
        except Exception:
            pass


def _fix_finish_layers(project: Project, state: ProjectState, cut_id: str, issue: ImageIssue, provider: Any) -> dict[str, Any]:
    ep_id = state.episode.episode_id
    cut_state = state.episode.cuts.get(cut_id)
    if cut_state is None:
        raise IssueError(409, "cut 还没开工")
    _guard_finish_editable(cut_state)
    finish_dir = project.cut_stage_dir(cut_id, "finish", ep_id)
    finish_path = finish_dir / "finish.json"
    if not finish_path.exists():
        raise IssueError(409, "上色还没有生成")
    fin = FinishArtifact.model_validate(read_json(finish_path))
    drawing = next((d for d in fin.drawings if d.drawing_ref == issue.drawing_ref), None)
    if drawing is None:
        raise IssueError(404, f"找不到图 {issue.drawing_ref}")
    by_role = {f.role: f for f in drawing.files}
    if "line" not in by_role or "color" not in by_role:
        raise IssueError(409, "这张图没有分层（旧版单层上色），请改用「让 AI 重画」")
    spec = cut_spec(project, cut_id, ep_id)
    palette, line_color = palette_for_cut(project, spec)
    line_p = project.abs(by_role["line"].file)
    color_p = project.abs(by_role["color"].file)
    paints = [project.abs(by_role[r].file) for r in ("color", "shadow", "highlight", "fx") if r in by_role and project.abs(by_role[r].file).exists()]
    before_files = [f.file for f in drawing.files]

    k = _next_fix_index(finish_dir, f"v{fin.version}_{drawing.drawing_ref}")
    prefix = f"v{fin.version}_{drawing.drawing_ref}_fix{k}"
    new_color = finish_dir / f"{prefix}_base.png"
    new_combined = finish_dir / f"{prefix}_color.png"
    Image.open(color_p).save(new_color, "PNG")

    note = ""
    bbox_px = issue.fix_params.get("bbox_px")
    if issue.fix_kind == "fill":
        painted, _ = pixelqa.fill_holes_inplace(
            new_color, line_p, paints, palette, region_bbox=tuple(bbox_px) if isinstance(bbox_px, (list, tuple)) and len(bbox_px) == 4 else None
        )
        slot = issue.fix_params.get("slot") or ""
        slot_cn = SLOT_TITLES.get(slot, slot or "周边颜色")
        note = f"已按色指定「{slot_cn}」自动补涂 {painted} px"
        if painted == 0:
            raise IssueError(422, "没有找到可补涂的漏色区域（可能已被修过）；请重新自检")
    elif issue.fix_kind == "recolor":
        changed = pixelqa.snap_colors_to_palette(new_color, palette)
        note = f"已把 {changed} px 偏离色指定的颜色吸附回最近的色指定"
        if changed == 0:
            raise IssueError(422, "没有需要吸附的颜色；请重新自检")
    elif issue.fix_kind == "clip":
        # clip all paint layers: work on copies so the originals stay intact
        layer_paths_new: dict[str, Path] = {}
        cleared = 0
        for role in ("color", "shadow", "highlight", "fx"):
            if role not in by_role:
                continue
            src = project.abs(by_role[role].file)
            if role == "color":
                dst = new_color
            else:
                dst = finish_dir / f"{prefix}_{layer_utils.ROLE_SUFFIX[role]}.png"
                Image.open(src).save(dst, "PNG")
            cleared += pixelqa.clip_bleed_inplace([dst], line_p)
            layer_paths_new[role] = dst
        note = f"已擦除线稿轮廓外的 {cleared} px 溢色"
        if cleared == 0:
            raise IssueError(422, "没有找到越界的颜色；请重新自检")
    else:  # pragma: no cover - defensive
        raise IssueError(422, f"不支持的自动修复方式: {issue.fix_kind}")

    # re-stack combined from the (possibly updated) layers
    stack: dict[str, Path] = {"line": line_p}
    for role in ("color", "shadow", "highlight", "fx"):
        if role not in by_role:
            continue
        if issue.fix_kind == "clip":
            stack[role] = new_color if role == "color" else finish_dir / f"{prefix}_{layer_utils.ROLE_SUFFIX[role]}.png"
        elif role == "color":
            stack[role] = new_color
        else:
            stack[role] = project.abs(by_role[role].file)
    layer_utils.stack_to_combined(stack, new_combined)

    # rebuild files list: combined first
    new_files = [
        by_role["combined"].model_copy(update={"file": project.rel(new_combined)}),
    ]
    for f in drawing.files:
        if f.role == "combined":
            continue
        if f.role == "color":
            new_files.append(f.model_copy(update={"file": project.rel(new_color), "method": "code"}))
        elif issue.fix_kind == "clip" and f.role in ("shadow", "highlight", "fx") and f.role in stack:
            new_files.append(f.model_copy(update={"file": project.rel(stack[f.role]), "method": "code"}))
        else:
            new_files.append(f)
    drawing.files = new_files
    drawing.palette_checked = image_readable(new_combined)
    drawing.stacked = True
    write_json(finish_path, fin)

    # re-run deterministic QA for this drawing and sync the issue book
    checks, fresh = finish_drawing_checks(project, drawing, palette, version=fin.version)
    book = load_book(project, cut_id, ep_id)
    # replace checks of this drawing inside finish_qa.json
    qa_path = finish_dir / "finish_qa.json"
    old_checks: list[QACheck] = []
    if qa_path.exists():
        try:
            old_checks = [c for c in AutoQAReport.model_validate(read_json(qa_path)).checks if not c.detail.startswith(f"[{drawing.drawing_ref}]")]
        except Exception:
            old_checks = []
    merged = old_checks + [QACheck(name=c.name, passed=c.passed, detail=f"[{drawing.drawing_ref}] {c.detail}", severity=c.severity) for c in checks]
    # other drawings' open issues stay; this drawing's are replaced
    other_open = [i for i in book.issues if i.stage == "finish" and i.status == "open" and i.drawing_ref != drawing.drawing_ref]
    report = AutoQAReport(
        target=f"finish:{cut_id}",
        passed=all(c.passed for c in merged if c.severity == "error"),
        checks=merged,
        issues=[i for i in fresh] + other_open,
    )
    write_json(qa_path, report)
    sync_issues(project, cut_id, "finish", fresh, drawings={drawing.drawing_ref}, artifact_version=fin.version, episode_id=ep_id)

    # mark the issue fixed
    book = load_book(project, cut_id, ep_id)
    target = next((i for i in book.issues if i.issue_id == issue.issue_id), None)
    if target is not None:
        target.status = "fixed"
        target.resolved_at = utc_now()
        target.fix_note = note
        # a fresh duplicate with the same fingerprint (if any) is resolved by the fix
        book.issues = [i for i in book.issues if not (i.status == "open" and i.stage == "finish" and i.drawing_ref == drawing.drawing_ref and i.code == issue.code)]
        _log(book, "fixed", target.issue_id, note)
        save_book(project, book)

    state_changed = False
    if cut_state.stages.get("finish") == "rework":
        # a fix inside rework only clears the rework flag when no unfinished target remains
        cut_state.stages["finish"] = "done"
        state_changed = True
    rerendered, rerender_note = (False, "")
    if (project.cut_stage_dir(cut_id, "composite", ep_id) / "composite.json").exists():
        rerendered, rerender_note = _rerender_after_fix(project, state, cut_id, provider)
    from . import editing

    if _promote(cut_state):
        state_changed = True
    if state_changed:
        project.save_state(state)
    return {
        "issue": target.model_dump(mode="json") if target is not None else None,
        "stage": "finish",
        "drawing_ref": drawing.drawing_ref,
        "before_files": before_files,
        "after_file": project.rel(new_combined),
        "fix_note": note,
        "rerendered": rerendered,
        "rerender_note": rerender_note,
    }


def _promote(cut_state: Any) -> bool:
    """If Gate E / Gate D was rework-mode and the stage is now done again, return it to review."""
    changed = False
    for gate, stages in (("cut", ["composite"]), ("genga", ["genga"]), ("layout", ["layout"])):
        if cut_state.gates.get(gate) == "changes_requested" and all(cut_state.stages.get(s) == "done" for s in stages):
            cut_state.gates[gate] = "awaiting_review"
            changed = True
    return changed


def fix_issue(project: Project, state: ProjectState, cut_id: str, issue_id: str, provider: Any = None) -> dict[str, Any]:
    ep_id = state.episode.episode_id
    book = load_book(project, cut_id, ep_id)
    issue = next((i for i in book.issues if i.issue_id == issue_id), None)
    if issue is None:
        raise IssueError(404, f"找不到问题 {issue_id}")
    if issue.status != "open":
        raise IssueError(409, f"这个问题已经是「{issue.status}」状态，不需要再修")
    result: dict[str, Any]
    if issue.fix_kind in ("fill", "recolor", "clip"):
        result = _fix_finish_layers(project, state, cut_id, issue, provider)
    elif issue.fix_kind == "rerender" or (issue.fix_kind == "retouch" and issue.stage == "composite"):
        from . import editing

        cut_state = state.episode.cuts.get(cut_id)
        if cut_state is None:
            raise IssueError(409, "cut 还没开工")
        try:
            res = editing.rerender_composite(project, state, cut_id, provider)
        except editing.EditingError as exc:
            raise IssueError(exc.status, exc.detail)
        result = {"stage": "composite", "rerendered": True, "after_file": res.get("after_file", ""), "fix_note": "已重新合成成片"}
        _mark_fixed(project, cut_id, ep_id, issue_id, result["fix_note"])
    elif issue.fix_kind == "retouch":
        from . import editing

        instruction = str(issue.fix_params.get("instruction") or "").strip() or f"{issue.title}：{issue.detail}".strip("：")
        if issue.region is not None:
            r = issue.region
            instruction += f"（位置：画面 x {r.x:.2f}–{r.x + r.w:.2f}、y {r.y:.2f}–{r.y + r.h:.2f}，只改这一带）"
        try:
            if issue.stage == "layout":
                res = editing.regenerate_layout(project, state, cut_id, instruction, provider)
            elif issue.stage == "genga":
                res = editing.retouch_genga(project, state, cut_id, issue.drawing_ref or "G1", instruction, provider)
            elif issue.stage == "finish":
                res = editing.retouch_finish(project, state, cut_id, issue.drawing_ref, instruction, provider)
            elif issue.stage == "background":
                res = editing.regenerate_background(project, state, cut_id, instruction, provider)
            else:
                raise IssueError(422, f"这个工序不支持让 AI 重画: {issue.stage}")
        except editing.EditingError as exc:
            raise IssueError(exc.status, exc.detail)
        note = f"已让 AI 按说明重画（{STAGE_TITLES.get(issue.stage, issue.stage)}）"
        result = {"stage": issue.stage, **{k: v for k, v in res.items() if k != "qa_passed"}, "fix_note": note}
        _mark_fixed(project, cut_id, ep_id, issue_id, note)
        if issue.stage != "composite":
            scan(project, cut_id, issue.stage, drawing_ref=issue.drawing_ref or None)
    else:
        raise IssueError(422, "这个问题没有可自动修复的动作；请人工处理，或「忽略」它")
    book = load_book(project, cut_id, ep_id)
    out = dict(result)
    out["issue"] = next((i.model_dump(mode="json") for i in book.issues if i.issue_id == issue_id), None)
    out.update({k: v for k, v in _book_payload(project, book, state).items() if k in ("issues", "open_count", "blocking_count", "history", "updated_at")})
    return out


def _mark_fixed(project: Project, cut_id: str, ep_id: str, issue_id: str, note: str) -> None:
    book = load_book(project, cut_id, ep_id)
    it = next((i for i in book.issues if i.issue_id == issue_id), None)
    if it is None:
        return
    it.status = "fixed"
    it.resolved_at = utc_now()
    it.fix_note = note
    # issues of the same scope that were open from the same finding family are superseded
    other = [i for i in book.issues if i is not it and i.status == "open" and i.source == it.source and i.stage == it.stage and i.code == it.code]
    for o in other:
        o.status = "superseded"
        o.resolved_at = utc_now()
    _log(book, "fixed", it.issue_id, note)
    save_book(project, book)


def fix_all(project: Project, state: ProjectState, cut_id: str, provider: Any = None) -> dict[str, Any]:
    """Fix every open issue that has an automatic fix, deterministic ones first."""
    ep_id = state.episode.episode_id
    book = load_book(project, cut_id, ep_id)
    order = {"fill": 0, "recolor": 1, "clip": 2, "rerender": 3, "retouch": 4}
    todo = sorted(
        [i for i in book.issues if i.status == "open" and i.fix_kind != "none"],
        key=lambda i: order.get(i.fix_kind, 9),
    )
    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for it in todo:
        try:
            r = fix_issue(project, state, cut_id, it.issue_id, provider)
            results.append({"issue_id": it.issue_id, "title": it.title, "ok": True, "fix_note": r.get("fix_note", "")})
        except IssueError as exc:
            errors.append({"issue_id": it.issue_id, "title": it.title, "error": exc.detail})
        except Exception as exc:  # pragma: no cover - defensive
            errors.append({"issue_id": it.issue_id, "title": it.title, "error": str(exc)})
    book = load_book(project, cut_id, ep_id)
    return {"fixed": results, "errors": errors, **_book_payload(project, book, state)}


# --------------------------------------------------------------------------- #
# Calibration ("self-supervision": human gate verdicts vs AI state)
# --------------------------------------------------------------------------- #


def calibration_path(project: Project) -> Path:
    return project.root / "logs" / "calibration.jsonl"


def record_review_calibration(project: Project, rec: dict[str, Any]) -> CalibrationRecord | None:
    """Join a human gate verdict with the AI issue state at that moment (cut gates only)."""
    if rec.get("target_type") != "cut":
        return None
    gate = str(rec.get("gate") or "")
    if gate not in ("layout", "genga", "cut"):
        return None
    cut_id = str(rec.get("target_id") or "")
    decision = "approve" if rec.get("decision") == "approve" else "request_changes"
    ep_id = project.load_state().episode.episode_id
    book = load_book(project, cut_id, ep_id)
    # which stages does this gate look at?
    stage_map = {"layout": {"layout"}, "genga": {"genga"}, "cut": {"finish", "background", "composite"}}
    want = stage_map.get(gate, set())
    open_items = [i for i in book.issues if i.status == "open" and i.stage in want]
    codes = sorted({i.code for i in open_items})
    if decision == "approve":
        outcome = "ai_flag_human_approve" if any(i.severity in ("S1", "S2") for i in open_items) else "agree_pass"
    else:
        outcome = "agree_reject" if open_items else "ai_pass_human_reject"
    row = CalibrationRecord(
        review_id=str(rec.get("review_id") or ""),
        gate=gate,
        cut_id=cut_id,
        decision=decision,  # type: ignore[arg-type]
        open_issues=len(open_items),
        open_codes=codes,
        outcome=outcome,  # type: ignore[arg-type]
        notes=str(rec.get("notes") or "")[:200],
        created_at=utc_now(),
    )
    append_jsonl(calibration_path(project), row)
    return row


def calibration_stats(project: Project) -> dict[str, Any]:
    rows = read_jsonl(calibration_path(project))
    gates: dict[str, dict[str, Any]] = {}
    counts = {"agree_pass": 0, "agree_reject": 0, "ai_pass_human_reject": 0, "ai_flag_human_approve": 0}
    for r in rows:
        g = str(r.get("gate") or "?")
        d = gates.setdefault(g, {"total": 0, "agree_pass": 0, "agree_reject": 0, "ai_pass_human_reject": 0, "ai_flag_human_approve": 0})
        d["total"] += 1
        oc = str(r.get("outcome") or "agree_pass")
        if oc in d:
            d[oc] += 1
            counts[oc] += 1
    rejects = counts["agree_reject"] + counts["ai_pass_human_reject"]
    approves = counts["agree_pass"] + counts["ai_flag_human_approve"]
    return {
        "total": len(rows),
        "counts": counts,
        "by_gate": gates,
        # 漏检率: human rejected although the AI had nothing open
        "missed_detection_rate": round(counts["ai_pass_human_reject"] / rejects, 3) if rejects else None,
        # 误报率: AI had an open S1/S2 but the human approved anyway
        "false_positive_rate": round(counts["ai_flag_human_approve"] / approves, 3) if approves else None,
        "recent": rows[-12:],
    }
