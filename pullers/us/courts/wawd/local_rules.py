#!/usr/bin/env python3
"""Pull the Local Supplemental Admiralty Rules of the United States District Court for the Western
District of Washington into library/us/courts/wawd/corpora/local-rules/.

Source: https://www.wawd.uscourts.gov/local-rules-and-orders
The court's page links five sets of local rules, each as a PDF. This puller reads the page, takes the
address of the file from the one link whose words are exactly "Local Supplemental Admiralty Rules",
and reads that file. It stops when the page has no such link or more than one. The page prints a
heading with the same words over the link, and between the two a date ("Effective of 3/17/2014."),
which becomes source_updated. The puller stops when the date no longer stands there.

Output: one document, admiralty-rules.md, with one ``### LAR 100. TITLE AND SCOPE OF THESE RULES``
heading for each rule and for each range of reserved rules (``### LAR 106 THROUGH 109. RESERVED``).
The identifier is always written "LAR <number>"; the file prints one range without the space
("LAR102 THROUGH 104"), and that line of the file is named in left_out. The catchline is the file's own,
capitals included. The file's first line, "SUPPLEMENTAL ADMIRALTY RULES", is the file's own title and no
unit; the document's own title ("Local Supplemental Admiralty Rules ...") has its words, in order,
so the verbatim check accepts the line as passed over and left_out does not name it.

Coverage: the corpus is partial. This puller holds the admiralty rules only. The other four sets of
rules that the page links are not pulled: see coverage_notes in corpus.yaml.

A PDF holds lines, not paragraphs. A line begins a paragraph when it is set in from the margin, stands
below a gap, changes between bold and plain type, or follows a line that ended with room to spare for
its first word. The layout was looked at on 2026-12-20. A caption inside a rule stands on a line of its
own at the margin, in bold type in some rules and in plain type in others: it stays in the text as a
paragraph of its own and is never a heading. No check can see a wrong paragraph break, so after a
change to the file its paragraphs are compared by eye (see
.claude/skills/add-corpus/references/pdf-sources.md).
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from datetime import date
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    LayoutError,
    PdfLine,
    build_document,
    expect_edges,
    fetch_source,
    page_links,
    pdf_join,
    pdf_paragraphs,
    pdf_room_left,
    pdf_text,
    plain_text,
    run,
    verbatim_notice,
    write_corpus,
)

URL = "https://www.wawd.uscourts.gov/local-rules-and-orders"
CORPUS_DIR = _ROOT / "library" / "us" / "courts" / "wawd" / "corpora" / "local-rules"
DOC_STEM = "admiralty-rules"
TITLE = "Local Supplemental Admiralty Rules (Western District of Washington)"
CITATION = "Local Admiralty Rules (Western District of Washington)"
DOC_TYPE = "court-rule"
LANGUAGE = "en"
PUBLISHER = "the United States District Court for the Western District of Washington (www.wawd.uscourts.gov)"
LINK_WORDS = "Local Supplemental Admiralty Rules"  # the words of the one link that leads to the file

HANDLED: dict[str, str] = {
    "symbol": "Two glyphs that the file takes from another face than the rest of its text (CourierNewPSMT) and gives "
              "as an equals sign (=): one on page 4 in \"five days= written notice\" and one on page 7 in "
              "\"marshal=s\". The page shows an equals sign at each, as the file says. Kept as the file gives them.",
}

# The file has no running head, no running foot and no page number.
FURNITURE: list[str] = []

# Read from tools/probe.py --lines on 2026-12-20. Lines of a paragraph start at 72.0; the first line of a
# paragraph starts at 98.4 (26.4 further right), and the two lettered items under LAR 145(f)(2) at 123.0.
SET_IN = 13.0  # points: first lines are set in by 26.4 or more, other lines by 0
# Lines inside a paragraph lie 1.6 to 2.2 apart (twice -2.1, each time under a line that holds one of the
# two glyphs from the other face). Blocks are set off by 15.5 or more.
BLOCK_GAP = 9.0  # points
LONGEST = 3000  # characters. The longest paragraph of the file has under 1,500.

UNIT_HEADING = r"^LAR \d+( THROUGH \d+)?\. .+$"
# 16 single rules and 10 ranges of reserved rules were counted in the --lines view on 2026-12-20.
MIN_UNITS = 26
MIN_COVERAGE = 0.9
FIRST_WORDS = "These rules are entitled"
LAST_WORDS = "interest on judgments."

_ID = re.compile(r"^LAR ?(\d+)( THROUGH (\d+))?$")
# On the page: the heading of the set, the date, then the link, whose words are the heading's.
_EFFECTIVE = re.compile(
    re.escape(LINK_WORDS) + r"\s+(Effective of (\d{1,2})/(\d{1,2})/(\d{4})\.)\s+" + re.escape(LINK_WORDS)
)
# Words with which a file states a date of its own. This file has none of them.
_DATE_WORDS = re.compile(r"\b(effective|amended|adopted|revised)\b", re.IGNORECASE)


def parse(lines: list[PdfLine]) -> tuple[list[str], list[str]]:
    """Return the body lines (headings and verbatim paragraphs) and what is left out on purpose."""
    if not lines:
        raise LayoutError("the file gave no lines of text")
    margin = min(line.indent for line in lines)
    right = max(line.right for line in lines)

    def starts(previous: PdfLine, line: PdfLine) -> bool:
        return (
            line.bold != previous.bold
            or (line.gap is not None and line.gap >= BLOCK_GAP)
            or line.indent >= margin + SET_IN
            or pdf_room_left(previous, line, right)
        )

    groups = list(pdf_paragraphs(lines, starts))
    out: list[str] = []
    left_out: list[str] = []
    last = 0
    n = 0
    # The file's own title: a bold line before the first rule.
    title = groups[0]
    if not (all(line.bold for line in title) and not _ID.match(pdf_join(title))):
        raise LayoutError("the file does not open with its own title in bold type")
    # The title line is accounted for by the document's own title: its words stand, in order, in ours.
    n = 1
    while n < len(groups):
        group = groups[n]
        text = pdf_join(group)
        m = _ID.match(text) if all(line.bold for line in group) else None
        if m is None:
            if not out:
                raise LayoutError(f"text before the first rule heading: {text[:60]!r}")
            out.append(text)
            n += 1
            continue
        if n + 1 >= len(groups) or not all(line.bold for line in groups[n + 1]):
            raise LayoutError(f"{text!r} is not followed by a catchline in bold type")
        number = int(m.group(1))
        if number <= last or (m.group(3) and int(m.group(3)) <= number):
            raise LayoutError(f"rule numbers do not increase at {text!r}")
        last = int(m.group(3) or number)
        ident = "LAR " + text[3:].lstrip()
        if ident != text:
            left_out.append(text)  # the file prints this identifier in another form than the heading does
        # The catchline may run over two lines. The second line is bold, stands 1.8 points under the first
        # (the line above it stands 15.6 under the identifier) and is set in like a first line of a paragraph,
        # so the signs of starts() cut it off: join it here.
        catch = [groups[n + 1]]
        n += 2
        while (n < len(groups) and all(line.bold for line in groups[n])
               and groups[n][0].gap is not None and groups[n][0].gap < BLOCK_GAP
               and not _ID.match(pdf_join(groups[n])) and not pdf_join(groups[n]).startswith("(")):
            catch.append(groups[n])
            n += 1
        catchline = " ".join(pdf_join(g) for g in catch)
        out.append(f"### {ident}. {catchline}")
    for line in out:
        if len(line) > LONGEST:
            raise LayoutError(f"a paragraph of {len(line):,} characters, beginning {line[:60]!r}: the file is not "
                              "laid out the way this puller reads paragraphs from")
    return out, left_out


def main() -> int:
    page = fetch_source(URL)
    found = [(address, words) for address, words in page_links(page.text, page.url) if words.strip() == LINK_WORDS]
    if len(found) != 1:
        raise LayoutError(f"{URL}: expected one link with the words {LINK_WORDS!r}, found {len(found)}")
    file_url = found[0][0]
    if urllib.parse.urlsplit(file_url).scheme != "https" or not urllib.parse.urlsplit(file_url).path.lower().endswith(".pdf"):
        raise LayoutError(f"the link {LINK_WORDS!r} does not lead to a PDF file: {file_url!r}")
    stated = _EFFECTIVE.search(plain_text(page.text))
    if not stated:
        raise LayoutError(f"{URL}: the page no longer prints a date between the heading {LINK_WORDS!r} and its link")
    month, day, year = (int(stated.group(i)) for i in (2, 3, 4))
    source_updated = date(year, month, day).isoformat()
    currency_note = (
        f'The court\'s page prints "{stated.group(1)}" under its heading "{LINK_WORDS}", above the link to the '
        "file. That date stands on the page and not in the file. The file states no date of its own."
    )

    source = fetch_source(file_url)
    text = pdf_text(source, HANDLED, furniture=FURNITURE)
    dated = next((line.text for line in text.lines if _DATE_WORDS.search(line.text)), None)
    if dated is not None:
        raise LayoutError(f"the file may now state a date of its own: {dated[:80]!r}. Read it, and write the "
                          "currency note from what the file says")
    lines, left_out = parse(text.lines)
    units = sum(1 for line in lines if line.startswith("### "))
    if units < MIN_UNITS:
        raise LayoutError(f"parsed {units} units, expected at least {MIN_UNITS}")
    expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)

    draft = build_document(
        CORPUS_DIR,
        DOC_STEM,
        title=TITLE,
        citation=CITATION,
        doc_type=DOC_TYPE,
        text_status="consolidated",
        language=LANGUAGE,
        sources=[source],
        fragments=[source.data],  # a PDF is fingerprinted by its bytes
        verify_text=text.check_text,
        lines=lines,
        header=[f"Source: {file_url}", f"Listed on: {URL}", f"Pages: {text.pages}", f"Units: {units}"],
        notice=verbatim_notice(
            PUBLISHER,
            "A rule is one unit, and a range of reserved rules is one unit. The headings are the library's own",
            "and give each identifier as \"LAR <number>\" and the catchline as the file prints it.",
            "A caption inside a rule stands on a line of its own in the file and is kept as a paragraph of its own.",
        ),
        source_updated=source_updated,
        currency_note=currency_note,
        left_out=left_out,
        min_coverage=MIN_COVERAGE,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="partial",
        text_status="consolidated",
        source_updated=source_updated,
        currency_note=currency_note,
        unit_heading=UNIT_HEADING,
        markup=text.markup,
    )
    print(f"  {units} units; left out of the document: {left_out}")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
