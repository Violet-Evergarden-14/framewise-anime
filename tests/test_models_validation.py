import pytest
from pydantic import ValidationError

from sakuga.models import CutSpec, Storyboard


def _cut(cid: str, order: int, frames: int = 24, **kw) -> CutSpec:
    return CutSpec(cut_id=cid, order=order, duration_frames=frames, **kw)


def test_storyboard_reuse_of_must_reference_an_earlier_cut():
    sb = Storyboard(
        project_id="p", episode_id="ep01",
        cuts=[_cut("C001", 1), _cut("C002", 2, reuse_of="C001")],
    )
    assert sb.cuts[1].reuse_of == "C001"

    with pytest.raises(ValidationError):  # forward reference
        Storyboard(
            project_id="p", episode_id="ep01",
            cuts=[_cut("C001", 1, reuse_of="C002"), _cut("C002", 2)],
        )
    with pytest.raises(ValidationError):  # self reference
        Storyboard(project_id="p", episode_id="ep01", cuts=[_cut("C001", 1, reuse_of="C001")])
    with pytest.raises(ValidationError):  # missing target
        Storyboard(project_id="p", episode_id="ep01", cuts=[_cut("C001", 1, reuse_of="C999")])


def test_storyboard_total_duration_must_match_sum_of_cuts():
    with pytest.raises(ValidationError):
        Storyboard(
            project_id="p", episode_id="ep01", total_duration_frames=48,
            cuts=[_cut("C001", 1, 24)],
        )
    sb = Storyboard(
        project_id="p", episode_id="ep01", total_duration_frames=48,
        cuts=[_cut("C001", 1, 24), _cut("C002", 2, 24)],
    )
    assert sb.total_duration_frames == 48


def test_cut_dialogue_kind_and_panel_defaults():
    sb = Storyboard(
        project_id="p", episode_id="ep01",
        cuts=[_cut("C001", 1)],
    )
    c = sb.cuts[0]
    assert c.panel_file == ""
    assert c.dialogue == []


def test_storyboard_fps_must_be_supported():
    with pytest.raises(ValidationError):
        Storyboard(project_id="p", episode_id="ep01", fps=60, cuts=[_cut("C001", 1)])
    sb = Storyboard(project_id="p", episode_id="ep01", fps=25, cuts=[_cut("C001", 1)])
    assert sb.fps == 25
