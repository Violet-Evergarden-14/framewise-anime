"""Build stack (从线稿往上搭) + AI self-check (pinned issues / fix / calibration)."""

from __future__ import annotations

import base64
import io
import time

import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from sakuga import pixelqa
from sakuga.providers.openai_astra import OpenAIAstraProvider
from sakuga.web.app import create_app


@pytest.fixture
def web(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    app = create_app(project_roots=[root / "examples"], projects_root=root / "projects")
    client = TestClient(app)
    return client, app.state.workspace


def _make(client, pid="sc-test", **kw):
    body = {
        "title": "自检测试",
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


def _run(client, pid="sc-test", timeout=45.0):
    r = client.post(f"/api/projects/{pid}/run", json={"provider": "mock", "auto_approve": False, "reviewer": "tester"})
    assert r.status_code == 200, r.text
    jid = r.json()["id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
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


def _to_gate_e(client, pid="sc-test", cut_id="C001"):
    _make(client, pid)
    _run(client, pid)
    _review(client, pid, "source")
    _run(client, pid)
    _review(client, pid, "script")
    _run(client, pid)
    _review(client, pid, "storyboard")
    _review(client, pid, "design")
    _run(client, pid)
    _review(client, pid, "layout", cut_id=cut_id)
    _run(client, pid)
    _review(client, pid, "genga", cut_id=cut_id)
    _run(client, pid)  # douga, finish, composite → Gate E awaiting


# --------------------------------------------------------------------------- #
# pixelqa unit
# --------------------------------------------------------------------------- #


def test_pixelqa_fill_hole_bleed_and_recompose(tmp_path):
    w, h = 80, 60
    line = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(line)
    d.rectangle([10, 10, 50, 50], outline=(20, 20, 20, 255), width=2)
    d.rectangle([55, 10, 75, 30], outline=(20, 20, 20, 255), width=2)
    lp = tmp_path / "line.png"
    line.save(lp)
    base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)
    bd.rectangle([12, 12, 48, 48], fill=(240, 220, 200, 255))  # left box filled
    bd.rectangle([57, 13, 63, 27], fill=(240, 220, 200, 255))  # skin-coloured dab inside the right box (touches the hole)
    # right box (55..75, 10..30) is deliberately left empty → a hole whose boundary paint is skin
    bp = tmp_path / "base.png"
    base.save(bp)
    palette = {"skin": "#F0DCC8", "outfit_main": "#E8EEF6"}
    holes = pixelqa.find_fill_holes(lp, [bp], palette)
    assert len(holes) == 1
    hole = holes[0]
    assert hole["slot"] == "skin"
    assert 0 < hole["region"]["x"] < 1 and hole["region"]["w"] > 0
    painted, _ = pixelqa.fill_holes_inplace(bp, lp, [bp], palette)
    assert painted > 100
    assert pixelqa.find_fill_holes(lp, [bp], palette) == []

    # bleed: a colour blob far outside the silhouette
    bleed_layer = tmp_path / "shadow.png"
    bl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(bl).rectangle([0, 50, 6, 59], fill=(90, 90, 130, 255))
    bl.save(bleed_layer)
    bleeds = pixelqa.find_color_bleed(lp, [bp, bleed_layer])
    assert len(bleeds) == 1 and bleeds[0]["area"] >= 10
    cleared = pixelqa.clip_bleed_inplace([bleed_layer], lp)
    assert cleared >= 50
    assert pixelqa.find_color_bleed(lp, [bp, bleed_layer]) == []

    # recompose: stack == combined exactly
    combined = tmp_path / "combined.png"
    stacked = pixelqa.recompose_layers([(Image.open(bp), 1.0, "normal"), (Image.open(lp), 1.0, "normal")])
    stacked.save(combined)
    entries = [
        {"role": "color", "file": str(bp), "opacity": 1.0, "blend": "normal", "z": 10},
        {"role": "line", "file": str(lp), "opacity": 1.0, "blend": "normal", "z": 50},
    ]
    assert pixelqa.compare_to_combined(entries, combined)["passed"] is True
    # change one layer without re-baking → mismatch
    patched = Image.open(bp).convert("RGBA")
    ImageDraw.Draw(patched).rectangle([12, 12, 24, 24], fill=(10, 10, 10, 255))
    patched.save(bp)
    assert pixelqa.compare_to_combined(entries, combined)["passed"] is False


# --------------------------------------------------------------------------- #
# Layered finish + pinned issue + one-click fix
# --------------------------------------------------------------------------- #


def test_layered_finish_pinned_issue_and_one_click_fix(web):
    client, _ = web
    pid = "sc-fix"
    _to_gate_e(client, pid)

    detail = client.get(f"/api/projects/{pid}/cuts/C001").json()
    fin = detail["artifacts"]["finish"]["artifact"]
    g1 = fin["drawings"][0]
    assert g1["drawing_ref"] == "G1"
    roles = [f["role"] for f in g1["files"]]
    # combined stays files[0]; the cel is a real bottom-up stack
    assert roles[0] == "combined"
    for need in ("color", "shadow", "highlight", "line"):
        assert need in roles, roles
    assert g1["stacked"] is True
    zs = {f["role"]: f["z"] for f in g1["files"]}
    assert zs["color"] < zs["shadow"] < zs["highlight"] < zs["line"] < zs["combined"]
    for f in g1["files"]:
        assert (client.get(f"/api/projects/{pid}/file", params={"path": f["file"]}).status_code) == 200

    # deterministic self-check found the real 漏涂 on G1 and pinned it on the picture
    qa = client.get(f"/api/projects/{pid}/cuts/C001/issues").json()
    assert qa["open_count"] == 1, qa
    issue = next(i for i in qa["issues"] if i["status"] == "open")
    assert issue["code"] == "fill_hole"
    assert issue["source"] == "deterministic"
    assert issue["drawing_ref"] == "G1"
    assert issue["stage"] == "finish"
    assert issue["fix_kind"] == "fill"
    assert issue["fix_params"]["slot"] == "outfit_main"
    reg = issue["region"]
    assert 0.3 < reg["x"] < 0.6 and 0.4 < reg["y"] < 0.7 and reg["w"] > 0.02
    assert issue["file"].endswith("_base.png")

    # the stage QA report carries the failure + issue (non-blocking for the state machine)
    fin_qa = detail["artifacts"]["finish"]["qa"]
    assert fin_qa["passed"] is False and len(fin_qa["issues"]) == 1
    nxt = client.get(f"/api/projects/{pid}").json()["next"]
    assert "C001" in nxt and "Gate E" in nxt

    comp_v = detail["artifacts"]["composite"]["artifact"]["version"]

    # fix it with one click
    r = client.post(f"/api/projects/{pid}/cuts/C001/issues/{issue['issue_id']}/fix", json={"provider": "mock"})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["issue"]["status"] == "fixed"
    assert res["rerendered"] is True
    assert res["after_file"].endswith("_color.png") and "_fix1_" in res["after_file"]
    assert res["open_count"] == 0

    detail2 = client.get(f"/api/projects/{pid}/cuts/C001").json()
    g1b = detail2["artifacts"]["finish"]["artifact"]["drawings"][0]
    assert g1b["files"][0]["file"] == res["after_file"]  # combined first
    assert any("_fix1_base.png" in f["file"] for f in g1b["files"])
    assert detail2["artifacts"]["finish"]["qa"]["passed"] is True
    assert detail2["artifacts"]["composite"]["artifact"]["version"] == comp_v + 1  # re-composited
    assert detail2["state"]["gates"]["cut"] == "awaiting_review"

    # build manifest: stack bottom→top reproduces the layering, steps carry mechanisms
    b = client.get(f"/api/projects/{pid}/cuts/C001/build", params={"frame": 5}).json()
    groups = [e["group"] for e in b["stack"]]
    assert "bg" in groups and "cel" in groups and "result" in groups
    cel_roles = [e["role"] for e in b["stack"] if e["group"] == "cel"]
    assert cel_roles == ["color", "shadow", "highlight", "line"]
    assert all(e["exists"] for e in b["stack"] if e["group"] in ("bg", "cel", "result"))
    assert [s["id"] for s in b["steps"]][:3] == ["layout", "genga", "douga"]
    fin_color = next(s for s in b["steps"] if s["id"] == "finish.color")
    assert fin_color["by"] and fin_color["inputs"] and fin_color["operation"] and fin_color["checks"]
    assert fin_color["status"] == "done"
    assert next(s for s in b["steps"] if s["id"] == "composite")["passes"]  # ordered renders passes
    assert b["drawing_ref"] and b["summary"]["open_issues"] == 0

    # approving Gate E closes the fix window
    _review(client, pid, "cut", cut_id="C001")
    r2 = client.post(f"/api/projects/{pid}/cuts/C001/issues/scan", json={})
    assert r2.status_code == 200
    assert r2.json()["open_count"] == 0
    # unknown cut / bad stage are rejected cleanly
    assert client.get(f"/api/projects/{pid}/cuts/C999/build").status_code == 404
    assert client.get(f"/api/projects/{pid}/cuts/C999/issues").status_code == 404
    assert client.post(f"/api/projects/{pid}/cuts/C001/issues/scan", json={"stage": "nope"}).status_code == 422

    # the human verdict with a clean AI state calibrates as agree_pass
    sc = client.get(f"/api/projects/{pid}/selfcheck").json()
    assert sc["total"] >= 3  # layout / genga / cut gates
    assert any(r["gate"] == "cut" and r["outcome"] == "agree_pass" for r in sc["recent"])


# --------------------------------------------------------------------------- #
# Human annotation → AI retouch → calibration miss-rate
# --------------------------------------------------------------------------- #


def test_human_annotation_retouch_and_calibration(web):
    client, _ = web
    pid = "sc-note"
    # progress to Gate D (genga awaiting)
    _make(client, pid)
    _run(client, pid)
    _review(client, pid, "source")
    _run(client, pid)
    _review(client, pid, "script")
    _run(client, pid)
    _review(client, pid, "storyboard")
    _review(client, pid, "design")
    _run(client, pid)
    _review(client, pid, "layout", cut_id="C001")
    _run(client, pid)  # genga + background → Gate D awaiting

    genga = client.get(f"/api/projects/{pid}/cuts/C001").json()["artifacts"]["genga"]["artifact"]
    g2 = next(d for d in genga["drawings"] if d["drawing_ref"] == "G2")

    # AI has nothing open (mock VLM passes) but the human rejects → missed detection sample
    _review(client, pid, "genga", cut_id="C001", decision="request_changes", notes="G2 的右手画小了")
    sc = client.get(f"/api/projects/{pid}/selfcheck").json()
    assert sc["counts"]["ai_pass_human_reject"] == 1
    assert sc["missed_detection_rate"] == 1.0

    # the user pins their own note directly on the picture (normalised region)
    r = client.post(
        f"/api/projects/{pid}/cuts/C001/issues",
        json={
            "stage": "genga",
            "drawing_ref": "G2",
            "file": g2["file"],
            "region": {"x": 0.55, "y": 0.45, "w": 0.12, "h": 0.14},
            "title": "右手偏小",
            "detail": "把右手放大到与左手对称",
            "severity": "S2",
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["open_count"] == 1
    note = next(i for i in body["issues"] if i["source"] == "human")
    assert note["fix_kind"] == "retouch" and note["region"]["x"] == 0.55

    # bad input is rejected
    assert client.post(f"/api/projects/{pid}/cuts/C001/issues", json={"stage": "nope", "title": "x"}).status_code == 422
    assert (
        client.post(
            f"/api/projects/{pid}/cuts/C001/issues",
            json={"stage": "genga", "file": "../outside.png", "title": "x"},
        ).status_code in (403, 422)
    )

    # fix it → AI redraws that drawing only; gate returns to awaiting review
    r = client.post(f"/api/projects/{pid}/cuts/C001/issues/{note['issue_id']}/fix", json={"provider": "mock"})
    assert r.status_code == 200, r.text
    fx = r.json()
    assert fx["issue"]["status"] == "fixed"
    assert fx["after_file"].endswith("G2_ai1.png")
    d2 = client.get(f"/api/projects/{pid}/cuts/C001").json()
    assert d2["state"]["gates"]["genga"] == "awaiting_review"
    g2b = next(d for d in d2["artifacts"]["genga"]["artifact"]["drawings"] if d["drawing_ref"] == "G2")
    assert g2b["file"].endswith("G2_ai1.png")
    g1b = next(d for d in d2["artifacts"]["genga"]["artifact"]["drawings"] if d["drawing_ref"] == "G1")
    assert g1b["file"] == next(d for d in genga["drawings"] if d["drawing_ref"] == "G1")["file"]  # untouched

    # approving while the AI state is clean → agree_pass
    _review(client, pid, "genga", cut_id="C001")
    sc = client.get(f"/api/projects/{pid}/selfcheck").json()
    assert sc["counts"]["agree_pass"] >= 1 and sc["counts"]["ai_pass_human_reject"] == 1
    assert sc["missed_detection_rate"] == 1.0  # the only human reject was a case the AI had passed

    # dismissing a note
    r = client.post(
        f"/api/projects/{pid}/cuts/C001/issues",
        json={"stage": "genga", "drawing_ref": "G1", "file": genga["drawings"][0]["file"], "title": "发梢", "detail": "略大"},
    )
    nid = next(i for i in r.json()["issues"] if i["status"] == "open")["issue_id"]
    d = client.post(f"/api/projects/{pid}/cuts/C001/issues/{nid}/dismiss")
    assert d.status_code == 200 and d.json()["issue"]["status"] == "dismissed"
    assert client.post(f"/api/projects/{pid}/cuts/C001/issues/{nid}/fix", json={"provider": "mock"}).status_code == 409


# --------------------------------------------------------------------------- #
# mechanisms catalogue + openai adapter sends reference images
# --------------------------------------------------------------------------- #


def test_mechanisms_catalogue(web):
    client, _ = web
    r = client.get("/api/meta/mechanisms")
    assert r.status_code == 200
    data = r.json()
    assert [s["id"] for s in data["cut_steps"]][:4] == ["layout", "genga", "douga", "finish.color"]
    assert len(data["cut_steps"]) == 10 and len(data["pipeline"]) == 6
    for s in data["cut_steps"]:
        assert s["title"] and s["by"] and s["inputs"] and s["operation"] and s["checks"] and s["fallback"]
        # pure Chinese UI copy: no kana
        blob = "".join([s["title"], s["subtitle"], s["by"], s["operation"], s["fallback"]])
        assert not any("぀" <= ch <= "ヿ" for ch in blob), s["id"]


def test_openai_generate_image_sends_refs_as_image_input(tmp_path, monkeypatch):
    prov = OpenAIAstraProvider(api_key="sk-test", base_url="http://example.invalid", llm_model="m-text", vision_model="m-vis", image_model="m-img")
    ref = tmp_path / "ref.png"
    Image.new("RGB", (16, 16), (255, 0, 0)).save(ref)
    out = tmp_path / "out.png"
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), (0, 128, 255)).save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    captured: dict = {}

    def fake_post(path, body):
        captured["path"] = path
        captured["body"] = body
        return {
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": "done"}]},
                {"type": "image_generation_call", "result": b64},
            ],
            "usage": {"input_tokens": 10, "output_tokens": 20},
        }

    monkeypatch.setattr(prov, "_post", fake_post)
    from sakuga.providers.base import ImageRequest

    res = prov.generate_image(
        ImageRequest(kind="genga", label="t", prompt="draw G1", out_path=out, width=96, height=64, refs=[str(ref)])
    )
    assert captured["path"] == "/responses"
    body = captured["body"]
    assert body["tools"][0]["type"] == "image_generation"
    parts = body["input"][0]["content"]
    assert any(p["type"] == "input_image" and p["image_url"].startswith("data:image/png;base64,") for p in parts)
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (96, 64)
    assert res.files == [out]
