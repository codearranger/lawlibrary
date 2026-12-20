#!/usr/bin/env python3
"""Pull chapters of United States Code, Title 28: Judiciary and Judicial Procedure into library/us/corpora/usc-title-28/.

Source: the United States Code, 2024 Edition, as the U.S. Government Publishing Office
(govinfo.gov) publishes it in HTML, one page per chapter:
  https://www.govinfo.gov/content/pkg/USCODE-2024-title28/html/USCODE-2024-title28-partI-chap5.htm

Output (library/us/corpora/usc-title-28/): one document per chapter, ``chapter-5.md``. A chapter
is a ``## Chapter 5. DISTRICT COURTS`` division; a section is a ``### Section 81. Alabama``
unit. The notes the source prints with a chapter or a section (historical and revision notes,
editorial notes, amendments, statutory notes), the section's source credit and the footnotes
sit under the notes headings, apart from the operative text. A repealed section keeps its
bracketed line as its text.

Coverage: only the chapters in CHAPTERS, which are the chapter pages whose address was found.
The chapter's own table of contents (the "Sec." list before the first note) is left out; the
section headings stand in for it. No other chapter of Title 28 is held.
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

BASE = "https://www.govinfo.gov/content/pkg/USCODE-2024-title28/html/"
# (document name, page address). One entry per chapter whose address was found in a page the
# probe read.
CHAPTERS = [
    ("chapter-5", BASE + "USCODE-2024-title28-partI-chap5.htm"),
]
URL = CHAPTERS[0][1]
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "usc-title-28"
TITLE = "United States Code, Title 28: Judiciary and Judicial Procedure"
CITATION = "28 U.S.C."
DOC_TYPE = "code"
LANGUAGE = "en"
PUBLISHER = "the U.S. Government Publishing Office (govinfo.gov), United States Code, 2024 Edition"

# The law text of a chapter page starts right after its table of contents and ends at the end
# of the page body.
START_MARKER = "<!-- field-end:analysis -->"
END_MARKER = "</body>"

HANDLED: dict[str, str] = {
    "a": "Links in the chapter body are the anchors of footnote marks (an address that begins with #). "
         "Only their text is kept.",
    "i": "Italics set case names, titles and similar words in the notes, and in operative text on "
         "one occasion. They are kept as plain text.",
    "sup": "Superscripts carry the footnote marks in the operative text and in the footnotes. The mark "
           "stays as a digit in the text, and the footnote itself is kept under a notes heading.",
    "table": "A table is kept as paragraphs, one per row, with the cells separated by a vertical bar.",
}

VOLATILE: list[str] = []

UNIT_HEADING = r"^Section \d+[A-Z]*(\. .+)?$"
MIN_UNITS = 65
MIN_COVERAGE = 0.9
FIRST_WORDS = "Historical and Revision Notes"
LAST_WORDS = "see sections 138 and 139 of this title."

CURRENCY_NOTE = (
    "Each page's comments say \"currentthrough:20250106\" and its heading says \"United States Code, "
    "2024 Edition\". The page states no other date. The server's Last-Modified header only records "
    "when the page was generated."
)

SECTION_HEAD = re.compile(r'(?is)<h3 class="section-head">(.*?)</h3>')
FIELD = re.compile(r"<!-- field-start:([\w-]+) -->")
CHAPTER_HEAD = re.compile(r'(?s)<h3 class="chapter-head"><strong>CHAPTER (\d+)&mdash;(.+?)</strong></h3>')
SECTION_NUM = re.compile(r"^(?:§|\[§)\s?(\d+[A-Z]*)\.\s*(.*)$", re.S)
OPEN_BRACKET = re.compile(r"^\[§")


def paragraphs(html: str) -> list[str]:
    """Paragraphs of a piece of the page. A sub-heading inside a section's text is a paragraph."""
    html = re.sub(r'(?is)<h3 class="analysis-subhead">(.*?)</h3>', r"<p>\1</p>", html)
    return html_to_paragraphs(html)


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


def parse(fragment: str, chapter_heading: str) -> tuple[list[str], int]:
    lines = [f"## {chapter_heading}"]
    heads = list(SECTION_HEAD.finditer(fragment))
    if not heads:
        raise LayoutError("no section headings in the chapter")
    # Notes of the chapter itself, before the first section.
    parse_pieces(fragment[: heads[0].start()], lines, notes_only=True)
    seen: set[str] = set()
    for n, m in enumerate(heads):
        end = heads[n + 1].start() if n + 1 < len(heads) else len(fragment)
        raw = strip_tags(m.group(1))
        mm = SECTION_NUM.match(" ".join(raw.split()))
        if not mm:
            raise LayoutError(f"a section heading of an unknown shape: {raw[:80]!r}")
        num, catch = mm.group(1), mm.group(2)
        if num in seen:
            raise LayoutError(f"section {num} twice")
        seen.add(num)
        body = fragment[m.end() : end]
        if OPEN_BRACKET.match(raw):
            # A repealed section: the bracketed line is all the source prints as its text.
            lines.append(f"### Section {num}")
            lines.append(" ".join(raw.split()))
        else:
            if not catch:
                raise LayoutError(f"section {num} has no catchline")
            lines.append(f"### Section {num}. {catch}")
        parse_pieces(body, lines, notes_only=False)
    return lines, len(heads)


def main() -> int:
    drafts = []
    markup: dict[str, str] = {}
    sources = []
    updated = set()
    for stem, url in CHAPTERS:
        source = fetch_source(url, delay=2)
        sources.append(source)
        m = CHAPTER_HEAD.search(source.text)
        if not m:
            raise LayoutError("chapter heading not found")
        number = m.group(1)
        if f"chap{number}.htm" not in url:
            raise LayoutError(f"the page is chapter {number}, not the one the address names")
        chapter_heading = f"Chapter {number}. {strip_tags(m.group(2))}"
        updated.update(re.findall(r"currentthrough:(\d{8})", source.text))
        fragment = between(source.text, START_MARKER, END_MARKER)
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
            # A page-break comment (<!-- PDFPage:54 -->) can sit inside a word of the source ("coun" + "ties").
            # A reader of the page sees the word whole, so the comparison text is the fragment's text
            # with its comments taken out. It is read from the source, never from the document.
            verify_text=plain_text(re.sub(r"(?s)<!--.*?-->", "", fragment)),
            lines=lines,
            header=[f"Source: {url}", f"Units: {units}"],
            notice=verbatim_notice(
                PUBLISHER,
                "Under the notes headings are the notes the publisher prints with the chapter and with each",
                "section (historical and revision notes, editorial notes, amendments, statutory notes), the",
                "section's source credit and the footnotes. The chapter's table of contents is left out.",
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
