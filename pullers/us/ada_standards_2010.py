#!/usr/bin/env python3
"""Pull the 2010 ADA Standards for Accessible Design into library/us/corpora/ada-standards-2010/.

Source: https://www.ada.gov/law-and-regs/design-standards/2010-stds/, the Department of
Justice's online version of the 2010 Standards, one HTML page.

Output: library/us/corpora/ada-standards-2010/ada-standards-2010.md, one document in three
divisions, as the page has them:
  ``## Title II. 2010 STANDARDS FOR STATE AND LOCAL GOVERNMENT FACILITIES: TITLE II``, with the
  unit ``### 28 CFR 35.151. New construction and alterations``;
  ``## Title III. ...`` and ``## 28 CFR Part 36, Subpart D. New Construction and Alterations``,
  with a unit per section, ``### 28 CFR 36.401. New construction``;
  ``## 2004 ADAAG. ...``, with a division per chapter, ``## 2004 ADAAG, Chapter 1: APPLICATION
  AND ADMINISTRATION``, and a unit per section, ``### 2004 ADAAG, 101. Purpose``.
The page sets the heading of section 1004 as a bold paragraph, not as a heading as it does every
other section: it is read as a unit heading all the same.

What is not operative text sits under a notes heading: the Department's introduction and its
explanations at the head of each division (where the regulations and the 2004 ADAAG stand, the
compliance dates, where to find more information), each "Advisory" note of the 2004 ADAAG, the
number and caption of each figure, and the Department's pointers from the regulations to the
2004 ADAAG. Section 104.3 of the 2004 ADAAG says figures are "provided for informational purposes
only".

Coverage: the whole page between its first heading and its date. The library holds no images:
the drawings of the figures, the two diagrams at the head of the Title II and Title III
divisions, and the tactile symbols and braille in Table 407.4.7.1.3, which the page gives only
as images, are left out. The page's closing line "last updated December 7, 2012" is read for
the date and is not held as text.

The page writes three pieces of markup escaped, so that a browser shows them as text: the
opening and closing tags of the last row of Table 240.2.1.2 ("tr>" and "</tr>") and the picture
of Figure 705.1 with its description. They are read as markup (REPAIRS, BROKEN_PICTURE).
"""

from __future__ import annotations

import html
import re
import sys
from datetime import datetime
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
    require_handled,
    run,
    strip_tags,
    text_heading,
    verbatim_notice,
    write_corpus,
)

URL = "https://www.ada.gov/law-and-regs/design-standards/2010-stds/"
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "ada-standards-2010"
DOC_STEM = "ada-standards-2010"
TITLE = "2010 ADA Standards for Accessible Design"
CITATION = "2010 ADA Standards"
DOC_TYPE = "regulation"
LANGUAGE = "en"
PUBLISHER = "the U.S. Department of Justice, Civil Rights Division (ADA.gov)"

# The text starts at the page's block of headed content and ends at the date line under it.
START_MARKER = '<div class="interactive-headers">'
END_MARKER = '<p class="text-thin font-sans-3xs">'

HANDLED: dict[str, str] = {
    "a": "A link: to a section of the page, to another page of ADA.gov, or to a standards body "
         "named in section 105.2. Its text is kept and the link is not.",
    "em": "Italic type, once, for the signal \"See\" in a citation. The words are kept as plain text.",
    "u": "Underlining, once, for \"et seq\" in a citation. The words are kept as plain text.",
    "table": "A table is kept as paragraphs: its caption, then one paragraph per row with the "
             "cells separated by a vertical bar. Column headings are the first row.",
    "img": "A picture: the drawing of a figure, a diagram, or a tactile symbol or braille cell in "
           "a table. The library holds no images, so the picture is left out; a table cell that "
           "held only a picture is empty.",
}

VOLATILE: list[str] = []

# Markup the page writes escaped, so that a browser shows the tag as text. Each is repaired
# before the text is read, and each must occur exactly once: (as the page has it, as it is read,
# what it is).
REPAIRS: list[tuple[str, str, str]] = [
    (
        '</tr>\ntr&gt;\n<th scope="row">26 and over</th>',
        '</tr>\n<tr>\n<th scope="row">26 and over</th>',
        "the opening tag of the last row of Table 240.2.1.2",
    ),
    (
        "<td>5</td>\n&lt;/tr&gt;\n</tbody>",
        "<td>5</td>\n</tr>\n</tbody>",
        "the closing tag of the last row of Table 240.2.1.2",
    ),
]
# The picture of Figure 705.1, written escaped with its description and a template's closing
# mark: it is taken out, as every picture is.
BROKEN_PICTURE = re.compile(r'&lt;img src="/assets/images/project-images/ADA-AB102\.gif" alt="[^"]*" %\}')

