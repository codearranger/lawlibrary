"""Helpers shared by pullers: polite fetching, HTML-to-text, safety rails, document writing.

The rails exist because a puller can pass a structural count and still produce unsafe text:

  fetch_source()     asks the site's robots.txt first and keeps to its crawl delay. A redirect
                     to a different page stops the puller, so an error page served with
                     status 200 is never read as the source.
  between()          both boundary markers must be present, so a missing end marker cannot
                     silently pull in the rest of the page.
  require_handled()  links, strike-through, insertions, italics, footnote marks and tables
                     often carry legal meaning (superseded or amended text). A puller must
                     say how it treats each kind that occurs, or it refuses to run.
  verbatim_check()   the document's words must be an in-order subsequence of the source
                     fragment's words, with no long passage left out. It reads the source
                     through a different code path from the one that builds the document.
  build_document()   runs the check, counts headings, fingerprints the source, and writes.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import asdict, dataclass
from datetime import date, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

import yaml

from .library import CORPUS_FILE, LIBRARY_DIR, NOTES_HEADING, TEXT_HEADING, load_yaml, owner_of

DEFAULT_USER_AGENT = "lawlibrary-puller/0.2"


class LayoutError(RuntimeError):
    """The source no longer looks the way the puller expects. Nothing should be written."""


class FetchError(RuntimeError):
    """A page could not be fetched. ``status`` is the HTTP status of the last attempt, if any."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def user_agent() -> str:
    """Generic by default. Set LAWLIBRARY_USER_AGENT to identify yourself to a publisher."""
    return os.environ.get("LAWLIBRARY_USER_AGENT") or DEFAULT_USER_AGENT


# --------------------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------------------


@dataclass
class Source:
    """One fetched page plus the HTTP validators a later refresh can compare against."""

    url: str
    text: str
    etag: str | None = None
    last_modified: str | None = None  # ISO 8601, UTC
    final_url: str | None = None  # where the request ended up, when the server redirected it


def _iso_http_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def _cache_file(url: str) -> Path | None:
    """Development aid: with LAWLIBRARY_HTTP_CACHE set to a directory, each URL is fetched once."""
    root = os.environ.get("LAWLIBRARY_HTTP_CACHE")
    return Path(root) / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".json") if root else None


def same_page(a: str, b: str) -> bool:
    """True when two URLs name the same page, give or take the scheme, ``www.`` and a final slash."""
    pa, pb = urllib.parse.urlsplit(a), urllib.parse.urlsplit(b)

    def host(netloc: str) -> str:
        return netloc.lower().removeprefix("www.")

    return host(pa.netloc) == host(pb.netloc) and pa.path.rstrip("/") == pb.path.rstrip("/") and pa.query == pb.query


