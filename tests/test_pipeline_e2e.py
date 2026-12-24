import json
import os
import subprocess
import sys

import pytest

from sakuga.cli import main as cli_main
from sakuga.engine import Engine
from sakuga.models import (
    AutoQAReport,
    CompositeArtifact,
    Correction,
    DougaArtifact,
    EditList,
    FinishArtifact,
    GengaArtifact,
    LayoutArtifact,
    ReviewRecord,
    Storyboard,
    Timesheet,
)
from sakuga.project import Project, read_json, read_jsonl
from sakuga.render import find_ffmpeg
from sakuga.providers.mock import MockProvider
from sakuga.report import build_report
from sakuga.state import CUT_GATES, EPISODE_GATES, episode_is_complete
from sakuga.validate import validate_project


def _awaiting(eng):
    ep = eng.state.episode
    for g in EPISODE_GATES:
        if ep.gates[g] == "awaiting_review":
            return ("episode", g, None)
    for cid, cut in ep.cuts.items():
        for g in CUT_GATES:
            if cut.gates[g] == "awaiting_review":
                return ("cut", g, cid)
    return None


def advance(eng, stop=None, reviewer="tester"):
    """Run + approve every gate until complete or until ``stop`` gate is reached."""
    while True:
        eng.run()
        a = _awaiting(eng)
        if a is None:
            return None
        if stop is not None and a == stop:
            return a
        kind, gate, cid = a
        if kind == "episode":
            eng.approve_episode_gate(gate, reviewer)
        else:
            eng.approve_cut_gate(cid, gate, reviewer)


def test_full_manual_flow_produces_all_artifacts(tiny_project):
    eng = Engine(tiny_project)
    assert advance(eng) is None
    assert episode_is_complete(eng.state) is True

    ep = eng.state.episode
    assert ep.cuts_instantiated and len(ep.cuts) == 1
    cut = ep.cuts["C001"]
    assert cut.locked and cut.approved
    assert cut.attempts == {
        "layout": 1, "genga": 1, "background": 1, "douga": 1, "finish": 1, "composite": 1
    }

    p = tiny_project
    assert p.source_analysis_path.exists()
    assert p.story_bible_path.exists() and p.series_plan_path.exists()
    assert p.screenplay_path().exists() and p.storyboard_path().exists()
    assert p.asset_registry_path.exists() and p.art_bible_path.exists()

    cdir = p.cut_dir("C001")
    layout = LayoutArtifact.model_validate(read_json(cdir / "layout" / "layout.json"))
    assert layout.version == 1 and layout.files and p.abs(layout.files[0]).exists()
    assert AutoQAReport.model_validate(read_json(cdir / "layout" / "layout_qa.json")).passed

    genga = GengaArtifact.model_validate(read_json(cdir / "genga" / "genga.json"))
    ts = Timesheet.model_validate(read_json(cdir / "genga" / "timesheet.json"))
    assert len(genga.drawings) >= 2
    assert ts.duration_frames == 48
    assert ts.fps == 24
    assert sum(c.hold for c in ts.layers[0].cells) == 48
    assert all(p.abs(d.file).exists() for d in genga.drawings)

    douga = DougaArtifact.model_validate(read_json(cdir / "douga" / "douga.json"))
    assert len(douga.drawings) >= len(genga.drawings)
    assert not douga.interp_failures
    assert DougaArtifact.model_validate(read_json(cdir / "douga" / "douga.json")).version == 1

    finish = FinishArtifact.model_validate(read_json(cdir / "finish" / "finish.json"))
    assert [f.drawing_ref for f in finish.drawings] == [d.drawing_ref for d in douga.drawings]
    assert all(p.abs(f.file).exists() for d in finish.drawings for f in d.files)

    comp = CompositeArtifact.model_validate(read_json(cdir / "composite" / "composite.json"))
    assert comp.qc is not None and comp.qc.passed
    assert comp.render_plan.width == 192 and comp.render_plan.height == 108
    assert len(list((cdir / "composite" / "frames").glob("f*.png"))) == 48
    if find_ffmpeg():
        assert comp.output_video and p.abs(comp.output_video).exists()

    edit = EditList.model_validate(read_json(p.edit_dir() / "edit_list.json"))
    assert edit.total_duration_frames == 48
    assert [e.cut_id for e in edit.cuts] == ["C001"]
    qc = AutoQAReport.model_validate(read_json(p.episode_qc_path()))
    assert qc.passed
    if find_ffmpeg():
        assert p.episode_video_path().exists()

    # state file round trips
    assert p.load_state().episode.cuts["C001"].locked is True

    # reviews & ledger
    reviews = read_jsonl(p.reviews_path)
    for r in reviews:
        ReviewRecord.model_validate(r)
    assert len(reviews) == 8  # source, script, storyboard, design + 3 cut gates + final
    assert not any(r["auto_simulated"] for r in reviews)
    ledger = read_jsonl(p.ledger_path)
    assert ledger and all(e["cost_usd"] == 0.0 for e in ledger)

    # validation
    results = validate_project(p)
    failed = [r for r in results if not r["ok"] and not r.get("skipped")]
    assert failed == []

    # report
    rep = build_report(p)
    assert rep["episode"]["complete"] is True
    assert rep["gates"]["first_pass_rate"] == 1.0
    assert rep["gates"]["targets_reviewed"] == 8


