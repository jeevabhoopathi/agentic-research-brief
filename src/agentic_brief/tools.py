"""Live tools used by the agent.

web_search, wiki_search, and fetch_page read public pages at call time.
calculator evaluates a restricted arithmetic expression locally.
Nothing here returns a pre-written research answer.
"""

from __future__ import annotations

import ast
import ipaddress
import json
import math
import operator
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

USER_AGENT = "agentic-research-brief/1.0 (educational take-home; local CLI)"
SEARCH_URL = "https://html.duckduckgo.com/html/"
WIKI_API = "https://en.wikipedia.org/w/api.php"
MAX_PAGE_BYTES = 500_000
TOOL_NAMES = ("web_search", "wiki_search", "fetch_page", "calculator")

_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip += 1
        if tag in {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "section"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


class _SearchParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._mode: str | None = None
        self._href = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag != "a":
            return
        attr = {key: value for key, value in attrs}
        css = attr.get("class", "")
        if "result__a" in css:
            self._mode = "title"
            self._href = attr.get("href", "")
            self._buf = []
        elif "result__snippet" in css:
            self._mode = "snippet"
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag != "a" or self._mode is None:
            return
        text = " ".join("".join(self._buf).split())
        if self._mode == "title" and text:
            self.results.append({"title": text, "url": unwrap_duckduckgo_url(self._href), "snippet": ""})
        elif self._mode == "snippet" and self.results:
            self.results[-1]["snippet"] = text
        self._mode = None
        self._buf = []

    def handle_data(self, data: str) -> None:
        if self._mode is not None:
            self._buf.append(data)


def unwrap_duckduckgo_url(href: str) -> str:
    if href.startswith("//"):
        href = "https:" + href
    parsed = urllib.parse.urlparse(href)
    query = urllib.parse.parse_qs(parsed.query)
    if "uddg" in query and query["uddg"]:
        return query["uddg"][0]
    return href


def html_to_text(html: str, limit: int = 4000) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    text = " ".join("".join(parser.parts).split())
    return text[:limit]


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 12:
            raise ValueError("exponent is too large")
        return _BINOPS[type(node.op)](_eval_node(node.left), right)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval_node(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        if node.keywords:
            raise ValueError("keyword arguments are not allowed")
        args = [_eval_node(arg) for arg in node.args]
        return _FUNCS[node.func.id](*args)
    raise ValueError("expression uses a disallowed operation")


def evaluate_expression(expression: str) -> float:
    if len(expression) > 200:
        raise ValueError("expression is too long")
    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"could not parse expression: {exc.msg}") from exc
    return _eval_node(tree.body)


def _public_url_or_raise(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http and https URLs are allowed.")
    host = parsed.hostname
    if not host:
        raise ValueError("URL has no host.")
    lowered = host.lower().rstrip(".")
    if lowered in {"localhost", "0.0.0.0"} or lowered.endswith(".local"):
        raise ValueError("Local hosts are blocked.")
    try:
        literal = ipaddress.ip_address(lowered)
    except ValueError:
        literal = None
    if literal is not None and not _is_public_ip(literal):
        raise ValueError("That address is not public.")
    if literal is None:
        try:
            infos = socket.getaddrinfo(lowered, None)
        except socket.gaierror as exc:
            raise ValueError(f"Could not resolve host: {exc}") from exc
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if not _is_public_ip(ip):
                raise ValueError("That host resolves to a non-public address.")
    return parsed


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _read(url: str, *, data: bytes | None = None, timeout: float = 20.0) -> tuple[str, bytes]:
    request = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl()
            raw = response.read(MAX_PAGE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"HTTP {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"request failed: {exc.reason}") from exc
    if len(raw) > MAX_PAGE_BYTES:
        raw = raw[:MAX_PAGE_BYTES]
    return final_url, raw


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def _clamp_limit(arguments: dict, default: int = 3) -> int:
    raw = arguments.get("limit", default)
    try:
        limit = int(raw)
    except (TypeError, ValueError):
        limit = default
    return max(1, min(limit, 5))


def web_search(arguments: dict) -> dict:
    query = str(arguments.get("query", "")).strip()
    if not query:
        return {"ok": False, "error": "query is required"}
    limit = _clamp_limit(arguments, 5)
    body = urllib.parse.urlencode({"q": query, "kl": "us-en"}).encode("utf-8")
    try:
        _final, raw = _read(SEARCH_URL, data=body, timeout=20)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    parser = _SearchParser()
    parser.feed(_decode(raw))
    results = [item for item in parser.results if item.get("url")][:limit]
    return {"ok": True, "query": query, "results": results}


def wiki_search(arguments: dict) -> dict:
    query = str(arguments.get("query", "")).strip()
    if not query:
        return {"ok": False, "error": "query is required"}
    limit = _clamp_limit(arguments, 3)
    search_url = WIKI_API + "?" + urllib.parse.urlencode(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": str(limit),
            "format": "json",
            "utf8": "1",
        }
    )
    try:
        _final, raw = _read(search_url, timeout=20)
        payload = json.loads(_decode(raw))
    except (ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": str(exc)}
    hits = payload.get("query", {}).get("search", [])
    results = []
    for hit in hits:
        title = str(hit.get("title", "")).strip()
        if not title:
            continue
        extract_url = WIKI_API + "?" + urllib.parse.urlencode(
            {
                "action": "query",
                "prop": "extracts",
                "explaintext": "1",
                "exintro": "1",
                "redirects": "1",
                "titles": title,
                "format": "json",
            }
        )
        extract = ""
        try:
            _page_url, page_raw = _read(extract_url, timeout=20)
            page = json.loads(_decode(page_raw))
            for item in page.get("query", {}).get("pages", {}).values():
                extract = str(item.get("extract", ""))[:2400]
        except (ValueError, json.JSONDecodeError):
            extract = ""
        results.append(
            {
                "title": title,
                "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                "extract": extract,
            }
        )
    return {"ok": True, "query": query, "results": results}


def fetch_page(arguments: dict) -> dict:
    url = str(arguments.get("url", "")).strip()
    if not url:
        return {"ok": False, "error": "url is required"}
    try:
        _public_url_or_raise(url)
        final_url, raw = _read(url, timeout=20)
        _public_url_or_raise(final_url)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    text = html_to_text(_decode(raw))
    if not text.strip():
        return {"ok": False, "error": "page had no readable text", "url": final_url}
    return {"ok": True, "url": final_url, "text": text}


def calculator(arguments: dict) -> dict:
    expression = arguments.get("expression")
    if not isinstance(expression, str) or not expression.strip():
        return {"ok": False, "error": "expression is required"}
    try:
        value = evaluate_expression(expression.strip())
    except (ValueError, ZeroDivisionError, OverflowError, TypeError) as exc:
        return {"ok": False, "error": str(exc), "expression": expression}
    if isinstance(value, bool):
        return {"ok": False, "error": "expression did not return a number", "expression": expression}
    if isinstance(value, float):
        shown: int | float = int(value) if value.is_integer() else round(value, 6)
    else:
        shown = int(value)
    return {"ok": True, "expression": expression.strip(), "result": shown}


_HANDLERS = {
    "web_search": web_search,
    "wiki_search": wiki_search,
    "fetch_page": fetch_page,
    "calculator": calculator,
}


class ToolRegistry:
    """Dispatch tool calls. An optional injector fails one call on purpose."""

    def __init__(self, inject: str | None = None) -> None:
        if inject not in {None, "", "none", "web_search_timeout", "fetch_bad_response"}:
            raise ValueError(
                "inject must be none, web_search_timeout, or fetch_bad_response"
            )
        self.inject = None if inject in {None, "", "none"} else inject
        self._spent = False

    def call(self, name: str, arguments: dict) -> dict:
        if name not in _HANDLERS:
            return {
                "ok": False,
                "tool": name,
                "error": f"Unknown tool. Choose one of: {', '.join(TOOL_NAMES)}.",
            }
        induced = self._maybe_induce(name)
        if induced is not None:
            return induced
        if not isinstance(arguments, dict):
            return {"ok": False, "tool": name, "error": "arguments must be an object"}
        result = _HANDLERS[name](arguments)
        result["tool"] = name
        return result

    def _maybe_induce(self, name: str) -> dict | None:
        if self._spent or self.inject is None:
            return None
        if self.inject == "web_search_timeout" and name == "web_search":
            self._spent = True
            return {
                "ok": False,
                "tool": name,
                "induced": True,
                "error": "timeout: the search service did not respond within 12s",
            }
        if self.inject == "fetch_bad_response" and name == "fetch_page":
            self._spent = True
            return {
                "ok": False,
                "tool": name,
                "induced": True,
                "error": "invalid response: the page body was not readable text",
            }
        return None
