#!/usr/bin/env python3
"""Pull sections of United States Code, Title 47: Telecommunications into library/us/corpora/usc-title-47/.

Source: the United States Code, 2024 Edition, as the U.S. Government Publishing Office
(govinfo.gov) publishes it in HTML, one page per chapter:
  https://www.govinfo.gov/content/pkg/USCODE-2024-title47/html/USCODE-2024-title47-chap5.htm

Output (library/us/corpora/usc-title-47/): one document per chapter, ``chapter-5.md``, holding
only the sections in SECTIONS. The chapter is a ``## Chapter 5. WIRE OR RADIO COMMUNICATION``
division; above each section stands a division for the subchapter and part the page's own
``expcite`` comment places it in (``## Subchapter II, Part I. Common Carrier Regulation``). A
section is a ``### Section 225. Telecommunications services ...`` unit. The notes the source
prints with a section (editorial notes, amendments, statutory notes), the section's source credit
and the footnotes sit under the notes headings.

Coverage: only the sections in SECTIONS, which the Americans with Disabilities Act of 1990 added
or amended generally: section 225 (as added by Pub. L. 101-336, title IV, section 401(a)) and
section 611 (amended by Pub. L. 101-336, title IV, section 402), as each section's source credit
says. No other section of Chapter 5 and no other chapter of Title 47 is held.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    LayoutError,
    between,
    build_document,
    expect_edges,
    fetch_source,
    html_to_paragraphs,
    notes_heading,
    plain_text,
    require_handled,
    run,
    strip_tags,
    verbatim_notice,
    write_corpus,
)

URL = "https://www.govinfo.gov/content/pkg/USCODE-2024-title47/html/USCODE-2024-title47-chap5.htm"
CHAPTER = "5"
# The sections held, each with the words its source credit must hold: the credit is what ties
# the section to the Americans with Disabilities Act.
SECTIONS = {
    "225": "as added Pub. L. 101&ndash;336, title IV, &sect;401(a)",
    "611": "amended Pub. L. 101&ndash;336, title IV, &sect;402",
}
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "usc-title-47"
TITLE = "United States Code, Title 47: Telecommunications"
CITATION = "47 U.S.C."
DOC_TYPE = "code"
LANGUAGE = "en"
PUBLISHER = "the U.S. Government Publishing Office (govinfo.gov), United States Code, 2024 Edition"

# Each section's text starts at its heading and ends at the comment that opens the next item
# of the page.
START_MARKER = '<h3 class="section-head">&sect;{}. '
END_MARKER = "<!-- documentid:"

HANDLED: dict[str, str] = {
    "a": "Links in the chapter body are the anchors of footnote marks (an address that begins with #). "
         "Only their text is kept.",
    "i": "Italics set case names, titles and similar words in the notes. They are kept as plain text.",
    "sup": "Superscripts carry the footnote marks in the operative text and in the footnotes. The mark "
           "stays as a digit in the text, and the footnote itself is kept under a notes heading.",
    "table": "A table is kept as paragraphs, one per row, with the cells separated by a vertical bar.",
}

VOLATILE: list[str] = []

UNIT_HEADING = r"^Section \d+[a-z]*(\. .+)?$"
MIN_UNITS = len(SECTIONS)
MIN_COVERAGE = 0.9
FIRST_WORDS = "(a) Definitions"
LAST_WORDS = "set out as a note under section 521 of this title."

CURRENCY_NOTE = (
    "Each page's comments say \"currentthrough:20250106\" and its heading says \"United States Code, "
    "2024 Edition\". The page states no other date. The server's Last-Modified header only records "
    "when the page was generated."
)

CHAPTER_HEAD = re.compile(r'(?s)<h3 class="chapter-head"><strong>CHAPTER (\d+)&mdash;(.+?)</strong></h3>')
SECTION_HEAD = re.compile(r'(?s)^<h3 class="section-head">&sect;(\d+[a-z]*)\. (.+?)</h3>')
EXPCITE = re.compile(r"<!-- expcite:(.*?) -->")
FIELD = re.compile(r"<!-- field-start:([\w-]+) -->")
DIVISION = re.compile(r"^(SUBCHAPTER|Part) ([IVXLC]+|[A-Z])-(.+)$")


def divisions(page: str, start: int, number: str) -> list[str]:
    """The subchapter and part a section stands in, from the expcite comment before it."""
    m = None
    for m in EXPCITE.finditer(page, 0, start):
        pass
    if m is None:
        raise LayoutError(f"no expcite comment before section {number}")
    steps = m.group(1).split("!@!")
    if steps[-1] != f"Sec. {number}" or not steps[1].startswith(f"CHAPTER {CHAPTER}-"):
        raise LayoutError(f"the expcite comment before section {number} reads {m.group(1)!r}")
    names, catch = [], ""
    for step in steps[2:-1]:
        d = DIVISION.match(step)
        if not d:
            raise LayoutError(f"a division of an unknown shape: {step!r}")
        names.append(f"{d.group(1).capitalize()} {d.group(2)}")
        catch = d.group(3)
    if not names:
        raise LayoutError(f"section {number} stands in no subchapter")
    return [", ".join(names) + f". {catch}"]


def parse_section(fragment: str, number: str, lines: list[str]) -> None:
    m = SECTION_HEAD.match(fragment)
    if not m or m.group(1) != number:
        raise LayoutError(f"the text of section {number} does not begin with its heading")
    lines.append(f"### Section {number}. {strip_tags(m.group(2))}")
    pieces = FIELD.split(fragment[m.end():])
    in_notes = False
    for name, text in zip(pieces[1::2], pieces[2::2]):
        paras = html_to_paragraphs(text)
        if not paras:
            continue
        if name == "statute":
            if in_notes:
                raise LayoutError("operative text after notes")
            lines.extend(paras)
        elif name in ("head", "repealedhead", "analysis", "structuralhead"):
            raise LayoutError(f"text in field {name!r} that the puller does not expect: {paras[0][:60]!r}")
        else:
            if not in_notes:
                lines.append(notes_heading())
                in_notes = True
            lines.extend(paras)
    if html_to_paragraphs(pieces[0]):
        raise LayoutError(f"text in section {number} outside its fields")


def main() -> int:
    source = fetch_source(URL, delay=2)
    page = source.text
    m = CHAPTER_HEAD.search(page)
    if not m or m.group(1) != CHAPTER:
        raise LayoutError("the chapter heading was not found")
    chapter_heading = f"Chapter {CHAPTER}. {strip_tags(m.group(2))}"
    dates = set(re.findall(r"currentthrough:(\d{8})", page))
    if len(dates) != 1:
        raise LayoutError(f"the page states {len(dates)} different 'current through' dates")
    lines = [f"## {chapter_heading}"]
    fragments = []
    markup: dict[str, str] = {}
    for number, credit in SECTIONS.items():
        start = START_MARKER.format(number)
        if page.count(start) != 1:
            raise LayoutError(f"the heading of section {number} must occur exactly once")
        fragment = between(page, start, END_MARKER)
        if credit not in fragment:
            raise LayoutError(f"the source credit of section {number} does not say {credit!r}")
        markup.update(require_handled(fragment, HANDLED))
        for heading in divisions(page, page.index(start), number):
            lines.append(f"## {heading}")
        parse_section(fragment, number, lines)
        fragments.append(fragment)
    units = sum(1 for line in lines if line.startswith("### "))
    if units < MIN_UNITS:
        raise LayoutError(f"parsed {units} units, expected {MIN_UNITS}")
    expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)
    draft = build_document(
        CORPUS_DIR,
        f"chapter-{CHAPTER}",
        title=f"{TITLE}, {chapter_heading}",
        citation=CITATION,
        doc_type=DOC_TYPE,
        text_status="consolidated",
        language=LANGUAGE,
        sources=[source],
        fragments=fragments,
        # The comparison text is the sections' text with the page's comments taken out (a page
        # break comment can sit inside a word). It is read from the source, never from the document.
        verify_text=" ".join(plain_text(re.sub(r"(?s)<!--.*?-->", "", f)) for f in fragments),
        lines=lines,
        header=[f"Source: {URL}", f"Units: {units}"],
        notice=verbatim_notice(
            PUBLISHER,
            "Only the sections that the Americans with Disabilities Act of 1990 added or amended",
            "generally are held. Under the notes headings are the notes the publisher prints with",
            "each section, the section's source credit and the footnotes.",
        ),
        source_updated=None,
        currency_note=CURRENCY_NOTE,
        min_coverage=MIN_COVERAGE,
        volatile=VOLATILE,
        record_validators=False,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="partial",
        text_status="consolidated",
        source_updated=None,
        currency_note=CURRENCY_NOTE,
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