def fetch_source(
    url: str,
    *,
    encoding: str | None = None,
    retries: int = 3,
    timeout: int = 60,
    delay: float = 0.0,
    allow_redirect: bool = False,
    robots: bool = True,
    quiet: bool = False,
) -> Source:
    """GET a URL. Retries with backoff on network and server errors, and raises FetchError when
    they all fail. A 4xx answer is final and is not retried (408, 425 and 429 are).

    The site's robots.txt is asked first: a page it disallows for this client is not fetched
    (LayoutError). ``robots=False`` is for robots.txt itself.

    ``delay`` is the least number of seconds to leave between two requests to the same site,
    for a puller that walks many pages: fetch them one after another, never in parallel. A
    longer Crawl-delay in the site's robots.txt takes its place.

    A redirect to a different page is refused unless ``allow_redirect`` is set. Some sites
    answer a request they do not like with a redirect to an error page that returns 200, and a
    moved page means the puller's recorded source URL is out of date. Either way the puller
    should stop.
    """
    cached = _cache_file(url)
    if cached is not None and cached.exists():
        return Source(**json.loads(cached.read_text(encoding="utf-8")))
    host = urllib.parse.urlsplit(url).netloc.lower()
    if robots:
        rules = _robots(url)
        if not rules.can_fetch(user_agent(), url):
            raise LayoutError(f"robots.txt on {host} does not allow this client to fetch {url}")
        asked = rules.crawl_delay(user_agent())
        delay = max(delay, float(asked or 0))
    last: Exception | None = None
    status: int | None = None
    for attempt in range(retries):
        try:
            _pace(host, delay)
            req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                final = resp.geturl()
                enc = encoding or resp.headers.get_content_charset() or "utf-8"
                etag = resp.headers.get("ETag")
                modified = _iso_http_date(resp.headers.get("Last-Modified"))
            moved = final if final and not same_page(url, final) else None
            if moved and not allow_redirect:
                raise LayoutError(
                    f"{url} redirects to {moved}. If the page moved, update the puller's URL; if this is "
                    "an error page, the site may be refusing this client (see LAWLIBRARY_USER_AGENT)."
                )
            try:
                text = raw.decode(enc)
            except UnicodeDecodeError:
                text = raw.decode("cp1252", errors="replace")
            source = Source(url=url, text=text, etag=etag, last_modified=modified, final_url=moved)
            if cached is not None:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(json.dumps(asdict(source)), encoding="utf-8")
            return source
        except LayoutError:
            raise
        except Exception as exc:  # noqa: BLE001 - report and retry any fetch failure
            last = exc
            status = exc.code if isinstance(exc, urllib.error.HTTPError) else None
            final = status is not None and 400 <= status < 500 and status not in (408, 425, 429)
            if not quiet:
                attempts = "" if final else f" ({attempt + 1}/{retries})"
                print(f"  fetch failed{attempts} {url}: {exc}", file=sys.stderr)
            if final:
                break
            if attempt + 1 < retries:
                time.sleep(2 ** attempt)
        finally:
            _LAST_REQUEST[host] = time.monotonic()
    raise FetchError(f"could not fetch {url}: {last}", status)


def fetch(url: str, **kwargs) -> str:
    return fetch_source(url, **kwargs).text


_ROBOTS: dict[str, urllib.robotparser.RobotFileParser] = {}
_LAST_REQUEST: dict[str, float] = {}  # host -> time.monotonic() of the last request to it


def _pace(host: str, gap: float) -> None:
    """Sleep until ``gap`` seconds have passed since the last request to ``host``."""
    last = _LAST_REQUEST.get(host)
    if gap > 0 and last is not None:
        wait = last + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)


def _robots(url: str) -> urllib.robotparser.RobotFileParser:
    """The site's robots.txt, read once per run.

    A site that answers 4xx has no robots.txt, and nothing is disallowed. A site whose
    robots.txt cannot be read for any other reason (a server error, no connection) is not
    fetched from: its rules are unknown. That is RFC 9309, section 2.3.1.
    """
    parts = urllib.parse.urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"
    if site not in _ROBOTS:
        parser = urllib.robotparser.RobotFileParser()
        try:
            text = fetch_source(site + "/robots.txt", retries=2, allow_redirect=True, robots=False, quiet=True).text
        except FetchError as exc:
            if exc.status is None or not 400 <= exc.status < 500:
                raise FetchError(f"could not read {site}/robots.txt, so nothing is fetched from that site: {exc}", exc.status) from None
            text = ""
        parser.parse(text.splitlines())
        delay = parser.crawl_delay(user_agent())
        if delay:
            print(f"  {parts.netloc} asks for {delay} s between requests (robots.txt Crawl-delay)")
        _ROBOTS[site] = parser
    return _ROBOTS[site]


def robots_allowed(url: str) -> bool:
    """True when the site's robots.txt lets this client fetch the URL. fetch_source() asks for
    itself; this is for a puller that wants to know before it starts."""
    return _robots(url).can_fetch(user_agent(), url)


def between(text: str, start: str, end: str, *, after: int = 0) -> str:
    """Return ``text`` from ``start`` up to (not including) ``end``. Both must be present."""
    i = text.find(start, after)
    if i == -1:
        raise LayoutError(f"start marker not found: {start[:60]!r}")
    j = text.find(end, i + len(start))
    if j == -1:
        raise LayoutError(f"end marker not found: {end[:60]!r}")
    return text[i:j]


# --------------------------------------------------------------------------------------
# Markup that can carry legal meaning
# --------------------------------------------------------------------------------------

