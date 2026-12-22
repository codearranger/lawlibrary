"""Helpers shared by pullers: polite fetching, HTML-to-text, safety rails, document writing.

The rails exist because a puller can pass a structural count and still produce unsafe text:

  fetch_source()     asks the site's robots.txt first and keeps to its crawl delay. It stops
                     when the site reserves a use the library makes of a page (a
                     Content-Signal that says no, ai-train aside) or turns an AI reader
                     away from the page. Every process on the machine takes
                     turns at one site. A redirect to a different page stops the puller, so
                     an error page served with status 200 is never read as the source.
                     With via="firecrawl" a page a browser has to build is read through a
                     FireCrawl server, behind the same rules and one more: robots.txt must
                     not close the page to FireCrawl's own reader. A ZIP archive that holds
                     one text file is read as that file.
  between()          both boundary markers must be present, so a missing end marker cannot
                     silently pull in the rest of the page.
  require_handled()  links, strike-through, insertions, italics, footnote marks and tables
                     often carry legal meaning (superseded or amended text). A puller must
                     say how it treats each kind that occurs, or it refuses to run.
  verbatim_check()   every paragraph must be one unbroken run of the source, character for
                     character (only white space is not compared), and source text the
                     document passes over must have become a heading or be named by the
                     puller. It reads the source through a different code path from the
                     one that builds the document.
  build_document()   runs the check, counts headings, fingerprints the source, and writes.
  pdf_text()         a PDF is read by two libraries that must agree. Struck and underlined
                     text, colour, pictures, links, notes and form fields are counted, and a
                     puller must say how it treats each kind that occurs. A scan, an
                     encrypted file and a file cut short are refused.
"""

from __future__ import annotations

import base64
import contextlib
import difflib
import hashlib
import html
import io
import itertools
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import zipfile
import zlib
from dataclasses import asdict, dataclass
from datetime import date, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable, Sequence

import yaml

try:  # not on Windows: there the turns below are kept by the clock alone
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

from . import firecrawl, pdf
from .library import CORPUS_FILE, LIBRARY_DIR, NOTES_HEADING, TEXT_HEADING, load_yaml, owner_of

DEFAULT_USER_AGENT = "lawlibrary-puller/0.2"

# The ways fetch_source can read a page: a plain request, or through FireCrawl.
VIAS = ("direct", "firecrawl")

# The least time between two requests to one site, whoever on this machine makes them.
MIN_GAP = 1.0

# Client names that robots.txt files use for AI readers: crawlers that collect text for
# models, and agents that read a page for the person they work for. The library is read by
# AI agents, so a page that a site closes to one of these is closed to a puller as well.
AI_READERS = (
    "ClaudeBot", "Claude-User", "Claude-SearchBot", "Claude-Web", "anthropic-ai",
    "GPTBot", "ChatGPT-User", "OAI-SearchBot",
    "Google-Extended", "Applebot-Extended", "Amazonbot", "Bytespider", "CCBot",
    "PerplexityBot", "Perplexity-User", "meta-externalagent", "cohere-ai",
)


# Content-Signal uses the library does not make. It trains no model, so a publisher that
# reserves its pages from training (ai-train=no) has not reserved them from a puller. The
# signal is still reported by the probe and recorded with the corpus.
USES_NOT_MADE = frozenset({"ai-train"})


class LayoutError(RuntimeError):
    """The source no longer looks the way the puller expects. Nothing should be written."""


class FetchError(RuntimeError):
    """A page could not be fetched. ``status`` is the HTTP status of the last attempt, if any."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def user_agent() -> str:
    """Generic by default. A person sets LAWLIBRARY_USER_AGENT to identify themselves to a
    publisher. An agent does not set it, and never changes the name to get past a refusal."""
    return os.environ.get("LAWLIBRARY_USER_AGENT") or DEFAULT_USER_AGENT


# --------------------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------------------


@dataclass
class Source:
    """One fetched page plus the HTTP validators a later refresh can compare against.

    When the server sent a PDF, ``data`` holds the file and ``text`` is empty: a PDF is read
    with ``pdf_text``, never as a page of text.
    """

    url: str
    text: str
    etag: str | None = None
    last_modified: str | None = None  # ISO 8601, UTC
    final_url: str | None = None  # where the request ended up, when the server redirected it
    data: bytes | None = None  # the file itself, when it is a PDF
    via: str | None = None  # "firecrawl" when FireCrawl read the page; None for a plain request


def is_pdf(raw: bytes) -> bool:
    """True when a file begins the way a PDF does."""
    return raw[:1024].lstrip(b"\xef\xbb\xbf \t\r\n\x00").startswith(b"%PDF-")


# The most a file inside an archive may hold. The largest title of the United States Code is
# well under it, and a file made to fill the memory is not.
MAX_UNPACKED = 200_000_000


def is_zip(raw: bytes) -> bool:
    """True when a file begins the way a ZIP archive with something in it does."""
    return raw.startswith(b"PK\x03\x04")


def unzip_one(raw: bytes, url: str) -> bytes:
    """The one file inside a ZIP archive, as some publishers offer the whole of a text.

    Nothing is written to disk. An archive that holds more than one file, a damaged or an
    encrypted one, and one whose file is larger than MAX_UNPACKED are refused (LayoutError): a
    puller has to know which text it read, and that it read all of it.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            files = [entry for entry in archive.infolist() if not entry.is_dir()]
            if len(files) != 1:
                raise LayoutError(f"{url} is an archive of {len(files)} files. Only an archive that holds one file is read")
            if files[0].file_size > MAX_UNPACKED:
                raise LayoutError(f"{url} is an archive whose file holds {files[0].file_size:,} bytes, more than is read")
            inside = archive.read(files[0])  # checks the file against its checksum
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, zlib.error) as exc:
        if isinstance(exc, LayoutError):
            raise
        raise LayoutError(f"{url} is an archive that cannot be read: {exc}") from None
    if is_pdf(inside) or is_zip(inside) or b"\x00" in inside[:1024]:
        raise LayoutError(f"{url} is an archive whose file {files[0].filename!r} is not a page of text")
    return inside


def write_cached(path: Path, source: Source) -> None:
    """Keep one fetched page or file. A file's bytes are kept in base64, since the cache is JSON."""
    entry = asdict(source)
    data = entry.pop("data")
    if data is not None:
        entry["data_b64"] = base64.b64encode(data).decode("ascii")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entry), encoding="utf-8")


