"""Orchestration state machine for the SAKUGA pipeline.

Two levels are modelled:

* **Episode level** — pre-production chain
  ``source_analysis → adaptation → screenplay → [gate script] → storyboard /
  design → [gates storyboard & design]`` and, after all cuts are approved,
  ``assembly → [gate final]``.
* **Cut level** — production DAG
  ``layout → [gate layout] → genga → [gate genga] → douga → finish`` and
  ``layout → [gate layout] → background``; when both ``finish`` and
  ``background`` are done the cut is composited, then enters ``[gate cut]``.

The functions here are pure state transitions; the engine (``engine.py``)
executes stages and calls them.  Human review decisions arrive through
``episode_approve`` / ``episode_request_changes`` / ``cut_approve`` /
``cut_request_changes``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from .models import (
    CutState,
    EpisodeState,
    GateStatus,
    ProjectState,
    StageStatus,
)

# Canonical order (also the display / scheduling order).
CUT_STAGES: tuple[str, ...] = (
    "layout",
    "genga",
    "background",
    "douga",
    "finish",
    "composite",
)
CUT_GATES: tuple[str, ...] = ("layout", "genga", "cut")

# Each stage is a gate-bearing stage or an automatic stage.
CUT_STAGE_GATE: dict[str, str] = {
    "layout": "layout",
    "genga": "genga",
    "composite": "cut",
}

# Transitive stage dependencies (gate prerequisites are handled separately).
_CUT_DEPS: dict[str, set[str]] = {
    "layout": set(),
    "genga": {"layout"},
    "background": {"layout"},
    "douga": {"genga"},
    "finish": {"douga"},
    "composite": {"finish", "background"},
}


def _downstream(stage: str) -> list[str]:
    """All stages that transitively depend on ``stage`` (excluding itself)."""
    out: set[str] = set()
    frontier = {stage}
    while frontier:
        cur = frontier.pop()
        for s, deps in _CUT_DEPS.items():
            if cur in deps and s not in out:
                out.add(s)
                frontier.add(s)
    return [s for s in CUT_STAGES if s in out]


CUT_DOWNSTREAM: dict[str, list[str]] = {s: _downstream(s) for s in CUT_STAGES}

EPISODE_STAGES: tuple[str, ...] = (
    "source_analysis",
    "adaptation",
    "screenplay",
    "storyboard",
    "design",
    "assembly",
)
EPISODE_GATES: tuple[str, ...] = (
    "source",
    "script",
    "storyboard",
    "design",
    "final",
)

# Human-readable gate aliases used in docs and CLI output.
GATE_LABELS: dict[str, str] = {
    "source": "G1 原作解读",
    "script": "G2 剧本",
    "storyboard": "Gate A 分镜定稿",
    "design": "Gate B 设定定稿",
    "layout": "Gate C Layout 审",
    "genga": "Gate D 原画审",
    "cut": "Gate E Cut 成片审",
    "final": "Gate F 全片审",
}


class InvalidTransition(ValueError):
    """Raised when a stage/gate transition is not allowed in the current state."""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# --------------------------------------------------------------------------- #
# Construction
# --------------------------------------------------------------------------- #


def new_episode_state(episode_id: str = "ep01") -> EpisodeState:
    return EpisodeState(
        episode_id=episode_id,
        stages={s: "pending" for s in EPISODE_STAGES},
        gates={g: "none" for g in EPISODE_GATES},
        reworks={g: 0 for g in EPISODE_GATES},
    )


def new_cut_state(cut_id: str) -> CutState:
    return CutState(
        cut_id=cut_id,
        stages={s: "pending" for s in CUT_STAGES},
        gates={g: "none" for g in CUT_GATES},
        attempts={s: 0 for s in CUT_STAGES},
        reworks={g: 0 for g in CUT_GATES},
    )


def new_project_state(project_id: str, episode_id: str = "ep01") -> ProjectState:
    return ProjectState(
        project_id=project_id,
        updated_at=utc_now(),
        episode=new_episode_state(episode_id),
    )


# --------------------------------------------------------------------------- #
# Episode-level queries
# --------------------------------------------------------------------------- #


def episode_runnable(ep: EpisodeState) -> list[str]:
    """Automatic episode-level stages that may run now, in canonical order."""
    out: list[str] = []
    st, gates = ep.stages, ep.gates

    def open_(s: str) -> bool:
        return st[s] in ("pending", "rework")

    if open_("source_analysis"):
        out.append("source_analysis")
    if open_("adaptation") and gates["source"] == "approved":
        out.append("adaptation")
    if open_("screenplay") and st["adaptation"] == "done":
        out.append("screenplay")
    if open_("storyboard") and gates["script"] == "approved":
        out.append("storyboard")
    if open_("design") and gates["script"] == "approved":
        out.append("design")
    if open_("assembly") and ep.cuts_instantiated and ep.cuts:
        if all(c.approved for c in ep.cuts.values()):
            out.append("assembly")
    return out


def episode_awaiting_gates(ep: EpisodeState) -> list[str]:
    return [g for g in EPISODE_GATES if ep.gates[g] == "awaiting_review"]


def cuts_can_run(state: ProjectState) -> bool:
    ep = state.episode
    return (
        ep.cuts_instantiated
        and bool(ep.cuts)
        and ep.gates["storyboard"] == "approved"
        and ep.gates["design"] == "approved"
    )


# --------------------------------------------------------------------------- #
# Episode-level transitions
# --------------------------------------------------------------------------- #


def episode_start(ep: EpisodeState, stage: str) -> None:
    if stage not in EPISODE_STAGES:
        raise InvalidTransition(f"unknown episode stage: {stage}")
    if ep.stages[stage] not in ("pending", "rework"):
        raise InvalidTransition(
            f"episode stage {stage} is {ep.stages[stage]}, cannot start"
        )
    if stage not in episode_runnable(ep):
        raise InvalidTransition(
            f"episode stage {stage} is not runnable in current state"
        )
    ep.stages[stage] = "running"


def episode_finish(ep: EpisodeState, stage: str) -> None:
    if stage not in EPISODE_STAGES:
        raise InvalidTransition(f"unknown episode stage: {stage}")
    if ep.stages[stage] != "running":
        raise InvalidTransition(f"episode stage {stage} is not running")
    ep.stages[stage] = "done"
    gate = {
        "source_analysis": "source",
        "screenplay": "script",
        "storyboard": "storyboard",
        "design": "design",
        "assembly": "final",
    }.get(stage)
    if gate:
        ep.gates[gate] = "awaiting_review"


def episode_approve(ep: EpisodeState, gate: str) -> None:
    if gate not in EPISODE_GATES:
        raise InvalidTransition(f"unknown episode gate: {gate}")
    if ep.gates[gate] != "awaiting_review":
        raise InvalidTransition(
            f"episode gate {gate} is {ep.gates[gate]}, not awaiting_review"
        )
    ep.gates[gate] = "approved"
    if gate == "final":
        for cut in ep.cuts.values():
            cut.locked = True


def _reset_episode_stages(ep: EpisodeState, names: Iterable[str]) -> None:
    for s in names:
        ep.stages[s] = "pending"


def _clear_cuts(ep: EpisodeState) -> None:
    ep.cuts = {}
    ep.cuts_instantiated = False


def episode_request_changes(
    ep: EpisodeState,
    gate: str,
    target_stage: str | None = None,
    reopen: bool = False,
) -> None:
    """Reject at an episode gate and invalidate the affected downstream work.

    With ``reopen=True`` an already ``approved`` gate may be reopened (e.g.
    amend the design bible after Gate B) and goes through the same
    invalidation path.
    """
    if gate not in EPISODE_GATES:
        raise InvalidTransition(f"unknown episode gate: {gate}")
    allowed = ep.gates[gate] == "awaiting_review" or (
        reopen and ep.gates[gate] == "approved"
    )
    if not allowed:
        raise InvalidTransition(
            f"episode gate {gate} is {ep.gates[gate]}, not awaiting_review"
            + ("" if reopen else " (use reopen=True/--reopen to reopen an approved gate)")
        )
    if gate == "script":
        if target_stage not in (None, "", "adaptation", "screenplay"):
            raise InvalidTransition(
                f"episode gate script: target_stage must be 'adaptation' or 'screenplay', got {target_stage!r}"
            )
    elif target_stage not in (None, ""):
        raise InvalidTransition(f"episode gate {gate} does not accept target_stage, got {target_stage!r}")

    ep.gates[gate] = "changes_requested"
    ep.reworks[gate] = ep.reworks.get(gate, 0) + 1

    if gate == "source":
        ep.stages["source_analysis"] = "rework"
        _reset_episode_stages(ep, EPISODE_STAGES[1:])
        for g in ("script", "storyboard", "design", "final"):
            ep.gates[g] = "none"
        _clear_cuts(ep)
    elif gate == "script":
        target = target_stage if target_stage in ("adaptation", "screenplay") else "screenplay"
        if target == "adaptation":
            ep.stages["adaptation"] = "rework"
            ep.stages["screenplay"] = "pending"
        else:
            ep.stages["screenplay"] = "rework"
        _reset_episode_stages(ep, ("storyboard", "design", "assembly"))
        for g in ("storyboard", "design", "final"):
            ep.gates[g] = "none"
        _clear_cuts(ep)
    elif gate == "storyboard":
        ep.stages["storyboard"] = "rework"
        ep.stages["assembly"] = "pending"
        ep.gates["final"] = "none"
        _clear_cuts(ep)  # the cut list itself is changing
    elif gate == "design":
        ep.stages["design"] = "rework"
        ep.stages["assembly"] = "pending"
        ep.gates["final"] = "none"
        # Assets were not yet locked to cuts; any existing cuts are stale.
        _clear_cuts(ep)
    elif gate == "final":
        ep.stages["assembly"] = "rework"
        ep.gates["final"] = "none"
        for cut in ep.cuts.values():
            cut.locked = False  # unlock so individual cuts can be reopened too


def instantiate_cuts(ep: EpisodeState, cut_ids: Iterable[str]) -> bool:
    """Create cut states once both Gate A (storyboard) and Gate B (design) passed."""
    if ep.cuts_instantiated:
        return False
    if ep.gates["storyboard"] != "approved" or ep.gates["design"] != "approved":
        return False
    ids = list(cut_ids)
    if not ids:
        raise InvalidTransition("cannot instantiate cuts: storyboard has no cuts")
    ep.cuts = {cid: new_cut_state(cid) for cid in ids}
    ep.cuts_instantiated = True
    return True


# --------------------------------------------------------------------------- #
# Cut-level queries
# --------------------------------------------------------------------------- #


def cut_runnable(cut: CutState) -> list[str]:
    """Automatic cut stages that may run now, in canonical order."""
    if cut.locked:
        return []
    out: list[str] = []
    st, gates = cut.stages, cut.gates
    for s in CUT_STAGES:
        if st[s] not in ("pending", "rework"):
            continue
        if s == "layout":
            ready = True
        elif s in ("genga", "background"):
            ready = st["layout"] == "done" and gates["layout"] == "approved"
        elif s == "douga":
            ready = st["genga"] == "done" and gates["genga"] == "approved"
        elif s == "finish":
            ready = st["douga"] == "done"
        elif s == "composite":
            ready = st["finish"] == "done" and st["background"] == "done"
        else:  # pragma: no cover - defensive
            ready = False
        if ready:
            out.append(s)
    return out


def cut_awaiting_gates(cut: CutState) -> list[str]:
    return [g for g in CUT_GATES if cut.gates[g] == "awaiting_review"]


def cut_is_complete(cut: CutState) -> bool:
    return cut.approved and all(cut.stages[s] == "done" for s in CUT_STAGES)


# --------------------------------------------------------------------------- #
# Cut-level transitions
# --------------------------------------------------------------------------- #


def cut_start(cut: CutState, stage: str) -> None:
    if stage not in CUT_STAGES:
        raise InvalidTransition(f"unknown cut stage: {stage}")
    if cut.locked:
        raise InvalidTransition(f"cut {cut.cut_id} is locked")
    if stage not in cut_runnable(cut):
        raise InvalidTransition(
            f"cut {cut.cut_id}: stage {stage} is not runnable in current state"
        )
    cut.stages[stage] = "running"


def cut_finish(cut: CutState, stage: str) -> None:
    if stage not in CUT_STAGES:
        raise InvalidTransition(f"unknown cut stage: {stage}")
    if cut.stages[stage] != "running":
        raise InvalidTransition(f"cut {cut.cut_id}: stage {stage} is not running")
    cut.stages[stage] = "done"
    cut.attempts[stage] = cut.attempts.get(stage, 0) + 1
    gate = CUT_STAGE_GATE.get(stage)
    if gate:
        cut.gates[gate] = "awaiting_review"


def cut_approve(cut: CutState, gate: str) -> None:
    if gate not in CUT_GATES:
        raise InvalidTransition(f"unknown cut gate: {gate}")
    if cut.locked:
        raise InvalidTransition(f"cut {cut.cut_id} is locked")
    if cut.gates[gate] != "awaiting_review":
        raise InvalidTransition(
            f"cut {cut.cut_id}: gate {gate} is {cut.gates[gate]}, not awaiting_review"
        )
    cut.gates[gate] = "approved"
    if gate == "cut":
        cut.approved = True


def cut_request_changes(
    cut: CutState,
    gate: str,
    target_stage: str | None = None,
    reopen: bool = False,
) -> None:
    """Send a cut back for rework.

    * At ``layout`` / ``genga`` gates the target is the gated stage itself.
    * At the ``cut`` gate (Gate E) ``target_stage`` chooses which stage must be
      redone (default ``composite``); downstream stages are invalidated and any
      gate that must be re-earned returns to ``changes_requested``/``none``.
    * ``reopen=True`` allows reopening an already ``approved`` (but not locked)
      gate, e.g. to revise an approved cut after Gate F review.
    """
    if gate not in CUT_GATES:
        raise InvalidTransition(f"unknown cut gate: {gate}")
    if cut.locked:
        raise InvalidTransition(f"cut {cut.cut_id} is locked")
    allowed = cut.gates[gate] == "awaiting_review" or (
        reopen and cut.gates[gate] == "approved"
    )
    if not allowed:
        raise InvalidTransition(
            f"cut {cut.cut_id}: gate {gate} is {cut.gates[gate]}, not awaiting_review"
            + ("" if reopen else " (use reopen=True/--reopen to reopen an approved gate)")
        )
    if gate == "layout":
        if target_stage not in (None, "", "layout"):
            raise InvalidTransition(
                f"cut {cut.cut_id}: layout gate target_stage must be 'layout' or empty, got {target_stage!r}"
            )
        target = "layout"
    elif gate == "genga":
        if target_stage not in (None, "", "genga", "layout"):
            raise InvalidTransition(
                f"cut {cut.cut_id}: genga gate target_stage must be 'genga' or 'layout', got {target_stage!r}"
            )
        target = target_stage or "genga"
    else:
        target = target_stage or "composite"
        if target not in CUT_STAGES:
            raise InvalidTransition(
                f"cut {cut.cut_id}: unknown target stage {target!r}"
            )

    cut.gates[gate] = "changes_requested"
    cut.reworks[gate] = cut.reworks.get(gate, 0) + 1

    cut.stages[target] = "rework"
    for s in CUT_DOWNSTREAM[target]:
        cut.stages[s] = "pending"

    # Gate bookkeeping.
    if target == "layout":
        if gate != "layout":
            cut.gates["layout"] = "changes_requested"
        cut.gates["genga"] = "none"
        if gate != "cut":
            cut.gates["cut"] = "none"
    elif target == "genga":
        if gate != "genga":
            cut.gates["genga"] = "changes_requested"
        if gate != "cut":
            cut.gates["cut"] = "none"
    else:
        if gate != "cut":
            cut.gates["cut"] = "none"
    cut.approved = False


# --------------------------------------------------------------------------- #
# Derived summaries
# --------------------------------------------------------------------------- #


def next_pending_action(state: ProjectState) -> str:
    """A human-readable hint about what the pipeline is waiting for."""
    ep = state.episode
    awaiting = episode_awaiting_gates(ep)
    if awaiting:
        g = awaiting[0]
        return f"等待人工评审: {GATE_LABELS.get(g, g)} (gate={g})"
    if episode_runnable(ep):
        return f"可运行阶段: {episode_runnable(ep)[0]}"
    if ep.cuts_instantiated and ep.gates["design"] != "approved":
        return f"等待人工评审: {GATE_LABELS['design']} (gate=design)"
    if ep.cuts_instantiated:
        for cid, cut in ep.cuts.items():
            ag = cut_awaiting_gates(cut)
            if ag:
                return f"等待人工评审: cut {cid} {GATE_LABELS.get(ag[0], ag[0])} (gate={ag[0]})"
            r = cut_runnable(cut)
            if r:
                return f"可运行 cut {cid} 阶段: {r[0]}"
        if ep.cuts and all(c.approved for c in ep.cuts.values()):
            if ep.stages["assembly"] != "done":
                return "可运行阶段: assembly"
            if ep.gates["final"] == "awaiting_review":
                return "等待人工评审: " + GATE_LABELS["final"]
    return "已完成" if episode_is_complete(state) else "无待办动作"


def episode_is_complete(state: ProjectState) -> bool:
    ep = state.episode
    return (
        ep.stages["assembly"] == "done"
        and ep.gates["final"] == "approved"
        and ep.cuts_instantiated
        and all(c.locked for c in ep.cuts.values())
    )