REPORTED_TAGS = ("a", "del", "s", "strike", "ins", "u", "em", "i", "sup", "sub", "table", "img")
_STRIKE_TAGS = {"del", "s", "strike"}


def markup_census(fragment: str) -> dict[str, int]:
    """Count the tags in REPORTED_TAGS that occur in an HTML fragment (``a`` only with href)."""
    counts: dict[str, int] = {}
    for m in re.finditer(r"<([a-zA-Z][a-zA-Z0-9]*)\b([^>]*)>", fragment):
        tag = m.group(1).lower()
        if tag not in REPORTED_TAGS:
            continue
        if tag == "a" and not re.search(r"\bhref\s*=", m.group(2), re.IGNORECASE):
            continue
        counts[tag] = counts.get(tag, 0) + 1
    return counts


def require_handled(fragment: str, handled: dict[str, str]) -> dict[str, str]:
    """Refuse to continue if the source uses meaningful markup the puller has not accounted for.

    ``handled`` maps a tag to one sentence saying what the puller does with it. Returns the
    entries for tags that actually occur, ready to record as ``markup`` in corpus.yaml.
    """
    census = markup_census(fragment)
    missing = sorted(t for t in census if t not in handled)
    if missing:
        detail = ", ".join(f"<{t}> x{census[t]}" for t in missing)
        raise LayoutError(
            f"source uses markup this puller does not account for: {detail}. "
            "Look at what it marks (amended text? repealed text? footnotes?) and add it to the "
            "puller's handled-markup table."
        )
    return {t: handled[t] for t in sorted(census)}


# --------------------------------------------------------------------------------------
# HTML to paragraphs
# --------------------------------------------------------------------------------------

_BLOCK_TAGS = {
    "p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6",
    "table", "ul", "ol", "section", "article", "hr", "blockquote",
}

LinkFn = Callable[[str, str], "str | None"]

# Invisible formatting characters: soft hyphen, zero width space, byte order mark. Like runs
# of white space they are layout, not text, and they break searching, so they are removed.
_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\ufeff"))


class _TextExtractor(HTMLParser):
    """Convert an HTML fragment into paragraphs of plain text.

    Block-level tags become paragraph breaks. ``<li>`` items inside an ``<ol>`` are numbered
    (or lettered) so enumerated paragraphs keep their numbers. Table cells are separated with
    `` | ``. With ``link``, an ``<a href>`` becomes ``[text](target)`` when the function returns
    a target. With ``strike``, struck text becomes ``~~text~~``.
    """

    def __init__(self, link: LinkFn | None = None, strike: bool = True,
                 mark: dict[str, tuple[str, str]] | None = None) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.lists: list[list] = []  # stack of [kind, counter]
        self.spans: list[tuple[str, int, str | None]] = []  # (tag, index into parts, href)
        self.cells = 0
        self.rows = 0  # depth of open <tr>
        self.skip = 0
        self.link = link
        self.strike = strike
        self.mark = mark or {}

    def _break(self, tag: str) -> None:
        # A table row is one paragraph: blocks inside a cell do not split it.
        self.parts.append(" " if self.rows and tag not in ("tr", "table") else "\n\n")

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
            return
        if tag == "tr":
            self.parts.append("\n\n")
            self.rows += 1
            self.cells = 0
        elif tag in _BLOCK_TAGS:
            self._break(tag)
        if tag in self.mark:
            self.parts.append(self.mark[tag][0])
        if tag in ("td", "th"):
            if self.cells:
                self.parts.append(" | ")
            self.cells += 1
        elif tag == "ol":
            cls = dict(attrs).get("class") or ""
            self.lists.append(["alpha" if "latin" in cls or "alpha" in cls else "num", 0])
        elif tag == "ul":
            self.lists.append(["bullet", 0])
        elif tag == "li" and self.lists:
            lst = self.lists[-1]
            lst[1] += 1
            if lst[0] == "num":
                self.parts.append(f"{lst[1]}. ")
            elif lst[0] == "alpha":
                self.parts.append(f"{chr(ord('a') + lst[1] - 1)}. ")
            else:
                self.parts.append("- ")
        elif tag == "a" and self.link is not None:
            href = dict(attrs).get("href")
            if href:
                self.spans.append(("a", len(self.parts), href))
        elif tag in _STRIKE_TAGS and self.strike:
            self.spans.append((tag, len(self.parts), None))

    def _close_span(self, tag: str) -> None:
        for n in range(len(self.spans) - 1, -1, -1):
            if self.spans[n][0] == tag:
                _, start, href = self.spans.pop(n)
                raw = "".join(self.parts[start:])
                text = raw.strip()
                if not text:
                    return
                lead = raw[: len(raw) - len(raw.lstrip())]
                trail = raw[len(raw.rstrip()) :]
                if tag == "a":
                    target = self.link(href, " ".join(text.split())) if self.link else None
                    if not target:
                        return
                    wrap = lambda piece: f"[{piece}]({target})"  # noqa: E731
                else:
                    wrap = lambda piece: f"~~{piece}~~"  # noqa: E731
                # A span that crosses a paragraph break is marked paragraph by paragraph.
                pieces = re.split(r"(\n\n+)", text)
                marked = "".join(p if not p.strip() else wrap(p.strip()) for p in pieces)
                self.parts[start:] = [lead + marked + trail]
                return

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
            return
        if tag == "a" and self.link is not None:
            self._close_span("a")
        elif tag in _STRIKE_TAGS and self.strike:
            self._close_span(tag)
        if tag in self.mark:
            self.parts.append(self.mark[tag][1])
        if tag in ("ol", "ul") and self.lists:
            self.lists.pop()
        if tag == "tr":
            self.rows = max(0, self.rows - 1)
            self.parts.append("\n\n")
        elif tag in _BLOCK_TAGS:
            self._break(tag)

    def handle_data(self, data):
        if not self.skip:
            # Only tags make paragraph breaks, as in a browser: a blank line inside running
            # text, or between the cells of a table row, is just white space.
            self.parts.append(re.sub(r"\s+", " ", data.translate(_INVISIBLE)))


