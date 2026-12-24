"""Command line interface: ``python -m sakuga`` / ``sakuga``."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from . import __version__
from .config import REPO_ROOT
from .demo import (
    DEMO_FPS,
    DEMO_HEIGHT,
    DEMO_PROJECT_ID,
    DEMO_RUNTIME_SEC,
    DEMO_STORY,
    DEMO_TITLE,
    DEMO_WIDTH,
)
from .engine import Engine, gate_label, parse_corrections
from .project import (
    Project,
    add_source,
    init_project,
    read_json,
    write_source_text,
)
from .providers import get_provider
from .report import build_report, format_report_text
from .state import (
    CUT_GATES,
    CUT_STAGES,
    EPISODE_GATES,
    episode_is_complete,
    next_pending_action,
)
from .validate import summarize, validate_project


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _open_project(path: str) -> Project:
    return Project(path)


def _print_status(project: Project, as_json: bool = False) -> None:
    state = project.load_state()
    if as_json:
        print(json.dumps({"state": state.model_dump(mode="json"), "next": next_pending_action(state)}, ensure_ascii=False, indent=2))
        return
    ep = state.episode
    spec = project.spec
    print(f"项目: {spec.project_id} · 《{spec.title}》 · {spec.format.width}x{spec.format.height} @ {spec.format.fps}fps · {spec.format.target_runtime_sec}s")
    print(f"剧集: {ep.episode_id}")
    print("前期阶段: " + "  ".join(f"{k}={v}" for k, v in ep.stages.items()))
    print("前期关口: " + "  ".join(f"{k}={v}" for k, v in ep.gates.items()))
    if ep.cuts:
        print("")
        print("cut   状态 (stages)                                   gates                        rework")
        for cid, cut in ep.cuts.items():
            stages = " ".join(f"{k[:4]}:{v[:4]}" for k, v in cut.stages.items())
            gates = " ".join(f"{k}:{v}" for k, v in cut.gates.items())
            print(f"{cid:<5} {stages:<44} {gates:<28} {sum(cut.reworks.values())}")
    print("")
    print("下一步: " + next_pending_action(state))


def _next_hint(project_path: str, state) -> str:
    ep = state.episode
    for g in EPISODE_GATES:
        if ep.gates[g] == "awaiting_review":
            return f"sakuga review {project_path} --gate {g} --decision approve|request-changes --by <你的名字> --note \"...\""
    for cid, cut in ep.cuts.items():
        for g in CUT_GATES:
            if cut.gates[g] == "awaiting_review":
                return f"sakuga review {project_path} --gate {g} --cut {cid} --decision approve|request-changes --by <你的名字> --note \"...\""
    if not episode_is_complete(state):
        return f"sakuga run {project_path}"
    return "（已完成）"


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #


def cmd_init(args: argparse.Namespace) -> int:
    try:
        proj = init_project(
            args.path,
            title=args.title,
            project_id=args.project_id,
            kind=args.kind,
            logline=args.logline,
            target_audience=args.audience,
            fps=args.fps,
            width=args.width,
            height=args.height,
            animation_tier=args.tier,
            target_runtime_sec=args.runtime,
            episode_count=args.episodes,
        )
    except FileExistsError as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1
    print(f"已创建项目: {proj.root}")
    print(f"下一步:")
    print(f"  sakuga intake {args.path} <原作文件> --kind novel|manga|script|notes|reference")
    print(f"  sakuga run {args.path} --provider mock   # 先用离线 mock 打通流程")
    return 0


def cmd_intake(args: argparse.Namespace) -> int:
    proj = _open_project(args.project)
    entry = add_source(proj, args.file, kind=args.kind, notes=args.notes or "")
    print(f"已登记原作: {entry.source_id} · {entry.kind} · {entry.filename} · sha256={entry.sha256[:12]}…")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    proj = _open_project(args.project)
    _print_status(proj, as_json=args.json)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    proj = _open_project(args.project)
    provider = get_provider(args.provider)
    engine = Engine(
        proj,
        provider=provider,
        auto_approve=args.auto_approve,
        reviewer=args.reviewer,
    )
    summary = engine.run(max_steps=args.max_steps)
    stages = summary.get("stage_actions", [])
    if stages:
        print(f"本次运行执行了 {len(stages)} 个阶段:")
        for s in stages:
            scope = s.get("scope")
            cid = s.get("cut_id")
            print(f"  - {s['stage']}" + (f"  [{cid}]" if cid else "  [episode]"))
    else:
        print("没有可自动执行的阶段。")
    gates = summary.get("gate_actions", [])
    if gates:
        print("关口动作: " + ", ".join(f"{g['target']}:{g['gate']}→{g['decision']}" for g in gates))
    print("")
    print(("✅ " if summary["complete"] else "⏸ ") + summary["next"])
    if not summary["complete"]:
        print("下一步: " + _next_hint(args.project, proj.load_state()))
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    proj = _open_project(args.project)
    engine = Engine(proj, provider=get_provider(args.provider), auto_approve=False)
    corrections = parse_corrections(args.correction)
    try:
        if args.gate in EPISODE_GATES:
            if args.cut:
                raise ValueError(f"--cut is not valid for episode gate {args.gate!r}")
            if args.decision == "approve":
                rec = engine.approve_episode_gate(args.gate, args.by, role=args.role, notes=args.note)
            else:
                rec = engine.request_changes_episode_gate(
                    args.gate, args.by, notes=args.note, target_stage=args.target_stage,
                    role=args.role, corrections=corrections, reopen=args.reopen,
                )
        else:
            if not args.cut:
                raise ValueError(f"cut gate {args.gate!r} requires --cut C001")
            if args.decision == "approve":
                rec = engine.approve_cut_gate(args.cut, args.gate, args.by, role=args.role, notes=args.note)
            else:
                rec = engine.request_changes_cut_gate(
                    args.cut, args.gate, args.by, notes=args.note, target_stage=args.target_stage,
                    role=args.role, corrections=corrections, reopen=args.reopen,
                )
    except (ValueError, KeyError) as e:
        print(f"错误: {e}", file=sys.stderr)
        return 1
    print(f"已记录评审 {rec.review_id}: {gate_label(rec.gate)} · {rec.target_type} {rec.target_id} → {rec.decision} (by {rec.reviewer})")
    if args.decision == "request-changes" and args.target_stage:
        print(f"打回目标阶段: {args.target_stage}")
    print(_next_hint(args.project, engine.state))
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    proj = _open_project(args.project)
    rep = build_report(proj)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(format_report_text(rep))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    proj = _open_project(args.project)
    results = validate_project(proj)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(summarize(results))
    return 0 if all(r["ok"] or r.get("skipped") for r in results) else 1


def cmd_demo(args: argparse.Namespace) -> int:
    out = Path(args.out).resolve() if args.out else (REPO_ROOT / "examples" / "demo-short")
    if out.exists():
        if args.force:
            shutil.rmtree(out)
        else:
            print(f"目标已存在: {out}（加 --force 覆盖）", file=sys.stderr)
            return 1
    proj = init_project(
        out,
        title=DEMO_TITLE,
        project_id=DEMO_PROJECT_ID,
        kind="original",
        logline="盛夏午后，少女阿澈回到废弃的旧车站，接住一张十年前的车票。",
        fps=DEMO_FPS,
        width=DEMO_WIDTH,
        height=DEMO_HEIGHT,
        animation_tier="limited",
        target_runtime_sec=DEMO_RUNTIME_SEC,
        episode_count=1,
    )
    write_source_text(proj, DEMO_STORY, "风铃与旧车站.md", kind="novel", notes="内置 demo 原作（mock 场景）")
    # Auto-approve everything except the LAST cut's Gate E, so the workbench demo opens on a
    # cut that is awaiting review with a real self-check finding pinned on the picture.
    from .demo import STORYBOARD as _DEMO_STORYBOARD

    last_cut = max(_DEMO_STORYBOARD["cuts"], key=lambda c: c.get("order", 0))["cut_id"]
    engine = Engine(
        proj, provider=get_provider("mock"), auto_approve=True, reviewer="demo-director",
        auto_hold={("cut", last_cut)},
    )
    summary = engine.run()
    print(f"demo 项目: {proj.root}")
    print(f"阶段动作 {len(summary['stage_actions'])} 次 · 关口动作 {len(summary['gate_actions'])} 次 · complete={summary['complete']}")
    if summary["complete"]:
        print(f"成片: {proj.episode_video_path('ep01')}")
        print(f"分镜: {proj.storyboard_path('ep01')}")
        print(f"账本: {proj.ledger_path}")
    else:
        print(f"停在待审: {summary['next']}（{last_cut} 的成片审留给你在网页工作台里审）")
    return 0 if (summary["complete"] or summary["next"]) else 1


def cmd_web(args: argparse.Namespace) -> int:
    try:
        import uvicorn
    except ImportError:  # pragma: no cover - deps are declared in pyproject
        print("缺少 web 依赖，请先运行: uv pip install -e .", file=sys.stderr)
        return 1
    from .web.app import create_app

    roots = None
    if args.project_root:
        roots = [Path(p).resolve() for p in args.project_root] + [REPO_ROOT / "examples", REPO_ROOT / "projects"]
    app = create_app(project_roots=roots)
    host = args.host
    url_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{url_host}:{args.port}"
    print(f"逐格工作台已启动: {url}  （Ctrl+C 结束）")
    if not (REPO_ROOT / "web" / "dist" / "index.html").exists():
        print("提示：前端尚未构建。请先运行: cd web && npm install && npm run build")
    if not args.no_browser:
        import threading
        import webbrowser

        threading.Timer(0.9, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=args.port, log_level="warning")
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="framewise",
        description="逐格 FRAMEWISE — AI 动漫制作框架（模型出稿 + 确定性代码 + 人工关口）",
    )
    p.add_argument("--version", action="version", version=f"sakuga {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("init", help="创建新项目（project.yaml + 目录骨架）")
    q.add_argument("path")
    q.add_argument("--title", required=True)
    q.add_argument("--project-id", default=None)
    q.add_argument("--kind", default="original", choices=["original", "novel_adaptation", "manga_adaptation", "game_adaptation", "other"])
    q.add_argument("--logline", default="")
    q.add_argument("--audience", default="", help="目标受众（Gate G0 确认项）")
    q.add_argument("--fps", type=int, default=24)
    q.add_argument("--width", type=int, default=1920)
    q.add_argument("--height", type=int, default=1080)
    q.add_argument("--tier", default="limited", choices=["limited", "standard", "full"])
    q.add_argument("--runtime", type=int, default=60, help="目标单集时长（秒）")
    q.add_argument("--episodes", type=int, default=1)
    q.set_defaults(func=cmd_init)

    q = sub.add_parser("intake", help="登记原作材料（复制进 sources/ 并计算 sha256）")
    q.add_argument("project")
    q.add_argument("file")
    q.add_argument("--kind", default=None, choices=["novel", "manga", "script", "notes", "reference", "other"])
    q.add_argument("--notes", default="")
    q.set_defaults(func=cmd_intake)

    q = sub.add_parser("status", help="查看项目/阶段/关口/cut 状态")
    q.add_argument("project")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_status)

    q = sub.add_parser("run", help="推进管线直到完成或停在下一个需要人工评审的关口")
    q.add_argument("project")
    q.add_argument("--provider", default=None, choices=["mock", "openai"])
    q.add_argument("--auto-approve", action="store_true", help="自动通过所有关口（仅用于离线演示/测试，评审会标记 auto_simulated）")
    q.add_argument("--reviewer", default="auto-director")
    q.add_argument("--max-steps", type=int, default=2000)
    q.set_defaults(func=cmd_run)

    q = sub.add_parser("review", help="在关口做人工评审：通过 / 打回重做")
    q.add_argument("project")
    q.add_argument("--gate", required=True, choices=list(EPISODE_GATES) + list(CUT_GATES))
    q.add_argument("--cut", default=None, help="cut 级关口必须指定，如 C001")
    q.add_argument("--decision", required=True, choices=["approve", "request-changes"])
    q.add_argument("--by", required=True, help="评审人姓名")
    q.add_argument("--role", default="", help="评审角色，如 作画監督 / 演出")
    q.add_argument("--note", default="")
    q.add_argument("--target-stage", default=None, help="打回目标阶段（cut gate: %s; script gate: adaptation|screenplay）" % "|".join(CUT_STAGES))
    q.add_argument("--reopen", action="store_true", help="重新打开一个已通过的关口（如 Gate B 通过后修改设定、或返修已通过的 cut；locked 的 cut 需先 reopen final）")
    q.add_argument("--correction", action="append", default=[], help='修正指示，格式 "red|G2|左手偏高"（可多次）')
    q.add_argument("--provider", default=None, choices=["mock", "openai"])
    q.set_defaults(func=cmd_review)

    q = sub.add_parser("report", help="项目指标与成本报表")
    q.add_argument("project")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_report)

    q = sub.add_parser("validate", help="按数据契约校验所有已生成的产物")
    q.add_argument("project")
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_validate)

    q = sub.add_parser("demo", help="运行内置离线 demo《风铃与旧车站》走完整个流程")
    q.add_argument("--out", default=None)
    q.add_argument("--force", action="store_true")
    q.set_defaults(func=cmd_demo)

    q = sub.add_parser("web", help="启动 逐格 网页工作台（FastAPI 后端 + 构建好的前端，本机 127.0.0.1）")
    q.add_argument("--host", default="127.0.0.1")
    q.add_argument("--port", type=int, default=8000)
    q.add_argument("--no-browser", action="store_true")
    q.add_argument("--project-root", action="append", default=None, help="额外的项目根目录（可多次指定）")
    q.set_defaults(func=cmd_web)

    return p


def _force_utf8_stdio() -> None:
    """Avoid UnicodeEncodeError on legacy Windows code pages (e.g. GBK)."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # pragma: no cover - e.g. pytest capture streams
                pass


def main(argv: list[str] | None = None) -> int:
    _force_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
