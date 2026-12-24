"""AI assistant ("对话端口") tests: chat storage, proposals, edits, image touch-ups, web search."""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from sakuga import editing
from sakuga.web.app import create_app
from sakuga.web.service import WebError


@pytest.fixture
def web(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    app = create_app(project_roots=[root / "examples"], projects_root=root / "projects")
    client = TestClient(app)
    return client, app.state.workspace


def _make(client, pid="ai-test", runtime=2):
    r = client.post(
        "/api/projects",
        json={
            "title": "助手测试",
            "project_id": pid,
            "logline": "少女在夏夜的车站等一班车。",
            "target_runtime_sec": runtime,
            "fps": 24,
            "width": 192,
            "height": 108,
            "tier": "limited",
        },
    )
    assert r.status_code == 200, r.text


def _run(client, pid="ai-test"):
    r = client.post(
        f"/api/projects/{pid}/run",
        json={"provider": "mock", "auto_approve": False, "reviewer": "tester"},
    )
    assert r.status_code == 200, r.text
    jid = r.json()["id"]
    for _ in range(800):
        j = client.get(f"/api/jobs/{jid}").json()
        if j["status"] in ("done", "error"):
            assert j["status"] == "done", j
            return j
        time.sleep(0.05)
    raise AssertionError("job timed out")


def _review(client, pid, gate, decision="approve", cut_id=None, **kw):
    body = {"gate": gate, "decision": decision, "reviewer": "tester", "role": "导演"}
    if cut_id is not None:
        body["cut_id"] = cut_id
    body.update(kw)
    r = client.post(f"/api/projects/{pid}/reviews", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _chat(client, pid, message, context=None, provider="mock"):
    r = client.post(
        f"/api/projects/{pid}/chat",
        json={"message": message, "provider": provider, "context": context or {}},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    return data, data["messages"][-1]


def _to_storyboard(client, pid="ai-test"):
    _make(client, pid)
    _run(client, pid)
    _review(client, pid, "source")
    _run(client, pid)
    _review(client, pid, "script")
    _run(client, pid)  # storyboard + design generated → Gates A & B awaiting


def _to_genga(client, pid="ai-test", cut_id="C001"):
    _to_storyboard(client, pid)
    _review(client, pid, "storyboard")
    _review(client, pid, "design")
    _run(client, pid)  # instantiate + layout → Gate C awaiting
    _review(client, pid, "layout", cut_id=cut_id)
    _run(client, pid)  # genga + background → Gate D awaiting


def _to_gate_e(client, pid="ai-test", cut_id="C001"):
    _to_genga(client, pid, cut_id)
    _review(client, pid, "genga", cut_id=cut_id)
    _run(client, pid)  # douga, finish, composite → Gate E awaiting


def _cut(client, pid, cut_id="C001"):
    return client.get(f"/api/projects/{pid}/cuts/{cut_id}").json()


# --------------------------------------------------------------------------- #
# Chat basics, proposals & edits
# --------------------------------------------------------------------------- #


def test_chat_help_persistence_and_validation(web):
    client, _ = web
    _make(client)
    assert client.get("/api/projects/ai-test/chat").json() == {"messages": [], "proposals": [], "updated_at": ""}

    data, msg = _chat(client, "ai-test", "你能做什么？")
    assert msg["role"] == "assistant"
    assert "修图" in msg["text"] and "上网搜索" in msg["text"]
    assert msg["suggestions"]
    assert len(data["messages"]) == 2

    got = client.get("/api/projects/ai-test/chat").json()
    assert [m["role"] for m in got["messages"]] == ["user", "assistant"]

    # validation
    assert client.post("/api/projects/ai-test/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/projects/ai-test/chat", json={"message": "x" * 3000}).status_code == 422
    assert client.post("/api/projects/ai-test/chat", json={"message": "hi", "provider": "nope"}).status_code == 422
    assert client.get("/api/projects/missing/chat").status_code == 404

    # unknown proposal id
    assert client.post("/api/projects/ai-test/chat/proposals/P9999/apply").status_code == 404
    assert client.post("/api/projects/ai-test/chat/proposals/P9999/dismiss").status_code == 404

    # clear
    assert client.post("/api/projects/ai-test/chat/clear").json()["messages"] == []


def test_storyboard_patch_proposal_apply_dismiss_and_stale(web):
    client, ws = web
    _to_storyboard(client)
    pid = "ai-test"

    # before a storyboard exists, the assistant explains instead of proposing
    _make(client, "ai-empty")
    data, msg = _chat(client, "ai-empty", "把 C001 的氛围改成 夏日午后", {"step": "source"})
    assert msg["events"] == [] and "分镜" in msg["text"]

    data, msg = _chat(client, pid, "把 C001 的氛围改成 夜晚 · 安静 · 微凉", {"step": "storyboard", "cut_id": "C001"})
    ev = msg["events"][0]
    assert ev["type"] == "proposal"
    prop = data["proposals"][-1]
    assert prop["id"] == "P0001" and prop["status"] == "pending"
    assert prop["kind"] == "storyboard_cut"
    assert prop["payload"] == {"cut_id": "C001", "patch": {"atmosphere": "夜晚 · 安静 · 微凉"}}
    assert prop["diff"] == [
        {"field": "atmosphere", "before": "（mock）待补全", "after": "夜晚 · 安静 · 微凉"}
    ]
    # not written until applied
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert sb["cuts"][0]["atmosphere"] == "（mock）待补全"

    # apply
    r = client.post(f"/api/projects/{pid}/chat/proposals/{prop['id']}/apply")
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["result"]["cut"]["atmosphere"] == "夜晚 · 安静 · 微凉"
    assert res["chat"]["proposals"][-1]["status"] == "applied"
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert sb["cuts"][0]["atmosphere"] == "夜晚 · 安静 · 微凉"
    # idempotency guards
    assert client.post(f"/api/projects/{pid}/chat/proposals/{prop['id']}/apply").status_code == 409
    assert client.post(f"/api/projects/{pid}/chat/proposals/{prop['id']}/dismiss").status_code == 409

    # dismiss a fresh proposal
    data, msg = _chat(client, pid, "把 C001 的台词改成「……还在啊。」", {"step": "storyboard", "cut_id": "C001"})
    prop2 = data["proposals"][-1]
    assert prop2["status"] == "pending"
    dlg = prop2["payload"]["patch"]["dialogue"]
    assert dlg and dlg[0]["line"] == "……还在啊。"
    r = client.post(f"/api/projects/{pid}/chat/proposals/{prop2['id']}/dismiss")
    assert r.status_code == 200
    assert r.json()["chat"]["proposals"][-1]["status"] == "dismissed"
    assert client.post(f"/api/projects/{pid}/chat/proposals/{prop2['id']}/apply").status_code == 409

    # stale proposal: content changes between proposal creation and apply
    data, msg = _chat(client, pid, "把 C001 的氛围改成 清晨 · 薄雾", {"step": "storyboard", "cut_id": "C001"})
    stale = data["proposals"][-1]
    r = client.patch(f"/api/projects/{pid}/storyboard/cuts/C001", json={"patch": {"notes": "手工改动"}})
    assert r.status_code == 200
    r = client.post(f"/api/projects/{pid}/chat/proposals/{stale['id']}/apply")
    assert r.status_code == 409 and "改动" in r.json()["detail"]
    # still pending → can be dismissed
    assert client.post(f"/api/projects/{pid}/chat/proposals/{stale['id']}/dismiss").status_code == 200

    # invalid duration (total frames must stay 48) → error event with friendly message
    data, msg = _chat(client, pid, "把 C001 的时长改成 30 帧", {"step": "storyboard"})
    ev = msg["events"][0]
    assert ev["type"] == "error"
    assert "48" in ev["detail"] and "目标" in ev["detail"]

    # single-cut project: a message without a cut id defaults to that only cut
    data, msg = _chat(client, pid, "把氛围改成 黄昏", {"step": "storyboard"})
    prop3 = data["proposals"][-1]
    assert msg["events"][0]["type"] == "proposal"
    assert prop3["status"] == "pending" and prop3["payload"] == {"cut_id": "C001", "patch": {"atmosphere": "黄昏"}}
    assert client.post(f"/api/projects/{pid}/chat/proposals/{prop3['id']}/dismiss").status_code == 200
    # a bare "改一下" without a value/verb target never triggers an image retouch
    data, msg = _chat(client, pid, "把 C001 的氛围改一下", {"step": "storyboard", "cut_id": "C001", "stage": "genga"})
    assert msg["events"] == []

    # invalid dialogue timing range is rejected at proposal time
    r = client.patch(
        f"/api/projects/{pid}/storyboard/cuts/C001",
        json={
            "patch": {
                "dialogue": [
                    {
                        "character_id": "CH-001",
                        "line": "hi",
                        "timing_hint": "9.0s–12.0s",
                        "kind": "dialogue",
                        "on_screen": True,
                    }
                ]
            }
        },
    )
    # 2s project: an explicit range beyond 2s must not be accepted
    assert r.status_code == 422
    _ = ws


def test_design_proposals_patch_character_and_art_bible(web):
    client, ws = web
    _to_storyboard(client)
    pid = "ai-test"
    design = client.get(f"/api/projects/{pid}/design").json()
    assert design["editable"] is True
    ch = design["characters"][0]
    cid, name = ch["character_id"], ch["name"]

    # character patch proposal
    data, msg = _chat(client, pid, f"把{name}的服装改成黄色雨衣", {"step": "design"})
    ev = msg["events"][0]
    assert ev["type"] == "proposal", msg
    prop = data["proposals"][-1]
    assert prop["kind"] == "character_sheet" and prop["payload"]["character_id"] == cid
    patched = prop["payload"]["patch"]
    assert any("黄色雨衣" in f for f in patched["features"])
    assert "黄色雨衣" in patched["prompt_positive"]
    fields = {d["field"] for d in prop["diff"]}
    assert {"features", "prompt_positive"} <= fields

    r = client.post(f"/api/projects/{pid}/chat/proposals/{prop['id']}/apply")
    assert r.status_code == 200, r.text
    assert r.json()["result"]["sheet"]["features"] == patched["features"]
    design2 = client.get(f"/api/projects/{pid}/design").json()
    assert design2["characters"][0]["features"] == patched["features"]
    # registry prompt stays in sync
    reg = design2["registry"]
    asset = next(a for a in reg["assets"] if a["asset_id"] == cid)
    assert asset["versions"][-1]["prompt"] == patched["prompt_positive"]

    # art bible patch via natural language ("色调") — partial style_guide merge keeps other keys
    before_sg = design2["art_bible"]["style_guide"]
    data, msg = _chat(client, pid, "把美术色调改成暖黄", {"step": "design"})
    prop2 = data["proposals"][-1]
    assert prop2["kind"] == "art_bible"
    assert prop2["payload"]["patch"]["style_guide"]["color_mood"] == "暖黄"
    assert prop2["payload"]["patch"]["style_guide"]["art_style"] == before_sg["art_style"]
    r = client.post(f"/api/projects/{pid}/chat/proposals/{prop2['id']}/apply")
    assert r.status_code == 200, r.text
    ab = client.get(f"/api/projects/{pid}/design").json()["art_bible"]
    assert ab["style_guide"]["color_mood"] == "暖黄"
    assert ab["style_guide"]["art_style"] == before_sg["art_style"]

    # partial style_guide patch through the editing primitive directly
    r = client.patch(f"/api/projects/{pid}/design/art", json={"patch": {"style_guide": {"shading": "硬边阴影"}}})
    assert r.status_code == 200 and r.json()["art_bible"]["style_guide"]["art_style"] == before_sg["art_style"]

    # invalid character id / non-editable field
    r = client.patch(f"/api/projects/{pid}/design/characters/..%2F..%2Fetc", json={"patch": {"features": ["x"]}})
    assert r.status_code in (400, 404, 405, 422)
    r = client.patch(f"/api/projects/{pid}/design/characters/{cid}", json={"patch": {"turnaround": []}})
    assert r.status_code == 422 and "不可修改" in r.json()["detail"]

    # create a proposal, then close the edit window (approve Gate B) → apply fails 409
    data, msg = _chat(client, pid, "把美术风格改成水彩质感", {"step": "design"})
    pending = data["proposals"][-1]
    _review(client, pid, "design")
    r = client.post(f"/api/projects/{pid}/chat/proposals/{pending['id']}/apply")
    assert r.status_code == 409
    # …and the assistant explains why instead of proposing
    data, msg = _chat(client, pid, "把美术风格改成水彩质感", {"step": "design"})
    ev = msg["events"][0]
    assert ev["type"] == "error" and "Gate B" in ev["detail"]
    assert client.get(f"/api/projects/{pid}/design").json()["editable"] is False

    # direct primitive / workspace reject traversal-style ids
    proj = ws.resolve_project(pid)
    with pytest.raises(editing.EditingError) as exc:
        editing._character_sheet_path(proj, "../../etc")
    assert exc.value.status == 422
    with pytest.raises(editing.EditingError) as exc2:
        editing.plan_character_patch(proj, proj.load_state(), "../../etc", {"features": ["x"]})
    assert exc2.value.status in (409, 422)
    with pytest.raises(WebError) as exc3:
        ws.update_design_character(pid, "../x", {"features": ["x"]})
    assert exc3.value.status == 422
    with pytest.raises(WebError) as exc4:
        ws.update_design_character(pid, "CH/../x", {"features": ["x"]})
    assert exc4.value.status == 422


# --------------------------------------------------------------------------- #
# Image touch-ups
# --------------------------------------------------------------------------- #


def test_genga_retouch_keeps_other_drawings_and_resubmits(web):
    client, _ = web
    pid = "ai-test"
    _to_genga(client, pid)
    d0 = _cut(client, pid)
    genga0 = d0["artifacts"]["genga"]["artifact"]
    g1 = next(d for d in genga0["drawings"] if d["drawing_ref"] == "G1")
    g2 = next(d for d in genga0["drawings"] if d["drawing_ref"] == "G2")

    data, msg = _chat(
        client, pid, "把 G1 的右手抬高一点", {"step": "cuts", "cut_id": "C001", "stage": "genga", "drawing_ref": "G2"}
    )
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["ok"] is True, msg
    assert ev["target"] == "genga" and ev["drawing_ref"] == "G1"
    assert ev["before_file"] == g1["file"]
    assert ev["after_file"].endswith("v1_G1_ai1.png")
    assert ev["qa_passed"] is True
    assert client.get(f"/api/projects/{pid}/file?path={ev['after_file']}").status_code == 200

    d1 = _cut(client, pid)
    genga1 = d1["artifacts"]["genga"]["artifact"]
    g1b = next(d for d in genga1["drawings"] if d["drawing_ref"] == "G1")
    g2b = next(d for d in genga1["drawings"] if d["drawing_ref"] == "G2")
    assert g1b["file"] == ev["after_file"]
    assert "AI 修图" in g1b["notes"]
    assert g2b["file"] == g2["file"]  # untouched
    # the original drawing file is kept on disk (before/after comparison)
    assert client.get(f"/api/projects/{pid}/file?path={g1['file']}").status_code == 200
    # state: still waiting at Gate D, nothing approved
    assert d1["state"]["gates"]["genga"] == "awaiting_review"
    assert client.get(f"/api/projects/{pid}/validate").json()["ok"] is True

    # second retouch of the same drawing creates ai2 and replaces the AI checks (no duplicate prefix)
    data, msg = _chat(client, pid, "把 G1 的右手再抬高一点")
    ev2 = msg["events"][0]
    assert ev2["after_file"].endswith("v1_G1_ai2.png")
    qa = _cut(client, pid)["artifacts"]["genga"]["qa"]
    prefixed = [c for c in qa["checks"] if str(c.get("detail", "")).startswith("[AI 修图 G1]")]
    assert len(prefixed) == 3  # replaces, does not append forever

    # unknown drawing / missing target → error event, chat still 200
    data, msg = _chat(client, pid, "把 G9 改一下", {"step": "cuts", "cut_id": "C001", "stage": "genga"})
    assert msg["events"][0]["type"] == "error" and "G9" in msg["events"][0]["detail"]

    # reject Gate D, then retouch: the gate goes back to awaiting_review and the stage to done,
    # and approving + running does NOT regenerate the genga (so the AI fix survives)
    _review(client, pid, "genga", cut_id="C001", decision="request_changes", notes="右手太低")
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["genga"] == "changes_requested" and st["stages"]["genga"] == "rework"
    data, msg = _chat(client, pid, "把 G1 的右手抬高一点", {"step": "cuts", "cut_id": "C001", "stage": "genga"})
    assert msg["events"][0]["type"] == "image"
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["genga"] == "awaiting_review" and st["stages"]["genga"] == "done"
    fixed_file = msg["events"][0]["after_file"]
    assert _cut(client, pid)["artifacts"]["genga"]["artifact"]["drawings"][0]["file"] == fixed_file
    _review(client, pid, "genga", cut_id="C001")
    j = _run(client, pid)
    assert any(a.get("stage") == "composite" for a in j["result"]["stage_actions"])
    # genga.json version is still 1 → the engine went straight to douga/finish/composite
    assert _cut(client, pid)["artifacts"]["genga"]["artifact"]["version"] == 1
    assert _cut(client, pid)["artifacts"]["genga"]["artifact"]["drawings"][0]["file"] == fixed_file

    # Gate D approved now → retouching genga must be refused with a clear message
    data, msg = _chat(client, pid, "把 G1 再改一下", {"step": "cuts", "cut_id": "C001", "stage": "genga"})
    ev = msg["events"][0]
    assert ev["type"] == "error" and "Gate D" in ev["detail"]


def test_layout_background_finish_retouch_and_rerender(web):
    client, _ = web
    pid = "ai-test"
    _to_storyboard(client, pid)
    _review(client, pid, "storyboard")
    _review(client, pid, "design")
    _run(client, pid)  # instantiate + layout v1 → Gate C awaiting

    # layout retouch: new version, same gate awaiting
    data, msg = _chat(
        client, pid, "把这张 Layout 改成：人物站到画面右边", {"step": "cuts", "cut_id": "C001", "stage": "layout"}
    )
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "layout" and ev["version"] == 2
    assert ev["after_file"].endswith("layout_v2.png")
    d = _cut(client, pid)
    assert d["artifacts"]["layout"]["artifact"]["version"] == 2
    assert d["artifacts"]["layout"]["artifact"]["files"] == [ev["after_file"]]
    assert d["state"]["gates"]["layout"] == "awaiting_review"

    # Gate C rejected → AI fixes layout → gate back to awaiting & stage done → approve + run: no layout v3
    _review(client, pid, "layout", cut_id="C001", decision="request_changes", notes="人物太靠左")
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["layout"] == "changes_requested" and st["stages"]["layout"] == "rework"
    data, msg = _chat(client, pid, "把这张 Layout 改成：人物靠右", {"step": "cuts", "cut_id": "C001"})
    assert msg["events"][0]["type"] == "image" and msg["events"][0]["version"] == 3
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["layout"] == "awaiting_review" and st["stages"]["layout"] == "done"
    _review(client, pid, "layout", cut_id="C001")
    j = _run(client, pid)
    assert {a.get("stage") for a in j["result"]["stage_actions"]} >= {"genga", "background"}
    assert _cut(client, pid)["artifacts"]["layout"]["artifact"]["version"] == 3

    # approve Gate D → run → composite exists, Gate E awaiting
    _review(client, pid, "genga", cut_id="C001")
    _run(client, pid)
    d = _cut(client, pid)
    assert d["state"]["gates"]["cut"] == "awaiting_review"
    comp_v1 = d["artifacts"]["composite"]["artifact"]["version"]

    # retouching genga while Gate D is approved but Gate E is pending → refused (Gate D is closed)
    data, msg = _chat(client, pid, "把 G1 改一下", {"step": "cuts", "cut_id": "C001", "stage": "genga"})
    assert msg["events"][0]["type"] == "error" and "Gate D" in msg["events"][0]["detail"]

    # background retouch: background v2 + composite automatically re-rendered
    data, msg = _chat(client, pid, "把背景改成黄昏，暖一点", {"step": "cuts", "cut_id": "C001", "stage": "composite"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "background" and ev["version"] == 2 and ev["rerendered"] is True
    d = _cut(client, pid)
    assert d["artifacts"]["background"]["artifact"]["version"] == 2
    comp = d["artifacts"]["composite"]["artifact"]
    assert comp["background_version"] == 2
    assert comp["version"] == comp_v1 + 1
    assert d["state"]["gates"]["cut"] == "awaiting_review"

    # finish retouch (single drawing): ai file + composite re-rendered again
    data, msg = _chat(client, pid, "把人物颜色调暖一点", {"step": "cuts", "cut_id": "C001", "stage": "composite"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "finish" and ev["rerendered"] is True
    assert ev["after_file"].endswith("_ai1_color.png")
    d = _cut(client, pid)
    fin = d["artifacts"]["finish"]["artifact"]
    assert fin["drawings"][0]["files"][0]["file"] == ev["after_file"]
    assert d["artifacts"]["composite"]["artifact"]["version"] == comp_v1 + 2
    assert client.get(f"/api/projects/{pid}/validate").json()["ok"] is True

    # "重新合成成片" → composite re-rendered without touching artifacts
    data, msg = _chat(client, pid, "重新合成成片")
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "composite" and ev["version"] == comp_v1 + 3

    # Gate E requested changes targeting finish → retouch finish → gate returns to awaiting and stage done
    _review(client, pid, "cut", cut_id="C001", decision="request_changes", target_stage="finish", notes="上色偏冷")
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["cut"] == "changes_requested" and st["stages"]["finish"] == "rework"
    # while the target is finish, composite-only rerender is refused
    data, msg = _chat(client, pid, "重新合成成片")
    assert msg["events"][0]["type"] == "error"
    data, msg = _chat(client, pid, "把人物颜色调暖一点", {"step": "cuts", "cut_id": "C001", "stage": "finish"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "finish" and ev["rerendered"] is True
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["cut"] == "awaiting_review" and st["stages"]["finish"] == "done" and st["stages"]["composite"] == "done"

    # Gate E requested changes targeting background → finish retouch is refused (wrong target)
    _review(client, pid, "cut", cut_id="C001", decision="request_changes", target_stage="background", notes="背景太暗")
    data, msg = _chat(client, pid, "把人物颜色调暖一点")
    assert msg["events"][0]["type"] == "error"
    data, msg = _chat(client, pid, "把背景改成黄昏")
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "background" and ev["rerendered"] is True
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["cut"] == "awaiting_review" and st["stages"]["background"] == "done" and st["stages"]["composite"] == "done"

    # approve Gate E → run → assembly → Gate F → approve → locked; retouches are refused
    _review(client, pid, "cut", cut_id="C001")
    _run(client, pid)
    _review(client, pid, "final")
    assert client.get(f"/api/projects/{pid}").json()["complete"] is True
    data, msg = _chat(client, pid, "把背景改成黄昏")
    ev = msg["events"][0]
    assert ev["type"] == "error" and "锁定" in ev["detail"]


def test_character_sheet_image_retouch(web):
    client, _ = web
    _to_storyboard(client)
    pid = "ai-test"
    design = client.get(f"/api/projects/{pid}/design").json()
    ch = design["characters"][0]
    cid, name = ch["character_id"], ch["name"]

    data, msg = _chat(client, pid, f"把{name}的设定图重画得开朗一点", {"step": "design", "character_id": cid})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "character_sheet", msg
    assert ev["character_id"] == cid
    assert len(ev["files"]) >= 6  # 3 turnaround + 3 expressions
    for item in ev["files"]:
        assert "_ai1_" in item["after"]
        assert client.get(f"/api/projects/{pid}/file?path={item['after']}").status_code == 200
        assert client.get(f"/api/projects/{pid}/file?path={item['before']}").status_code == 200
    design2 = client.get(f"/api/projects/{pid}/design").json()
    sheet = design2["characters"][0]
    assert all("_ai1_" in t["file"] for t in sheet["turnaround"])
    assert all("_ai1_" in t["file"] for t in sheet["expressions"])
    # registry files point to the new files (validate media check stays green)
    reg = design2["registry"]
    asset = next(a for a in reg["assets"] if a["asset_id"] == cid)
    files = [f["file"] for v in asset["versions"] for f in v["files"]]
    assert not any(f in files for f in [i["before"] for i in ev["files"]])
    assert client.get(f"/api/projects/{pid}/validate").json()["ok"] is True

    # once Gate B approved, image retouch is refused
    _review(client, pid, "design")
    data, msg = _chat(client, pid, f"把{name}的设定图重画得开朗一点", {"step": "design"})
    assert msg["events"][0]["type"] == "error" and "Gate B" in msg["events"][0]["detail"]


# --------------------------------------------------------------------------- #
# Web search & real-provider fallback
# --------------------------------------------------------------------------- #


def test_web_search_tool_and_fallback(web, monkeypatch):
    client, _ = web
    _make(client)
    calls = []

    def fake_search(query, max_results=5, timeout=8.0):
        calls.append(query)
        return {
            "query": query,
            "provider": "360",
            "error": "",
            "results": [
                {"title": "夏日车站 构图参考", "url": "https://example.com/a", "snippet": "构图与配色"},
                {"title": "动画分镜资料", "url": "https://example.org/b", "snippet": "分镜"},
            ][:max_results],
        }

    monkeypatch.setattr("sakuga.websearch.search_web", fake_search)
    data, msg = _chat(client, "ai-test", "搜一下 夏日车站 构图参考")
    ev = msg["events"][0]
    assert ev["type"] == "search" and ev["ok"] is True and ev["provider"] == "360"
    assert len(ev["results"]) == 2 and ev["results"][0]["url"] == "https://example.com/a"
    assert calls == ["夏日车站 构图参考"]
    assert "找到 2 条结果" in msg["text"]

    # error path stays graceful
    def failing(query, max_results=5, timeout=8.0):
        return {"query": query, "provider": "", "error": "duckduckgo: TimeoutError；360: TimeoutError", "results": []}

    monkeypatch.setattr("sakuga.websearch.search_web", failing)
    data, msg = _chat(client, "ai-test", "上网查一下 动画配色")
    ev = msg["events"][0]
    assert ev["type"] == "search" and ev["ok"] is False and "TimeoutError" in ev["error"]
    assert "没有成功" in msg["text"]

    data, msg = _chat(client, "ai-test", "搜一下")
    assert "搜什么" in msg["text"]


def test_real_provider_failure_degrades_to_mock(web, monkeypatch):
    client, _ = web
    _to_storyboard(client)
    pid = "ai-test"

    class BoomProvider:
        name = "openai"

        def llm_json(self, req):
            raise RuntimeError("network down")

    monkeypatch.setattr("sakuga.assistant.get_provider", lambda name: BoomProvider())
    data, msg = _chat(client, pid, "把 C001 的氛围改成 夜晚 · 安静", {"step": "storyboard"}, provider="openai")
    assert msg["provider"] == "mock"
    assert "AI 调用失败" in msg["text"]
    assert msg["events"][0]["type"] == "proposal"
    assert data["proposals"][-1]["status"] == "pending"

    # provider that cannot be initialised at all (e.g. missing API key)
    def no_provider(name):
        raise RuntimeError("OPENAI_API_KEY is not set")

    monkeypatch.setattr("sakuga.assistant.get_provider", no_provider)
    data, msg = _chat(client, pid, "你能做什么？", {}, provider="openai")
    assert "未能连接 openai" in msg["text"]
    assert msg["provider"] == "mock"

    # outage + image request: the degraded rule planner must NOT paint a mock placeholder
    # over the project's artwork — it reports that the retouch was not executed
    _to_genga(client, "ai-fb")
    g_before = _cut(client, "ai-fb")["artifacts"]["genga"]["artifact"]["drawings"]
    data, msg = _chat(
        client, "ai-fb", "把 G1 的右手抬高一点", {"step": "cuts", "cut_id": "C001", "stage": "genga"}, provider="openai"
    )
    assert msg["provider"] == "mock"
    assert "AI 调用失败" in msg["text"] and "不会修改图片" in msg["text"]
    ev = msg["events"][0]
    assert ev["type"] == "error" and ev["tool"] == "retouch_image" and ev["ok"] is False
    assert ev["title"] == "未执行修图"
    g_after = _cut(client, "ai-fb")["artifacts"]["genga"]["artifact"]["drawings"]
    assert g_after == g_before  # no mock image overwrote the genga
    st = client.get("/api/projects/ai-fb").json()["state"]["episode"]["cuts"]["C001"]
    assert st["gates"]["genga"] == "awaiting_review"


def test_real_provider_llm_protocol_with_fake_provider(web, monkeypatch):
    client, _ = web
    _to_storyboard(client)
    pid = "ai-test"
    seen = []

    class FakeRes:
        def __init__(self, data, text=""):
            self.data = data
            self.text = text
            self.provider = "openai"
            self.model = "fake-llm"
            self.usage = {"input_tokens": 10, "output_tokens": 5}
            self.cost_usd = 0.001

    class FakeProvider:
        name = "openai"

        def __init__(self):
            self.calls = []

        def llm_json(self, req):
            self.calls.append(req.payload)
            seen.append(req)
            if "tool_results" in req.payload:
                return FakeRes({"reply": "查到了：可以多用水面反光来表现夏夜。", "actions": [], "suggestions": []})
            return FakeRes(
                {
                    "reply": "我先帮你查一下参考资料。",
                    "actions": [{"tool": "web_search", "args": {"query": "夏夜 车站 氛围 参考"}}],
                    "suggestions": ["把 C001 的氛围改成 夜晚 · 安静"],
                }
            )

    fake = FakeProvider()
    monkeypatch.setattr("sakuga.assistant.get_provider", lambda name: fake)
    monkeypatch.setattr(
        "sakuga.websearch.search_web",
        lambda q, max_results=5, timeout=8.0: {
            "query": q,
            "provider": "duckduckgo",
            "error": "",
            "results": [{"title": "夏夜参考", "url": "https://example.com/n", "snippet": "夜色与反光"}],
        },
    )
    data, msg = _chat(client, pid, "帮我找点夏夜氛围的参考", {"step": "storyboard"}, provider="openai")
    assert msg["provider"] == "openai"
    assert "水面反光" in msg["text"]
    assert msg["events"][0]["type"] == "search" and msg["events"][0]["query"] == "夏夜 车站 氛围 参考"
    assert len(fake.calls) == 2
    assert "user_message" in fake.calls[0] and fake.calls[0]["context"]["project"]["title"]
    assert fake.calls[1]["tool_results"][0]["tool"] == "web_search"
    # ledger recorded the LLM usage under the assistant stage
    ledger = client.get(f"/api/projects/{pid}/ledger").json()["entries"]
    assert any(e["stage"] == "assistant" and e["kind"] == "llm" for e in ledger)

    # unknown tool from the model → error event, no crash
    class UnknownToolProvider(FakeProvider):
        def llm_json(self, req):
            return FakeRes({"reply": "试试", "actions": [{"tool": "delete_everything", "args": {}}], "suggestions": []})

    monkeypatch.setattr("sakuga.assistant.get_provider", lambda name: UnknownToolProvider())
    data, msg = _chat(client, pid, "随便改改", {}, provider="openai")
    assert msg["events"][0]["type"] == "error" and "不支持" in msg["events"][0]["detail"]


# --------------------------------------------------------------------------- #
# Regression tests for the adversarial-review findings
# --------------------------------------------------------------------------- #


def test_mock_planner_two_cuts_duration_and_no_accidental_retouch(web):
    client, _ = web
    pid = "ai-two"
    _make(client, pid, runtime=10)
    _run(client, pid)
    _review(client, pid, "source")
    _run(client, pid)
    _review(client, pid, "script")
    _run(client, pid)  # 2 cuts: C001 120f, C002 120f; Gates A & B awaiting
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert [c["cut_id"] for c in sb["cuts"]] == ["C001", "C002"]
    assert sb["total_duration_frames"] == 240

    # no cut id with several cuts -> asks which cut (no proposal, no retouch)
    data, msg = _chat(client, pid, "把氛围改成 黄昏", {"step": "storyboard"})
    assert msg["events"] == [] and "哪个 cut" in msg["text"]

    # whitespace variants are recognised as field edits (not image retouches)
    data, msg = _chat(client, pid, "把 C002 的氛围 改成 雨夜 · 安静", {"step": "storyboard"})
    assert msg["events"][0]["type"] == "proposal"
    prop = data["proposals"][-1]
    assert prop["kind"] == "storyboard_cut"
    assert prop["payload"] == {"cut_id": "C002", "patch": {"atmosphere": "雨夜 · 安静"}}

    # "BGM 氛围改成 …" edits the BGM cue, not the cut atmosphere
    data, msg = _chat(client, pid, "把 C001 的 BGM 氛围 改成 低落", {"step": "storyboard"})
    prop = data["proposals"][-1]
    assert set(prop["payload"]["patch"]) == {"bgm_cues"}
    assert prop["payload"]["patch"]["bgm_cues"][0]["mood"] == "低落"
    assert "atmosphere" not in prop["payload"]["patch"]

    # dialogue with spaces -> line edit, never an image retouch
    data, msg = _chat(client, pid, "把 C001 的台词 改成 「……还在啊。」", {"step": "storyboard", "cut_id": "C001"})
    assert msg["events"][0]["type"] == "proposal"
    assert data["proposals"][-1]["payload"]["patch"]["dialogue"][0]["line"] == "……还在啊。"

    # Chinese shot-size aliases
    data, msg = _chat(client, pid, "把 C002 的景别 改成 特写", {"step": "storyboard"})
    assert data["proposals"][-1]["payload"]["patch"] == {"shot_size": "CU"}
    data, msg = _chat(client, pid, "把 C002 的景别改成 大特写", {"step": "storyboard"})
    assert data["proposals"][-1]["payload"]["patch"] == {"shot_size": "ECU"}

    # questions / text-only edits never trigger an image retouch
    for text, ctx in (
        ("原画好了吗？", {"step": "cuts", "cut_id": "C001", "stage": "genga"}),
        ("背景审核到哪了", {"step": "cuts", "cut_id": "C001", "stage": "background"}),
        ("把 C001 的服装颜色改一下", {"step": "cuts", "cut_id": "C001", "stage": "genga"}),
        ("把 C001 的台词改一下", {"step": "storyboard", "cut_id": "C001"}),
        ("这张图挺好看的", {"step": "cuts", "cut_id": "C001", "stage": "layout"}),
    ):
        data, msg = _chat(client, pid, text, ctx)
        assert all(ev["type"] != "image" for ev in msg["events"]), (text, msg)
        assert all(ev.get("tool") != "retouch_image" for ev in msg["events"]), (text, msg)

    # duration: shrinking C001 shifts the delta onto C002 in one atomic proposal
    data, msg = _chat(client, pid, "把 C001 的时长改成 100 帧", {"step": "storyboard"})
    assert msg["events"][0]["type"] == "proposal", msg
    prop = data["proposals"][-1]
    assert prop["kind"] == "storyboard_cut"
    assert prop["payload"] == {"patches": {"C001": {"duration_frames": 100}, "C002": {"duration_frames": 140}}}
    assert "C002" in prop["summary"] and "140" in prop["summary"]
    assert {d["cut_id"] for d in prop["diff"]} == {"C001", "C002"}
    # nothing written until applied
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert sb["cuts"][0]["duration_frames"] == 120
    r = client.post(f"/api/projects/{pid}/chat/proposals/{prop['id']}/apply")
    assert r.status_code == 200, r.text
    res = r.json()["result"]
    assert res["cuts"]["C001"]["duration_frames"] == 100 and res["cuts"]["C002"]["duration_frames"] == 140
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert [c["duration_frames"] for c in sb["cuts"]] == [100, 140]
    assert sb["total_duration_frames"] == 240

    # growing C002 pulls the frames from C001
    data, msg = _chat(client, pid, "把 C002 的时长改成 150 帧", {"step": "storyboard"})
    prop = data["proposals"][-1]
    assert prop["payload"]["patches"] == {"C002": {"duration_frames": 150}, "C001": {"duration_frames": 90}}

    # direct multi-cut endpoint: atomic (bad cut id -> nothing written), validates total
    r = client.patch(
        f"/api/projects/{pid}/storyboard/cuts",
        json={"patches": {"C001": {"duration_frames": 90}, "C999": {"notes": "x"}}},
    )
    assert r.status_code == 404
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert sb["cuts"][0]["duration_frames"] == 100  # unchanged
    r = client.patch(
        f"/api/projects/{pid}/storyboard/cuts",
        json={"patches": {"C001": {"duration_frames": 90}, "C002": {"duration_frames": 150}}},
    )
    assert r.status_code == 200, r.text
    sb = client.get(f"/api/projects/{pid}/storyboard").json()["storyboard"]
    assert [c["duration_frames"] for c in sb["cuts"]] == [90, 150]
    assert sb["total_duration_frames"] == 240
    r = client.patch(f"/api/projects/{pid}/storyboard/cuts", json={"patches": {"C002": {"duration_frames": 160}}})
    assert r.status_code == 422 and "240" in r.json()["detail"]
    assert client.patch(f"/api/projects/{pid}/storyboard/cuts", json={"patches": {}}).status_code == 422
    # a single-cut duration edit that cannot be balanced still fails validation
    data, msg = _chat(client, pid, "把 C002 的时长改成 500 帧", {"step": "storyboard"})
    assert msg["events"][0]["type"] == "error"


def test_finish_stage_g_ref_routes_to_finish(web):
    client, _ = web
    pid = "ai-finish"
    _to_gate_e(client, pid)  # Gate E awaiting; finish drawings exist

    # during finish review a bare G-ref targets the finish drawing (not genga)
    data, msg = _chat(client, pid, "把 G2 改亮一点", {"step": "cuts", "cut_id": "C001", "stage": "finish"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "finish" and ev["drawing_ref"] == "G2", msg
    assert ev["after_file"].endswith("G2_ai1_color.png")

    # a finish edit with an explicit G-ref works from any stage
    data, msg = _chat(client, pid, "把 G1 的颜色调暖一点", {"step": "cuts", "cut_id": "C001"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "finish" and ev["drawing_ref"] == "G1", msg
    assert ev["after_file"].endswith("G1_ai1_color.png")

    # the workbench's selected drawing (context.drawing_ref) is only a genga fallback:
    # at the finish stage without a G-ref, ALL drawings are retouched
    data, msg = _chat(
        client, pid, "把人物颜色调暖一点", {"step": "cuts", "cut_id": "C001", "stage": "finish", "drawing_ref": "G2"}
    )
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "finish" and ev["drawing_ref"] == "全部", msg
    fin = _cut(client, pid)["artifacts"]["finish"]["artifact"]
    assert len(ev["files"]) == len(fin["drawings"]) >= 2
    assert all("_ai" in d["files"][0]["file"] for d in fin["drawings"])
    assert client.get(f"/api/projects/{pid}/validate").json()["ok"] is True


def test_genga_retouch_recovers_from_blank_qa(web):
    client, ws = web
    pid = "ai-qa"
    _to_genga(client, pid)
    proj = ws.resolve_project(pid)
    qa_path = proj.cut_stage_dir("C001", "genga", "ep01") / "genga_qa.json"
    # simulate a blank / envelope-less QA file (e.g. older or truncated file)
    qa_path.write_text("{}", encoding="utf-8")
    data, msg = _chat(client, pid, "把 G1 的右手抬高一点", {"step": "cuts", "cut_id": "C001", "stage": "genga"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["qa_passed"] is True, msg
    qa = _cut(client, pid)["artifacts"]["genga"]["qa"]
    assert qa["target"] == "genga:C001" and qa["passed"] is True
    assert len(qa["checks"]) == 3
    assert all(c["detail"].startswith("[AI 修图 G1]") for c in qa["checks"])
    # a second retouch still replaces (not appends) the AI checks
    _chat(client, pid, "把 G1 的右手再抬高一点", {"step": "cuts", "cut_id": "C001", "stage": "genga"})
    qa = _cut(client, pid)["artifacts"]["genga"]["qa"]
    assert qa["target"] == "genga:C001" and len(qa["checks"]) == 3


def test_reuse_of_dependent_background_refresh(web):
    client, _ = web
    pid = "ai-reuse"
    _make(client, pid, runtime=10)
    _run(client, pid)
    _review(client, pid, "source")
    _run(client, pid)
    _review(client, pid, "script")
    _run(client, pid)
    r = client.patch(f"/api/projects/{pid}/storyboard/cuts/C002", json={"patch": {"reuse_of": "C001"}})
    assert r.status_code == 200, r.text
    _review(client, pid, "storyboard")
    _review(client, pid, "design")
    _run(client, pid)  # layout for both -> Gate C
    for c in ("C001", "C002"):
        _review(client, pid, "layout", cut_id=c)
    _run(client, pid)  # genga + background (C002 reuses C001's) -> Gate D
    for c in ("C001", "C002"):
        _review(client, pid, "genga", cut_id=c)
    _run(client, pid)  # douga / finish / composite -> Gate E for both
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]
    assert st["C001"]["gates"]["cut"] == "awaiting_review" and st["C002"]["gates"]["cut"] == "awaiting_review"
    bg2 = _cut(client, pid, "C002")["artifacts"]["background"]["artifact"]
    assert bg2["reuse_of"] == "C001" and bg2["version"] == 1

    # approving the 兼用 cut closes the door: the source background can't change silently
    _review(client, pid, "cut", cut_id="C002")
    data, msg = _chat(client, pid, "把 C001 的背景改成黄昏", {"step": "cuts", "cut_id": "C001", "stage": "background"})
    ev = msg["events"][0]
    assert ev["type"] == "error" and "C002" in ev["detail"] and "兼用" in ev["detail"], msg
    assert _cut(client, pid, "C001")["artifacts"]["background"]["artifact"]["version"] == 1

    # reopen C002's cut -> the source background can be redrawn, C002 is marked for redo
    _review(client, pid, "cut", cut_id="C002", decision="request_changes", reopen=True, notes="背景要跟着改")
    data, msg = _chat(client, pid, "把 C001 的背景改成黄昏", {"step": "cuts", "cut_id": "C001", "stage": "background"})
    ev = msg["events"][0]
    assert ev["type"] == "image" and ev["target"] == "background" and ev["rerendered"] is True, msg
    assert ev["dependent_cuts"] == ["C002"]
    assert "C002" in msg["text"]
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]
    assert st["C002"]["stages"]["background"] == "rework" and st["C002"]["stages"]["composite"] == "pending"
    assert st["C002"]["approved"] is False
    assert st["C001"]["gates"]["cut"] == "awaiting_review"

    # next run re-copies the new background to C002 and re-composites it -> Gate E again
    _run(client, pid)
    d2 = _cut(client, pid, "C002")
    assert d2["artifacts"]["background"]["artifact"]["reuse_of"] == "C001"
    assert d2["artifacts"]["background"]["artifact"]["version"] == 2
    assert d2["artifacts"]["composite"]["artifact"]["background_version"] == 2
    st = client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"]
    assert st["C002"]["gates"]["cut"] == "awaiting_review" and st["C002"]["stages"]["composite"] == "done"
    _ = _run(client, pid)  # still waiting on Gate E; nothing left to run
    assert _overview_gate(client, pid, "C002") == "awaiting_review"


def _overview_gate(client, pid, cut_id="C001"):
    return client.get(f"/api/projects/{pid}").json()["state"]["episode"]["cuts"][cut_id]["gates"]["cut"]
