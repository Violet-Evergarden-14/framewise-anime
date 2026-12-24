"""Keyless web search used by the AI assistant ("上网搜索").

Tries DuckDuckGo's HTML endpoint first and falls back to 360 search (so.com)
when DuckDuckGo shows a bot challenge / returns nothing.  No API key, no extra
dependency.  ``search_web`` never raises: it returns
``{"query", "results", "provider", "error"}`` so callers can degrade
gracefully offline.
"""

from __future__ import annotations

import html
import re
import urllib.parse
import urllib.request

_DDG_URL = "https://html.duckduckgo.com/html/"
_SO_URL = "https://www.so.com/s"
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
MAX_QUERY_CHARS = 200
MAX_RESULTS = 8
MAX_BODY_BYTES = 600_000


def _clean_text(raw: str) -> str:
    text = re.sub(r"<[^>]+>", "", raw or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _unwrap_url(url: str) -> str:
    """DuckDuckGo wraps results as //duckduckgo.com/l/?uddg=<encoded>."""
    url = html.unescape(url or "").strip()
    if url.startswith("//"):
        url = "https:" + url
    if "duckduckgo.com/l/" in url:
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if qs.get("uddg"):
            return qs["uddg"][0]
    return url


def _safe_http_url(url: str) -> str:
    """Keep only plain http(s) URLs with a host (drops javascript:, data:, relative junk)."""
    url = (url or "").strip()
    if not url or any(ch in url for ch in ("\r", "\n", "\t")):
        return ""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return ""
    return url


def parse_ddg_html(body: str, max_results: int = 5) -> list[dict[str, str]]:
    """Extract ``{title, url, snippet}`` from DuckDuckGo HTML search results."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in re.finditer(r'<a([^>]*class="result__a"[^>]*)>(.*?)</a>', body, re.S):
        attrs, title_html = m.group(1), m.group(2)
        hm = re.search(r'href="([^"]+)"', attrs)
        if not hm:
            continue
        url = _safe_http_url(_unwrap_url(hm.group(1)))
        title = _clean_text(title_html)
        if not url or not title or url in seen:
            continue
        rest = body[m.end() : m.end() + 4000]
        sm = re.search(r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>', rest, re.S)
        snippet = _clean_text(sm.group(1)) if sm else ""
        seen.add(url)
        out.append({"title": title[:160], "url": url, "snippet": snippet[:320]})
        if len(out) >= max_results:
            break
    return out


def parse_so_html(body: str, max_results: int = 5) -> list[dict[str, str]]:
    """Extract results from 360 search (www.so.com/s) HTML."""
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    blocks = re.findall(r'<li class="res-list".*?(?=<li class="res-list"|</ol>)', body, re.S)
    for b in blocks:
        hm = re.search(r"<h3[^>]*>(.*?)</h3>", b, re.S)
        if not hm:
            continue
        h3 = hm.group(1)
        title = _clean_text(h3)
        if not title or "其他人还搜了" in title or "360图片" in title:
            continue
        md = re.search(r'data-mdurl="([^"]+)"', b)
        url = html.unescape(md.group(1)).strip() if md else ""
        if not url or not url.startswith("http"):
            am = re.search(r'<a[^>]*href="([^"]+)"', h3)
            url = html.unescape(am.group(1)).strip() if am else ""
            if url.startswith("//"):
                url = "https:" + url
        url = _safe_http_url(url)
        if not url or url in seen:
            continue
        dm = re.search(r'class="res-desc"[^>]*>(.*?)</p>', b, re.S) or re.search(r"<p[^>]*>(.*?)</p>", b, re.S)
        snippet = _clean_text(dm.group(1)) if dm else ""
        seen.add(url)
        out.append({"title": title[:160], "url": url, "snippet": snippet[:320]})
        if len(out) >= max_results:
            break
    return out


def _fetch(url: str, referer: str, timeout: float) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _USER_AGENT,
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=float(timeout)) as resp:
        return resp.read(MAX_BODY_BYTES).decode("utf-8", "replace")


def search_web(query: str, max_results: int = 5, timeout: float = 8.0) -> dict:
    """Search the web (DuckDuckGo HTML → 360 fallback).  Never raises."""
    q = re.sub(r"[\x00-\x1f\x7f]+", " ", str(query or "")).strip()[:MAX_QUERY_CHARS]
    result: dict = {"query": q, "results": [], "provider": "", "error": ""}
    if not q:
        result["error"] = "搜索词为空"
        return result
    try:
        n = max(1, min(int(max_results or 5), MAX_RESULTS))
    except (TypeError, ValueError):
        n = 5

    engines = [
        ("duckduckgo", _DDG_URL + "?" + urllib.parse.urlencode({"q": q, "kl": "wt-wt"}), parse_ddg_html),
        ("360", _SO_URL + "?" + urllib.parse.urlencode({"q": q}), parse_so_html),
    ]
    errors: list[str] = []
    for name, url, parser in engines:
        try:
            body = _fetch(url, url, timeout)
            rows = parser(body, max_results=n)
            if rows:
                result["results"] = rows
                result["provider"] = name
                result["error"] = ""
                return result
            errors.append(f"{name}: 没有解析到搜索结果（可能被限流或没有匹配内容）")
        except Exception as exc:  # noqa: BLE001 - caller shows the error text to the user
            errors.append(f"{name}: {type(exc).__name__}: {exc}"[:200])
    result["error"] = "；".join(errors)[:400]
    return result
