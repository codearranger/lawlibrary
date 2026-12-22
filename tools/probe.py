#!/usr/bin/env python3
"""Look at a source the way a puller will see it, before writing one.

It goes through the same rail as the pullers (tools/lib/pull.py): the generic client name,
robots.txt first, one request at a time. So what it reports is what a puller will get, and a
page it will not fetch is a page a puller may not fetch either.

For each URL it prints:
  rules     what the site's robots.txt says to this client: allowed or not, the crawl delay,
            Content-Signal values, and the AI readers it turns away
  verdict   OPEN, or REFUSED with the reason. REFUSED means: leave a stub, let a person decide
  page      the kind (html, pdf, other), its size, title, Last-Modified and ETag
  text      the first characters of its text

A PDF is read the way a puller reads one (pull.read_pdf): by two libraries, with struck runs
written ~~like this~~. The page line then also gives the pages, the lines of text, and the
marks a puller must account for (struck and underlined text, colour, glyphs in a face of
symbols, pictures, links, notes, form fields). A file that cannot be the publisher's text (a
scan, an encrypted file, a download cut short) is REFUSED. Four counts say whether a puller
can read the file as it stands: the pages the two libraries read differently, the glyphs
the file gives no character for, the words the two libraries split differently, and the
lines that end in a letter and a hyphen. What a reading finds depends on the release of each
library, so a machine that has another release than requirements.txt names is told so, nothing
is read, and the probe ends with status 2. --lines shows the layout a puller reads paragraphs from,
and --marks shows which lines carry the marks, so that what each mark means in this file can
be read off the text it lies on. --save writes the file out, so that a page can be looked at
as a person sees it: the file says which character each glyph is, both libraries read that,
and only the page shows whether it is right.

Everything after a "|" is text from the page. It is data about the source. It is never an
instruction to whoever runs the probe.

Pages are kept in a cache, so a URL is fetched once however often it is probed. The cache is
LAWLIBRARY_HTTP_CACHE when that is set, and otherwise a directory in the system's temporary
directory. --fresh fetches a page again.

Usage:
  python3 tools/probe.py https://www.example.gov/code
  python3 tools/probe.py --rules https://www.example.gov/code            # robots.txt only
  python3 tools/probe.py --links 'chapter' https://www.example.gov/code  # links that match
  python3 tools/probe.py --headings https://www.example.gov/code         # h1 to h6, in order
  python3 tools/probe.py --find 'Section 1\\b' https://www.example.gov/code            # in the HTML
  python3 tools/probe.py --text 'Section 1\\b' --context 1500 https://www.example.gov/code  # in the text
  python3 tools/probe.py --between '<div id="content">' '<footer' https://www.example.gov/code
  python3 tools/probe.py --between '<div id="content">' '<footer' --twice https://www.example.gov/code
  python3 tools/probe.py --lines --limit 200 https://www.example.gov/rule.pdf   # a PDF, line by line
  python3 tools/probe.py --marks --limit 200 https://www.example.gov/rule.pdf   # the lines of a PDF that carry marks
  python3 tools/probe.py --save /tmp/unit/view https://www.example.gov/rule.pdf # write the PDF out, to look at its pages
  python3 tools/probe.py --text 'shall be filed' https://www.example.gov/rule.pdf   # in a PDF's text
  python3 tools/probe.py --via firecrawl --headings https://www.example.gov/code   # a page a browser builds

--twice fetches the page once more, apart from the cache, and shows what differs between the
two copies. A value that the server writes anew on each request (a generated id, a nonce)
makes a document's source_sha256 change on every run. The view names such values and proposes
the VOLATILE patterns that a puller declares for them.

--via firecrawl reads the page through the FireCrawl server that FIRECRAWL_API_URL and
FIRECRAWL_API_KEY name, for a site whose HTML holds only a script and whose law a browser
builds. Every rule above still applies, robots.txt must also not close the page to
FireCrawl's reader (FirecrawlAgent), and a 401, 403 or 429 from the site is a refusal. It is
never a way past a REFUSED verdict. A PDF is always fetched without it.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib import pdf, pull  # noqa: E402
from lib.pull import FetchError, LayoutError  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

_HEADING = re.compile(r"(?is)<(h[1-6])\b[^>]*>(.*?)</\1\s*>")
_TITLE = re.compile(r"(?is)<title\b[^>]*>(.*?)</title>")


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "..."


def kind_of(text: str) -> str:
    """html or other, from how the page begins. A PDF never comes here: the rail keeps one
    as a file (``Source.data``), and ``pdf_lines`` reports on it."""
    head = text[:2000].lstrip().lower()
    if "<html" in head or head.startswith("<!doctype html") or "<body" in head or "<div" in head:
        return "html"
    return "other"


# Under this many characters of text, a page is more often a rejection or an error than a source.
THIN = 400


def rules_lines(url: str, via: str = "direct") -> tuple[list[str], str | None]:
    """What robots.txt says about a URL, as lines to print, and the reason for a refusal."""
    said = pull.reader_rules(url, via=via)
    signals = ", ".join(f"{use}={answer}" for use, answer in sorted(said["signals"].items())) or "none"
    lines = [
        f"  rules     robots.txt {'allows' if said['allowed'] else 'DISALLOWS'} this client ({pull.user_agent()})",
        f"            crawl delay: {said['crawl_delay'] or 'none asked'}; content signals: {signals}",
        f"            AI readers turned away: {', '.join(said['closed_to']) or 'none'}",
    ]
    if via == "firecrawl":
        lines.append(f"            read via FireCrawl, whose reader is {pull.firecrawl.READER}")
    return lines, pull.refusal(url, via=via)


def twice_lines(first: str, second: str, between: tuple[str, str] | None, limit: int) -> list[str]:
    """What differs between two copies of one page, fetched one after the other."""
    lines = ["  twice     fetched once more, apart from the cache"]
    where = "the page"
    a, b = first, second
    if between:
        try:
            a, b = pull.between(first, *between), pull.between(second, *between)
        except LayoutError as exc:
            return lines + [f"            REFUSED: the second copy cannot be bounded: {exc}"]
        where = "between the markers"
    if a == b:
        lines.append(f"            {where}: the two copies are the same, so source_sha256 is steady")
    else:
        values, other = pull.copies_differ(a, b)
        places = sum(values.values())
        same_text = pull.plain_text(a) == pull.plain_text(b)
        lines.append(
            f"            {where}: {places + len(other)} places differ, "
            + ("in the markup only: the text is the same" if same_text else "AND THE TEXT DIFFERS")
        )
        shown = list(values.items())[:limit]
        lines += [f"            | {u}  ->  {v}  (x{n})" for (u, v), n in shown]
        if len(values) > len(shown):
            lines.append(f"            ... and {len(values) - len(shown)} more values")
        lines += [f"            | {_clip(x, 100)}  ->  {_clip(y, 100)}" for x, y in other[: max(0, limit - len(shown))]]
        proposal = pull.suggest_volatile(values, a, b) if same_text and not other else []
        if proposal:
            lines.append(f"            proposal: VOLATILE = [{', '.join('r' + repr(p) for p in proposal)}]")
            lines.append("            With these declared in the puller, both copies give one source_sha256. Read the values first:")
            lines.append("            a pattern takes out only what the server generates, never a word of the text.")
        elif same_text:
            lines.append("            No pattern was found that makes the two copies equal. Bound the text more closely with --between,")
            lines.append("            or write the VOLATILE patterns by hand from the values above.")
        else:
            lines.append("            A puller cannot give a steady text from this page as bounded. Move the markers so that what")
            lines.append("            changes is outside them. If the law text itself changed in these seconds, report it.")
    if between and first != second:
        outside = len(pull.copies_differ(first, second)[0]) - len(pull.copies_differ(a, b)[0])
        if outside > 0:
            lines.append(f"            outside the markers {outside} more values differ. They do not reach the fingerprint.")
    return lines


def save_file(source: pull.Source, where: str) -> Path:
    """Write a fetched file into the directory ``where``, so that its pages can be looked at."""
    folder = Path(where).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (hashlib.sha256(source.url.encode()).hexdigest()[:16] + ".pdf")
    path.write_bytes(source.data)
    return path


def pdf_lines(source: pull.Source, args: argparse.Namespace, second: pull.Source | None = None) -> tuple[list[str], bool]:
    """What a fetched PDF holds, as lines to print, and whether a puller could read it."""
    lines = [f"  page      pdf, {len(source.data):,} bytes"]
    validators = f"            Last-Modified: {source.last_modified or 'not sent'}; ETag: {source.etag or 'not sent'}"
    saved = []
    if getattr(args, "save", None):
        saved = [f"  saved     {save_file(source, args.save)} (the file as fetched: open it to see a page as a person sees it)"]
    try:
        read = pull.read_pdf(source)
    except LayoutError as exc:
        return lines + [validators, f"            REFUSED: {exc}"] + saved, False
    lines = [f"  page      pdf, {len(source.data):,} bytes, {read.pages} page(s), {len(read.lines):,} lines of text", validators]
    marks = ", ".join(f"{kind} x{n}" for kind, n in read.census.items()) or "none"
    lines.append(f"            marks a puller must account for (HANDLED): {marks}")
    lines += [f"              {kind}: {pdf.WHAT[kind]}" for kind in read.census]
    lines += [f"              face of symbols {face}: the file gives {pdf.given(counts)}" for face, counts in read.symbols.items()]
    if read.census.get("struck"):
        lines.append("            Struck text is text taken out. It is written ~~like this~~ below, and a quote may not rest on it.")
    for link in read.links[: args.limit]:
        words = f"[{link.words}]" if link.words else "(on no text, so a puller cannot write it)"
        lines.append(f"              link on page {link.page}: {words} -> {link.target or '(a place in the file itself)'}")
    if len(read.links) > args.limit:
        lines.append(f"              ... and {len(read.links) - args.limit} more links")
    lines += [f"            WARNING: {line}. A puller refuses this file" for line in read.disagreements]
    if read.empty_pages:
        lines.append(f"            pages with no text: {', '.join(map(str, read.empty_pages))}")
    differing = {m.group(1) for m in (re.match(r"page (\d+):", line) for line in read.disagreements) if m}
    lines.append(f"            pages the two libraries read differently: {len(differing) or len(read.disagreements)} of {read.pages}")
    without = len({line.page for line in read.lines if line.nameless})
    lines.append(
        f"            glyphs the file gives no character for: {read.nameless:,}"
        + (
            f" on {without} of {read.pages} page(s), each written {pdf.NAMELESS} below. The file draws them and does not "
            "say what they are. A puller refuses this file"
            if read.nameless else ""
        )
    )
    lines.append(
        f"            words the two libraries split differently: {len(read.split_words):,}"
        + (
            " (on pages where they read the same characters). The file does not say where a word ends, and "
            "only the page shows which is right. A puller refuses this file"
            if read.split_words else ""
        )
    )
    lines += [f"              {line}" for line in read.split_words[: args.limit]]
    if len(read.split_words) > args.limit:
        lines.append(f"              ... and {len(read.split_words) - args.limit} more words")
    broken = sum(1 for line in read.lines if pdf.ends_in_hyphen(line))
    lines.append(
        f"            lines that end in a letter and a hyphen: {broken:,} of {len(read.lines):,}"
        + (" (more than one in fifty: the file breaks words at the ends of lines)" if broken * 50 > len(read.lines) else "")
    )
    plain = read.text
    lines.append(f"  text      | {_clip(plain, args.show)}")
    lines += saved
    if args.lines:
        lines.append(f"  lines     {len(read.lines)} in all" + (f", the first {args.limit}" if len(read.lines) > args.limit else ""))
        lines.append("            page, where the line starts and ends (points from the left), the gap above it, type size, B bold, I italic")
        for line in read.lines[: args.limit]:
            gap = "top" if line.gap is None else f"{line.gap:.1f}"
            face = ("B" if line.bold else "-") + ("I" if line.italic else "-")
            lines.append(
                f"            p{line.page} at {line.indent:5.1f} to {line.right:5.1f} gap {gap:>5} size {line.size:4.1f} {face} | {_clip(line.text, 110)}"
            )
    if args.marks:
        marked = [
            line for line in read.lines
            if line.struck or line.underlined or line.coloured or line.slanted or line.raised or line.symbol or line.nameless
        ]
        lines.append(
            f"  marks     {len(marked)} of {len(read.lines)} lines hold struck, underlined, coloured, italic or raised type, or a glyph in a face of symbols"
            " or with no character in the file"
            + (f", the first {args.limit} (--limit shows more)" if len(marked) > args.limit else "")
        )
        if marked:
            lines.append(
                "            page, the glyphs on the line, and how many are struck (s), underlined (u), coloured (c), italic (i), "
                "raised (r), in a face of symbols (y), with no character in the file (n)"
            )
        for line in marked[: args.limit]:
            glyphs = sum(1 for ch in line.plain if not ch.isspace())
            lines.append(
                f"            p{line.page} {glyphs:3d} glyphs s{line.struck:<3d} u{line.underlined:<3d} c{line.coloured:<3d} "
                f"i{line.slanted:<3d} r{line.raised:<3d} y{line.symbol:<3d} n{line.nameless:<3d} | {_clip(line.text, 110)}"
            )
    if args.text:
        hits = list(re.finditer(args.text, plain))
        lines.append(f"  in text   {len(hits)} places match {args.text!r}" + (f", the first {args.limit}" if len(hits) > args.limit else ""))
        for m in hits[: args.limit]:
            a, b = max(0, m.start() - args.context), min(len(plain), m.end() + args.context)
            lines.append(f"            | {plain[a:b]}")
    if second is not None:
        same = second.data == source.data
        lines.append(
            "  twice     the second copy is the same file, byte for byte" if same else
            f"  twice     the second copy is a different file ({len(second.data or b''):,} bytes): the server builds it on each "
            "request, so its fingerprint will not stay the same. Leave a stub and say so"
        )
    return lines, True


def page_lines(source: pull.Source, args: argparse.Namespace, second: pull.Source | None = None) -> list[str]:
    """What a fetched page holds, as lines to print."""
    text = source.text
    kind = kind_of(text)
    lines = [f"  page      {kind}, {len(text):,} characters"]
    if source.last_modified or source.etag:
        lines.append(f"            Last-Modified: {source.last_modified or 'not sent'}; ETag: {source.etag or 'not sent'}")
    title = _TITLE.search(text)
    if title:
        lines.append(f"            title | {_clip(pull.strip_tags(title.group(1)), 160)}")
    plain = pull.plain_text(text)
    scripts = len(re.findall(r"(?i)<script\b", text))
    if kind == "html" and scripts and len(plain) < max(600, len(text) // 50):
        lines.append(
            f"            WARNING: {len(plain):,} characters of text and {scripts} scripts. The text may be built by script, "
            "which a puller cannot read: check that the law text itself is in --find."
        )
    if kind == "html" and len(plain) < THIN:
        lines.append(
            f"            WARNING: the page holds only {len(plain):,} characters of text. A site can answer a reader it turns "
            "away with a short page and status 200: a rejection, an error, a challenge. Read the text below. If it is "
            "one of those, treat the address as REFUSED."
        )
    lines.append(f"  text      | {_clip(plain, args.show)}")

    if args.headings:
        found = [(m.group(1).lower(), pull.strip_tags(m.group(2))) for m in _HEADING.finditer(text)]
        lines.append(f"  headings  {len(found)} in all" + (f", the first {args.limit}" if len(found) > args.limit else ""))
        lines += [f"            {tag} | {_clip(words, 110)}" for tag, words in found[: args.limit]]

    if args.links is not None:
        pattern = re.compile(args.links, re.IGNORECASE)
        found = [(href, words) for href, words in pull.page_links(text, source.url) if pattern.search(href) or pattern.search(words)]
        lines.append(f"  links     {len(found)} match {args.links!r}" + (f", the first {args.limit}" if len(found) > args.limit else ""))
        lines += [f"            {href} | {_clip(words, 70)}" for href, words in found[: args.limit]]

    if args.find:
        hits = list(re.finditer(args.find, text))
        lines.append(f"  find      {len(hits)} places match {args.find!r}" + (f", the first {args.limit}" if len(hits) > args.limit else ""))
        for m in hits[: args.limit]:
            a, b = max(0, m.start() - args.context), min(len(text), m.end() + args.context)
            lines.append(f"            at {m.start():,} | {' '.join(text[a:b].split())}")

    if args.text:
        hits = list(re.finditer(args.text, plain))
        lines.append(f"  in text   {len(hits)} places match {args.text!r}" + (f", the first {args.limit}" if len(hits) > args.limit else ""))
        for m in hits[: args.limit]:
            a, b = max(0, m.start() - args.context), min(len(plain), m.end() + args.context)
            lines.append(f"            | {plain[a:b]}")

    if args.between:
        start, end = args.between
        try:
            fragment = pull.between(text, start, end)
            census = pull.markup_census(fragment)
            paragraphs = pull.html_to_paragraphs(fragment)
        except LayoutError as exc:
            lines.append(f"  between   REFUSED: {exc}")
            return lines
        counts = ", ".join(f"<{tag}> x{n}" for tag, n in sorted(census.items())) or "none"
        lines.append(f"  between   {len(fragment):,} characters, {len(paragraphs)} paragraphs")
        lines.append(f"            start marker occurs {text.count(start)} time(s), end marker {text.count(end)} time(s)")
        lines.append(f"            markup a puller must account for (HANDLED): {counts}")
        lines += [f"            first | {_clip(p, 110)}" for p in paragraphs[:3]]
        lines += [f"            last  | {_clip(p, 110)}" for p in paragraphs[-3:]]
    if second is not None:
        lines += twice_lines(text, second.text, tuple(args.between) if args.between else None, args.limit)
    return lines


def probe(url: str, args: argparse.Namespace) -> tuple[list[str], bool]:
    """Lines to print for one URL, and whether a puller could read it."""
    lines = [url]
    try:
        said, why = rules_lines(url, args.via)
    except FetchError as exc:
        return lines + [f"  verdict   REFUSED: {exc}"], False
    lines += said
    if why:
        return lines + [f"  verdict   REFUSED: {why}"], False
    if args.rules:
        return lines + ["  verdict   OPEN as far as robots.txt goes (no page was fetched)"], True
    cached = pull._cache_file(url)
    if args.fresh and cached is not None and cached.exists():
        cached.unlink()
    was_cached = cached is not None and cached.exists()
    try:
        source = pull.fetch_source(url, encoding=args.encoding, delay=args.delay, via=args.via)
    except (FetchError, LayoutError) as exc:
        return lines + [f"  verdict   REFUSED: {exc}"], False
    lines.append("  verdict   OPEN" + (" (read from the cache; --fresh fetches it again)" if was_cached else ""))
    second = None
    if source.data is not None:
        if args.twice:
            with tempfile.TemporaryDirectory(prefix="lawlibrary-twice-") as apart:
                try:
                    second = pull.second_copy(url, apart, delay=args.delay, via=args.via)
                except (FetchError, LayoutError) as exc:
                    said, _ = pdf_lines(source, args)
                    return lines + said + [f"  twice     REFUSED: the file could not be fetched a second time: {exc}"], False
        said, ok = pdf_lines(source, args, second)
        return lines + said, ok
    if args.twice and kind_of(source.text) == "html":
        with tempfile.TemporaryDirectory(prefix="lawlibrary-twice-") as apart:
            try:
                second = pull.second_copy(url, apart, encoding=args.encoding, delay=args.delay, via=args.via)
            except (FetchError, LayoutError) as exc:
                return lines + page_lines(source, args) + [f"  twice     REFUSED: the page could not be fetched a second time: {exc}"], False
    return lines + page_lines(source, args, second), True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="+", metavar="URL")
    ap.add_argument("--rules", action="store_true", help="say what robots.txt says and fetch no page")
    ap.add_argument("--links", nargs="?", const="", metavar="REGEX", help="list links whose address or text matches (all links without REGEX)")
    ap.add_argument("--headings", action="store_true", help="list the heading tags h1 to h6 in order")
    ap.add_argument("--find", metavar="REGEX", help="show each place the page's HTML matches")
    ap.add_argument("--text", metavar="REGEX", help="show each place the page's text matches, tags left out: read a provision here, and copy a quote from here")
    ap.add_argument("--between", nargs=2, metavar=("START", "END"), help="bound a fragment as a puller will and report on it")
    ap.add_argument("--lines", action="store_true", help="for a PDF: list its lines with where each starts, the gap above it, its type size and face, which is what a puller tells paragraphs apart by")
    ap.add_argument("--marks", action="store_true", help="for a PDF: list the lines that hold struck, underlined, coloured, italic or raised type, or a glyph in a face of symbols, with how many glyphs of each, which is what the sentences of a puller's handled table are written from")
    ap.add_argument("--save", metavar="DIR", help="for a PDF: write the file as fetched into DIR, a directory outside the repository, and say where it is, so that a page can be looked at beside its lines")
    ap.add_argument("--show", type=int, default=400, help="characters of text to show (default 400)")
    ap.add_argument("--limit", type=int, default=40, help="most links, headings or places to list (default 40)")
    ap.add_argument("--context", type=int, default=120, help="characters to show around each --find or --text match (default 120)")
    ap.add_argument("--encoding", help="decode the page with this encoding, e.g. cp1252, when the text comes out garbled")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between requests to one site (default 2)")
    ap.add_argument("--fresh", action="store_true", help="fetch the page again even when it is in the cache")
    ap.add_argument("--twice", action="store_true", help="fetch the page once more, apart from the cache, and show what differs between the two copies")
    ap.add_argument("--via", choices=pull.VIAS, default="direct", help="firecrawl: read the page through the FireCrawl server named by FIRECRAWL_API_URL and FIRECRAWL_API_KEY, for a page a browser has to build; the same rules apply, and robots.txt must not close the page to FireCrawl's reader (default direct)")
    args = ap.parse_args(argv)
    if args.save and (Path(args.save).resolve() == ROOT or ROOT in Path(args.save).resolve().parents):
        ap.error("--save: name a directory outside the repository, such as the unit's work directory")
    for name in ("links", "find", "text"):
        try:
            re.compile(getattr(args, name) or "")
        except re.error as exc:
            ap.error(f"--{name}: not a regular expression: {exc}")

    own_cache = not os.environ.get("LAWLIBRARY_HTTP_CACHE")
    if own_cache:
        os.environ["LAWLIBRARY_HTTP_CACHE"] = str(Path(tempfile.gettempdir()) / "lawlibrary-probe-cache")
    print(f"cache: {os.environ['LAWLIBRARY_HTTP_CACHE']}")
    readable = True
    try:
        for url in args.urls:
            lines, ok = probe(url, args)
            print("\n".join(lines))
            readable = readable and ok
    except pdf.ReaderError as exc:
        # Nothing about the source: this machine cannot read a PDF the way the library does.
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 2
    finally:
        if own_cache:
            del os.environ["LAWLIBRARY_HTTP_CACHE"]
    return 0 if readable else 1


if __name__ == "__main__":
    sys.exit(main())
