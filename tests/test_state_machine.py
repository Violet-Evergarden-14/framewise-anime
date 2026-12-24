import pytest

from sakuga.state import (
    InvalidTransition,
    cut_approve,
    cut_finish,
    cut_is_complete,
    cut_request_changes,
    cut_runnable,
    cut_start,
    episode_approve,
    episode_finish,
    episode_request_changes,
    episode_runnable,
    episode_start,
    instantiate_cuts,
    new_cut_state,
    new_episode_state,
    new_project_state,
)


# --------------------------------------------------------------------------- #
# Episode level
# --------------------------------------------------------------------------- #


def _episode_through_screenplay():
    ep = new_episode_state()
    episode_start(ep, "source_analysis")
    episode_finish(ep, "source_analysis")
    episode_approve(ep, "source")
    episode_start(ep, "adaptation")
    episode_finish(ep, "adaptation")
    episode_start(ep, "screenplay")
    episode_finish(ep, "screenplay")
    return ep


def _episode_through_design():
    ep = _episode_through_screenplay()
    episode_approve(ep, "script")
    episode_start(ep, "storyboard")
    episode_finish(ep, "storyboard")
    episode_start(ep, "design")
    episode_finish(ep, "design")
    episode_approve(ep, "storyboard")
    episode_approve(ep, "design")
    assert instantiate_cuts(ep, ["C001", "C002"]) is True
    return ep


def test_episode_happy_path_and_gates():
    ep = new_episode_state()
    assert episode_runnable(ep) == ["source_analysis"]
    episode_start(ep, "source_analysis")
    with pytest.raises(InvalidTransition):
        episode_finish(ep, "screenplay")  # not running
    episode_finish(ep, "source_analysis")
    assert ep.gates["source"] == "awaiting_review"
    assert episode_runnable(ep) == []
    with pytest.raises(InvalidTransition):
        episode_start(ep, "adaptation")  # gate not approved
    episode_approve(ep, "source")
    assert episode_runnable(ep) == ["adaptation"]
    episode_start(ep, "adaptation")
    episode_finish(ep, "adaptation")
    assert episode_runnable(ep) == ["screenplay"]
    episode_start(ep, "screenplay")
    episode_finish(ep, "screenplay")
    assert ep.gates["script"] == "awaiting_review"
    episode_approve(ep, "script")
    assert episode_runnable(ep) == ["storyboard", "design"]


def test_cuts_need_both_gates():
    ep = _episode_through_screenplay()
    episode_approve(ep, "script")
    episode_start(ep, "storyboard")
    episode_finish(ep, "storyboard")
    episode_approve(ep, "storyboard")
    # design gate not approved yet -> no cuts
    assert instantiate_cuts(ep, ["C001"]) is False
    episode_start(ep, "design")
    episode_finish(ep, "design")
    assert instantiate_cuts(ep, ["C001"]) is False
    episode_approve(ep, "design")
    assert instantiate_cuts(ep, ["C001"]) is True
    assert "C001" in ep.cuts
    assert ep.cuts_instantiated is True
    # idempotent
    assert instantiate_cuts(ep, ["C001", "C002"]) is False


def test_script_gate_request_changes_screenplay():
    ep = _episode_through_screenplay()
    episode_request_changes(ep, "script")
    assert ep.gates["script"] == "changes_requested"
    assert ep.stages["screenplay"] == "rework"
    assert episode_runnable(ep) == ["screenplay"]
    episode_start(ep, "screenplay")
    episode_finish(ep, "screenplay")
    assert ep.gates["script"] == "awaiting_review"


def test_script_gate_request_changes_adaptation():
    ep = _episode_through_screenplay()
    episode_request_changes(ep, "script", target_stage="adaptation")
    assert ep.stages["adaptation"] == "rework"
    assert ep.stages["screenplay"] == "pending"
    assert episode_runnable(ep) == ["adaptation"]
    episode_start(ep, "adaptation")
    episode_finish(ep, "adaptation")
    assert episode_runnable(ep) == ["screenplay"]