def read_cached(path: Path) -> Source:
    """A page or file that ``write_cached`` kept."""
    entry = json.loads(path.read_text(encoding="utf-8"))
    data = entry.pop("data_b64", None)
    return Source(**entry, data=None if data is None else base64.b64decode(data))


def _iso_http_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return None


def cache_name(url: str) -> str:
    """The name of the file that a cache directory keeps one URL in."""
    return hashlib.sha256(url.encode()).hexdigest()[:24] + ".json"


def _cache_file(url: str) -> Path | None:
    """Development aid: with LAWLIBRARY_HTTP_CACHE set to a directory, each URL is fetched once."""
    root = os.environ.get("LAWLIBRARY_HTTP_CACHE")
    return Path(root) / cache_name(url) if root else None


@contextlib.contextmanager
def cache_at(directory: Path | str):
    """Keep the pages fetched inside the block in ``directory`` and not in the usual cache."""
    usual = os.environ.get("LAWLIBRARY_HTTP_CACHE")
    os.environ["LAWLIBRARY_HTTP_CACHE"] = str(directory)
    try:
        yield
    finally:
        if usual is None:
            del os.environ["LAWLIBRARY_HTTP_CACHE"]
        else:
            os.environ["LAWLIBRARY_HTTP_CACHE"] = usual


def second_copy(url: str, keep: Path | str, **kwargs) -> Source:
    """A page fetched once more, apart from the cache, to compare with the copy the cache holds.

    The second copy is kept in the directory ``keep``, so it is fetched once however often it
    is asked for. It goes through ``fetch_source`` like every other request.
    """
    with cache_at(keep):
        return fetch_source(url, **kwargs)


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
    via: str = "direct",
) -> Source:
    """GET a URL. Retries with backoff on network and server errors, and raises FetchError when
    they all fail. A 4xx answer is final and is not retried (408, 425 and 429 are).

    The site's robots.txt is asked first, and a page is not fetched (LayoutError) when it
    disallows the page for this client, reserves a use the library makes with a Content-Signal that says no, or
    closes the page to an AI reader: see ``refusal``. ``robots=False`` is for robots.txt itself.

    ``delay`` is the least number of seconds to leave between two requests to the same site,
    for a puller that walks many pages: fetch them one after another, never in parallel. A
    longer Crawl-delay in the site's robots.txt takes its place, and it is never less than
    MIN_GAP. Pullers and probes running at the same time on one machine share the wait: each
    takes its turn at a site, so together they are one polite client.

    A redirect to a different page is refused unless ``allow_redirect`` is set. Some sites
    answer a request they do not like with a redirect to an error page that returns 200, and a
    moved page means the puller's recorded source URL is out of date. Either way the puller
    should stop.

    ``via="firecrawl"`` reads the page through the FireCrawl server that FIRECRAWL_API_URL and
    FIRECRAWL_API_KEY name, for a page whose law a browser has to build: see ``lib/firecrawl``.
    It is for HTML only, keeps every rule above, and also stops when robots.txt closes the page
    to FireCrawl's reader, or when the site answers FireCrawl with 401, 403 or 429. The source
    then records ``via``. A cached copy read through FireCrawl answers a plain request for the
    same URL as well, and a cached plain copy does not answer a request via FireCrawl.

    Some publishers offer the whole of a text as a ZIP archive with one file in it. The source
    then holds the text of that file, read as a page would be: see ``unzip_one``.
    """
    if via not in VIAS:
        raise ValueError(f"via must be one of {', '.join(VIAS)}, not {via!r}")
    cached = _cache_file(url)
    if cached is not None and cached.exists():
        kept = read_cached(cached)
        if via == "direct" or kept.via == via:
            return kept
    host = urllib.parse.urlsplit(url).netloc.lower()
    if robots:
        why = refusal(url, via=via)
        if why:
            raise LayoutError(why)
        delay = max(delay, float(_robots(url).crawl_delay(user_agent()) or 0))
    delay = max(delay, MIN_GAP)
    if via == "firecrawl":
        source = _through_firecrawl(url, host, delay=delay, retries=retries, allow_redirect=allow_redirect, quiet=quiet)
        if cached is not None:
            write_cached(cached, source)
        return source
    last: Exception | None = None
    status: int | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": user_agent()})
            with _turn(host, delay), urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                final = resp.geturl()
                enc = encoding or resp.headers.get_content_charset() or "utf-8"
                etag = resp.headers.get("ETag")
                modified = _iso_http_date(resp.headers.get("Last-Modified"))
            moved = final if final and not same_page(url, final) else None
            if moved and not allow_redirect:
                raise LayoutError(
                    f"{url} redirects to {moved}. If the page moved, update the puller's URL. If this is an "
                    "error page, the site is refusing this client: leave a stub and let a person decide."
                )
            if is_pdf(raw):
                source = Source(url=url, text="", etag=etag, last_modified=modified, final_url=moved, data=raw)
            else:
                if is_zip(raw):
                    raw = unzip_one(raw, url)
                try:
                    text = raw.decode(enc)
                except UnicodeDecodeError:
                    text = raw.decode("cp1252", errors="replace")
                source = Source(url=url, text=text, etag=etag, last_modified=modified, final_url=moved)
            if cached is not None:
                write_cached(cached, source)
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
    raise FetchError(f"could not fetch {url}: {last}", status)


def _through_firecrawl(url: str, host: str, *, delay: float, retries: int, allow_redirect: bool, quiet: bool) -> Source:
    """One page read through FireCrawl, with the checks fetch_source makes of a plain request."""
    last: Exception | None = None
    status: int | None = None
    for attempt in range(retries):
        try:
            with _turn(host, delay):  # FireCrawl's request to the site takes this machine's turn
                page = firecrawl.scrape(url, user_agent=user_agent())
        except firecrawl.FirecrawlError as exc:
            last, status = exc, exc.status
            if not quiet:
                print(f"  fetch via FireCrawl failed ({attempt + 1}/{retries}) {url}: {exc}", file=sys.stderr)
            if attempt + 1 < retries:
                time.sleep(2 ** attempt)
            continue
        status = page.status
        if status in (401, 403, 429):
            raise LayoutError(
                f"{host} answered FireCrawl with {status} for {url}: the site turns this reader away. "
                "Nothing is fetched another way: leave the corpus a stub and let a person decide"
            )
        if status is not None and status >= 400:
            last = FetchError(f"{host} answered FireCrawl with {status}", status)
            if status < 500:
                break
            if attempt + 1 < retries:
                time.sleep(2 ** attempt)
            continue
        if page.content_type and "pdf" in page.content_type.lower():
            raise LayoutError(f"{url} is a PDF. FireCrawl reads pages a browser builds; fetch a PDF with a plain request")
        moved = page.final_url if page.final_url and not same_page(url, page.final_url) else None
        if moved and not allow_redirect:
            raise LayoutError(
                f"{url} redirects to {moved} when FireCrawl reads it. If the page moved, update the puller's URL. If this "
                "is an error page, the site is refusing this reader: leave a stub and let a person decide."
            )
        return Source(url=url, text=page.html, final_url=moved, via="firecrawl")
    raise FetchError(f"could not fetch {url} via FireCrawl: {last}", status)


