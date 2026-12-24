"""Pipeline engine: drives the state machine, executes stages, records reviews."""

from __future__ import annotations

from typing import Any

from .context import StageContext
from .models import (
    Correction,
    ProjectState,
    ReviewRecord,
    Storyboard,
)
from .project import Project, append_jsonl, read_json, read_jsonl, write_json
from .providers import Provider, get_provider
from .state import (
    CUT_GATES,
    EPISODE_GATES,
    GATE_LABELS,
    cut_approve,
    cut_awaiting_gates,
    cut_finish,
    cut_request_changes,
    cut_runnable,
    cut_start,
    cuts_can_run,
    episode_approve,
    episode_awaiting_gates,
    episode_finish,
    episode_is_complete,
    episode_request_changes,
    episode_runnable,
    episode_start,
    instantiate_cuts,
    next_pending_action,
    utc_now,
)
from .stages_cut import (
    run_background,
    run_composite,
    run_douga,
    run_finish,
    run_genga,
    run_layout,
)
from .stages_episode import (
    lock_assets,
    run_adaptation,
    run_assembly,
    run_design,
    run_screenplay,
    run_source_analysis,
    run_storyboard,
)

EPISODE_STAGE_FUNCS = {
    "source_analysis": run_source_analysis,
    "adaptation": run_adaptation,
    "screenplay": run_screenplay,
    "storyboard": run_storyboard,
    "design": run_design,
    "assembly": run_assembly,
}

CUT_STAGE_FUNCS = {
    "layout": run_layout,
    "genga": run_genga,
    "background": run_background,
    "douga": run_douga,
    "finish": run_finish,
    "composite": run_composite,
}