def html_to_paragraphs(
    fragment: str,
    *,
    link: LinkFn | None = None,
    strike: bool = True,
    mark: dict[str, tuple[str, str]] | None = None,
) -> list[str]:
    """Return non-empty, whitespace-normalized paragraphs from an HTML fragment.

    ``link(href, text)`` may return a link target to keep the anchor as a Markdown link, or
    None to keep only its text. ``mark`` maps a tag to (open, close) strings written around
    its content, so a puller can see where the source used that tag (see ``marked_spans``).
    """
    parser = _TextExtractor(link=link, strike=strike, mark=mark)
    parser.feed(fragment)
    parser.close()
    text = "".join(parser.parts).replace("\xa0", " ")
    paras = []
    for chunk in re.split(r"\n\s*\n", text):
        chunk = re.sub(r"\s+", " ", chunk).strip()
        if chunk:
            paras.append(chunk)
    return paras


# Private-use characters for ``mark``: they cannot occur in law text and are easy to remove.
ITALIC = ("\ue000", "\ue001")
BOLD = ("\ue002", "\ue003")


def marked_spans(paragraphs: list[str], marks: tuple[str, str]) -> list[tuple[str, list[str]]]:
    """Take marker characters back out of paragraphs produced with ``mark``.

    Returns ``(paragraph without these markers, [text of each marked span in it])`` per
    paragraph. A span that runs across a paragraph break is reported in each paragraph it
    touches. Other marker pairs are left in place.
    """
    open_, close = marks
    out: list[tuple[str, list[str]]] = []
    depth = 0
    for para in paragraphs:
        clean: list[str] = []
        buf: list[str] = []
        pieces: list[str] = []
        for ch in para:
            if ch == open_:
                depth += 1
            elif ch == close:
                depth = max(0, depth - 1)
                if depth == 0:
                    pieces.append("".join(buf))
                    buf = []
            else:
                clean.append(ch)
                if depth:
                    buf.append(ch)
        if buf:
            pieces.append("".join(buf))
        text = re.sub(r"\s+", " ", "".join(clean)).strip()
        out.append((text, [re.sub(r"\s+", " ", x).strip() for x in pieces if x.strip()]))
    return out