UNIT_HEADING = r"^(28 CFR \d+\.\d+(–\d+\.\d+)?|2004 ADAAG, \d{3,4})\. .+$"

# 28 CFR 35.151; 28 CFR 36.401 to 36.406 and the reserved range; the 118 sections of the 2004
# ADAAG.
MIN_UNITS = 126
MIN_COVERAGE = 0.9

FIRST_WORDS = "The Department of Justice published revised regulations for Titles II and III"
LAST_WORDS = "shall be provided at shooting facilities with firing positions."

_TOKEN = re.compile(
    r"(?s)<(?P<h>h[23])\b[^>]*>(?P<head>.*?)</(?P=h)>"
    r"|<details\b[^>]*>(?P<details>.*?)</details>"
    r"|<figure\b[^>]*>(?P<figure>.*?)</figure>"
    # A section heading set as a bold paragraph: a number and a title with no full stop.
    r"|<p>\s*<strong>(?P<boldhead>\d{3,4} [A-Z][^<]*[^.<\s])\s*</strong>\s*</p>"
)
_UPDATED = re.compile(r"^last updated ((?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4})$")
_POINTER = re.compile(r"^The remaining text of the 2010 Standards for Title (?:II|III) – the 2004 ADAAG – can be found at ")
_TITLE_DIV = re.compile(r"^2010 STANDARDS FOR (?:STATE AND LOCAL GOVERNMENT|PUBLIC ACCOMMODATIONS AND COMMERCIAL) FACILITIES: TITLE (II|III)$")
_ADAAG_DIV = re.compile(r"^2010 STANDARDS FOR TITLES II AND III FACILITIES: 2004 ADAAG$")
_PART36_DIV = re.compile(r"^28 CFR part 36, subpart D – (New Construction and Alterations)$")
_CHAPTER = re.compile(r"^CHAPTER (\d+): (.+)$")
_SECTION_35 = re.compile(r"^28 CFR (35\.151) (.+)$")
_SECTION_36 = re.compile(r"^§(36\.\d+) (.+)$")
_RESERVED_36 = re.compile(r"^§(36\.\d+) – (36\.\d+) (\[Reserved\])$")
_ADAAG_SECTION = re.compile(r"^(\d{3,4}) (.+)$")
_EXPLANATIONS = {"For More Information", "Compliance Date for Title II", "Compliance Date for Title III"}
_APPENDIX_HEADS = {"Appendix to 35.151(c)", "Appendix to 36.406(a)"}


def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(strip_tags(fragment))).strip()