def fetch(url: str, **kwargs) -> str:
    return fetch_source(url, **kwargs).text


class _Rules(urllib.robotparser.RobotFileParser):
    """A site's robots.txt as the standard library reads it, plus the Content-Signal lines,
    which the standard library skips."""

    signals: dict[str, str] = {}
    text: str = ""


def _content_signals(text: str, client: str) -> dict[str, str]:
    """The Content-Signal values a robots.txt gives ``client``: ``{"ai-train": "no", ...}``.

    A signal stands in a group, like Allow and Disallow. The group that names this client is
    the one that applies, and otherwise the group for ``*``. A signal written before any group
    is for everyone. See https://contentsignals.org/.
    """
    name = client.split("/", 1)[0].strip().lower()
    groups: dict[str, dict[str, str]] = {"": {}}  # "" holds signals written before any group
    agents: list[str] = []
    in_rules = False
    for raw in text.splitlines():
        key, sep, value = raw.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if not sep or not key:
            continue
        if key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value.lower())
            continue
        in_rules = True
        if key != "content-signal":
            continue
        found = {}
        for part in value.split(","):
            use, eq, answer = part.partition("=")
            if eq and use.strip():
                found[use.strip().lower()] = answer.strip().lower()
        for agent in agents or [""]:
            groups.setdefault(agent, {}).update(found)
    named = [agent for agent in groups if agent not in ("", "*") and agent in name]
    mine = groups[max(named, key=len)] if named else groups.get("*", {})
    return {**groups[""], **mine}


_ROBOTS: dict[str, _Rules] = {}


def _clock() -> float:
    """The time of day in seconds. Other processes read what is written from it."""
    return time.time()


def _state_dir() -> Path:
    """Where this machine keeps the time of the last request to each site."""
    return Path(os.environ.get("LAWLIBRARY_FETCH_STATE") or Path(tempfile.gettempdir()) / "lawlibrary-fetch")


@contextlib.contextmanager
def _turn(host: str, gap: float):
    """Hold this machine's one line to ``host`` for the length of a request.

    Pullers and probes running at the same time, in any number of processes, take turns at a
    site, and each waits until ``gap`` seconds have passed since the last request to it ended.
    The time is kept in a small file per site, locked while a request is under way.
    """
    path = _state_dir() / (re.sub(r"[^a-z0-9.-]", "_", host.lower()) + ".last")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as state:
        if fcntl is not None:
            fcntl.flock(state, fcntl.LOCK_EX)
        try:
            state.seek(0)
            try:
                last = float(state.read().strip() or 0)
            except ValueError:
                last = 0.0
            wait = last + gap - _clock()
            if last and wait > 0:
                time.sleep(min(wait, gap))  # never longer than the gap, whatever the file says
            yield
        finally:
            state.seek(0)
            state.truncate()
            state.write(repr(_clock()))
            state.flush()
            if fcntl is not None:
                fcntl.flock(state, fcntl.LOCK_UN)


def _robots(url: str) -> _Rules:
    """The site's robots.txt, read once per run.

    A site that answers 4xx has no robots.txt, and nothing is disallowed. A site whose
    robots.txt cannot be read for any other reason (a server error, no connection) is not
    fetched from: its rules are unknown. That is RFC 9309, section 2.3.1.
    """
    parts = urllib.parse.urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"
    if site not in _ROBOTS:
        parser = _Rules()
        try:
            text = fetch_source(site + "/robots.txt", retries=2, allow_redirect=True, robots=False, quiet=True).text
        except FetchError as exc:
            if exc.status is None or not 400 <= exc.status < 500:
                raise FetchError(f"could not read {site}/robots.txt, so nothing is fetched from that site: {exc}", exc.status) from None
            text = ""
        parser.parse(text.splitlines())
        parser.signals = _content_signals(text, user_agent())
        parser.text = text
        delay = parser.crawl_delay(user_agent())
        if delay:
            print(f"  {parts.netloc} asks for {delay} s between requests (robots.txt Crawl-delay)")
        _ROBOTS[site] = parser
    return _ROBOTS[site]


def reader_rules(url: str, *, via: str = "direct") -> dict:
    """What the site's robots.txt says to this client about a URL.

    ``allowed``: robots.txt lets this client fetch it. ``crawl_delay``: the seconds it asks
    for between requests, or None. ``signals``: its Content-Signal values for this client.
    ``closed_to``: the AI readers in AI_READERS that it turns away from the URL. With
    ``via="firecrawl"``, FireCrawl's reader is asked about as well: a disallow for it counts
    in ``closed_to``, and its Content-Signal values join ``signals``.
    """
    rules = _robots(url)
    readers = AI_READERS + ((firecrawl.READER,) if via == "firecrawl" else ())
    signals = dict(rules.signals)
    if via == "firecrawl":
        for use, answer in _content_signals(rules.text, firecrawl.READER).items():
            if answer == "no" or use not in signals:
                signals[use] = answer
    return {
        "allowed": rules.can_fetch(user_agent(), url),
        "crawl_delay": rules.crawl_delay(user_agent()),
        "signals": signals,
        "closed_to": [name for name in readers if not rules.can_fetch(name, url)],
    }


def refusal(url: str, *, via: str = "direct") -> str | None:
    """Why a puller may not fetch this URL, or None when it may.

    Three things stop a puller, and none of them is worked around: leave the corpus a stub
    and let a person decide.

    1. robots.txt disallows the page for this client.
    2. robots.txt carries a Content-Signal that says no to a use, other than the uses in
       USES_NOT_MADE. The library copies the text into a public repository, where no later
       reader sees the publisher's condition.
    3. robots.txt closes the page to an AI reader by name. The library is read by AI agents.
       Via FireCrawl, its own reader counts as one of them.
    """
    host = urllib.parse.urlsplit(url).netloc.lower()
    said = reader_rules(url, via=via)
    if not said["allowed"]:
        return f"robots.txt on {host} does not allow this client to fetch {url}"
    reserved = sorted(f"{use}={answer}" for use, answer in said["signals"].items() if answer == "no" and use not in USES_NOT_MADE)
    if reserved:
        return (
            f"robots.txt on {host} reserves a use of its pages (Content-Signal: {', '.join(reserved)}). "
            "Nothing is fetched: leave the corpus a stub, record the signal in its licence fields, "
            "and let a person decide"
        )
    if said["closed_to"]:
        names = ", ".join(said["closed_to"][:4]) + (" and others" if len(said["closed_to"]) > 4 else "")
        return (
            f"robots.txt on {host} closes {url} to AI readers ({names}), and this library is read by AI agents. "
            "Nothing is fetched: leave the corpus a stub and let a person decide"
        )
    return None