def test_source_gate_request_changes_resets_everything():
    ep = new_episode_state()
    episode_start(ep, "source_analysis")
    episode_finish(ep, "source_analysis")
    episode_request_changes(ep, "source")
    assert ep.gates["source"] == "changes_requested"
    assert ep.stages["source_analysis"] == "rework"
    assert ep.stages["storyboard"] == "pending"
    assert ep.stages["design"] == "pending"
    assert ep.cuts == {} and ep.cuts_instantiated is False
    assert ep.gates["script"] == "none"
    assert ep.gates["storyboard"] == "none"
    assert episode_runnable(ep) == ["source_analysis"]
    episode_start(ep, "source_analysis")
    episode_finish(ep, "source_analysis")
    assert ep.gates["source"] == "awaiting_review"


def test_storyboard_gate_request_changes_clears_cuts_keeps_design():
    ep = _episode_through_screenplay()
    episode_approve(ep, "script")
    episode_start(ep, "storyboard")
    episode_finish(ep, "storyboard")
    episode_start(ep, "design")
    episode_finish(ep, "design")
    episode_approve(ep, "design")
    episode_request_changes(ep, "storyboard")
    assert ep.stages["storyboard"] == "rework"
    assert ep.stages["design"] == "done"
    assert ep.gates["design"] == "approved"
    assert ep.cuts == {}
    assert episode_runnable(ep) == ["storyboard"]
    episode_start(ep, "storyboard")
    episode_finish(ep, "storyboard")
    assert ep.gates["storyboard"] == "awaiting_review"
    episode_approve(ep, "storyboard")
    assert instantiate_cuts(ep, ["C001"]) is True


def test_design_gate_request_changes_clears_cuts():
    ep = _episode_through_screenplay()
    episode_approve(ep, "script")
    episode_start(ep, "storyboard")
    episode_finish(ep, "storyboard")
    episode_start(ep, "design")
    episode_finish(ep, "design")
    episode_approve(ep, "storyboard")
    episode_request_changes(ep, "design")
    assert ep.stages["design"] == "rework"
    assert ep.stages["storyboard"] == "done"
    assert ep.gates["storyboard"] == "approved"
    assert ep.cuts == {}
    assert episode_runnable(ep) == ["design"]
    episode_start(ep, "design")
    episode_finish(ep, "design")
    episode_approve(ep, "design")
    assert instantiate_cuts(ep, ["C001"]) is True


# --------------------------------------------------------------------------- #
# Cut level
# --------------------------------------------------------------------------- #


def test_genga_gate_can_target_layout():
    cut = new_cut_state("C001")
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    cut_approve(cut, "layout")
    cut_start(cut, "genga")
    cut_finish(cut, "genga")
    cut_request_changes(cut, "genga", target_stage="layout")
    assert cut.stages["layout"] == "rework"
    assert cut.stages["genga"] == "pending"
    assert cut.gates["layout"] == "changes_requested"
    assert cut.gates["genga"] == "none"
    assert cut_runnable(cut) == ["layout"]

    cut2 = new_cut_state("C002")
    cut_start(cut2, "layout")
    cut_finish(cut2, "layout")
    cut_approve(cut2, "layout")
    cut_start(cut2, "genga")
    cut_finish(cut2, "genga")
    with pytest.raises(InvalidTransition):
        cut_request_changes(cut2, "genga", target_stage="douga")


def _cut_at_composite_review() -> "object":
    cut = new_cut_state("C001")
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    cut_approve(cut, "layout")
    cut_start(cut, "genga")
    cut_finish(cut, "genga")
    cut_approve(cut, "genga")
    cut_start(cut, "background")
    cut_finish(cut, "background")
    cut_start(cut, "douga")
    cut_finish(cut, "douga")
    cut_start(cut, "finish")
    cut_finish(cut, "finish")
    cut_start(cut, "composite")
    cut_finish(cut, "composite")
    return cut


def test_cut_happy_path():
    cut = new_cut_state("C001")
    assert cut_runnable(cut) == ["layout"]
    with pytest.raises(InvalidTransition):
        cut_start(cut, "genga")
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    assert cut.gates["layout"] == "awaiting_review"
    assert cut_runnable(cut) == []
    cut_approve(cut, "layout")
    assert cut_runnable(cut) == ["genga", "background"]
    cut_start(cut, "genga")
    cut_finish(cut, "genga")
    assert cut.gates["genga"] == "awaiting_review"
    assert cut_runnable(cut) == ["background"]
    cut_approve(cut, "genga")
    assert cut_runnable(cut) == ["background", "douga"]
    cut_start(cut, "background")
    cut_finish(cut, "background")
    cut_start(cut, "douga")
    cut_finish(cut, "douga")
    assert cut_runnable(cut) == ["finish"]
    cut_start(cut, "finish")
    cut_finish(cut, "finish")
    assert cut_runnable(cut) == ["composite"]
    cut_start(cut, "composite")
    cut_finish(cut, "composite")
    assert cut.gates["cut"] == "awaiting_review"
    cut_approve(cut, "cut")
    assert cut.approved is True
    assert cut_is_complete(cut) is True
    assert cut.attempts["layout"] == 1


