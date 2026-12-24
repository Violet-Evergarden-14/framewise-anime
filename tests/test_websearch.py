"""Keyless web search helper tests (parser + graceful failure, no live network)."""

from __future__ import annotations

import io

from sakuga import websearch


SAMPLE_HTML = """
<html><body>
<div class="result results_links">
  <h2 class="result__title">
    <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa%3Fx%3D1%26y%3D2&amp;rut=abc">旧车站 &amp; 夏日 <b>构图</b></a>
  </h2>
  <a class="result__snippet" href="x">第一段 <b>摘要</b> &amp; 内容</a>
</div>
<div class="result results_links">
  <h2 class="result__title">
    <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fb">Second Result</a>
  </h2>
  <a class="result__snippet" href="x">Second snippet</a>
</div>
<div class="result results_links">
  <h2 class="result__title">
    <a rel="nofollow" class="result__a" href="https://example.net/direct">Direct URL</a>
  </h2>
  <a class="result__snippet" href="x">Direct snippet</a>
</div>
<div class="result results_links">
  <h2 class="result__title">
    <a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.org%2Fb">Duplicate URL</a>
  </h2>
  <a class="result__snippet" href="x">Duplicate snippet</a>
</div>
<div class="result results_links">
  <h2 class="result__title">
    <a rel="nofollow" class="result__a" href="javascript:alert(1)">Bad scheme</a>
  </h2>
  <a class="result__snippet" href="x">should be dropped</a>
</div>
</body></html>
"""


def test_parse_ddg_html_extracts_and_decodes():
    rows = websearch.parse_ddg_html(SAMPLE_HTML, max_results=5)
    assert [r["title"] for r in rows] == ["旧车站 & 夏日 构图", "Second Result", "Direct URL"]
    assert rows[0]["url"] == "https://example.com/a?x=1&y=2"
    assert rows[0]["snippet"] == "第一段 摘要 & 内容"
    assert rows[1]["url"] == "https://example.org/b"
    assert rows[2]["url"] == "https://example.net/direct"
    # non-http(s) links (javascript:, data:, relative) are never returned
    assert all(r["url"].startswith("https://") for r in rows)
    assert websearch.parse_ddg_html(SAMPLE_HTML, max_results=2) == rows[:2]


def test_parse_ddg_html_handles_empty_and_junk():
    assert websearch.parse_ddg_html("") == []
    assert websearch.parse_ddg_html("<html><body>nothing here</body></html>") == []
    bad = (
        '<a class="result__a" href="javascript:alert(1)">x</a>'
        '<a class="result__a" href="data:text/html,hi">y</a>'
        '<a class="result__a" href="/relative">z</a>'
        '<a class="result__a" href="https://ok.example/z">ok</a>'
    )
    assert [r["url"] for r in websearch.parse_ddg_html(bad)] == ["https://ok.example/z"]


class _FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_search_web_success(monkeypatch):
    captured = {}

    def fake_urlopen(req, timeout=0):
        captured["url"] = req.full_url
        captured["timeout"] = timeout
        captured["ua"] = req.headers.get("User-agent")
        return _FakeResp(SAMPLE_HTML.encode("utf-8"))

    monkeypatch.setattr(websearch.urllib.request, "urlopen", fake_urlopen)
    res = websearch.search_web("旧车站 夏日 构图", max_results=2, timeout=3)
    assert res["error"] == ""
    assert res["provider"] == "duckduckgo"
    assert res["query"] == "旧车站 夏日 构图"
    assert len(res["results"]) == 2
    assert "q=" in captured["url"] and "html.duckduckgo.com" in captured["url"]
    assert captured["timeout"] == 3.0
    assert "Mozilla" in captured["ua"]


def test_search_web_never_raises(monkeypatch):
    def boom(req, timeout=0):
        raise TimeoutError("timed out")

    monkeypatch.setattr(websearch.urllib.request, "urlopen", boom)
    res = websearch.search_web("anything")
    assert res["results"] == []
    assert "TimeoutError" in res["error"]

    assert websearch.search_web("   ")["error"] == "搜索词为空"
    assert websearch.search_web("")["results"] == []


SO_HTML = r"""
<html><body><ol class="result">
<li class="res-list">
  <h3 class="res-title"><a href="https://www.so.com/link?m=abc" data-mdurl="https://example.com/art">夏日车站 构图 参考\_素材</a></h3>
  <p class="res-desc">夏日车站的构图参考与配色分析。</p>
</li>
<li class="res-list">
  <h3 class="res-title"><a href="https://image.so.com/i?q=x">夏日车站 构图 参考 - 360图片</a></h3>
  <p class="res-desc">图片聚合</p>
</li>
<li class="res-list">
  <h3>其他人还搜了</h3>
</li>
<li class="res-list">
  <h3 class="res-title"><a href="//example.org/page">Second &amp; Result</a></h3>
  <p>Simple snippet</p>
</li>
<li class="res-list">
  <h3 class="res-title"><a href="javascript:alert(2)" data-mdurl="javascript:alert(2)">Bad SO scheme</a></h3>
  <p class="res-desc">should be dropped</p>
</li>
</ol></body></html>
"""


def test_parse_so_html_skips_aggregates_and_prefers_data_mdurl():
    rows = websearch.parse_so_html(SO_HTML, max_results=5)
    assert len(rows) == 2
    assert rows[0]["title"].startswith("夏日车站 构图 参考")
    assert rows[0]["url"] == "https://example.com/art"
    assert rows[0]["snippet"] == "夏日车站的构图参考与配色分析。"
    assert rows[1]["title"] == "Second & Result"
    assert rows[1]["url"] == "https://example.org/page"
    assert rows[1]["snippet"] == "Simple snippet"
    assert not any(r["title"] == "Bad SO scheme" for r in rows)
    assert websearch.parse_so_html(SO_HTML, max_results=1) == rows[:1]


def test_search_web_falls_back_to_360_when_ddg_is_blocked(monkeypatch):
    calls = []

    def fake_urlopen(req, timeout=0):
        calls.append(req.full_url)
        if "duckduckgo" in req.full_url:
            return _FakeResp(b"<html><body>Unfortunately, bots use DuckDuckGo too.</body></html>")
        return _FakeResp(SO_HTML.encode("utf-8"))

    monkeypatch.setattr(websearch.urllib.request, "urlopen", fake_urlopen)
    res = websearch.search_web("夏日车站 构图 参考", max_results=3)
    assert res["error"] == ""
    assert res["provider"] == "360"
    assert len(res["results"]) == 2
    assert len(calls) == 2 and "duckduckgo" in calls[0] and "so.com" in calls[1]


def test_search_web_sanitizes_query_and_clamps_results(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout=0):
        seen["url"] = req.full_url
        return _FakeResp(b"<html></html>")

    monkeypatch.setattr(websearch.urllib.request, "urlopen", fake_urlopen)
    res = websearch.search_web("a\nb\x00c" + "x" * 500, max_results=999)
    assert "\n" not in res["query"] and "\x00" not in res["query"]
    assert len(res["query"]) <= websearch.MAX_QUERY_CHARS
    assert res["results"] == []
    assert "没有解析到搜索结果" in res["error"]
