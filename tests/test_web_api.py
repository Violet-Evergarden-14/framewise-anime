"""Web tool backend tests (FastAPI TestClient, isolated temp workspace)."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from sakuga.web.app import create_app
from sakuga.web.service import WebError


@pytest.fixture
def web(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    app = create_app(project_roots=[root / "examples"], projects_root=root / "projects")
    client = TestClient(app)
    return client, app.state.workspace


def _make_project(client, pid="web-test", **kw):
    body = {
        "title": "Web 测试",
        "project_id": pid,
        "logline": "少女回到旧车站。",
        "target_runtime_sec": 2,
        "fps": 24,
        "width": 192,
        "height": 108,
        "tier": "limited",
    }
    body.update(kw)
    r = client.post("/api/projects", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _run(client, pid="web-test", expect="done", timeout=45.0):
    r = client.post(
        f"/api/projects/{pid}/run",
        json={"provider": "mock", "auto_approve": False, "reviewer": "tester"},
    )
    assert r.status_code == 200, r.text
    jid = r.json()["id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("done", "error"):
            assert j["status"] == expect, j
            return j
        time.sleep(0.05)
    raise AssertionError("job timed out")


def _review(client, pid, gate, decision="approve", cut_id=None, **kw):
    body = {"gate": gate, "decision": decision, "reviewer": "tester", "role": "导演"}
    if cut_id is not None:
        body["cut_id"] = cut_id
    body.update(kw)
    return client.post(f"/api/projects/{pid}/reviews", json=body)


def _overview(client, pid="web-test"):
    r = client.get(f"/api/projects/{pid}")
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- #
# Basics
# --------------------------------------------------------------------------- #


def test_health_meta_and_empty_workspace(web):
    client, _ = web
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/meta/gates").json()
    for key in ("source", "script", "storyboard", "design", "layout", "genga", "cut", "final"):
        assert key in meta["gates"], key
    assert meta["gates"]["storyboard"]["checklist"]
    assert client.get("/api/projects").json()["projects"] == []
    assert client.get("/api/projects/nope").status_code == 404
    assert client.get("/api/projects/..%2Fetc").status_code in (404, 422)


def test_create_project_validation_and_listing(web):
    client, _ = web
    p = _make_project(client)
    assert p["id"] == "web-test"
    assert p["format"]["fps"] == 24
    lst = client.get("/api/projects").json()["projects"]
    assert [x["id"] for x in lst] == ["web-test"]
    assert lst[0]["pending_count"] == 0

    # duplicate id
    assert client.post("/api/projects", json={"title": "again", "project_id": "web-test"}).status_code == 409
    # validation
    assert client.post("/api/projects", json={"title": "  "}).status_code == 422
    assert client.post("/api/projects", json={"title": "x", "project_id": "bad id!"}).status_code == 422
    assert client.post("/api/projects", json={"title": "x", "project_id": "p2", "fps": 60}).status_code == 422
    assert client.post("/api/projects", json={"title": "x", "project_id": "p3", "tier": "ultra"}).status_code == 422
    assert client.post("/api/projects", json={"title": "x", "project_id": "p4", "kind": "anime"}).status_code == 422
    assert (
        client.post("/api/projects", json={"title": "x", "project_id": "p5", "target_runtime_sec": 0}).status_code
        == 422
    )
    # 4K UHD (3840x2160) is accepted and is the upper bound
    r = client.post("/api/projects", json={"title": "4K 片", "project_id": "p-4k", "width": 3840, "height": 2160})
    assert r.status_code == 200, r.text
    assert r.json()["format"]["width"] == 3840 and r.json()["format"]["height"] == 2160
    for w, h in ((3841, 2160), (3840, 2161), (4096, 2160), (63, 64), (64, 63)):
        r = client.post("/api/projects", json={"title": "x", "project_id": f"bad-{w}-{h}", "width": w, "height": h})
        assert r.status_code == 422, (w, h, r.status_code)

    ov = _overview(client)
    assert ov["id"] == "web-test"
    assert ov["pending"] == []
    assert ov["next"].startswith("可运行阶段")
    assert ov["storyboard"] is None
    assert ov["storyboard_editable"] is False
    assert ov["state"]["episode"]["stages"]["source_analysis"] == "pending"


def test_project_lock_rejects_concurrent_mutations(web):
    client, ws = web
    _make_project(client)
    lock = ws._lock_for("web-test")
    lock.acquire()
    try:
        r = client.post(
            "/api/projects/web-test/run",
            json={"provider": "mock", "auto_approve": False, "reviewer": "tester"},
        )
        assert r.status_code == 409
        r2 = client.post(
            "/api/projects/web-test/reviews",
            json={"gate": "source", "decision": "approve", "reviewer": "x"},
        )
        assert r2.status_code == 409
    finally:
        lock.release()


def test_run_rejects_unknown_provider(web):
    client, _ = web
    _make_project(client)
    r = client.post("/api/projects/web-test/run", json={"provider": "nope"})
    assert r.status_code == 422
    # auto_approve (自动演示) is only allowed with the mock provider
    r = client.post("/api/projects/web-test/run", json={"provider": "openai", "auto_approve": True})
    assert r.status_code == 422 and "mock" in r.json()["detail"]
    assert client.get("/api/jobs/doesnotexist").status_code == 404


# --------------------------------------------------------------------------- #
# Episode gates, reviews & storyboard editing
# --------------------------------------------------------------------------- #


def test_gate_reviews_corrections_and_reopen(web):
    client, _ = web
    _make_project(client)

    j = _run(client)
    assert j["result"]["steps_this_run"] == 1
    ov = _overview(client)
    assert [p["gate"] for p in ov["pending"]] == ["source"]
    assert ov["state"]["episode"]["gates"]["source"] == "awaiting_review"

    # reviewer is required
    r = client.post("/api/projects/web-test/reviews", json={"gate": "source", "decision": "approve", "reviewer": " "})
    assert r.status_code == 422
    # approving when not awaiting -> 409
    assert _review(client, "web-test", "script").status_code == 409
    # episode gate must not take a cut_id
    assert _review(client, "web-test", "source", cut_id="C001").status_code == 422

    # request_changes on a gate that is not awaiting/approved is rejected
    assert _review(client, "web-test", "design", "request_changes", reopen=True).status_code == 409
    # approve + reopen together is rejected
    assert _review(client, "web-test", "source", "approve", reopen=True).status_code == 422
    # target_stage is validated per gate: only script (adaptation|screenplay) accepts one
    r = _review(client, "web-test", "source", "request_changes", target_stage="screenplay")
    assert r.status_code == 409 and "target_stage" in r.json()["detail"]
    assert _overview(client)["state"]["episode"]["gates"]["source"] == "awaiting_review"  # nothing mutated

    rec = _review(client, "web-test", "source", notes="解读准确")
    assert rec.status_code == 200, rec.text
    body = rec.json()
    assert body["decision"] == "approve"
    assert body["reviewer"] == "tester" and body["reviewer_role"] == "导演"
    assert body["review_id"] == "R0001"

    j = _run(client)
    assert j["result"]["steps_this_run"] == 2  # adaptation + screenplay
    ov = _overview(client)
    assert [p["gate"] for p in ov["pending"]] == ["script"]

    # request changes with corrections
    r = _review(
        client,
        "web-test",
        "script",
        "request_changes",
        notes="结尾再收一点",
        corrections=[{"severity": "red", "drawing_ref": "", "instruction": "结尾多留 0.5s 静默"}],
    )
    assert r.status_code == 200, r.text
    rec = r.json()
    assert rec["decision"] == "request_changes"
    assert rec["corrections"][0]["instruction"] == "结尾多留 0.5s 静默"
    assert rec["corrections"][0]["severity"] == "red"

    ov = _overview(client)
    ep = ov["state"]["episode"]
    assert ep["gates"]["script"] == "changes_requested"
    assert ep["stages"]["screenplay"] == "rework"
    assert ep["reworks"]["script"] == 1

    # re-running regenerates the screenplay and returns to review
    j = _run(client)
    assert j["result"]["steps_this_run"] == 1
    assert _overview(client)["state"]["episode"]["gates"]["script"] == "awaiting_review"

    assert _review(client, "web-test", "script").status_code == 200
    # script accepts only adaptation / screenplay as target_stage (checked before any mutation)
    r = _review(client, "web-test", "script", "request_changes", reopen=True, target_stage="storyboard")
    assert r.status_code == 409 and "target_stage" in r.json()["detail"]
    assert _overview(client)["state"]["episode"]["gates"]["script"] == "approved"
    j = _run(client)
    assert j["result"]["steps_this_run"] == 2  # storyboard + design
    ov = _overview(client)
    assert sorted(p["gate"] for p in ov["pending"]) == ["design", "storyboard"]
    assert ov["storyboard_editable"] is True

    # reopen approved gate: source is approved -> reopening resets downstream
    r = _review(client, "web-test", "source", "request_changes", reopen=True, notes="补充原作引用")
    assert r.status_code == 200, r.text
    ov = _overview(client)
    ep = ov["state"]["episode"]
    assert ep["gates"]["source"] == "changes_requested"
    assert ep["stages"]["source_analysis"] == "rework"
    assert ep["gates"]["script"] == "none"
    assert ep["gates"]["storyboard"] == "none"
    assert ep["gates"]["design"] == "none"
    assert ep["stages"]["adaptation"] == "pending"
    assert ep["stages"]["storyboard"] == "pending"
    assert ep["cuts_instantiated"] is False
    assert ov["storyboard_editable"] is False


def test_storyboard_online_editing_window_and_submit(web):
    client, _ = web
    _make_project(client)
    _run(client)
    _review(client, "web-test", "source")
    _run(client)
    _review(client, "web-test", "script")
    _run(client)

    sb = client.get("/api/projects/web-test/storyboard").json()
    assert sb["editable"] is True
    cuts = sb["storyboard"]["cuts"]
    assert len(cuts) >= 1
    cid = cuts[0]["cut_id"]
    total = sb["storyboard"]["total_duration_frames"]
    assert total == 48
    dur = cuts[0]["duration_frames"]

    # valid edit: atmosphere, dialogue, sfx / bgm cues
    patch = {
        "atmosphere": "夜晚 · 安静 · 微凉",
        "dialogue": [
            {
                "character_id": "CH-001",
                "line": "……还在啊。",
                "emotion": "轻声",
                "timing_hint": "",
                "kind": "dialogue",
                "on_screen": True,
            }
        ],
        "sfx_cues": [{"name": "虫鸣", "start_frame": 0, "end_frame": dur, "note": ""}],
        "bgm_cues": [
            {
                "cue_id": "M-01",
                "name": "夜航",
                "mood": "安静、深邃",
                "start_frame": 0,
                "end_frame": dur,
                "intensity": "low",
                "note": "",
            }
        ],
    }
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": patch})
    assert r.status_code == 200, r.text
    cut = r.json()["cut"]
    assert cut["atmosphere"] == "夜晚 · 安静 · 微凉"
    assert cut["bgm_cues"][0]["mood"] == "安静、深邃"
    assert cut["sfx_cues"][0]["name"] == "虫鸣"

    # non-whitelisted field
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": {"panel_file": "x.png"}})
    assert r.status_code == 422 and "panel_file" in r.json()["detail"]
    # unknown cut
    r = client.patch("/api/projects/web-test/storyboard/cuts/C999", json={"patch": {"atmosphere": "x"}})
    assert r.status_code == 404
    # cue beyond the cut duration
    r = client.patch(
        f"/api/projects/web-test/storyboard/cuts/{cid}",
        json={"patch": {"sfx_cues": [{"name": "x", "start_frame": 0, "end_frame": dur + 5, "note": ""}]}},
    )
    assert r.status_code == 422
    # total duration must equal target (48f): shrinking one cut breaks the total
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": {"duration_frames": dur + 1}})
    assert r.status_code == 422 and "48" in r.json()["detail"]
    # empty patch
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": {}})
    assert r.status_code == 422

    # reject Gate A -> rework, but the cut list stays editable online
    r = _review(client, "web-test", "storyboard", "request_changes", notes="氛围再具体一点")
    assert r.status_code == 200, r.text
    sb2 = client.get("/api/projects/web-test/storyboard").json()
    assert sb2["editable"] is True
    assert _overview(client)["state"]["episode"]["gates"]["storyboard"] == "changes_requested"
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": {"atmosphere": "夜晚 · 静谧"}})
    assert r.status_code == 200

    # submitting puts the edited storyboard back to review without regenerating
    r = client.post("/api/projects/web-test/storyboard/submit")
    assert r.status_code == 200
    assert r.json() == {"stage": "done", "gate": "awaiting_review"}
    ov = _overview(client)
    assert ov["state"]["episode"]["gates"]["storyboard"] == "awaiting_review"
    assert ov["state"]["episode"]["stages"]["storyboard"] == "done"
    # idempotent while waiting for review
    assert client.post("/api/projects/web-test/storyboard/submit").status_code == 200
    # edit persisted
    assert client.get("/api/projects/web-test/storyboard").json()["storyboard"]["cuts"][0]["atmosphere"] == "夜晚 · 静谧"

    # approve Gate A -> lock the edit window
    assert _review(client, "web-test", "storyboard").status_code == 200
    ov = _overview(client)
    assert ov["storyboard_editable"] is False
    assert "Gate A" in ov["storyboard_edit_reason"]
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": {"atmosphere": "x"}})
    assert r.status_code == 409
    assert client.post("/api/projects/web-test/storyboard/submit").status_code == 409

    # reopen Gate A -> editable again (stage rework + gate changes_requested)
    r = _review(client, "web-test", "storyboard", "request_changes", reopen=True, notes="再改一次")
    assert r.status_code == 200, r.text
    sb3 = client.get("/api/projects/web-test/storyboard").json()
    assert sb3["editable"] is True
    r = client.patch(f"/api/projects/web-test/storyboard/cuts/{cid}", json={"patch": {"notes": "重新打开后修改"}})
    assert r.status_code == 200
    assert client.post("/api/projects/web-test/storyboard/submit").json()["gate"] == "awaiting_review"
    assert _review(client, "web-test", "storyboard").status_code == 200


# --------------------------------------------------------------------------- #
# Sources & documents
# --------------------------------------------------------------------------- #


def test_source_upload_and_documents(web):
    client, _ = web
    _make_project(client)

    r = client.post(
        "/api/projects/web-test/sources",
        files={"file": ("story.txt", "盛夏午后，少女回到旧车站。".encode("utf-8"), "text/plain")},
        data={"kind": "novel", "notes": "原作节选"},
    )
    assert r.status_code == 200, r.text
    entry = r.json()
    assert entry["source_id"] == "SRC-001"
    assert entry["filename"].startswith("sources/SRC-001__") and entry["filename"].endswith("story.txt")
    assert entry["kind"] == "novel"

    # no leftover temp dirs inside the project
    proj_dir = client.app.state.workspace.resolve_project("web-test").root
    assert not [p for p in proj_dir.iterdir() if p.name.startswith(".upload_")]

    payload = client.get("/api/projects/web-test/sources").json()
    assert len(payload["sources"]) == 1
    assert "旧车站" in payload["preview"]

    # auto-detect kind + empty file + bad kind
    r = client.post(
        "/api/projects/web-test/sources",
        files={"file": ("notes.md", b"# notes", "text/markdown")},
    )
    assert r.status_code == 200 and r.json()["source_id"] == "SRC-002"
    assert client.post("/api/projects/web-test/sources", files={"file": ("e.txt", b"", "text/plain")}).status_code == 422
    assert (
        client.post(
            "/api/projects/web-test/sources",
            files={"file": ("e.txt", b"x", "text/plain")},
            data={"kind": "video"},
        ).status_code
        == 422
    )

    # docs before generation -> 404
    assert client.get("/api/projects/web-test/docs/source_analysis").status_code == 404
    assert client.get("/api/projects/web-test/docs/whatever").status_code == 404
    assert client.get("/api/projects/web-test/storyboard").status_code == 404
    assert client.get("/api/projects/web-test/cuts").json()["cuts"] == []

    # generate through the first stages and inspect documents
    _run(client)
    doc = client.get("/api/projects/web-test/docs/source_analysis").json()
    assert doc["project_id"] == "web-test"
    assert client.get("/api/projects/web-test/docs/source_index").status_code == 200

    _review(client, "web-test", "source")
    _run(client)
    assert client.get("/api/projects/web-test/docs/story_bible").status_code == 200
    assert client.get("/api/projects/web-test/docs/series_plan").status_code == 200
    assert client.get("/api/projects/web-test/docs/screenplay").status_code == 200
    _review(client, "web-test", "script")
    _run(client)
    assert client.get("/api/projects/web-test/docs/storyboard").status_code == 200
    design = client.get("/api/projects/web-test/design").json()
    assert design["registry"] and design["art_bible"]
    assert len(design["characters"]) >= 1
    assert design["characters"][0]["palette"]


# --------------------------------------------------------------------------- #
# Cut workbench lifecycle
# --------------------------------------------------------------------------- #


def test_cut_lifecycle_production_context_and_reopen(web):
    client, _ = web
    _make_project(client)

    # production metadata before cuts exist -> 404
    r = client.patch("/api/projects/web-test/cuts/C001/production", json={"assignee": "x"})
    assert r.status_code == 404

    # advance to storyboard + design approval
    _run(client)
    _review(client, "web-test", "source")
    _run(client)
    _review(client, "web-test", "script")
    _run(client)
    # fill atmosphere / dialogue / SE / BGM online before locking Gate A —
    # these must flow into the timesheet and the per-frame context.
    sb = client.get("/api/projects/web-test/storyboard").json()
    assert sb["editable"] is True
    for c in sb["storyboard"]["cuts"]:
        d = c["duration_frames"]
        r = client.patch(
            f"/api/projects/web-test/storyboard/cuts/{c['cut_id']}",
            json={
                "patch": {
                    "atmosphere": "夏日午后 · 安静 · 怀旧",
                    "dialogue": [
                        {
                            "character_id": "CH-001",
                            "line": "……还在啊。",
                            "emotion": "轻声、怀念",
                            "timing_hint": "",
                            "kind": "dialogue",
                            "on_screen": True,
                        }
                    ],
                    "sfx_cues": [{"name": "蝉鸣", "start_frame": 0, "end_frame": d, "note": ""}],
                    "bgm_cues": [
                        {
                            "cue_id": "M-01",
                            "name": "旧站台的夏天",
                            "mood": "安静、怀旧、轻柔",
                            "start_frame": 0,
                            "end_frame": d,
                            "intensity": "low",
                            "note": "",
                        }
                    ],
                }
            },
        )
        assert r.status_code == 200, r.text
    _review(client, "web-test", "storyboard")
    _review(client, "web-test", "design")
    ov = _overview(client)
    assert ov["state"]["episode"]["cuts_instantiated"] is False  # instantiated on next run

    j = _run(client)
    assert any(a.get("stage") == "layout" for a in j["result"]["stage_actions"])
    cl = client.get("/api/projects/web-test/cuts").json()
    assert cl["instantiated"] is True
    cut_ids = [c["cut"]["cut_id"] for c in cl["cuts"]]
    cid = cut_ids[0]
    c0 = cl["cuts"][0]
    assert c0["state"]["gates"]["layout"] == "awaiting_review"
    assert c0["state"]["stages"]["layout"] == "done"
    assert c0["thumb"].endswith("layout_v1.png")

    detail = client.get(f"/api/projects/web-test/cuts/{cid}").json()
    assert detail["cut"]["cut_id"] == cid
    assert detail["artifacts"]["layout"]["artifact"]["files"]
    assert detail["artifacts"]["layout"]["qa"]["passed"] is True
    assert detail["artifacts"]["genga"]["timesheet"] is None
    assert detail["reviews"] == []

    # frame context is unavailable until the timesheet exists
    assert client.get(f"/api/projects/web-test/cuts/{cid}/context?frame=0").status_code == 404
    assert client.get("/api/projects/web-test/cuts/C999").status_code == 404

    # production metadata
    r = client.patch(
        f"/api/projects/web-test/cuts/{cid}/production",
        json={"assignee": "原画 小林", "due_date": "2026-12-30", "production_notes": "注意风向"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["assignee"] == "原画 小林"
    assert r.json()["production_notes"] == "注意风向"
    assert (
        client.patch(f"/api/projects/web-test/cuts/{cid}/production", json={"foo": "bar"}).status_code == 422
    )
    assert (
        client.patch(f"/api/projects/web-test/cuts/{cid}/production", json={"assignee": "x" * 81}).status_code == 422
    )
    # stored in state.json and survives a reload
    ov = _overview(client)
    assert ov["state"]["episode"]["cuts"][cid]["assignee"] == "原画 小林"
    assert ov["state"]["episode"]["cuts"][cid]["due_date"] == "2026-12-30"

    # cut gate validation
    assert _review(client, "web-test", "layout", cut_id=None).status_code == 422
    assert _review(client, "web-test", "layout", cut_id=cid).status_code == 200

    # approve Gate C for all cuts, then run -> genga + background
    for other in cut_ids:
        if other != cid:
            assert _review(client, "web-test", "layout", cut_id=other).status_code == 200
    j = _run(client)
    stages_run = {(a.get("cut_id"), a.get("stage")) for a in j["result"]["stage_actions"]}
    assert (cid, "genga") in stages_run and (cid, "background") in stages_run

    detail = client.get(f"/api/projects/web-test/cuts/{cid}").json()
    ts = detail["artifacts"]["genga"]["timesheet"]
    assert ts["cut_id"] == cid and ts["duration_frames"] == detail["cut"]["duration_frames"]
    assert ts["sfx_cues"] and ts["sfx_cues"][0]["name"] == "蝉鸣"  # copied from the cut spec
    assert ts["bgm_cues"] and ts["bgm_cues"][0]["cue_id"] == "M-01"
    assert ts["dialogue"] and ts["dialogue"][0]["line"] == "……还在啊。"
    assert detail["artifacts"]["genga"]["qa"]["passed"] is True
    assert detail["state"]["gates"]["genga"] == "awaiting_review"

    # frame context: everything active at one frame
    dur = detail["cut"]["duration_frames"]
    frame = dur // 2
    ctx = client.get(f"/api/projects/web-test/cuts/{cid}/context?frame={frame}").json()
    assert ctx["frame"] == frame
    assert ctx["drawing_ref"]
    assert ctx["cut_id"] == cid and ctx["fps"] == 24 and ctx["duration_frames"] == dur
    assert ctx["sfx"] and ctx["sfx"][0]["start_frame"] <= frame < ctx["sfx"][0]["end_frame"]
    assert ctx["bgm"] and ctx["bgm"][0]["mood"]
    assert ctx["atmosphere"] == detail["cut"]["atmosphere"] != ""
    assert "zoom" in ctx["camera"]
    assert client.get(f"/api/projects/web-test/cuts/{cid}/context?frame={dur}").status_code == 422
    assert client.get(f"/api/projects/web-test/cuts/{cid}/context?frame=-1").status_code == 422
    # unknown cut ids (incl. path-traversal attempts) are rejected before touching any file
    assert client.get("/api/projects/web-test/cuts/C999/context?frame=0").status_code == 404
    ws = client.app.state.workspace
    for bad in ("../layout", "../../project", "..", "C999", ""):
        with pytest.raises(WebError) as exc:
            ws.frame_context("web-test", bad, 0)
        assert exc.value.status == 404

    # approve Gate D for all cuts -> run -> douga, finish, composite -> Gate E
    for c in cut_ids:
        assert _review(client, "web-test", "genga", cut_id=c).status_code == 200
    _run(client)
    detail = client.get(f"/api/projects/web-test/cuts/{cid}").json()
    assert detail["state"]["gates"]["cut"] == "awaiting_review"
    comp = detail["artifacts"]["composite"]
    assert comp["artifact"]["output_video"].endswith(".mp4")
    assert comp["frames_dir"] and comp["qa"]["passed"] is True
    assert detail["artifacts"]["finish"]["artifact"]["drawings"][0]["palette_checked"] is True

    # render the correct per-frame drawing at a composite frame
    fdir = comp["frames_dir"]
    assert client.get(f"/api/projects/web-test/file?path={fdir}/f0000.png").status_code == 200
    assert client.get(f"/api/projects/web-test/file?path={comp['output_video']}").status_code == 200

    # Gate E request_changes targeting "finish": finish + composite go back to rework
    for c in cut_ids:
        if c != cid:
            assert _review(client, "web-test", "cut", cut_id=c).status_code == 200
    r = _review(client, "web-test", "cut", cut_id=cid, decision="request_changes", target_stage="finish", notes="上色偏冷")
    assert r.status_code == 200, r.text
    st = _overview(client)["state"]["episode"]["cuts"][cid]
    assert st["gates"]["cut"] == "changes_requested"
    assert st["stages"]["finish"] == "rework" and st["stages"]["composite"] == "pending"
    assert st["reworks"]["cut"] == 1
    # bad target stage -> 409 from the state machine rules
    r_bad = _review(client, "web-test", "cut", cut_id=cid, decision="request_changes", target_stage="draw")
    assert r_bad.status_code == 409
    r_bad2 = _review(client, "web-test", "genga", cut_id=cid, decision="request_changes", target_stage="finish")
    assert r_bad2.status_code in (409, 404)

    # rerun: finish + composite re-run, back to Gate E review -> approve
    j = _run(client)
    rerun = {(a.get("cut_id"), a.get("stage")) for a in j["result"]["stage_actions"]}
    assert (cid, "finish") in rerun and (cid, "composite") in rerun
    assert _overview(client)["state"]["episode"]["cuts"][cid]["gates"]["cut"] == "awaiting_review"
    assert _review(client, "web-test", "cut", cut_id=cid).status_code == 200
    cut_state = _overview(client)["state"]["episode"]["cuts"][cid]
    assert cut_state["approved"] is True and cut_state["locked"] is False
    # reopening an approved but unlocked cut gate works
    r = _review(client, "web-test", "cut", cut_id=cid, decision="request_changes", reopen=True)
    assert r.status_code == 200, r.text
    assert _overview(client)["state"]["episode"]["cuts"][cid]["gates"]["cut"] == "changes_requested"
    _run(client)
    assert _review(client, "web-test", "cut", cut_id=cid).status_code == 200

    # all cuts approved -> run -> assembly -> Gate F
    j = _run(client)
    assert any(a.get("stage") == "assembly" for a in j["result"]["stage_actions"])
    ov = _overview(client)
    assert ov["complete"] is False
    assert [p["gate"] for p in ov["pending"]] == ["final"]

    # rejecting a cut while Gate F is waiting invalidates the stale assembly and final review
    r = _review(client, "web-test", "cut", cut_id=cid, decision="request_changes", reopen=True, notes="成片再补一点")
    assert r.status_code == 200, r.text
    ov = _overview(client)
    assert ov["state"]["episode"]["gates"]["final"] == "none"
    assert ov["state"]["episode"]["stages"]["assembly"] == "rework"
    assert all(p["gate"] != "final" for p in ov["pending"])
    assert _review(client, "web-test", "final").status_code == 409
    # fix the cut -> re-run -> assembly re-runs -> Gate F again -> approve -> complete & locked
    _run(client)
    assert _overview(client)["state"]["episode"]["cuts"][cid]["gates"]["cut"] == "awaiting_review"
    assert _overview(client)["state"]["episode"]["stages"]["assembly"] == "rework"
    assert _review(client, "web-test", "cut", cut_id=cid).status_code == 200
    j = _run(client)
    assert any(a.get("stage") == "assembly" for a in j["result"]["stage_actions"])
    assert [p["gate"] for p in _overview(client)["pending"]] == ["final"]
    assert _review(client, "web-test", "final", notes="OK").status_code == 200
    ov = _overview(client)
    assert ov["complete"] is True
    assert all(c["locked"] for c in ov["state"]["episode"]["cuts"].values())
    assert ov["next"] == "已完成"

    # locked cut gates cannot be reopened until Gate F is reopened
    r = _review(client, "web-test", "cut", cut_id=cid, decision="request_changes", reopen=True)
    assert r.status_code == 409
    r = _review(client, "web-test", "final", decision="request_changes", reopen=True, notes="补一个镜头")
    assert r.status_code == 200, r.text
    ov = _overview(client)
    assert ov["complete"] is False
    # reopening the final gate sends assembly back to rework and clears the gate (re-earned on next run)
    assert ov["state"]["episode"]["gates"]["final"] == "none"
    assert ov["state"]["episode"]["stages"]["assembly"] == "rework"
    assert ov["pending"] == []
    assert not any(c["locked"] for c in ov["state"]["episode"]["cuts"].values())
    # now the cut gate can be reopened
    assert _review(client, "web-test", "cut", cut_id=cid, decision="request_changes", reopen=True).status_code == 200

    # logs & reports
    reviews = client.get("/api/projects/web-test/reviews").json()["reviews"]
    assert len(reviews) >= 10
    assert any(r["decision"] == "request_changes" for r in reviews)
    assert client.get("/api/projects/web-test/ledger").json()["entries"]
    assert client.get("/api/projects/web-test/runs").json()["runs"]
    rep = client.get("/api/projects/web-test/report").json()
    assert rep["episode"]["cuts_total"] == len(cut_ids)
    assert rep["ledger"]["entries"] > 0
    # episode gates require awaiting state; cut gates unknown id -> 404
    assert _review(client, "web-test", "cut", cut_id="C999").status_code == 404
    assert _review(client, "web-test", "bogus").status_code == 422
    assert _review(client, "web-test", "layout", cut_id=cid, decision="maybe").status_code == 422


def test_validate_endpoint_reports_consistent_project(web):
    client, _ = web
    _make_project(client)
    v = client.get("/api/projects/web-test/validate").json()
    assert v["ok"] is True
    assert v["failed"] == 0
    assert isinstance(v["results"], list) and len(v["results"]) > 5
    # corrupt a file -> validation surfaces the failure
    proj = client.app.state.workspace.resolve_project("web-test")
    (proj.root / "project.yaml").write_text("title: [broken", encoding="utf-8")
    v2 = client.get("/api/projects/web-test/validate").json()
    assert v2["ok"] is False and v2["failed"] >= 1
    bad = client.get("/api/projects/web-test")
    assert bad.status_code == 422
    assert "project.yaml" in bad.json()["detail"]
    # the project is still listed (with its error surfaced) instead of crashing the list endpoint
    lst = client.get("/api/projects").json()["projects"]
    assert lst[0]["id"] == "web-test" and lst[0]["error"]
    # restore -> healthy again
    (proj.root / "project.yaml").write_text(
        "schema_version: 0.1.0\nproject_id: web-test\ntitle: Web 测试\nkind: original\n"
        "format:\n  fps: 24\n  width: 192\n  height: 108\n  target_runtime_sec: 2\n  animation_tier: limited\n",
        encoding="utf-8",
    )
    assert client.get("/api/projects/web-test").status_code == 200
    assert client.get("/api/projects/web-test/validate").json()["ok"] is True


# --------------------------------------------------------------------------- #
# Files, traversal & SPA fallback
# --------------------------------------------------------------------------- #


def test_file_endpoint_and_traversal(web, tmp_path):
    client, ws = web
    _make_project(client)
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret", encoding="utf-8")

    r = client.get("/api/projects/web-test/file?path=project.yaml")
    assert r.status_code == 200
    assert "project_id: web-test" in r.text or "web-test" in r.text

    # traversal / absolute / missing
    for bad in ("../../secret.txt", "..\\..\\secret.txt", "project.yaml/../../secret.txt", str(secret)):
        r = client.get("/api/projects/web-test/file", params={"path": bad})
        assert r.status_code in (400, 403, 404), (bad, r.status_code)
        assert "top secret" not in r.text
    assert client.get("/api/projects/web-test/file", params={"path": "nope.png"}).status_code == 404
    assert client.get("/api/projects/web-test/file", params={"path": ""}).status_code in (400, 404, 422)

    # unknown api paths are JSON 404, never the SPA index
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")

    # SPA root: serves built index when present, otherwise a helpful JSON hint
    r = client.get("/")
    assert r.status_code == 200
    if "text/html" in r.headers.get("content-type", ""):
        assert "FRAMEWISE" in r.text
    else:
        assert "npm run build" in r.text


def test_project_id_and_file_guards_directly(web, tmp_path):
    client, ws = web
    _make_project(client)
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret", encoding="utf-8")
    with pytest.raises(Exception) as exc:
        ws.file_path("web-test", "../" + secret.name)
    assert getattr(exc.value, "status", None) == 403
    with pytest.raises(Exception):
        ws.resolve_project("../etc")
    with pytest.raises(Exception):
        ws._path_for("no-such-project")