def test_composite_requires_background_and_finish():
    cut = new_cut_state("C001")
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    cut_approve(cut, "layout")
    cut_start(cut, "genga")
    cut_finish(cut, "genga")
    cut_approve(cut, "genga")
    cut_start(cut, "douga")
    cut_finish(cut, "douga")
    cut_start(cut, "finish")
    cut_finish(cut, "finish")
    # background not done yet
    assert cut_runnable(cut) == ["background"]
    cut_start(cut, "background")
    cut_finish(cut, "background")
    assert cut_runnable(cut) == ["composite"]


def test_layout_gate_request_changes_resets_downstream():
    cut = new_cut_state("C001")
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    cut_request_changes(cut, "layout")
    assert cut.gates["layout"] == "changes_requested"
    assert cut.stages["layout"] == "rework"
    assert cut.stages["genga"] == "pending"
    assert cut.stages["background"] == "pending"
    assert cut_runnable(cut) == ["layout"]
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    assert cut.attempts["layout"] == 2
    assert cut.gates["layout"] == "awaiting_review"


def test_genga_gate_request_changes_keeps_background():
    cut = new_cut_state("C001")
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    cut_approve(cut, "layout")
    cut_start(cut, "background")
    cut_finish(cut, "background")
    cut_start(cut, "genga")
    cut_finish(cut, "genga")
    cut_request_changes(cut, "genga")
    assert cut.gates["genga"] == "changes_requested"
    assert cut.stages["genga"] == "rework"
    assert cut.stages["douga"] == "pending"
    assert cut.stages["background"] == "done"
    assert cut_runnable(cut) == ["genga"]


def test_cut_gate_request_changes_target_douga():
    cut = _cut_at_composite_review()
    cut_request_changes(cut, "cut", target_stage="douga")
    assert cut.gates["cut"] == "changes_requested"
    assert cut.stages["douga"] == "rework"
    assert cut.stages["finish"] == "pending"
    assert cut.stages["composite"] == "pending"
    assert cut.stages["genga"] == "done"
    assert cut.gates["layout"] == "approved" and cut.gates["genga"] == "approved"
    assert cut.approved is False
    assert cut_runnable(cut) == ["douga"]


def test_cut_gate_request_changes_target_genga_requires_regate():
    cut = _cut_at_composite_review()
    cut_request_changes(cut, "cut", target_stage="genga")
    assert cut.stages["genga"] == "rework"
    assert cut.stages["douga"] == "pending"
    assert cut.stages["finish"] == "pending"
    assert cut.stages["composite"] == "pending"
    assert cut.stages["background"] == "done"
    assert cut.gates["genga"] == "changes_requested"
    assert cut.gates["cut"] == "changes_requested"
    assert cut_runnable(cut) == ["genga"]
    cut_start(cut, "genga")
    cut_finish(cut, "genga")
    assert cut.gates["genga"] == "awaiting_review"
    assert cut_runnable(cut) == []  # must pass Gate D again
    cut_approve(cut, "genga")
    assert cut_runnable(cut) == ["douga"]


def test_cut_gate_request_changes_target_layout_resets_all():
    cut = _cut_at_composite_review()
    cut_request_changes(cut, "cut", target_stage="layout")
    for s in ("layout",):
        assert cut.stages[s] == "rework"
    for s in ("genga", "background", "douga", "finish", "composite"):
        assert cut.stages[s] == "pending"
    assert cut.gates["layout"] == "changes_requested"
    assert cut.gates["genga"] == "none"
    assert cut_runnable(cut) == ["layout"]
    cut_start(cut, "layout")
    cut_finish(cut, "layout")
    assert cut.gates["layout"] == "awaiting_review"
    assert cut_runnable(cut) == []


