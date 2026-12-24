"""Metrics & cost report builder (`sakuga report`)."""

from __future__ import annotations

from collections import OrderedDict, defaultdict
from typing import Any

from .project import Project, read_jsonl
from .state import CUT_STAGES, episode_is_complete


def build_report(project: Project) -> dict[str, Any]:
    state = project.load_state()
    ep = state.episode
    reviews = read_jsonl(project.reviews_path)
    ledger = read_jsonl(project.ledger_path)

    # ---- gate statistics -------------------------------------------------
    decisions: "OrderedDict[tuple[str, str, str], list[str]]" = OrderedDict()
    for r in reviews:
        key = (r.get("target_type", ""), r.get("target_id", ""), r.get("gate", ""))
        decisions.setdefault(key, []).append(r.get("decision", ""))
    total_decided = len(decisions)
    first_pass = sum(1 for seq in decisions.values() if seq and seq[0] == "approve")
    total_decisions = sum(len(seq) for seq in decisions.values())
    changes = sum(1 for seq in decisions.values() for d in seq if d == "request_changes")

    # ---- cut summary -----------------------------------------------------
    cuts: dict[str, dict[str, Any]] = {}
    stage_attempts: dict[str, int] = defaultdict(int)
    for cid, cut in ep.cuts.items():
        cuts[cid] = {
            "stages": dict(cut.stages),
            "gates": dict(cut.gates),
            "attempts": dict(cut.attempts),
            "reworks": dict(cut.reworks),
            "approved": cut.approved,
            "locked": cut.locked,
            "rework_rounds": sum(cut.reworks.values()),
        }
        for s in CUT_STAGES:
            stage_attempts[s] += int(cut.attempts.get(s, 0))
    completed_cuts = sum(1 for c in ep.cuts.values() if c.approved)

    # ---- ledger ------------------------------------------------------------
    total_cost = sum(float(e.get("cost_usd", 0.0)) for e in ledger)
    by_kind: dict[str, dict[str, float]] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    by_stage: dict[str, dict[str, float]] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    units_totals: dict[str, float] = defaultdict(float)
    for e in ledger:
        kind = e.get("kind", "other")
        stage = e.get("stage", "other")
        cost = float(e.get("cost_usd", 0.0))
        by_kind[kind]["calls"] += 1
        by_kind[kind]["cost_usd"] += cost
        by_stage[stage]["calls"] += 1
        by_stage[stage]["cost_usd"] += cost
        for k, v in (e.get("units") or {}).items():
            units_totals[k] += float(v)

    return {
        "project": {
            "project_id": state.project_id,
            "title": project.spec.title,
            "format": project.spec.format.model_dump(mode="json"),
        },
        "episode": {
            "episode_id": ep.episode_id,
            "complete": episode_is_complete(state),
            "stages": dict(ep.stages),
            "gates": dict(ep.gates),
            "reworks": dict(ep.reworks),
            "cuts_instantiated": ep.cuts_instantiated,
            "cuts_total": len(ep.cuts),
            "cuts_approved": completed_cuts,
        },
        "gates": {
            "targets_reviewed": total_decided,
            "total_decisions": total_decisions,
            "first_pass_approvals": first_pass,
            "first_pass_rate": round(first_pass / total_decided, 4) if total_decided else None,
            "changes_requested": changes,
        },
        "cuts": cuts,
        "stage_attempts": dict(stage_attempts),
        "ledger": {
            "entries": len(ledger),
            "total_cost_usd": round(total_cost, 4),
            "by_kind": {k: dict(v) for k, v in by_kind.items()},
            "by_stage": {k: dict(v) for k, v in by_stage.items()},
            "units": dict(units_totals),
        },
    }


def format_report_text(rep: dict[str, Any]) -> str:
    P = rep["project"]
    E = rep["episode"]
    G = rep["gates"]
    L = rep["ledger"]
    f = P["format"]
    lines = []
    lines.append(f"项目 {P['project_id']} · 《{P['title']}》")
    lines.append(f"规格: {f['width']}x{f['height']} @ {f['fps']}fps · {f['animation_tier']} · 目标 {f['target_runtime_sec']}s")
    lines.append("")
    lines.append(f"剧集 {E['episode_id']} · 完成={E['complete']} · cuts {E['cuts_approved']}/{E['cuts_total']} 已通过")
    lines.append("前期阶段: " + "  ".join(f"{k}={v}" for k, v in E["stages"].items()))
    lines.append("前期关口: " + "  ".join(f"{k}={v}" for k, v in E["gates"].items()))
    lines.append("")
    lines.append("关口统计:")
    lines.append(f"  已评审对象 {G['targets_reviewed']} · 首轮通过 {G['first_pass_approvals']} · 首轮通过率 {G['first_pass_rate']}")
    lines.append(f"  总决策 {G['total_decisions']} · 打回次数 {G['changes_requested']}")
    if rep["cuts"]:
        lines.append("")
        lines.append("Cut 状态:")
        for cid, c in rep["cuts"].items():
            st = " ".join(f"{k[:4]}:{v[:4]}" for k, v in c["stages"].items())
            gates = " ".join(f"{k}:{v}" for k, v in c["gates"].items())
            lines.append(f"  {cid}: approved={c['approved']} locked={c['locked']} rework={c['rework_rounds']}")
            lines.append(f"        stages: {st}")
            lines.append(f"        gates:  {gates}")
    lines.append("")
    lines.append("账本 (ledger):")
    lines.append(f"  记录 {L['entries']} 条 · 总成本 ${L['total_cost_usd']}")
    for kind, v in L["by_kind"].items():
        lines.append(f"  - {kind}: {int(v['calls'])} 次 · ${round(v['cost_usd'], 4)}")
    if L["units"]:
        lines.append("  units: " + ", ".join(f"{k}={v:g}" for k, v in L["units"].items()))
    return "\n".join(lines)
