import pytest
from pydantic import ValidationError

from sakuga.models import (
    CameraKey,
    CutDialogue,
    CutSpec,
    DialogueTiming,
    Provenance,
    Timesheet,
    TimesheetCell,
    TimesheetLayer,
)
from sakuga.stages_cut import _build_timesheet, _camera_keys, _dialogue_timings
from sakuga.timesheet import camera_at, expand_layer, find_layer, summarise_cadence


def make_cut(**kw) -> CutSpec:
    base = dict(
        cut_id="C001",
        order=1,
        scene_id="S01",
        duration_frames=48,
        shot_size="MS",
        camera_angle="eye_level",
        camera_move="TU",
        action="测试动作",
        background_location_id="LOC-001",
    )
    base.update(kw)
    return CutSpec(**base)


def test_timesheet_cadence_expansion():
    cut = make_cut(duration_frames=48)
    ts = _build_timesheet(cut, [0, 24], 3, 24, 1, Provenance(), 640, 360)
    layer = find_layer(ts)
    assert layer is not None and layer.layer_id == "A"
    frames = expand_layer(layer)
    assert len(frames) == 48
    assert frames[0:3] == ["G1"] * 3
    assert frames[3:6] == ["I000-024-01"] * 3
    assert frames[6:9] == ["I000-024-02"] * 3
    assert frames[21:24] == ["I000-024-07"] * 3
    assert frames[24:48] == ["G2"] * 24
    # background layer covers the whole cut with one cell
    bg = find_layer(ts, "BG")
    assert bg is not None
    assert bg.cells[0].drawing_ref == "BG"
    assert bg.cells[0].hold == 48
    assert "3-frame" in ts.exposure_summary


def test_timesheet_remainder_absorbed_by_last_inbetween():
    cut = make_cut(duration_frames=50)
    ts = _build_timesheet(cut, [0, 20], 3, 24, 1, Provenance(), 640, 360)
    frames = expand_layer(find_layer(ts))
    assert len(frames) == 50
    # 20 frames segment split into ceil(20/3)=7 cells: 6*3 + 2
    assert frames[18:20] == ["I000-020-06"] * 2
    assert frames[20] == "G2"
    assert frames[20:50] == ["G2"] * 30


def test_timesheet_single_key_holds_whole_cut():
    cut = make_cut(duration_frames=30)
    ts = _build_timesheet(cut, [0], 2, 24, 1, Provenance(), 640, 360)
    frames = expand_layer(find_layer(ts))
    assert frames == ["G1"] * 30


def test_timesheet_dialogue_and_camera():
    cut = make_cut(
        duration_frames=120,
        camera_move="PAN",
        dialogue=[CutDialogue(character_id="CH-001", line="……还在啊。", emotion="轻声", timing_hint="2.5s–4.0s")],
        performance_notes="2 コマ打ち",
    )
    ts = _build_timesheet(cut, [0, 60], 2, 24, 1, Provenance(), 1280, 720)
    assert len(ts.dialogue) == 1
    d = ts.dialogue[0]
    assert d.start_frame == 60 and d.end_frame == 96
    assert d.line == "……还在啊。"
    assert ts.camera_keys[0].zoom == pytest.approx(1.06)
    assert ts.camera_keys[0].x > 0 and ts.camera_keys[-1].x < 0


def test_timesheet_validator_rejects_gap():
    with pytest.raises(ValidationError):
        Timesheet(
            cut_id="C001",
            duration_frames=10,
            layers=[
                TimesheetLayer(
                    layer_id="A",
                    cells=[
                        TimesheetCell(drawing_ref="G1", start=0, hold=4),
                        TimesheetCell(drawing_ref="G2", start=6, hold=4),
                    ],
                )
            ],
        )


def test_timesheet_validator_rejects_short_cover():
    with pytest.raises(ValidationError):
        Timesheet(
            cut_id="C001",
            duration_frames=10,
            layers=[
                TimesheetLayer(
                    layer_id="A",
                    cells=[TimesheetCell(drawing_ref="G1", start=0, hold=8)],
                )
            ],
        )


def test_camera_at_interpolation():
    keys = [CameraKey(frame=0, zoom=1.0, x=10, y=0), CameraKey(frame=10, zoom=1.2, x=-10, y=4)]
    z, x, y = camera_at(keys, 0)
    assert (z, x, y) == (1.0, 10, 0)
    z, x, y = camera_at(keys, 5)
    assert z == pytest.approx(1.1) and x == pytest.approx(0) and y == pytest.approx(2)
    z, x, y = camera_at(keys, 99)
    assert (z, x, y) == (1.2, -10, 4)
    assert camera_at([], 3) == (1.0, 0.0, 0.0)


def test_camera_keys_by_move():
    cut_tu = make_cut(camera_move="TU", duration_frames=10)
    keys = _camera_keys(cut_tu, 10, 1280, 720)
    assert keys[0].zoom == 1.0 and keys[-1].zoom == pytest.approx(1.1)
    cut_locked = make_cut(camera_move="LOCKED", duration_frames=10)
    keys = _camera_keys(cut_locked, 10, 1280, 720)
    assert all(k.zoom == 1.0 and k.x == 0 and k.y == 0 for k in keys)
    cut_pan = make_cut(camera_move="PAN", duration_frames=10)
    keys = _camera_keys(cut_pan, 10, 1280, 720)
    assert keys[0].x > 0 > keys[-1].x
    assert keys[0].x == float(round(1280 * 0.03))  # ±3% of frame width
    assert keys[0].zoom > 1.0  # margin for panning


def test_dialogue_timing_without_hint():
    cut = make_cut(duration_frames=96, dialogue=[CutDialogue(character_id="CH-001", line="你好")])
    timings = _dialogue_timings(cut, 96, 24)
    assert len(timings) == 1
    t = timings[0]
    assert 0 <= t.start_frame < t.end_frame <= 96


def test_dialogue_kind_is_preserved():
    cut = make_cut(
        duration_frames=96,
        dialogue=[
            CutDialogue(
                character_id="CH-001", line="……还在啊。", kind="monologue", on_screen=False,
                timing_hint="1.0s–2.0s",
            )
        ],
    )
    ts = _build_timesheet(cut, [0, 48], 2, 24, 1, Provenance(), 640, 360)
    d = ts.dialogue[0]
    assert d.kind == "monologue" and d.on_screen is False
    assert (d.start_frame, d.end_frame) == (24, 48)


def test_dialogue_overflow_raises_instead_of_silent_clip():
    cut = make_cut(
        duration_frames=24,
        dialogue=[CutDialogue(character_id="CH-001", line="太长", timing_hint="0.5s–3.0s")],
    )
    with pytest.raises(ValueError):
        _dialogue_timings(cut, 24, 24)


def test_hintless_dialogue_is_clamped_to_fit_short_cut():
    cut = make_cut(
        duration_frames=24,
        dialogue=[CutDialogue(character_id="CH-001", line="你还好吗")],
    )
    timings = _dialogue_timings(cut, 24, 24)
    assert len(timings) == 1
    t = timings[0]
    assert 0 <= t.start_frame < t.end_frame <= 24


def test_summarise_cadence():
    layer = TimesheetLayer(
        layer_id="A",
        cells=[
            TimesheetCell(drawing_ref="G1", start=0, hold=3),
            TimesheetCell(drawing_ref="I1", start=3, hold=3),
            TimesheetCell(drawing_ref="G2", start=6, hold=6),
        ],
    )
    s = summarise_cadence(layer, 24)
    assert "3-frame" in s and "24 fps" in s