def test_rework_cycle_layout_gate(tiny_project):
    p = tiny_project
    eng = Engine(p)
    a = advance(eng, stop=("cut", "layout", "C001"))
    assert a == ("cut", "layout", "C001")
    assert eng.state.episode.cuts["C001"].attempts["layout"] == 1

    rec = eng.request_changes_cut_gate(
        "C001",
        "layout",
        "作监甲",
        role="作画監督",
        notes="人物位置偏右，构图不对",
        corrections=[Correction(severity="red", instruction="人物移到画面左 1/3", target_stage="layout")],
    )
    assert rec.review_id == "R0005"
    cut = eng.state.episode.cuts["C001"]
    assert cut.stages["layout"] == "rework"
    assert cut.gates["layout"] == "changes_requested"
    assert cut.reworks["layout"] == 1
    fb = eng.ctx.review_feedback("C001", "layout")
    assert "人物位置偏右" in fb and "人物移到画面左 1/3" in fb

    # run again: layout is re-run (version 2), stops at Gate C again
    eng.run()
    a = _awaiting(eng)
    assert a == ("cut", "layout", "C001")
    cut = eng.state.episode.cuts["C001"]
    assert cut.attempts["layout"] == 2
    layout = LayoutArtifact.model_validate(read_json(p.cut_dir("C001") / "layout" / "layout.json"))
    assert layout.version == 2
    assert p.abs("episodes/ep01/cuts/C001/layout/layout_v2.png").exists()
    # immutable per-version JSON copies keep old versions resolvable
    assert p.abs("episodes/ep01/cuts/C001/layout/layout_v1.json").exists()
    v1 = LayoutArtifact.model_validate(read_json(p.abs("episodes/ep01/cuts/C001/layout/layout_v1.json")))
    assert v1.version == 1 and v1.files[0].endswith("layout_v1.png")

    # approve the reworked layout then finish everything
    eng.approve_cut_gate("C001", "layout", "作监甲")
    assert advance(eng) is None
    assert episode_is_complete(eng.state)

    reviews = read_jsonl(p.reviews_path)
    assert reviews[4]["decision"] == "request_changes"
    assert reviews[4]["corrections"][0]["instruction"].startswith("人物移到")
    assert reviews[4]["artifact_version"] == 1  # review bound to the artifact version it saw
    assert reviews[5]["decision"] == "approve" and reviews[5]["artifact_version"] == 2
    assert len(reviews) == 9

    rep = build_report(p)
    assert rep["gates"]["targets_reviewed"] == 8
    assert rep["gates"]["first_pass_approvals"] == 7
    assert rep["gates"]["first_pass_rate"] == pytest.approx(7 / 8)
    assert rep["gates"]["changes_requested"] == 1
    assert rep["cuts"]["C001"]["reworks"]["layout"] == 1
    assert rep["stage_attempts"]["layout"] == 2

    results = validate_project(p)
    assert [r for r in results if not r["ok"] and not r.get("skipped")] == []


