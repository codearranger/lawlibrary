"""Read one page through a FireCrawl MCP server, for pages a plain request cannot read.

Some official sites build their pages in the browser: the HTML a plain request gets holds
no law, only a script that fetches it. FireCrawl loads such a page in a browser and gives
back the HTML the browser ended up with. This module asks a FireCrawl MCP server for that
HTML. It is reached only through ``pull.fetch_source(url, via="firecrawl")``, which asks the
site's robots.txt first and refuses everything it refuses for a plain request, and also
refuses a page that robots.txt closes to FireCrawl's own reader (``READER``).

The server is named by two environment variables, the same two the project's ``.mcp.json``
uses: ``FIRECRAWL_API_URL`` (the server's base address; ``/mcp`` is added) and
``FIRECRAWL_API_KEY``. A person sets them. They are never written into the repository.

Every request asks for the page as the site serves it to an ordinary visitor: the basic
proxy only, never a "stealth" or "enhanced" one, which exist to get past sites that turn
automated readers away, and nothing from FireCrawl's own cache, so that the page is the
one the site serves today.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

# The name FireCrawl's crawler gives in robots.txt. A page that robots.txt closes to it is
# not asked for, because FireCrawl, not this machine, is the client the site would see.
READER = "FirecrawlAgent"

PROTOCOL = "2025-03-26"

# What every scrape asks for. ``proxy`` is never anything but "basic": see the module notes.
SCRAPE_OPTIONS = {
    "formats": ["rawHtml"],
    "onlyMainContent": False,
    "proxy": "basic",
    "maxAge": 0,
    "storeInCache": False,
}


class FirecrawlError(RuntimeError):
    """The server could not be reached, or did not return the page. ``status`` is the HTTP
    status the site answered FireCrawl with, when the server reported one."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class Page:
    """What FireCrawl got from the site."""

    html: str
    status: int | None
    final_url: str | None
    content_type: str | None


def configured() -> bool:
    """True when a person has named a FireCrawl server in the environment."""
    return bool(os.environ.get("FIRECRAWL_API_URL") and os.environ.get("FIRECRAWL_API_KEY"))


def endpoint() -> str:
    base = os.environ.get("FIRECRAWL_API_URL", "").rstrip("/")
    if not base or not os.environ.get("FIRECRAWL_API_KEY"):
        raise FirecrawlError(
            "FireCrawl is not configured: a person sets FIRECRAWL_API_URL and FIRECRAWL_API_KEY in the environment"
        )
    return base + "/mcp"


class _Session:
    """One MCP session over streamable HTTP: JSON-RPC requests, answers as JSON or as events."""

    def __init__(self, url: str, user_agent: str, timeout: int) -> None:
        self.url = url
        self.timeout = timeout
        self.headers = {
            "Authorization": "Bearer " + os.environ.get("FIRECRAWL_API_KEY", ""),
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": user_agent,
        }
        self.session_id: str | None = None
        self.next_id = 1

    def send(self, method: str, params: dict | None = None, *, notify: bool = False) -> dict | None:
        body: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            body["params"] = params
        if not notify:
            body["id"] = self.next_id
            self.next_id += 1
        headers = dict(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                kind = (resp.headers.get("Content-Type") or "") if resp.headers else ""
                self.session_id = (resp.headers.get("Mcp-Session-Id") if resp.headers else None) or self.session_id
        except urllib.error.HTTPError as exc:
            raise FirecrawlError(f"the FireCrawl server answered {exc.code} to {method}") from None
        except (urllib.error.URLError, OSError) as exc:
            raise FirecrawlError(f"the FireCrawl server could not be reached: {exc}") from None
        if notify:
            return None
        return _answer(raw, kind, body["id"])


def _answer(raw: str, kind: str, wanted: int) -> dict:
    """The JSON-RPC answer with id ``wanted``, from a JSON body or from a stream of events."""
    if "event-stream" in kind or raw.lstrip().startswith(("event:", "data:", "id:")):
        messages = []
        for line in raw.splitlines():
            if line.startswith("data:"):
                try:
                    messages.append(json.loads(line[5:]))
                except json.JSONDecodeError:
                    continue
    else:
        try:
            messages = [json.loads(raw)] if raw.strip() else []
        except json.JSONDecodeError:
            messages = []
    for message in messages:
        if isinstance(message, dict) and message.get("id") == wanted:
            if "error" in message:
                raise FirecrawlError(f"the FireCrawl server returned an error: {message['error']}")
            return message.get("result") or {}
    raise FirecrawlError("the FireCrawl server's answer could not be read")


def scrape(url: str, *, user_agent: str, timeout: int = 180) -> Page:
    """The HTML a browser ends up with at ``url``, as FireCrawl reports it.

    Raises FirecrawlError when the server cannot be reached or reports a failure. The caller
    decides what the site's status code, the final address and the content type mean.
    """
    session = _Session(endpoint(), user_agent, timeout)
    session.send(
        "initialize",
        {"protocolVersion": PROTOCOL, "capabilities": {}, "clientInfo": {"name": "lawlibrary", "version": "1"}},
    )
    session.send("notifications/initialized", notify=True)
    result = session.send("tools/call", {"name": "firecrawl_scrape", "arguments": {"url": url, **SCRAPE_OPTIONS}})
    texts = [c.get("text", "") for c in result.get("content", []) if isinstance(c, dict) and c.get("type") == "text"]
    if result.get("isError"):
        raise FirecrawlError(f"FireCrawl could not read {url}: {' '.join(texts)[:300]}")
    try:
        data = json.loads(texts[0])
    except (IndexError, json.JSONDecodeError):
        raise FirecrawlError(f"FireCrawl's answer for {url} could not be read") from None
    if isinstance(data, dict) and isinstance(data.get("data"), dict):  # some servers wrap it
        data = data["data"]
    meta = data.get("metadata") or {}
    status = meta.get("statusCode")
    html = data.get("rawHtml")
    if html is None:
        raise FirecrawlError(f"FireCrawl's answer for {url} holds no HTML", status if isinstance(status, int) else None)
    return Page(
        html=html,
        status=status if isinstance(status, int) else None,
        final_url=meta.get("url") or meta.get("sourceURL"),
        content_type=meta.get("contentType"),
    )