class Engine:
    def __init__(
        self,
        project: Project,
        provider: Provider | None = None,
        *,
        auto_approve: bool = False,
        reviewer: str = "auto-director",
        auto_hold: set[tuple[str, str]] | None = None,
    ):
        self.project = project
        self.provider = provider or get_provider()
        self.state: ProjectState = project.load_state()
        self._recover_running()
        self.ctx = StageContext(project, self.provider, self.state)
        self.auto_approve = auto_approve
        self.reviewer = reviewer
        # gates the auto-approver must leave open, e.g. {("cut", "C003")} → demo stops at Gate E
        self.auto_hold: set[tuple[str, str]] = set(auto_hold or ())
        self.steps: list[dict[str, Any]] = []

    def _recover_running(self) -> None:
        """A persisted ``running`` stage is a leftover from a killed process.

        No stage can still be executing in a new process, so reset such stages
        to ``rework`` (they are runnable again) instead of wedging the pipeline.
        """
        ep = self.state.episode
        changed = False
        for s, v in list(ep.stages.items()):
            if v == "running":
                ep.stages[s] = "rework"
                changed = True
        for cut in ep.cuts.values():
            for s, v in list(cut.stages.items()):
                if v == "running":
                    cut.stages[s] = "rework"
                    changed = True
        if changed:
            self.project.save_state(self.state)

    # ------------------------------------------------------------------ #
    # Reviews
    # ------------------------------------------------------------------ #

    def _artifact_version(self, target_type: str, target_id: str, gate: str) -> int | None:
        """Version of the artifact being reviewed (cut gates), for auditability."""
        if target_type != "cut":
            return None
        mapping = {
            "layout": ("layout", "layout.json"),
            "genga": ("genga", "genga.json"),
            "cut": ("composite", "composite.json"),
        }
        item = mapping.get(gate)
        if not item:
            return None
        p = self.project.cut_stage_dir(target_id, item[0], self.state.episode.episode_id) / item[1]
        if p.exists():
            try:
                return int(read_json(p).get("version"))
            except Exception:
                return None
        return None

    def _make_review(
        self,
        gate: str,
        target_type: str,
        target_id: str,
        decision: str,
        *,
        reviewer: str,
        reviewer_role: str = "",
        notes: str = "",
        corrections: list[Correction] | None = None,
        target_stage: str | None = None,
        auto: bool = False,
    ) -> ReviewRecord:
        existing = read_jsonl(self.project.reviews_path)
        rec = ReviewRecord(
            review_id=f"R{len(existing) + 1:04d}",
            gate=gate,
            target_type=target_type,  # type: ignore[arg-type]
            target_id=target_id,
            episode_id=self.state.episode.episode_id,
            decision=decision,  # type: ignore[arg-type]
            reviewer=reviewer,
            reviewer_role=reviewer_role,
            notes=notes,
            corrections=corrections or [],
            target_stage=target_stage,
            artifact_version=self._artifact_version(target_type, target_id, gate),
            auto_simulated=auto,
            created_at=utc_now(),
        )
        append_jsonl(self.project.reviews_path, rec)
        return rec

    # -- human-facing decision APIs (used by CLI and auto mode) ---------------

    def approve_episode_gate(
        self, gate: str, reviewer: str, *, role: str = "", notes: str = "", auto: bool = False
    ) -> ReviewRecord:
        ep = self.state.episode
        episode_approve(ep, gate)
        if gate == "design":
            lock_assets(self.project)
        rec = self._make_review(
            gate, "episode", ep.episode_id, "approve",
            reviewer=reviewer, reviewer_role=role, notes=notes, auto=auto,
        )
        self.project.save_state(self.state)
        self.steps.append({"kind": "gate", "gate": gate, "decision": "approve", "target": ep.episode_id})
        return rec

    def request_changes_episode_gate(
        self,
        gate: str,
        reviewer: str,
        *,
        notes: str = "",
        target_stage: str | None = None,
        role: str = "",
        corrections: list[Correction] | None = None,
        auto: bool = False,
        reopen: bool = False,
    ) -> ReviewRecord:
        ep = self.state.episode
        episode_request_changes(ep, gate, target_stage, reopen=reopen)
        rec = self._make_review(
            gate, "episode", ep.episode_id, "request_changes",
            reviewer=reviewer, reviewer_role=role, notes=notes,
            corrections=corrections, target_stage=target_stage, auto=auto,
        )
        self.project.save_state(self.state)
        self.steps.append({"kind": "gate", "gate": gate, "decision": "request_changes", "target": ep.episode_id})
        return rec

    def approve_cut_gate(
        self, cut_id: str, gate: str, reviewer: str, *, role: str = "", notes: str = "", auto: bool = False
    ) -> ReviewRecord:
        cut = self._get_cut(cut_id)
        cut_approve(cut, gate)
        rec = self._make_review(
            gate, "cut", cut_id, "approve",
            reviewer=reviewer, reviewer_role=role, notes=notes, auto=auto,
        )
        self.project.save_state(self.state)
        self.steps.append({"kind": "gate", "gate": gate, "decision": "approve", "target": cut_id})
        return rec

    def request_changes_cut_gate(
        self,
        cut_id: str,
        gate: str,
        reviewer: str,
        *,
        notes: str = "",
        target_stage: str | None = None,
        role: str = "",
        corrections: list[Correction] | None = None,
        auto: bool = False,
        reopen: bool = False,
    ) -> ReviewRecord:
        cut = self._get_cut(cut_id)
        cut_request_changes(cut, gate, target_stage, reopen=reopen)
        # A rejected cut can no longer back the final edit: invalidate the
        # assembly so Gate F cannot pass on a stale episode.mp4.
        ep = self.state.episode
        if ep.stages.get("assembly") in ("done", "running") or ep.gates.get("final") == "awaiting_review":
            ep.stages["assembly"] = "rework"
            if ep.gates.get("final") == "awaiting_review":
                ep.gates["final"] = "none"
        rec = self._make_review(
            gate, "cut", cut_id, "request_changes",
            reviewer=reviewer, reviewer_role=role, notes=notes,
            corrections=corrections, target_stage=target_stage, auto=auto,
        )
        self.project.save_state(self.state)
        self.steps.append(
            {"kind": "gate", "gate": gate, "decision": "request_changes", "target": cut_id, "target_stage": target_stage}
        )
        return rec

    def _get_cut(self, cut_id: str):
        cut = self.state.episode.cuts.get(cut_id)
        if cut is None:
            raise KeyError(f"cut {cut_id!r} not instantiated (approve storyboard + design gates first)")
        return cut

    # ------------------------------------------------------------------ #
    # Internal steps
    # ------------------------------------------------------------------ #

    def _ensure_instantiated(self) -> bool:
        ep = self.state.episode
        if ep.cuts_instantiated:
            return False
        if ep.gates["storyboard"] != "approved" or ep.gates["design"] != "approved":
            return False
        sb = Storyboard.model_validate(read_json(self.project.storyboard_path(ep.episode_id)))
        created = instantiate_cuts(ep, [c.cut_id for c in sorted(sb.cuts, key=lambda c: c.order)])
        if created:
            for cid in ep.cuts:
                self._seed_attempts_from_disk(cid)
            self.project.save_state(self.state)
            self.steps.append({"kind": "instantiate_cuts", "cuts": list(ep.cuts.keys())})
        return created

    def _seed_attempts_from_disk(self, cut_id: str) -> None:
        """Keep attempts/version/seed consistent when cuts are re-instantiated.

        Reopening storyboard/design clears and recreates CutState, while old
        artifact files (version n) may still exist on disk. Seed attempts with
        the existing artifact version so the next run continues at n+1.
        """
        cut = self.state.episode.cuts.get(cut_id)
        if cut is None:
            return
        ep_id = self.state.episode.episode_id
        stage_files = {
            "layout": ("layout", "layout.json"),
            "genga": ("genga", "genga.json"),
            "douga": ("douga", "douga.json"),
            "finish": ("finish", "finish.json"),
            "background": ("background", "background.json"),
            "composite": ("composite", "composite.json"),
        }
        for stage, (sub, fname) in stage_files.items():
            p = self.project.cut_stage_dir(cut_id, sub, ep_id) / fname
            if not p.exists():
                continue
            try:
                v = int(read_json(p).get("version", 0))
            except Exception:
                continue
            if v > int(cut.attempts.get(stage, 0)):
                cut.attempts[stage] = v

    def _reuse_map(self) -> dict[str, str]:
        try:
            sb = Storyboard.model_validate(read_json(self.project.storyboard_path(self.state.episode.episode_id)))
        except Exception:
            return {}
        return {c.cut_id: c.reuse_of for c in sb.cuts if c.reuse_of}

    def _step_episode(self) -> bool:
        ep = self.state.episode
        runnable = episode_runnable(ep)
        if not runnable:
            return False
        stage = runnable[0]
        fn = EPISODE_STAGE_FUNCS[stage]
        prev = ep.stages[stage]
        episode_start(ep, stage)
        self.project.save_state(self.state)
        try:
            fn(self.ctx)
        except BaseException:
            ep.stages[stage] = prev
            self.project.save_state(self.state)
            raise
        episode_finish(ep, stage)
        self.project.save_state(self.state)
        self.steps.append({"kind": "stage", "stage": stage, "scope": "episode"})
        return True

    def _step_auto_approve(self) -> bool:
        if not self.auto_approve:
            return False
        ep = self.state.episode
        awaiting = episode_awaiting_gates(ep)
        if awaiting:
            gate = awaiting[0]
            self.approve_episode_gate(
                gate, self.reviewer, role="auto (simulated)", notes="auto-approved in offline demo mode", auto=True
            )
            return True
        for cid, cut in ep.cuts.items():
            ag = cut_awaiting_gates(cut)
            for gate in ag:
                if ("cut", cid) in self.auto_hold and gate == "cut":
                    continue
                self.approve_cut_gate(
                    cid, gate, self.reviewer, role="auto (simulated)", notes="auto-approved in offline demo mode", auto=True
                )
                return True
        return False

    def _step_cut(self) -> bool:
        if not cuts_can_run(self.state):
            return False
        ep = self.state.episode
        reuse_map = self._reuse_map()
        for cid, cut in ep.cuts.items():
            runnable = cut_runnable(cut)
            if not runnable:
                continue
            stage = None
            for cand in runnable:
                if cand == "background" and cid in reuse_map:
                    src = ep.cuts.get(reuse_map[cid])
                    if src is None or src.stages.get("background") != "done":
                        continue  # wait for the source cut's background to exist
                stage = cand
                break
            if stage is None:
                continue
            fn = CUT_STAGE_FUNCS[stage]
            prev = cut.stages[stage]
            cut_start(cut, stage)
            self.project.save_state(self.state)
            try:
                fn(self.ctx, cid)
            except BaseException:
                cut.stages[stage] = prev
                self.project.save_state(self.state)
                raise
            cut_finish(cut, stage)
            self.project.save_state(self.state)
            self.steps.append({"kind": "stage", "stage": stage, "scope": "cut", "cut_id": cid})
            return True
        return False

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #

    def _has_work(self) -> bool:
        ep = self.state.episode
        if episode_runnable(ep):
            return True
        if not ep.cuts_instantiated and ep.gates["storyboard"] == "approved" and ep.gates["design"] == "approved":
            return True
        if self.auto_approve:
            if episode_awaiting_gates(ep):
                return True
            if any(
                g != "cut" or ("cut", cid) not in self.auto_hold
                for cid, c in ep.cuts.items()
                for g in cut_awaiting_gates(c)
            ):
                return True
        if cuts_can_run(self.state) and any(cut_runnable(c) for c in ep.cuts.values()):
            return True
        return False

    def run(self, max_steps: int = 2000) -> dict[str, Any]:
        """Advance the pipeline until it either completes or waits for a human."""
        start_idx = len(self.steps)
        n = 0
        while True:
            progressed = (
                self._step_episode()
                or self._ensure_instantiated()
                or self._step_auto_approve()
                or self._step_cut()
            )
            if not progressed:
                break
            n += 1
            if n >= max_steps:
                if self._has_work():
                    raise RuntimeError(
                        f"engine hit max_steps={max_steps} while more work is runnable "
                        f"(possible transition loop)"
                    )
                break

        new_steps = self.steps[start_idx:]
        self.project.save_state(self.state)
        summary = {
            "finished_at": utc_now(),
            "steps_this_run": len(new_steps),
            "complete": episode_is_complete(self.state),
            "next": next_pending_action(self.state),
            "stage_actions": [s for s in new_steps if s.get("kind") == "stage"],
            "gate_actions": [s for s in new_steps if s.get("kind") == "gate"],
            "cuts_created": [s for s in new_steps if s.get("kind") == "instantiate_cuts"],
        }
        append_jsonl(self.project.runs_path, summary)
        return summary


# --------------------------------------------------------------------------- #
# Convenience helpers used by CLI
# --------------------------------------------------------------------------- #


def gate_label(gate: str) -> str:
    return GATE_LABELS.get(gate, gate)


def parse_corrections(raw: list[str] | None) -> list[Correction]:
    """Parse ``--correction "severity|drawing_ref|instruction"`` strings."""
    out: list[Correction] = []
    for item in raw or []:
        parts = [p.strip() for p in item.split("|")]
        if len(parts) >= 3:
            sev = parts[0] if parts[0] in ("red", "yellow") else "red"
            out.append(Correction(severity=sev, drawing_ref=parts[1], instruction="|".join(parts[2:])))
        elif item.strip():
            out.append(Correction(severity="red", instruction=item.strip()))
    return out