def robots_allowed(url: str) -> bool:
    """True when nothing in the site's robots.txt stops this client from fetching the URL.
    fetch_source() asks for itself; this is for a puller that wants to know before it starts."""
    return refusal(url) is None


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
# PDF
# --------------------------------------------------------------------------------------

PdfLine = pdf.Line
pdf_paragraphs = pdf.paragraphs
pdf_join = pdf.join
pdf_room_left = pdf.room_left


@dataclass
class PdfText:
    """A PDF as a puller works with it."""

    lines: list[pdf.Line]  # every page from the top down, without page furniture
    check_text: str  # the same pages as a second library reads them: pass it as ``verify_text``
    markup: dict[str, str]  # the handled kinds that occur, ready to record in corpus.yaml
    census: dict[str, int]
    pages: int
    links: list[pdf.Link]  # every link in the file, with the words the lines carry it on


def read_pdf(source: Source) -> pdf.PdfRead:
    """What a fetched PDF holds, for looking at it: lines, the second reading, and the census.

    Raises LayoutError when the address did not answer with a PDF, or the file cannot be the
    publisher's text (cut short, encrypted, a scan). Pages the two libraries read differently
    are listed in ``disagreements`` and are not refused here: ``pdf_text`` refuses them.
    """
    if source.data is None:
        raise LayoutError(
            f"{source.url} did not answer with a PDF. A site can answer a reader it turns away with a page of "
            "text and status 200: look at the address with tools/probe.py"
        )
    try:
        return pdf.read_pdf(source.data)
    except pdf.PdfError as exc:
        raise LayoutError(f"{source.url}: {exc}") from None


def pdf_text(source: Source, handled: dict[str, str], *, furniture: Sequence[str] = ()) -> PdfText:
    """Read a fetched PDF for a puller, or refuse.

    ``handled`` maps each kind of mark in ``pdf.CENSUS`` to one sentence saying what the
    puller does with it, as ``require_handled`` asks for the tags of a page. A kind that
    occurs and is not there stops the puller. Struck runs come marked ``~~like this~~`` and
    the words under a link to an address ``[like this](address)``; every other kind is
    counted and the text is left as it is. A link that lies on no text, or leads to a place
    in the file itself, cannot be written that way: it is printed, and ``links`` lists it.
    Each face of symbols is printed with the characters the file gives for its glyphs: the
    sentence for ``symbol`` says, from a look at the page, that the page shows the same.

    ``furniture`` holds patterns for running heads, running feet and page numbers: whole
    lines at the top or bottom of a page that are no part of the text. They are taken out of
    both readings, and a pattern that matches nothing is refused.

    The file must end the way a PDF ends, must not be encrypted, and no page may be a picture
    of a page. Both libraries must read the same characters on every page and split them into
    the same words, the file must give a character for every glyph, and no line may print
    the characters a struck run or a link is written with here.
    """
    read = read_pdf(source)
    try:
        if read.nameless:
            pages = sorted({line.page for line in read.lines if line.nameless})
            raise pdf.PdfError(
                f"the file draws {read.nameless:,} glyph(s) and gives no character for them, on {len(pages)} of "
                f"{read.pages} page(s) (the first is page {pages[0]}). What they are is not in the file, so its text "
                "cannot be taken from it: leave a stub that points to the file"
            )
        if read.disagreements:
            raise pdf.PdfError("the two libraries read the file differently. " + " ".join(read.disagreements[:3]))
        if read.split_words:
            raise pdf.PdfError(
                f"the two libraries read the same characters and split {len(read.split_words)} word(s) differently. "
                + ". ".join(read.split_words[:3])
                + ". The file does not say which is right, and this rail does not measure the page to decide: "
                "leave a stub that says so"
            )
        for line in read.lines:
            if line.words is not None and pdf.reads_as_a_mark(line.words):
                raise pdf.PdfError(
                    f"page {line.page}: the line {line.words[:60]!r} prints the characters a struck run ({pdf.STRIKE}) or "
                    "a link ([words](address)) is written with here, so its text could not be told from a mark"
                )
        missing = sorted(kind for kind in read.census if kind not in handled)
        if missing:
            detail = "; ".join(f"{kind} x{read.census[kind]} ({pdf.WHAT[kind]})" for kind in missing)
            raise pdf.PdfError(
                f"the file uses marks this puller does not account for: {detail}. Look at what each one marks "
                "and add it to the puller's handled table"
            )
        lines, check_pages, report = pdf.without_furniture(read, furniture)
    except pdf.PdfError as exc:
        raise LayoutError(f"{source.url}: {exc}") from None
    if not lines:
        raise LayoutError(f"{source.url}: the file holds no text")
    for line in report:
        print(f"  left out as page furniture: {line}")
    for number in read.empty_pages:
        print(f"  page {number} of {source.url} holds no text")
    for face, counts in read.symbols.items():
        print(f"  face of symbols {face} in {source.url}: the file gives {pdf.given(counts)}. Each must be what the page shows")
    for link in read.links:
        if link.target is None:
            print(f"  not written: a link on page {link.page} of {source.url} that leads to a place in the file itself")
        elif not link.words:
            print(f"  not written: a link on page {link.page} of {source.url} to {link.target}, which lies on no text")
    return PdfText(
        lines=lines,
        check_text="\n".join(check_pages),
        markup={kind: handled[kind] for kind in read.census},
        census=read.census,
        pages=read.pages,
        links=read.links,
    )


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