def test_cut_gate_rework_target_stage(tiny_project):
    p = tiny_project
    eng = Engine(p)
    a = advance(eng, stop=("cut", "cut", "C001"))
    assert a == ("cut", "cut", "C001")
    cut = eng.state.episode.cuts["C001"]
    assert cut.gates["cut"] == "awaiting_review"

    eng.request_changes_cut_gate(
        "C001", "cut", "演出乙", notes="结尾回头动作不够清楚，重做 finish 之后的环节", target_stage="finish"
    )
    cut = eng.state.episode.cuts["C001"]
    assert cut.stages["finish"] == "rework"
    assert cut.stages["composite"] == "pending"
    assert cut.gates["cut"] == "changes_requested"
    assert cut.approved is False

    eng.run()
    a = _awaiting(eng)
    assert a == ("cut", "cut", "C001")
    cut = eng.state.episode.cuts["C001"]
    assert cut.attempts["finish"] == 2
    assert cut.attempts["composite"] == 2
    finish = FinishArtifact.model_validate(read_json(p.cut_dir("C001") / "finish" / "finish.json"))
    assert finish.version == 2
    comp = CompositeArtifact.model_validate(read_json(p.cut_dir("C001") / "composite" / "composite.json"))
    assert comp.version == 2

    assert advance(eng) is None
    assert episode_is_complete(eng.state)
    rep = build_report(p)
    assert rep["gates"]["changes_requested"] == 1
    assert rep["cuts"]["C001"]["reworks"]["cut"] == 1


def test_design_gate_rework_bumps_versions_and_rewrites_registry(tiny_project):
    p = tiny_project
    eng = Engine(p)
    a = advance(eng, stop=("episode", "design", None))
    assert a == ("episode", "design", None)
    eng.request_changes_episode_gate("design", "导演", notes="角色配色重做")
    assert eng.state.episode.stages["design"] == "rework"
    eng.run()
    assert _awaiting(eng) == ("episode", "design", None)
    sheet = read_json(p.character_dir("CH-001") / "sheet.json")
    assert sheet["version"] == 2
    assert p.abs("assets/characters/CH-001/v2_front.png").exists()
    reg = read_json(p.asset_registry_path)
    char_asset = [a for a in reg["assets"] if a["asset_id"] == "CH-001"][0]
    assert [v["version"] for v in char_asset["versions"]] == [1, 2]
    loc_asset = [a for a in reg["assets"] if a["asset_id"] == "LOC-001"][0]
    assert [v["version"] for v in loc_asset["versions"]] == [1, 2]  # art board regenerated as v2
    assert p.abs("assets/art/artboard_LOC-001_v1.png").exists()
    assert p.abs("assets/art/artboard_LOC-001_v2.png").exists()
    assert p.abs("assets/characters/CH-001/sheet_v1.json").exists()
    assert p.abs("assets/characters/CH-001/sheet_v2.json").exists()
    eng.approve_episode_gate("design", "导演")
    assert advance(eng) is None
    assert episode_is_complete(eng.state)


def test_genga_rework_receives_review_feedback(tiny_project):
    p = tiny_project
    eng = Engine(p)
    a = advance(eng, stop=("cut", "genga", "C001"))
    assert a == ("cut", "genga", "C001")
    eng.request_changes_cut_gate(
        "C001", "genga", "作监甲", notes="G2 手臂位置不对",
        corrections=[Correction(severity="red", drawing_ref="G2", instruction="手臂抬到胸口高度")],
    )
    eng.run()
    assert _awaiting(eng) == ("cut", "genga", "C001")
    genga = GengaArtifact.model_validate(read_json(p.cut_dir("C001") / "genga" / "genga.json"))
    assert genga.version == 2
    assert "G2 手臂位置不对" in genga.review_feedback
    assert "手臂抬到胸口高度" in genga.review_feedback
    assert advance(eng) is None
    assert episode_is_complete(eng.state)