@dataclass
class Para:
    """One paragraph plus where the source used italics and bold in it."""

    text: str
    italic: list[str]
    bold: list[str]


def annotated_paragraphs(fragment: str, *, link: LinkFn | None = None, strike: bool = True) -> list[Para]:
    """``html_to_paragraphs`` that also reports the italic and bold spans of each paragraph.

    Publishers often use italics for superseded text and bold for editorial labels, so a
    puller needs to see them to keep operative text and annotations apart.
    """
    raw = html_to_paragraphs(
        fragment, link=link, strike=strike, mark={"em": ITALIC, "i": ITALIC, "strong": BOLD, "b": BOLD}
    )
    italic = marked_spans(raw, ITALIC)
    bold = marked_spans([text for text, _ in italic], BOLD)
    drop = str.maketrans("", "", "".join(ITALIC + BOLD))
    out = []
    for (_, it), (text, bo) in zip(italic, bold):
        if text:
            out.append(Para(text, [x.translate(drop).strip() for x in it if x.translate(drop).strip()], bo))
    return out


def strip_tags(fragment: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment)).translate(_INVISIBLE)
    return re.sub(r"\s+", " ", text).replace("\xa0", " ").strip()


def split_by_headings(fragment: str, tags: tuple[str, ...] = ("h2", "h3")) -> list[tuple[str, str, str]]:
    """Split an HTML fragment at the given heading tags.

    Returns ``(tag, heading_text, following_html)`` tuples in document order. Content before
    the first heading is returned with tag ``""``.
    """
    pattern = re.compile(
        r"<(" + "|".join(tags) + r")\b[^>]*>(.*?)</\1\s*>", re.IGNORECASE | re.DOTALL
    )
    out: list[tuple[str, str, str]] = []
    pos = 0
    cur_tag, cur_head = "", ""
    for m in pattern.finditer(fragment):
        out.append((cur_tag, cur_head, fragment[pos : m.start()]))
        cur_tag, cur_head = m.group(1).lower(), strip_tags(m.group(2))
        pos = m.end()
    out.append((cur_tag, cur_head, fragment[pos:]))
    return [o for o in out if o[0] or o[2].strip()]


# --------------------------------------------------------------------------------------
# Verbatim check
# --------------------------------------------------------------------------------------


def plain_text(fragment: str) -> str:
    """Text of an HTML fragment by regular expression, independent of ``html_to_paragraphs``."""
    fragment = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", fragment)
    fragment = re.sub(r"(?s)<!--.*?-->", " ", fragment)
    text = html.unescape(re.sub(r"<[^>]+>", " ", fragment)).translate(_INVISIBLE)
    return re.sub(r"\s+", " ", text).replace("\xa0", " ").strip()


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower(), flags=re.UNICODE)


_LIST_MARKER = re.compile(r"^(?:\d+|[a-z])\. |^- ")
_LINK_TARGET = re.compile(r"\]\([^)\s]*\)")


def _content_words(paragraph: str) -> list[str]:
    """Words of a document paragraph, without what the extractor itself adds."""
    paragraph = _LIST_MARKER.sub("", paragraph, count=1)
    paragraph = _LINK_TARGET.sub("]", paragraph)
    return _words(paragraph)


