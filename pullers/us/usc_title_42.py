#!/usr/bin/env python3
"""Pull chapters of United States Code, Title 42: The Public Health and Welfare into library/us/corpora/usc-title-42/.

Source: the United States Code, 2024 Edition, as the U.S. Government Publishing Office
(govinfo.gov) publishes it in HTML, one page per chapter:
  https://www.govinfo.gov/content/pkg/USCODE-2024-title42/html/USCODE-2024-title42-chap126.htm

Output (library/us/corpora/usc-title-42/): one document per chapter, ``chapter-126.md``. A chapter
is a ``## Chapter 126. EQUAL OPPORTUNITY FOR INDIVIDUALS WITH DISABILITIES`` division, and each
subchapter, part and subpart the source prints is a division of its own, qualified with its
parents (``## Subchapter II, Part B, Subpart i. public transportation ...``). A section is a
``### Section 12101. Findings and purpose`` unit. The notes the source prints with a section
(editorial notes, amendments, statutory notes, executive documents), the section's source credit
and the footnotes sit under the notes headings, apart from the operative text.

Coverage: only the chapters in CHAPTERS. Chapter 126 is the Americans with Disabilities Act of
1990 as classified to the Code (sections 12101 to 12213). The chapter's own table of contents
(the "Sec." list and the subchapter lists that run on from it before the first section) is left
out; the headings stand in for it. No other chapter of Title 42 is held.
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

BASE = "https://www.govinfo.gov/content/pkg/USCODE-2024-title42/html/"
# (document name, page address). One entry per chapter whose address was read with the probe.
CHAPTERS = [
    ("chapter-126", BASE + "USCODE-2024-title42-chap126.htm"),
]
URL = CHAPTERS[0][1]
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "usc-title-42"
TITLE = "United States Code, Title 42: The Public Health and Welfare"
CITATION = "42 U.S.C."
DOC_TYPE = "code"
LANGUAGE = "en"
PUBLISHER = "the U.S. Government Publishing Office (govinfo.gov), United States Code, 2024 Edition"

# The chapter's table of contents starts at the analysis field. On this page it runs on into a
# notes field that holds only more of the list, up to the comment that opens the first section.
# The law text starts at that comment and ends at the end of the page body.
TOC_MARKER = "<!-- field-end:analysis -->"
START_MARKER = "<!-- documentid:"
END_MARKER = "</body>"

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
MIN_UNITS = 52
MIN_COVERAGE = 0.9
FIRST_WORDS = "(a) Findings"
LAST_WORDS = "see Short Title note set out under section 12101 of this title and Tables."

CURRENCY_NOTE = (
    "Each page's comments say \"currentthrough:20250106\" and its heading says \"United States Code, "
    "2024 Edition\". The page states no other date. The server's Last-Modified header only records "
    "when the page was generated."
)

SECTION_HEAD = re.compile(r'(?is)<h3 class="section-head">(.*?)</h3>')
STRUCT_HEAD = re.compile(
    r'(?s)<!-- field-start:structuralhead -->\s*<h3 class="(subchapter|part|subpart)-head">(.*?)</h3>\s*'
    r"<!-- field-end:structuralhead -->"
)
FIELD = re.compile(r"<!-- field-start:([\w-]+) -->")
CHAPTER_HEAD = re.compile(r'(?s)<h3 class="chapter-head"><strong>CHAPTER (\d+)&mdash;(.+?)</strong></h3>')
SECTION_NUM = re.compile(r"^(?:§|\[§)\s?(\d+[a-z]*)\.\s*(.*)$", re.S)
OPEN_BRACKET = re.compile(r"^\[§")
DIVISION_NAME = re.compile(r"^(SUBCHAPTER|Part|subpart) ([IVXLC]+|[A-Z]|[ivxlc]+)\u2014(.+)$", re.S)
# What the run-on table of contents is made of: list rows, the subheadings between them and
# field comments. Anything else that holds text there stops the puller.
TOC_PIECES = re.compile(
    r'(?s)<div class="two-column-analysis-style-content-(?:left|right)">[^<]*</div>'
    r'|<h4 class="(?:analysis-subhead|note-head)">.*?</h4>'
    r"|<!--.*?-->"
)


def paragraphs(html: str) -> list[str]:
    """Paragraphs of a piece of the page. A sub-heading inside a section's text is a paragraph."""
    html = re.sub(r'(?is)<h3 class="analysis-subhead">(.*?)</h3>', r"<p>\1</p>", html)
    return html_to_paragraphs(html)


def check_toc(toc: str) -> None:
    """The text between the analysis field and the first section must be table of contents only."""
    rest = TOC_PIECES.sub("", toc)
    if plain_text(rest).strip():
        raise LayoutError(f"text before the first section that is not the table of contents: {plain_text(rest)[:80]!r}")


def parse_pieces(content: str, lines: list[str], *, notes_only: bool) -> None:
    """Add the paragraphs of the fields in ``content``: the statute field is operative, any other
    field is a note. The notes heading is written once, at the first note."""
    in_notes = False
    pieces = FIELD.split(content)
    # pieces: text before the first field, then (name, text) pairs.
    heads = [("", pieces[0])] + list(zip(pieces[1::2], pieces[2::2]))
    for name, text in heads:
        paras = paragraphs(text)
        if not paras:
            continue
        if name == "statute" and not notes_only:
            if in_notes:
                raise LayoutError("operative text after notes")
            lines.extend(paras)
        elif name in ("", "head", "repealedhead", "analysis", "structuralhead", "statute"):
            raise LayoutError(f"text in field {name!r} that the puller does not expect: {paras[0][:60]!r}")
        else:
            if not in_notes:
                lines.append(notes_heading())
                in_notes = True
            lines.extend(paras)