def test_storyboard_gate_request_changes_reinstantiates(tiny_project):
    p = tiny_project
    eng = Engine(p)
    a = advance(eng, stop=("episode", "storyboard", None))
    assert a == ("episode", "storyboard", None)
    # design was likely done too (runs after script gate); reject the storyboard
    eng.request_changes_episode_gate("storyboard", "演出丙", notes="cut 划分需要调整")
    assert eng.state.episode.cuts == {}
    assert eng.state.episode.cuts_instantiated is False
    assert advance(eng) is None
    assert episode_is_complete(eng.state)
    rep = build_report(p)
    assert rep["episode"]["complete"] is True
    assert rep["gates"]["changes_requested"] == 1


def test_storyboard_must_match_target_runtime(tiny_project):
    class BadStoryboardProvider(MockProvider):
        def llm_json(self, req):
            r = super().llm_json(req)
            if req.task == "storyboard":
                d = dict(r.data)
                d["cuts"] = [dict(c, duration_frames=c["duration_frames"] + 48) for c in d["cuts"]]
                d["total_duration_frames"] = sum(c["duration_frames"] for c in d["cuts"])
                r.data = d
            return r

    eng = Engine(tiny_project, provider=BadStoryboardProvider())
    with pytest.raises(ValueError, match="target_runtime_sec"):
        advance(eng)
    # stage rolled back to pending (not left running)
    assert eng.state.episode.stages["storyboard"] == "pending"


def test_validate_detects_missing_media(tiny_project):
    p = tiny_project
    eng = Engine(p)
    assert advance(eng) is None
    assert [r for r in validate_project(p) if not r["ok"] and not r.get("skipped")] == []
    layout_png = p.cut_dir("C001") / "layout" / "layout_v1.png"
    assert layout_png.exists()
    layout_png.unlink()
    failed = [r for r in validate_project(p) if not r["ok"]]
    assert any("layout media" in r["path"] or "layout" in r["path"] for r in failed)


def test_reopen_final_and_cut_after_completion(tiny_project):
    p = tiny_project
    eng = Engine(p)
    assert advance(eng) is None
    assert episode_is_complete(eng.state)
    eng.request_changes_episode_gate("final", "导演", notes="C001 结尾需修", reopen=True)
    assert eng.state.episode.cuts["C001"].locked is False
    eng.request_changes_cut_gate(
        "C001", "cut", "导演", notes="重做 finish", target_stage="finish", reopen=True
    )
    cut = eng.state.episode.cuts["C001"]
    assert cut.stages["finish"] == "rework"
    assert cut.approved is False
    eng.run()
    assert _awaiting(eng) == ("cut", "cut", "C001")
    assert advance(eng) is None
    assert episode_is_complete(eng.state)
    rep = build_report(p)
    assert rep["gates"]["changes_requested"] >= 2
    assert rep["cuts"]["C001"]["attempts"]["finish"] == 2


def test_cli_init_creates_project(tmp_path, capsys):
    root = tmp_path / "cli-proj"
    code = cli_main([
        "init", str(root), "--title", "CLI Test", "--width", "160", "--height", "90",
        "--runtime", "2", "--audience", "全年龄",
    ])
    assert code == 0
    assert (root / "project.yaml").exists()
    proj = Project(root)
    assert proj.spec.title == "CLI Test"
    assert proj.spec.target_audience == "全年龄"
    assert (root / "state" / "state.json").exists()
    assert "已创建项目" in capsys.readouterr().out


def test_engine_max_steps_and_per_run_summary(tiny_project):
    p = tiny_project
    eng = Engine(p)
    s1 = eng.run(max_steps=1)  # must NOT raise when exactly one action was possible
    assert [a["stage"] for a in s1["stage_actions"]] == ["source_analysis"]
    assert s1["steps_this_run"] == 1
    assert s1["next"].startswith("等待人工评审")

    eng.approve_episode_gate("source", "tester")
    s2 = eng.run(max_steps=10)
    # only the actions performed inside this run() call are reported
    assert s2["steps_this_run"] == 2
    assert [a["stage"] for a in s2["stage_actions"]] == ["adaptation", "screenplay"]
    assert s2["gate_actions"] == []
    assert s2["next"].startswith("等待人工评审")


