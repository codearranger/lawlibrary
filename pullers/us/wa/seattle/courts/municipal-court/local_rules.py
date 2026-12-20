#!/usr/bin/env python3
"""Pull the Seattle Municipal Court Local Rules into library/us/wa/seattle/courts/municipal-court/corpora/local-rules/.

Source: https://www.seattle.gov/courts/for-attorneys/local-court-rules
The page prints each rule as an accordion: an ``<h2>`` holding the rule's designation and title
(SMCLR ... for the criminal rules, SMCLIR ... for the infraction rules), then a ``<div class="content">``
with its text. The page's footer has further ``<h2>`` headings (Municipal Court, Citywide
Information, Policies); they lie outside the markers and are not rules.

Output: one document, local-rules.md, with a ``### SMCLR 8.2.1. MOTIONS`` heading per rule, in the
order the page prints them. Where the page prints a colon or a hyphen between a designation and its
title ("SMCLR 3.2.1: ELECTRONIC FILING ...", "SMCLR 74 - RULES ON APPEAL ..."), the heading has a
period there instead, so that the heading's anchor is the designation alone.

What goes under a notes heading, because it is not operative rule text: a bracketed paragraph that
closes a rule, which is its adoption or amendment history ("[Effective May 2, 1988.]").

Coverage: the 34 rules on that page. Not covered: the court's general administrative orders (a
separate page), forms, fees and the proposed rules out for public comment.
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.library import anchor  # noqa: E402
from lib.pull import (  # noqa: E402
    LayoutError,
    between,
    build_document,
    expect_edges,
    fetch_source,
    html_to_paragraphs,
    link_base,
    notes_heading,
    require_handled,
    run,
    split_by_headings,
    strip_tags,
    verbatim_notice,
    write_corpus,
)

URL = 'https://www.seattle.gov/courts/for-attorneys/local-court-rules'
BASE = "https://www.seattle.gov/"  # the page declares <base href="/">
CORPUS_DIR = _ROOT / "library" / "us" / "wa" / "seattle" / "courts" / "municipal-court" / "corpora" / "local-rules"
DOC_STEM = 'local-rules'
TITLE = 'Seattle Municipal Court Local Rules'
CITATION = 'Seattle Municipal Court Local Rules'
DOC_TYPE = 'court-rule'
LANGUAGE = 'en'
PUBLISHER = "the Seattle Municipal Court's Local Court Rules page (seattle.gov)"

# The accordion list that holds the rules starts at its container and ends with <main>.
START_MARKER = '<div class="padTop MainColumnAccordionListComponent"'
END_MARKER = "</main>"

HANDLED: dict[str, str] = {
    "a": "Kept as a Markdown link, with the address resolved against the page's base address. A link to this "
         "page whose text is another rule's designation points at that rule's heading in this document.",
    "em": "Italic type sets off the captions of subsections and, once, the words pro tempore. Kept as plain text.",
    "i": "An icon in each rule's heading that shows whether the accordion is open. It holds no text.",
    "s": "One empty strikethrough (a single space) in SMCLR 6.1. It strikes no words, so it is kept as nothing.",
}

VOLATILE: list[str] = []

# SMCLR 3.2(o), SMCLIR 2.6.1, SMCLR 7.3 (k)(1): the court's own designation, then a period.
UNIT_HEADING = r"^SMCL(I)?R \d+(\.\d+)*( ?\([a-z0-9]+\))*\. .+$"

MIN_UNITS = 30
MIN_COVERAGE = 0.9

FIRST_WORDS = "These rules are adopted pursuant to"
LAST_WORDS = "[Effective April 11, 2013]"

CURRENCY_NOTE = ("The page states no date of its own for the rules. Each rule ends with the date it took effect "
                 "or was amended, kept under the notes heading.")

_DESIGNATION = re.compile(
    r"^(?P<num>SMCL(?:I)?R \d+(?:\.\d+)*(?: ?\([a-z0-9]+\))*)(?:\s*[:.-]\s+|\s+)(?P<title>\S.*)$"
)
_BRACKETED = re.compile(r"(?s)^\[.+\]\.?$")
# The page declares each rule once: 25 SMCLR and 9 SMCLIR on the day this was written.
MIN_SMCLR, MIN_SMCLIR = 20, 8


def split_notes(paras: list[str]) -> tuple[list[str], list[str]]:
    """Split a rule's paragraphs into (operative text, closing bracketed history)."""
    cut = len(paras)
    while cut > 0 and _BRACKETED.match(paras[cut - 1]):
        cut -= 1
    return paras[:cut], paras[cut:]