def test_cut_gate_request_changes_target_background():
    cut = _cut_at_composite_review()
    cut_request_changes(cut, "cut", target_stage="background")
    assert cut.stages["background"] == "rework"
    assert cut.stages["composite"] == "pending"
    assert cut.stages["douga"] == "done" and cut.stages["finish"] == "done"
    assert cut_runnable(cut) == ["background"]


def test_cut_gate_request_changes_default_target_composite():
    cut = _cut_at_composite_review()
    cut_request_changes(cut, "cut")
    assert cut.stages["composite"] == "rework"
    assert cut_runnable(cut) == ["composite"]


def test_locked_cut_rejects_changes():
    cut = _cut_at_composite_review()
    cut_approve(cut, "cut")
    cut.locked = True
    with pytest.raises(InvalidTransition):
        cut_request_changes(cut, "cut")
    with pytest.raises(InvalidTransition):
        cut_start(cut, "layout")


def test_episode_final_approval_locks_cuts():
    ep = _episode_through_design()
    ep.cuts = {"C001": _cut_at_composite_review()}
    cut_approve(ep.cuts["C001"], "cut")
    assert episode_runnable(ep) == ["assembly"]
    episode_start(ep, "assembly")
    episode_finish(ep, "assembly")
    assert ep.gates["final"] == "awaiting_review"
    episode_approve(ep, "final")
    assert ep.cuts["C001"].locked is True


def test_final_gate_request_changes_reruns_assembly():
    ep = _episode_through_design()
    ep.cuts = {"C001": _cut_at_composite_review()}
    cut_approve(ep.cuts["C001"], "cut")
    episode_start(ep, "assembly")
    episode_finish(ep, "assembly")
    episode_request_changes(ep, "final")
    assert ep.stages["assembly"] == "rework"
    assert ep.gates["final"] == "none"
    assert episode_runnable(ep) == ["assembly"]
    assert ep.cuts["C001"].locked is False


def test_new_project_state_shape():
    st = new_project_state("p1")
    assert st.episode.stages["source_analysis"] == "pending"
    assert all(v == "pending" for v in st.episode.stages.values())


# --------------------------------------------------------------------------- #
# Reopening approved gates
# --------------------------------------------------------------------------- #


def test_reopen_approved_design_gate():
    ep = _episode_through_design()
    with pytest.raises(InvalidTransition):
        episode_request_changes(ep, "design")  # approved -> needs reopen
    episode_request_changes(ep, "design", reopen=True)
    assert ep.stages["design"] == "rework"
    assert ep.gates["design"] == "changes_requested"
    assert ep.cuts == {} and ep.cuts_instantiated is False
    assert episode_runnable(ep) == ["design"]
    episode_start(ep, "design")
    episode_finish(ep, "design")
    episode_approve(ep, "design")
    assert instantiate_cuts(ep, ["C001"]) is True


def test_reopen_approved_cut_gate():
    cut = _cut_at_composite_review()
    cut_approve(cut, "cut")
    with pytest.raises(InvalidTransition):
        cut_request_changes(cut, "cut", target_stage="finish")
    cut_request_changes(cut, "cut", target_stage="finish", reopen=True)
    assert cut.approved is False
    assert cut.stages["finish"] == "rework"
    assert cut.stages["composite"] == "pending"
    assert cut.gates["cut"] == "changes_requested"
    assert cut_runnable(cut) == ["finish"]


def test_reopen_locked_cut_blocked_until_final_reopened():
    ep = _episode_through_design()
    ep.cuts = {"C001": _cut_at_composite_review()}
    cut_approve(ep.cuts["C001"], "cut")
    episode_start(ep, "assembly")
    episode_finish(ep, "assembly")
    episode_approve(ep, "final")
    assert ep.cuts["C001"].locked is True
    with pytest.raises(InvalidTransition):
        cut_request_changes(ep.cuts["C001"], "cut", reopen=True)
    episode_request_changes(ep, "final", reopen=True)
    assert ep.cuts["C001"].locked is False
    assert ep.stages["assembly"] == "rework"
    cut_request_changes(ep.cuts["C001"], "layout", reopen=True)
    assert ep.cuts["C001"].stages["layout"] == "rework"
    assert ep.cuts["C001"].approved is False
    assert ep.cuts["C001"].gates["layout"] == "changes_requested"