def test_engine_recovers_from_killed_running_stage(tiny_project):
    p = tiny_project
    st = p.load_state()
    st.episode.stages["source_analysis"] = "running"
    p.save_state(st)
    eng = Engine(p)
    assert eng.state.episode.stages["source_analysis"] == "rework"
    eng.run()
    assert eng.state.episode.stages["source_analysis"] == "done"
    assert eng.state.episode.gates["source"] == "awaiting_review"


def test_keyboard_interrupt_rolls_back_running_state(tiny_project):
    class InterruptProvider(MockProvider):
        def llm_json(self, req):
            if req.task == "source_analysis":
                raise KeyboardInterrupt
            return super().llm_json(req)

    p = tiny_project
    eng = Engine(p, provider=InterruptProvider())
    with pytest.raises(KeyboardInterrupt):
        eng.run()
    assert p.load_state().episode.stages["source_analysis"] == "pending"


def test_reopen_design_keeps_versions_attempts_seeds_consistent(tiny_project):
    p = tiny_project
    eng = Engine(p)
    assert advance(eng) is None
    eng.request_changes_episode_gate("design", "导演", reopen=True)
    assert advance(eng) is None
    cut = eng.state.episode.cuts["C001"]
    assert cut.attempts["layout"] == 2 and cut.attempts["genga"] == 2
    layout = LayoutArtifact.model_validate(read_json(p.cut_dir("C001") / "layout" / "layout.json"))
    assert layout.version == 2 and layout.provenance.attempt == 2
    genga = GengaArtifact.model_validate(read_json(p.cut_dir("C001") / "genga" / "genga.json"))
    assert genga.version == 2 and genga.provenance.attempt == 2
    assert genga.timesheet_file.endswith("timesheet_v2.json")
    comp = CompositeArtifact.model_validate(read_json(p.cut_dir("C001") / "composite" / "composite.json"))
    assert comp.version == 2
    assert comp.output_video.endswith("cut_v2.mp4")
    assert p.abs(comp.output_video).exists()
    assert p.abs("episodes/ep01/cuts/C001/composite/cut_v1.mp4").exists()


def test_validate_reports_corrupt_state_and_jsonl_without_crashing(tiny_project):
    p = tiny_project
    eng = Engine(p)
    assert advance(eng) is None
    (p.root / "state" / "state.json").write_text("{not json", encoding="utf-8")
    with open(p.reviews_path, "a", encoding="utf-8") as f:
        f.write("{broken json\n")
    results = validate_project(p)
    failed = [r for r in results if not r["ok"]]
    assert any(r["path"] == "state/state.json" for r in failed)
    assert any("reviews.jsonl" in r["path"] for r in failed)


def test_cli_init_status_validate(tiny_project, capsys):
    assert cli_main(["status", str(tiny_project.root)]) == 0
    out = capsys.readouterr().out
    assert "tiny-test" in out or "风铃测试" in out
    assert cli_main(["validate", str(tiny_project.root)]) == 0
    out = capsys.readouterr().out
    assert "失败 0" in out

    # run via CLI with auto-approve then report
    assert cli_main(["run", str(tiny_project.root), "--auto-approve", "--provider", "mock"]) == 0
    capsys.readouterr()
    assert cli_main(["report", str(tiny_project.root), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    assert rep["episode"]["complete"] is True
    assert cli_main(["validate", str(tiny_project.root), "--json"]) == 0
    validation = json.loads(capsys.readouterr().out)  # stdout must be pure JSON
    assert isinstance(validation, list) and all(r["ok"] or r.get("skipped") for r in validation)


def test_cli_survives_gbk_stdio(tiny_project):
    """Legacy Windows code pages must not crash printing emoji/UTF-8 output."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "gbk"
    proc = subprocess.run(
        [sys.executable, "-m", "sakuga", "run", str(tiny_project.root), "--auto-approve", "--provider", "mock"],
        capture_output=True,
        timeout=240,
        env=env,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")[-800:]
    proc2 = subprocess.run(
        [sys.executable, "-m", "sakuga", "status", str(tiny_project.root)],
        capture_output=True,
        timeout=60,
        env=env,
    )
    assert proc2.returncode == 0, proc2.stderr.decode("utf-8", errors="replace")[-400:]