def parse(fragment: str) -> tuple[list[str], list[str]]:
    """Return the body lines (headings are ours) and the designations, in page order."""
    parts = split_by_headings(fragment, ("h2",))
    rules = []
    for tag, heading, content in parts:
        if tag == "":
            if strip_tags(content):
                raise LayoutError(f"text before the first rule heading: {strip_tags(content)[:60]!r}")
            continue
        m = _DESIGNATION.match(heading)
        if not m:
            raise LayoutError(f"rule heading of an unknown shape: {heading!r}")
        num, title = m.group("num"), m.group("title").strip()
        rules.append((num, title, content))
    seen: set[str] = set()
    for num, _, _ in rules:
        a = anchor(num + ". x")
        if a in seen:
            raise LayoutError(f"{num} appears twice")
        seen.add(a)
    targets = {a: a for a in seen}

    def link(href: str, text: str) -> str | None:
        url = urllib.parse.urljoin(BASE, href.strip())
        parts_ = urllib.parse.urlsplit(url)
        if parts_.scheme not in ("http", "https"):
            raise LayoutError(f"link with an unexpected scheme: {href!r}")
        if parts_.netloc == "www.seattle.gov" and parts_.path.rstrip("/") == urllib.parse.urlsplit(URL).path:
            a = anchor(text.strip() + ". x")
            if a in targets:
                return f"{DOC_STEM}.md#{a}"
        return url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")

    lines: list[str] = []
    for num, title, content in rules:
        paras = html_to_paragraphs(content, link=link)
        if not paras:
            raise LayoutError(f"{num}: no text")
        text, tail = split_notes(paras)
        lines.append(f"### {num}. {title}")
        lines.extend(text)
        if tail:
            lines.append(notes_heading())
            lines.extend(tail)
    return lines, [n for n, _, _ in rules]


def main() -> int:
    source = fetch_source(URL)
    if link_base(source.text, URL) != BASE:
        raise LayoutError(f"the page declares the base address {link_base(source.text, URL)!r}; its links were read against {BASE!r}")
    fragment = between(source.text, START_MARKER, END_MARKER)
    markup = require_handled(fragment, HANDLED)
    lines, numbers = parse(fragment)
    units = sum(1 for line in lines if line.startswith("### "))
    if units < MIN_UNITS:
        raise LayoutError(f"parsed {units} units, expected at least {MIN_UNITS}")
    smclr = sum(1 for n in numbers if n.startswith("SMCLR "))
    smclir = sum(1 for n in numbers if n.startswith("SMCLIR "))
    if smclr < MIN_SMCLR or smclir < MIN_SMCLIR:
        raise LayoutError(f"found {smclr} SMCLR and {smclir} SMCLIR rules; the page held 25 and 9")
    expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)
    with_history = sum(1 for line in lines if line == notes_heading())
    if with_history < 0.5 * units:
        raise LayoutError(f"only {with_history} of {units} rules end with a bracketed history line; the layout changed")

    source_updated = None  # the page states no date
    draft = build_document(
        CORPUS_DIR,
        DOC_STEM,
        title=TITLE,
        citation=CITATION,
        doc_type=DOC_TYPE,
        text_status="consolidated",
        language=LANGUAGE,
        sources=[source],
        fragments=[fragment],
        lines=lines,
        header=[f"Source: {URL}", f"Rules: {units} ({smclr} SMCLR, {smclir} SMCLIR)"],
        notice=verbatim_notice(
            PUBLISHER,
            "Each rule's closing bracketed line, which gives when it took effect or was amended, is under",
            "the notes heading.",
        ),
        source_updated=source_updated,
        currency_note=CURRENCY_NOTE,
        min_coverage=MIN_COVERAGE,
        volatile=VOLATILE,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="complete",
        text_status="consolidated",
        source_updated=source_updated,
        currency_note=CURRENCY_NOTE,
        coverage_notes=(f"All {units} rules the page prints ({smclr} SMCLR and {smclir} SMCLIR), in the page's order, "
                        "as one document. Not reproduced: the court's general administrative orders, which are on "
                        "another page, and its forms and fees. Documents the rules link to (the penalty-schedule "
                        "files of SMCLIR 6.2) are linked, not reproduced."),
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    print(f"  {units} rules; {with_history} with closing history lines")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