def verbatim_check(
    source_text: str,
    paragraphs: list[str],
    *,
    min_coverage: float = 0.9,
    max_gap: int = 40,
) -> dict:
    """Check that the document text is the source text and nothing else.

    1. Nothing invented or reordered: every word of ``paragraphs`` appears in ``source_text``
       in the same order.
    2. Nothing dropped: no run of more than ``max_gap`` consecutive source words is missing,
       and at least ``min_coverage`` of the source words are present. Source headings that
       became our headings are the expected short gaps.

    Raises LayoutError on failure. Returns the measured figures on success.
    """
    src = _words(source_text)
    doc = [w for p in paragraphs for w in _content_words(p)]
    if not src:
        raise LayoutError("verbatim check: source fragment has no text")
    if not doc:
        raise LayoutError("verbatim check: document has no text")

    matched_at: list[int] = []
    pos = 0
    for n, word in enumerate(doc):
        try:
            pos = src.index(word, pos)
        except ValueError:
            context = " ".join(doc[max(0, n - 8) : n + 4])
            raise LayoutError(
                f"verbatim check: document word {word!r} (#{n}) is not in the source at this point; "
                f"text was invented, altered or reordered near: ...{context}..."
            ) from None
        matched_at.append(pos)
        pos += 1

    longest, where = 0, 0
    prev = -1
    for at in matched_at + [len(src)]:
        gap = at - prev - 1
        if gap > longest:
            longest, where = gap, prev + 1
        prev = at
    coverage = len(doc) / len(src)
    if longest > max_gap:
        raise LayoutError(
            f"verbatim check: {longest} consecutive source words are missing from the document, "
            f"starting: {' '.join(src[where : where + 14])}..."
        )
    if coverage < min_coverage:
        raise LayoutError(f"verbatim check: document holds {coverage:.1%} of the source words (minimum {min_coverage:.0%})")
    return {"source_words": len(src), "document_words": len(doc), "coverage": round(coverage, 4), "longest_gap": longest}


# --------------------------------------------------------------------------------------
# Writing
# --------------------------------------------------------------------------------------


def today() -> str:
    return date.today().isoformat()


def verbatim_notice(source_name: str, *extra: str) -> str:
    lines = [
        f"> Verbatim text from {source_name}. Headings are added for navigation;",
        "> the text under each heading is reproduced as published. NOT LEGAL ADVICE:",
        "> verify against the official source before relying on it.",
    ]
    lines += [f"> {line}" for line in extra]
    return "\n".join(lines)


def notes_heading() -> str:
    """Heading line that must precede superseded text, editorial notes and other non-operative material."""
    return f"#### {NOTES_HEADING}"


def text_heading() -> str:
    """Heading line that marks the return to operative text after notes, when no ## or ### heading does."""
    return f"#### {TEXT_HEADING}"