def parse(fragment: str) -> tuple[list[str], int, str]:
    """Return (lines, units, the "last updated" line)."""
    lines: list[str] = []
    units = 0
    # "pre": the explanations at the head of a division, which are notes; "division": a
    # division that must open with a unit; "unit": the text of a section.
    context = "pre"
    in_notes = False
    updated = ""
    last36 = 0.0
    chapter = 0
    last_adaag = 0

    def heading(line: str, new_context: str) -> None:
        nonlocal context, in_notes
        lines.append(line)
        context = new_context
        in_notes = False

    def notes(paras: list[str]) -> None:
        nonlocal in_notes
        if paras and not in_notes:
            lines.append(notes_heading())
            in_notes = True
        lines.extend(paras)

    def text(paras: list[str]) -> None:
        nonlocal in_notes
        if paras and in_notes:
            lines.append(text_heading())
            in_notes = False
        lines.extend(paras)

    def body(chunk: str) -> None:
        nonlocal updated
        for p in html_to_paragraphs(chunk):
            m = _UPDATED.match(p)
            if m:
                if updated:
                    raise LayoutError("a second \"last updated\" line")
                updated = p
            elif updated:
                raise LayoutError(f"text after the \"last updated\" line: {p[:60]!r}")
            elif context == "pre":
                notes([p])
            elif context == "division":
                raise LayoutError(f"text before the first section of a division: {p[:60]!r}")
            elif _POINTER.match(p):
                notes([p])
            else:
                text([p])

    def adaag_section(number: str, title: str) -> None:
        nonlocal units, last_adaag
        n = int(number)
        if not chapter or n // 100 != chapter or n <= last_adaag:
            raise LayoutError(f"section {number} in chapter {chapter}, after section {last_adaag}")
        last_adaag = n
        heading(f"### 2004 ADAAG, {number}. {title}", "unit")
        units += 1

    pos = 0
    for m in _TOKEN.finditer(fragment):
        body(fragment[pos : m.start()])
        pos = m.end()
        if updated:
            raise LayoutError("a heading after the \"last updated\" line")
        if m.group("h"):
            head = _plain(m.group("head"))
            level = m.group("h")
            if level == "h2" and head == "Introduction" and not lines:
                heading("## Introduction", "pre")
            elif level == "h2" and (t := _TITLE_DIV.match(head)):
                heading(f"## Title {t.group(1)}. {head}", "pre")
            elif level == "h2" and (s := _SECTION_35.match(head)):
                heading(f"### 28 CFR {s.group(1)}. {s.group(2)}", "unit")
                units += 1
            elif level == "h2" and (d := _PART36_DIV.match(head)):
                heading(f"## 28 CFR Part 36, Subpart D. {d.group(1)}", "division")
            elif level == "h2" and _ADAAG_DIV.match(head):
                heading(f"## 2004 ADAAG. {head}", "pre")
            elif level == "h2" and (c := _CHAPTER.match(head)):
                if int(c.group(1)) != chapter + 1:
                    raise LayoutError(f"chapter {c.group(1)} after chapter {chapter}")
                chapter = int(c.group(1))
                heading(f"## 2004 ADAAG, Chapter {chapter}: {c.group(2)}", "division")
            elif head in _APPENDIX_HEADS and context == "unit":
                # The appendix to a paragraph of the section, printed inside it.
                text([head])
            elif level == "h3" and head in _EXPLANATIONS and context == "pre":
                notes([head])
            elif level == "h3" and (r := _RESERVED_36.match(head)):
                heading(f"### 28 CFR {r.group(1)}–{r.group(2)}. {r.group(3)}", "unit")
                units += 1
            elif level == "h3" and (s := _SECTION_36.match(head)):
                if float(s.group(1)) <= last36:
                    raise LayoutError(f"section {s.group(1)} out of order")
                last36 = float(s.group(1))
                heading(f"### 28 CFR {s.group(1)}. {s.group(2)}", "unit")
                units += 1
            elif level == "h3" and chapter and (a := _ADAAG_SECTION.match(head)):
                adaag_section(a.group(1), a.group(2))
            else:
                raise LayoutError(f"a heading of an unknown shape: <{level}> {head[:80]!r}")
        elif m.group("boldhead"):
            a = _ADAAG_SECTION.match(_plain(m.group("boldhead")))
            if not chapter or not a:
                raise LayoutError(f"a bold heading outside the 2004 ADAAG: {m.group('boldhead')[:60]!r}")
            adaag_section(a.group(1), a.group(2))
        elif m.group("details") is not None:
            if context != "unit":
                raise LayoutError("an advisory outside a section")
            notes(html_to_paragraphs(m.group("details")))
        else:
            if context != "unit":
                raise LayoutError("a figure outside a section")
            notes(html_to_paragraphs(m.group("figure")))
    body(fragment[pos:])
    if not updated:
        raise LayoutError("no \"last updated\" line at the end of the text")
    return lines, units, updated


def main() -> int:
    source = fetch_source(URL)
    fragment = between(source.text, START_MARKER, END_MARKER)
    for broken, fixed, what in REPAIRS:
        if fragment.count(broken) != 1:
            raise LayoutError(f"{what}: expected once, found {fragment.count(broken)} times")
        fragment = fragment.replace(broken, fixed)
    fragment, pictures = BROKEN_PICTURE.subn("", fragment)
    if pictures != 1:
        raise LayoutError(f"the escaped picture of Figure 705.1: expected once, found {pictures} times")
    if "&lt;" in fragment:
        raise LayoutError("markup written escaped that the puller does not repair")
    markup = require_handled(fragment, HANDLED)
    lines, units, updated = parse(fragment)
    if units < MIN_UNITS:
        raise LayoutError(f"parsed {units} units, expected at least {MIN_UNITS}")
    expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)

    stated = _UPDATED.match(updated).group(1)
    iso = datetime.strptime(stated, "%B %d, %Y").date().isoformat()
    tail = source.text[source.text.index(END_MARKER) :]
    date = re.search(r'<time datetime="(\d{4}-\d{2}-\d{2})[^"]*"\s*>\s*([^<]+?)\s*</time>', tail)
    if not date:
        raise LayoutError("no date under the text")
    currency = (
        f"The page ends \"{updated}\", and under it gives the date \"{date.group(2)}\", the day the "
        "Department of Justice published the regulations that adopted the 2010 Standards."
    )
    if source.last_modified:
        currency += f" The server's Last-Modified header gives {source.last_modified[:10]}."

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
        left_out=(updated,),
        header=[f"Source: {URL}", f"Units: {units}"],
        notice=verbatim_notice(
            PUBLISHER,
            "Under the notes headings are the Department's introduction and explanations, the",
            "Advisory notes of the 2004 ADAAG, and the number and caption of each figure.",
            "Pictures are left out.",
        ),
        source_updated=iso,
        currency_note=currency,
        min_coverage=MIN_COVERAGE,
        volatile=VOLATILE,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="complete",
        text_status="consolidated",
        source_updated=iso,
        currency_note=currency,
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