def _list_kind(attrs: dict) -> str:
    """How an ``<ol>`` is numbered: ``num`` (1, 2, 3) or ``alpha`` (a, b, c).

    The numbers are written by the extractor. They are not in the source text, so no later
    check can catch a wrong one, and a list numbered any other way is refused here.
    """
    cls = (attrs.get("class") or "").lower()
    kind = attrs.get("type")
    odd = []
    if (attrs.get("start") or "1").strip() != "1":
        odd.append(f'start="{attrs["start"]}"')
    if "reversed" in attrs:
        odd.append("reversed")
    if kind not in (None, "1", "a"):
        odd.append(f'type="{kind}"')
    if any(word in cls for word in ("roman", "upper", "greek")):
        odd.append(f'class="{cls}"')
    if odd:
        raise LayoutError(
            "an ordered list is numbered in a way the extractor does not reproduce (" + ", ".join(odd) + "); "
            "the numbers a reader of the source sees would differ from ours"
        )
    return "alpha" if kind == "a" or "latin" in cls or "alpha" in cls else "num"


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
        self.marker_at = -1  # index into parts just after the last list marker written
        self.skip = 0
        self.link = link
        self.strike = strike
        self.mark = mark or {}

    def _break(self, tag: str, opening: bool = False) -> None:
        # A list item whose content opens with a block (<li><p>...) keeps that block in the
        # paragraph of its marker: "3. In residential dwelling units...", not "3." alone.
        if opening and self.marker_at >= 0 and not "".join(self.parts[self.marker_at :]).strip():
            return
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
            self._break(tag, opening=True)
        if tag in self.mark:
            self.parts.append(self.mark[tag][0])
        if tag in ("td", "th"):
            if self.cells:
                self.parts.append(" | ")
            self.cells += 1
        elif tag == "ol":
            self.lists.append([_list_kind(dict(attrs)), 0])
        elif tag == "ul":
            self.lists.append(["bullet", 0])
        elif tag == "li" and self.lists:
            lst = self.lists[-1]
            lst[1] += 1
            if lst[0] != "bullet" and dict(attrs).get("value") is not None:
                raise LayoutError("a list item sets its own number (<li value>), which the extractor does not reproduce")
            if lst[0] == "num":
                self.parts.append(f"{lst[1]}. ")
            elif lst[0] == "alpha":
                if lst[1] > 26:
                    raise LayoutError("a lettered list has more than 26 items; the extractor does not know what follows z")
                self.parts.append(f"{chr(ord('a') + lst[1] - 1)}. ")
            else:
                self.parts.append("- ")
            self.marker_at = len(self.parts)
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