def write_document(path: Path, frontmatter: dict, body: str) -> None:
    """Write a Markdown document with YAML frontmatter."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fm = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True, width=1000).strip()
    path.write_text(f"---\n{fm}\n---\n\n{body.rstrip()}\n", encoding="utf-8")
    print(f"  wrote {path} ({path.stat().st_size:,} bytes)")


def expect_edges(lines: list[str], *, first: str | None = None, last: str | None = None) -> None:
    """Assert how the text begins and ends, so a moved boundary cannot pass unnoticed."""
    content = [line for line in lines if not line.startswith("#")]
    if first is not None and not (content and content[0].startswith(first)):
        raise LayoutError(f"text does not begin with {first!r}; got {content[0][:60] if content else ''!r}")
    if last is not None and not (content and content[-1].endswith(last)):
        raise LayoutError(f"text does not end with {last!r}; got {content[-1][-60:] if content else ''!r}")


@dataclass
class Draft:
    """A verified document that has not been written yet."""

    path: Path
    frontmatter: dict
    body: str


def build_document(
    corpus_dir: Path,
    stem: str,
    *,
    title: str,
    citation: str,
    doc_type: str,
    text_status: str,
    language: str,
    sources: list[Source],
    fragments: list[str],
    lines: list[str],
    header: list[str],
    notice: str,
    source_updated: str | None = None,
    currency_note: str | None = None,
    notes: str | None = None,
    verify_text: str | None = None,
    min_coverage: float = 0.9,
    max_gap: int = 40,
    record_validators: bool = True,
    library_dir: Path = LIBRARY_DIR,
) -> Draft:
    """Verify and fingerprint one document. Nothing is written until ``write_corpus``.

    ``lines`` are the body: heading lines (``## ``, ``### ``, ``#### ``) and verbatim
    paragraphs. ``fragments`` are the bounded pieces of source HTML the text came from; they
    are what the verbatim check reads and what ``source_sha256`` fingerprints. Pass
    ``verify_text`` when the comparison text has to be bounded some other way. Set
    ``record_validators`` to False when the server's ETag and Last-Modified only say when the
    page was generated, so recording them would change the file on every run.
    """
    content = []
    for line in lines:
        if re.match(r"#{2,4} \S", line):
            continue
        if line.startswith("#"):
            raise LayoutError(f"a text paragraph starts with '#', which would read as a heading: {line[:60]!r}")
        content.append(line)
    stats = verbatim_check(
        verify_text if verify_text is not None else " ".join(plain_text(f) for f in fragments),
        content,
        min_coverage=min_coverage,
        max_gap=max_gap,
    )
    print(f"  verbatim check passed: {stats}")

    corpus_id = corpus_dir.relative_to(library_dir).as_posix()
    jurisdiction, court = owner_of(corpus_id)
    digest = hashlib.sha256()
    for fragment in fragments:
        digest.update(fragment.encode("utf-8"))
    retrieved = today()

    frontmatter: dict = {
        "id": f"{corpus_id}/{stem}",
        "title": title,
        "citation": citation,
        "jurisdiction": jurisdiction,
    }
    if court:
        frontmatter["court"] = court
    frontmatter.update(
        {
            "corpus": corpus_id,
            "type": doc_type,
            "text_status": text_status,
            "language": language,
            "source_url": sources[0].url,
        }
    )
    if 1 < len(sources) <= 5:
        frontmatter["source_urls"] = [s.url for s in sources]
    elif len(sources) > 5:
        frontmatter["source_pages"] = len(sources)
    frontmatter["retrieved"] = retrieved
    frontmatter["source_updated"] = source_updated
    if currency_note:
        frontmatter["currency_note"] = currency_note
    frontmatter["source_sha256"] = digest.hexdigest()
    if len(sources) == 1 and record_validators:
        if sources[0].etag:
            frontmatter["source_etag"] = sources[0].etag
        if sources[0].last_modified:
            frontmatter["source_last_modified"] = sources[0].last_modified
    frontmatter.update(
        {
            "verbatim": True,
            "divisions": sum(1 for line in lines if line.startswith("## ")),
            "units": sum(1 for line in lines if line.startswith("### ")),
        }
    )
    if notes:
        frontmatter["notes"] = notes

    head = [f"# {title}", "", f"- Citation: {citation}", *[f"- {h}" for h in header], f"- Retrieved: {retrieved}", "", notice, ""]
    return Draft(corpus_dir / f"{stem}.md", frontmatter, "\n".join(head) + "\n" + "\n\n".join(lines))


def write_corpus(corpus_dir: Path, drafts: list[Draft], **fields) -> None:
    """Write every draft, drop documents the puller no longer produces, and update corpus.yaml.

    Call it once, after every document has been built, so a failed check leaves the corpus
    untouched. ``retrieved`` and ``documents`` are filled in.
    """
    if not drafts:
        raise LayoutError("no documents to write")
    keep = {d.path.resolve() for d in drafts}
    for stale in sorted(corpus_dir.rglob("*.md")):
        if stale.name != "README.md" and stale.resolve() not in keep:
            stale.unlink()
            print(f"  removed {stale} (no longer produced)")
    for d in drafts:
        write_document(d.path, d.frontmatter, d.body)
    update_corpus(
        corpus_dir,
        retrieved=today(),
        documents=[d.path.relative_to(corpus_dir).as_posix() for d in drafts],
        **fields,
    )


def run(main: Callable[[], int]) -> int:
    """Run a puller's main(); a layout or fetch problem prints one line and exits 1 with nothing written."""
    try:
        return main()
    except (LayoutError, RuntimeError) as exc:
        print(f"REFUSING TO WRITE: {exc}", file=sys.stderr)
        return 1


CORPUS_KEYS = (
    "id", "title", "jurisdiction", "court", "type", "authority", "description", "source_urls", "license",
    "text_status", "source_updated", "currency_note", "retrieved", "puller", "status", "coverage_notes",
    "unit_heading", "markup", "documents",
)


def update_corpus(corpus_dir: Path, **fields) -> None:
    """Update fields in corpus.yaml, keeping the keys in their usual order."""
    cfile = corpus_dir / CORPUS_FILE
    data = load_yaml(cfile)
    data.update(fields)
    data = {k: data[k] for k in (*CORPUS_KEYS, *[k for k in data if k not in CORPUS_KEYS]) if k in data}
    cfile.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8"
    )
    print(f"  updated {cfile}")