def division_heading(kind: str, raw: str, path: dict[str, str]) -> str:
    """Our heading for a subchapter, part or subpart, qualified with its parents. ``path`` holds
    the identifiers of the divisions above it and is updated in place."""
    text = " ".join(strip_tags(raw).split())
    m = DIVISION_NAME.match(text)
    if not m:
        raise LayoutError(f"a division heading of an unknown shape: {text[:80]!r}")
    word, ident, catch = m.groups()
    if word.lower() != kind:
        raise LayoutError(f"a {kind} heading that reads {word!r}")
    if kind == "subchapter":
        path.clear()
        path["subchapter"] = f"Subchapter {ident}"
    elif kind == "part":
        if "subchapter" not in path:
            raise LayoutError("a part outside a subchapter")
        path.pop("subpart", None)
        path["part"] = f"Part {ident}"
    else:
        if "part" not in path:
            raise LayoutError("a subpart outside a part")
        path["subpart"] = f"Subpart {ident}"
    return ", ".join(path.values()) + f". {catch}"


def parse(fragment: str, chapter_heading: str) -> tuple[list[str], int]:
    lines = [f"## {chapter_heading}"]
    events = sorted(
        [(m.start(), m.end(), "section", m) for m in SECTION_HEAD.finditer(fragment)]
        + [(m.start(), m.end(), "division", m) for m in STRUCT_HEAD.finditer(fragment)],
        key=lambda e: e[0],
    )
    if not any(e[2] == "section" for e in events):
        raise LayoutError("no section headings in the chapter")
    if events[0][2] != "section" and fragment[: events[0][0]].strip():
        parse_pieces(fragment[: events[0][0]], lines, notes_only=True)
    path: dict[str, str] = {}
    seen: set[str] = set()
    last_num = 0
    units = 0
    for n, (start, end, kind, m) in enumerate(events):
        stop = events[n + 1][0] if n + 1 < len(events) else len(fragment)
        body = fragment[end:stop]
        if kind == "division":
            lines.append("## " + division_heading(m.group(1), m.group(2), path))
            parse_pieces(body, lines, notes_only=True)
            continue
        raw = strip_tags(m.group(1))
        mm = SECTION_NUM.match(" ".join(raw.split()))
        if not mm:
            raise LayoutError(f"a section heading of an unknown shape: {raw[:80]!r}")
        num, catch = mm.group(1), mm.group(2)
        if num in seen:
            raise LayoutError(f"section {num} twice")
        seen.add(num)
        value = int(re.match(r"\d+", num).group(0))
        if value < last_num:
            raise LayoutError(f"section {num} comes after section {last_num}")
        last_num = value
        units += 1
        if OPEN_BRACKET.match(raw):
            # A repealed section: the bracketed line is all the source prints as its text.
            lines.append(f"### Section {num}")
            lines.append(" ".join(raw.split()))
        else:
            if not catch:
                raise LayoutError(f"section {num} has no catchline")
            lines.append(f"### Section {num}. {catch}")
        parse_pieces(body, lines, notes_only=False)
    return lines, units


def main() -> int:
    drafts = []
    markup: dict[str, str] = {}
    updated = set()
    for stem, url in CHAPTERS:
        source = fetch_source(url, delay=2)
        m = CHAPTER_HEAD.search(source.text)
        if not m:
            raise LayoutError("chapter heading not found")
        number = m.group(1)
        if f"chap{number}.htm" not in url:
            raise LayoutError(f"the page is chapter {number}, not the one the address names")
        chapter_heading = f"Chapter {number}. {strip_tags(m.group(2))}"
        updated.update(re.findall(r"currentthrough:(\d{8})", source.text))
        toc_at = source.text.find(TOC_MARKER)
        if toc_at == -1 or source.text.find(TOC_MARKER, toc_at + 1) != -1:
            raise LayoutError("the table of contents marker must occur exactly once")
        fragment = between(source.text, START_MARKER, END_MARKER, after=toc_at)
        check_toc(source.text[toc_at + len(TOC_MARKER) : source.text.find(START_MARKER, toc_at)])
        markup.update(require_handled(fragment, HANDLED))
        lines, units = parse(fragment, chapter_heading)
        if units < MIN_UNITS:
            raise LayoutError(f"parsed {units} units, expected at least {MIN_UNITS}")
        expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)
        drafts.append(build_document(
            CORPUS_DIR,
            stem,
            title=f"{TITLE}, {chapter_heading}",
            citation=CITATION,
            doc_type=DOC_TYPE,
            text_status="consolidated",
            language=LANGUAGE,
            sources=[source],
            fragments=[fragment],
            # A page-break comment (<!-- PDFPage:8238 -->) can sit inside a word of the source.
            # A reader of the page sees the word whole, so the comparison text is the fragment's
            # text with its comments taken out. It is read from the source, never from the document.
            verify_text=plain_text(re.sub(r"(?s)<!--.*?-->", "", fragment)),
            lines=lines,
            header=[f"Source: {url}", f"Units: {units}"],
            notice=verbatim_notice(
                PUBLISHER,
                "Under the notes headings are the notes the publisher prints with each section",
                "(editorial notes, amendments, statutory notes, executive documents), the section's",
                "source credit and the footnotes. The chapter's table of contents is left out.",
            ),
            source_updated=None,
            currency_note=CURRENCY_NOTE,
            min_coverage=MIN_COVERAGE,
            volatile=VOLATILE,
            record_validators=False,
        ))
    if len(updated) != 1:
        raise LayoutError(f"the pages state {len(updated)} different 'current through' dates")
    write_corpus(
        CORPUS_DIR,
        drafts,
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