class _Links(HTMLParser):
    """The links of a page, read the way a browser reads its tags: an address may stand in
    double quotes, in single quotes or in none, only the ``href`` attribute is an address, and
    what stands in a script or a comment is no link."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.base: str | None = None
        self.found: list[tuple[str, list[str]]] = []
        self._words: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href = next((value for name, value in attrs if name == "href"), None)
        if tag == "base" and self.base is None and href is not None:
            self.base = href
        elif tag == "a":
            self._words = None  # a link does not hold another: a new one ends the one before it
            if href and href.strip():
                self._words = []
                self.found.append((href, self._words))

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self._words = None

    def handle_data(self, data: str) -> None:
        if self._words is not None:
            self._words.append(data)


def _links(page: str) -> _Links:
    reader = _Links()
    reader.feed(page)
    reader.close()
    return reader


def link_base(page: str, url: str) -> str:
    """The address that the relative links of ``page`` resolve against.

    A page may declare it in a ``<base href>`` element, and a browser then resolves every
    relative link against that address and not against the page's own. The first such element
    counts. Without one it is the address of the page.
    """
    base = _links(page).base
    return url if base is None else urllib.parse.urljoin(url, base.strip())


def page_links(page: str, url: str) -> list[tuple[str, str]]:
    """Every link of the HTML ``page`` fetched from ``url`` as ``(address, words)``, each
    address resolved the way a browser resolves it (see ``link_base``)."""
    reader = _links(page)
    base = url if reader.base is None else urllib.parse.urljoin(url, reader.base.strip())
    return [
        (urllib.parse.urljoin(base, href.strip()), strip_tags("".join(words)))
        for href, words in reader.found
    ]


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


_WORD = re.compile(r"[^\W_]+", flags=re.UNICODE)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


_LIST_MARKER = re.compile(r"^(?:\d+|[a-z])\. |^- ")
_LINK_TARGET = re.compile(r"\]\([^)\s]*\)")
_LINK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\([^)\s]*\)")
_HEADING_LINE = re.compile(r"#{1,4} \S")
_SOURCE_HEADING = re.compile(r"#{1,3} \S")  # a #### heading is ours alone and restates nothing


def _content_words(paragraph: str, *, joined: bool = False) -> list[str]:
    """Words of a document paragraph, without what the extractor itself adds.

    A strike mark or a link can begin or end inside a word: a redline strikes the last
    letter of "receiverships". The text of a page has a gap at that place, where the tag
    stood, so the mark parts the word in two. The text of a PDF has no gap there, and
    ``joined`` reads the word whole.
    """
    paragraph = _LIST_MARKER.sub("", paragraph, count=1)
    if joined:
        paragraph = _LINK.sub(r"\1", paragraph).replace("~~", "")
    paragraph = _LINK_TARGET.sub("]", paragraph)
    return _words(paragraph)


def _squeeze(text: str) -> tuple[str, list[int]]:
    """``text`` without white space, and the place in ``text`` of each character that is left."""
    index = [n for n, ch in enumerate(text) if not ch.isspace()]
    return "".join(text[n] for n in index), index


def _source_forms(paragraph: str) -> list[str]:
    """The ways the source can hold a document paragraph.

    The paragraph as written comes first. The rest take out, fewest first, the things the
    extractor adds: a list marker, table cell separators, link targets and strike marks.
    """
    forms: list[str] = []
    for marker, table, strike, link in sorted(itertools.product((False, True), repeat=4), key=sum):
        text = paragraph
        if link:
            text = _LINK.sub(r"\1", text)
        if strike:
            text = text.replace("~~", "")
        if table:
            text = " ".join(piece for piece in text.split(" ") if piece != "|")
        if marker:
            text = _LIST_MARKER.sub("", text, count=1)
        if text not in forms:
            forms.append(text)
    return forms


def _in_order(words, hay: list[str]) -> tuple[list[int], str | None]:
    """Read ``words`` while ``hay`` holds them in order.

    Returns where in ``hay`` each word read was found, and the first word that was missing.
    """
    where: list[int] = []
    pos = 0
    for word in words:
        try:
            pos = hay.index(word, pos) + 1
        except ValueError:
            return where, word
        where.append(pos - 1)
    return where, None


def _heading_words(line: str) -> list[tuple[str, str, str]]:
    """Each word of a heading line with the marks that stand right before and right after it."""
    text = line.lstrip("#").lower()
    spans = [m.span() for m in _WORD.finditer(text)]
    out = []
    for n, (start, end) in enumerate(spans):
        before = text[spans[n - 1][1] if n else 0 : start]
        after = text[end : spans[n + 1][0] if n + 1 < len(spans) else len(text)]
        out.append((text[start:end], "".join(before.split()), "".join(after.split())))
    return out


def _ends_a_paragraph(ch: str) -> bool:
    """A mark a paragraph can end with, so one that a heading should not begin with."""
    return ch in ".,;:!?%*\"'\u2026" or unicodedata.category(ch) in ("Pe", "Pf", "Pd")


def _starts_a_paragraph(ch: str) -> bool:
    """A mark a paragraph can begin with, so one that a heading should not end with."""
    return ch in "\"'*#\u00a7\u00b6\u2022" or unicodedata.category(ch) in ("Ps", "Pi", "Pd", "Sc")


def _find_run(words: list[str], run: list[str]) -> int:
    """Where ``run`` starts as consecutive items of ``words``, or -1."""
    for at in range(len(words) - len(run) + 1):
        if words[at : at + len(run)] == run:
            return at
    return -1


def _clip(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[:limit] + "..."


def _exact_check(source_text: str, lines: list[str], left_out: Sequence[str]) -> dict:
    """Parts 2 and 3 of ``verbatim_check``: character by character, with nothing passed over."""
    src, index = _squeeze(source_text)

    def source(a: int, b: int) -> str:
        """Source text, spaces and all, between two places in ``src``."""
        return source_text[index[a] : index[b - 1] + 1] if b > a else ""

    declared = [(entry, _words(entry)) for entry in left_out]
    for entry, entry_words in declared:
        if not entry_words:
            raise LayoutError(f"verbatim check: left_out entry {entry!r} has no words in it")
    spent: set[int] = set()

    def explain(a: int, b: int, headings: list[tuple[str, str, str]]) -> tuple[list[int], int] | str:
        """How the source between two places is accounted for: the ``left_out`` entries needed
        besides the headings, and the number of words there. When something there is neither
        heading text nor named, the reason as a string."""
        if a == b:
            return [], 0
        unspent = [n for n in range(len(declared)) if n not in spent]
        if not headings and not unspent:
            return "there is no heading there"
        gap = source(a, b).lower()
        hay = [word for word, _, _ in headings]
        spans = (m.span() for m in _WORD.finditer(gap))
        where, missing = _in_order((gap[start:end] for start, end in spans), hay)
        used: list[int] = []
        total = len(where)
        if missing is not None:
            # The headings alone do not account for it. Take out what the puller named.
            words = _WORD.findall(gap)
            total = len(words)
            while (missing := _in_order(words, hay)[1]) is not None:
                for n in unspent:
                    at = -1 if n in used else _find_run(words, declared[n][1])
                    if at >= 0:
                        del words[at : at + len(declared[n][1])]
                        used.append(n)
                        break
                else:
                    return f"{missing!r} is not in the headings there ({'; '.join(shown)})" if shown else (
                        f"{missing!r} is not named in left_out and there is no heading there"
                    )
        elif not where:
            return "it has no words, so it is not a heading"
        # The marks at its two edges must be a heading's, not the end of the paragraph before
        # or the start of the one after.
        edges = [m.span() for m in _WORD.finditer(gap)]
        lead = "".join(gap[: edges[0][0]].split())
        trail = "".join(gap[edges[-1][1] :].split())
        ours = not used and bool(where)
        if any(map(_ends_a_paragraph, lead)) and not (ours and headings[where[0]][1].endswith(lead)):
            return f"it begins with {lead!r}, which reads as the end of the paragraph before it"
        if any(map(_starts_a_paragraph, trail)) and not (ours and headings[where[-1]][2].startswith(trail)):
            return f"it ends with {trail!r}, which reads as the start of the paragraph after it"
        return used, total

    pos = held = 0
    headings: list[tuple[str, str, str]] = []  # words of the headings since the last paragraph
    shown: list[str] = []  # the same headings as written, for messages

    def left_out_error(a: int, b: int, where: str) -> LayoutError:
        return LayoutError(
            f"verbatim check: the source has text that the document leaves out: {_clip(source(a, b))!r}, {where}; "
            f"{explain(a, b, headings)}. Only text that became a heading may be left out: keep the rest "
            "as text, or name it in left_out if leaving it out is intended"
        )

    for line in lines:
        if _HEADING_LINE.match(line):
            if _SOURCE_HEADING.match(line):
                headings += _heading_words(line)
                shown.append(line)
            continue
        forms = [(text, *_squeeze(text)) for text in _source_forms(line)]
        hollow = any(not form[1] for form in forms)  # nothing but separators: a row of empty cells
        forms = [form for form in forms if form[1]]
        found = None
        for _, form, _ in forms:
            # The paragraph starts where the source text before it is accounted for. Text that
            # repeats the end of its own heading ("Repealed.") is there twice, so of the places
            # that qualify take the one with the most heading words before it, and of equals
            # the first, which keeps a run of identical lines in step.
            at, tries, most = src.find(form, pos), 0, -1
            while at >= 0 and tries < 100:
                answer = explain(pos, at, headings)
                if isinstance(answer, str):
                    break
                if answer[1] > most:
                    found, most = (at, form, answer[0]), answer[1]
                at, tries = src.find(form, at + 1), tries + 1
            if found:
                break
        if found is None and hollow:
            continue  # it holds no text of the source, so there is nothing to compare
        if found is None:
            ahead = [at for at in (src.find(form, pos) for _, form, _ in forms) if at >= 0]
            if ahead:
                raise left_out_error(pos, min(ahead), f"before the paragraph {_clip(line, 60)!r}")
            # Not there as written: show where the closest form stops agreeing with the source.
            best = (-1, 0, "", "", [])
            for text, form, places in forms:
                low, high = 0, len(form)
                while low < high:
                    mid = (low + high + 1) // 2
                    if src.find(form[:mid], pos) >= 0:
                        low = mid
                    else:
                        high = mid - 1
                if low > best[0]:
                    best = (low, src.find(form[:low], pos) if low else pos, text, form, places)
            agree, at, text, form, places = best
            before = text[places[max(0, agree - 30)] : places[agree - 1] + 1] if agree else ""
            after = text[places[agree] : places[agree] + 30]
            theirs = source(at + agree, min(len(src), at + agree + 30))
            raise LayoutError(
                f"verbatim check: a paragraph is not the source's text at this point: {_clip(line, 70)!r}. "
                + (f"After {before!r} the" if agree else "The")
                + f" document has {after!r} where the source has {theirs!r}. Punctuation, symbols and capital "
                "letters count; text was altered, invented or moved"
            )
        at, form, used = found
        spent.update(used)
        pos = at + len(form)
        held += len(form)
        headings, shown = [], []

    if pos < len(src):
        answer = explain(pos, len(src), headings)
        if isinstance(answer, str):
            raise left_out_error(pos, len(src), "after the last paragraph")
        spent.update(answer[0])
    idle = [entry for n, (entry, _) in enumerate(declared) if n not in spent]
    if idle:
        raise LayoutError(
            f"verbatim check: left_out names {idle[0]!r}, but the document does not pass over that text in the source"
        )
    return {"source_characters": len(src), "exact_characters": held}


def verbatim_check(
    source_text: str,
    lines: list[str],
    *,
    left_out: Sequence[str] = (),
    min_coverage: float = 0.9,
    max_gap: int = 40,
) -> dict:
    """Check that the document text is the source text and nothing else.

    ``lines`` is the document body in order: heading lines (one to four ``#``) and text
    paragraphs. Headings are ours and are not compared as text.

    1. Words. Every word of the paragraphs appears in ``source_text`` in the same order. No
       run of more than ``max_gap`` consecutive source words is missing, and the paragraphs
       hold at least ``min_coverage`` of the source words. Source headings that became our
       headings are the expected short gaps.
    2. Characters. Every paragraph, without what the extractor itself adds (a list marker,
       table cell separators, link targets, strike marks), is one unbroken run of the source.
       Letters, digits, punctuation, symbols and capitals all count; only white space does
       not. The paragraphs follow one another in the source.
    3. Nothing passed over. Source text between two paragraphs must have become the headings
       the document puts there: it has words, and they are, in order, among theirs. A mark at
       either edge of it that could be the end of the paragraph before or the start of the
       one after must stand at that place in our heading too. Anything else the document
       leaves out on purpose is named in ``left_out``, and every entry must be used.

    White space is not compared in part 2, so a space added or lost next to punctuation goes
    unseen; part 1 sees one added or lost between two words. Where a strike mark or a link
    begins or ends inside a word, part 1 takes the word parted there or whole, whichever the
    source has: a page has a gap at that place and a PDF has none. Inside a source heading
    only the words are compared. Raises LayoutError on failure. Returns the measured figures
    on success.
    """
    paragraphs = [line for line in lines if not _HEADING_LINE.match(line)]
    src = _words(source_text)
    if not src:
        raise LayoutError("verbatim check: source fragment has no text")
    if not any(_content_words(p) for p in paragraphs):
        raise LayoutError("verbatim check: document has no text")

    def place(words: list[str], start: int) -> tuple[list[int], int]:
        """Where each word stands in the source, looking on from ``start``, and how many were found."""
        found: list[int] = []
        at = start
        for word in words:
            try:
                at = src.index(word, at)
            except ValueError:
                break
            found.append(at)
            at += 1
        return found, len(found)

    doc: list[str] = []
    matched_at: list[int] = []
    pos = 0
    for paragraph in paragraphs:
        apart, whole = _content_words(paragraph), _content_words(paragraph, joined=True)
        if not apart:
            continue
        # Each reading of the paragraph that the source holds in full. The one that ends
        # soonest is the one the source has at this place; the first is taken when both do.
        readings = [(place(words, pos), words) for words in ([apart] if apart == whole else [apart, whole])]
        held = [(found, words) for (found, count), words in readings if count == len(words)]
        if not held:
            (found, count), words = readings[0]
            n = len(doc) + count
            context = " ".join([*doc, *words][max(0, n - 8) : n + 4])
            raise LayoutError(
                f"verbatim check: document word {words[count]!r} (#{n}) is not in the source at this point; "
                f"text was invented, altered or reordered near: ...{context}..."
            )
        found, words = min(held, key=lambda pair: pair[0][-1])
        doc += words
        matched_at += found
        pos = found[-1] + 1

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
    exact = _exact_check(source_text, lines, left_out)
    return {
        "source_words": len(src),
        "document_words": len(doc),
        "coverage": round(coverage, 4),
        "longest_gap": longest,
        **exact,
    }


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


# A value a server writes anew on each request is one unbroken token inside the markup: a
# generated id, a nonce, a stamp. It holds no white space, quote or angle bracket.
_GENERATED = re.compile(r"[\w.:$+/=-]{1,256}")
_LEFT_OUT_OF_FINGERPRINT = "\x00"


def without_generated(fragments: Sequence[str | bytes], volatile: Sequence[str]) -> tuple[list[str | bytes], list[str]]:
    """The fragments as ``source_sha256`` reads them, and a line of report for each pattern.

    Some pages carry values that their server writes anew on each request: an id built for a
    folding list, a nonce. They sit in the markup and never in the text, and they make the
    fingerprint differ on every fetch, so it could no longer say whether the source changed.
    ``volatile`` names them, as regular expressions, and each value they match is replaced by
    one fixed mark before the fingerprint is taken. Nothing else reads the result: the text is
    parsed from, and compared with, the fragments as they were served.

    A pattern may only take such values out. It is refused (LayoutError) when it matches
    nothing, when a match is not one unbroken token, or when the text of a fragment or the
    markup a puller must account for would read differently without the matches.

    A fragment given as bytes is a whole file (a PDF). It is fingerprinted as it is, and no
    pattern is tried on it.
    """
    out = list(fragments)
    report = []
    for pattern in volatile:
        compiled = re.compile(pattern)
        values: list[str] = []

        def mark(m: re.Match) -> str:
            if not _GENERATED.fullmatch(m.group(0)):
                raise LayoutError(
                    f"volatile pattern {pattern!r} matches {m.group(0)[:60]!r}, which is not one generated value: "
                    "a match may hold letters, digits and . : $ + / = - _ only"
                )
            values.append(m.group(0))
            return _LEFT_OUT_OF_FINGERPRINT

        out = [fragment if isinstance(fragment, bytes) else compiled.sub(mark, fragment) for fragment in out]
        if not values:
            raise LayoutError(f"volatile pattern {pattern!r} matches nothing in the source. Remove it, or look at the page again")
        report.append(f"{len(values)} generated value(s) ({len(set(values))} distinct) matching {pattern!r}")
    for before, after in zip(fragments, out):
        if isinstance(before, bytes):
            continue
        if plain_text(before) != plain_text(after) or markup_census(before) != markup_census(after):
            raise LayoutError(
                "a volatile pattern reaches the text or the markup of the source, and only values that a server "
                "generates inside tags may be left out of the fingerprint. Narrow the pattern"
            )
    return out, report


_TOKEN = re.compile(r"[\w.:$+/=-]+|\s+|[^\w\s]")


def copies_differ(a: str, b: str) -> tuple[dict[tuple[str, str], int], list[tuple[str, str]]]:
    """Where two copies of one page, or of one fragment of it, differ.

    Returns ``(values, other)``. ``values`` counts each pair of tokens that stand at the same
    place in the two copies and are not the same: what a value generated for each request
    looks like. ``other`` lists the stretches that differ in any other way, as
    ``(in a, in b)``: something was added, taken out or moved.
    """
    def cut(text: str) -> list[str]:
        return re.sub(r">\s*<", ">\n<", text).split("\n")

    la, lb = cut(a), cut(b)
    values: dict[tuple[str, str], int] = {}
    other: list[tuple[str, str]] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, la, lb).get_opcodes():
        if op == "equal":
            continue
        if op == "replace" and i2 - i1 == j2 - j1:
            for x, y in zip(la[i1:i2], lb[j1:j2]):
                tx, ty = _TOKEN.findall(x), _TOKEN.findall(y)
                if len(tx) != len(ty):
                    other.append((x, y))
                    continue
                for u, v in zip(tx, ty):
                    if u != v:
                        values[(u, v)] = values.get((u, v), 0) + 1
        else:
            other.append(("\n".join(la[i1:i2]), "\n".join(lb[j1:j2])))
    return values, other


_CLASSES = (("0123456789", r"\d"), ("0123456789abcdef", "[0-9a-f]"), ("0123456789ABCDEF", "[0-9A-F]"))


def _generated_pattern(u: str, v: str) -> str:
    """A regular expression for the part of a token that differs between two copies."""
    n = len(os.path.commonprefix([u, v]))
    m = len(os.path.commonprefix([u[n:][::-1], v[n:][::-1]]))
    middle = u[n : len(u) - m] + v[n : len(v) - m]
    members, cls = next(((chars, cls) for chars, cls in _CLASSES if all(c in chars for c in middle)), ("", ""))
    if not cls:
        members = "".join(c for c in map(chr, range(128)) if c.isalnum())
        cls = "[0-9A-Za-z]" if all(c in members for c in middle) else ""
    if not cls:
        return ""
    # The generated run can begin before the first character that happens to differ.
    while n > 0 and u[n - 1] in members:
        n -= 1
    while m > 0 and u[len(u) - m] in members:
        m -= 1
    lu, lv = len(u) - n - m, len(v) - n - m

    def literal(text: str) -> str:
        return re.escape(text).replace(r"\-", "-")

    return literal(u[:n]) + cls + (f"{{{lu}}}" if lu == lv else "+") + literal(u[len(u) - m :] if m else "")


def suggest_volatile(values: dict[tuple[str, str], int], a: str, b: str) -> list[str]:
    """Patterns for ``volatile`` that make two copies of a fragment give one fingerprint, or
    an empty list when no such patterns are found. They are a proposal: read the values."""
    found: dict[str, list[str]] = {}
    for u, v in values:
        pattern = _generated_pattern(u, v)
        if not pattern:
            return []
        found.setdefault(pattern, []).extend([u, v])
    kept: list[str] = []
    for pattern in sorted(found, key=lambda p: (len(p), p)):
        if not all(any(re.search(k, value) for k in kept) for value in found[pattern]):
            kept.append(pattern)
    try:
        same = kept and without_generated([a], kept)[0] == without_generated([b], kept)[0]
    except (LayoutError, re.error):
        same = False
    return kept if same else []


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
    fragments: list[str | bytes],
    lines: list[str],
    header: list[str],
    notice: str,
    source_updated: str | None = None,
    currency_note: str | None = None,
    notes: str | None = None,
    verify_text: str | None = None,
    left_out: Sequence[str] = (),
    min_coverage: float = 0.9,
    max_gap: int = 40,
    record_validators: bool = True,
    volatile: Sequence[str] = (),
    library_dir: Path = LIBRARY_DIR,
) -> Draft:
    """Verify and fingerprint one document. Nothing is written until ``write_corpus``.

    ``lines`` are the body: heading lines (``## ``, ``### ``, ``#### ``) and verbatim
    paragraphs. ``fragments`` are the bounded pieces of source HTML the text came from; they
    are what the verbatim check reads and what ``source_sha256`` fingerprints. Pass
    ``verify_text`` when the comparison text has to be bounded some other way. A PDF goes in
    ``fragments`` as its bytes (``source.data``), and ``verify_text`` is then required: give
    the ``check_text`` that ``pdf_text`` returned, alone or after the text of the pages. ``left_out``
    names source text the document leaves out on purpose and that is not a heading; the
    check refuses anything else it finds passed over, and any entry that is not used. Set
    ``record_validators`` to False when the server's ETag and Last-Modified only say when the
    page was generated, so recording them would change the file on every run. ``volatile``
    names values inside the markup that the server writes anew on each request, so that
    ``source_sha256`` stays the same while the source does: see ``without_generated``.
    """
    for line in lines:
        if line.startswith("#") and not re.match(r"#{2,4} \S", line):
            raise LayoutError(f"a text paragraph starts with '#', which would read as a heading: {line[:60]!r}")
    if verify_text is None and any(isinstance(f, bytes) for f in fragments):
        raise LayoutError("a file given as bytes has no text to compare with: pass verify_text (the check_text of pdf_text)")
    stats = verbatim_check(
        verify_text if verify_text is not None else " ".join(plain_text(f) for f in fragments),
        [f"# {title}", *lines],  # a source that prints the title has it accounted for by ours
        left_out=left_out,
        min_coverage=min_coverage,
        max_gap=max_gap,
    )
    print(f"  verbatim check passed: {stats}")

    corpus_id = corpus_dir.relative_to(library_dir).as_posix()
    jurisdiction, court = owner_of(corpus_id)
    fingerprinted, left = without_generated(fragments, volatile)
    for line in left:
        print(f"  left out of source_sha256: {line}")
    digest = hashlib.sha256()
    for fragment in fingerprinted:
        digest.update(fragment if isinstance(fragment, bytes) else fragment.encode("utf-8"))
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


NO_WRAP = 10**9  # a line width PyYAML never reaches: it breaks no value into lines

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
    # No width: a long note stays on one line, so writing a record again changes no line of it
    # but the fields asked for.
    cfile.write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=NO_WRAP), encoding="utf-8"
    )
    print(f"  updated {cfile}")
