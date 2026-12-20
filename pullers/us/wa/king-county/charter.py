#!/usr/bin/env python3
"""Pull the King County Charter from the King County Council clerk's code site.

Source: https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm (Word-exported HTML,
windows-1252). Output: library/us/wa/king-county/corpora/charter/charter.md with
``## Article 2 - THE LEGISLATIVE BRANCH`` headings and a ``### Section 220.10. ...`` heading for
every numbered section and subsection, so a search for "Section 230.40" lands on it.

Coverage: Preamble and Articles 1-9, including the ordinance histories in parentheses. The
1968 adoption resolution, the disposition table of former sections, the subject index, and the
amendment table that follow Article 9 on the source page are not reproduced.

The source states its currency in three places that do not agree (page header, the county's
code index, the HTTP Last-Modified header). All three are recorded.
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    LayoutError,
    annotated_paragraphs,
    build_document,
    expect_edges,
    fetch_source,
    html_to_paragraphs,
    require_handled,
    run,
    strip_tags,
    verbatim_notice,
    write_corpus,
)

URL = "https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm"
INDEX_URL = "https://kingcounty.gov/en/dept/council/governance-leadership/county-legislation-codes/king-county-code"
CORPUS_DIR = _ROOT / "library" / "us" / "wa" / "king-county" / "corpora" / "charter"

HANDLED: dict[str, str] = {}  # the charter text uses none of the reported markup; a new kind stops the puller
UNIT_HEADING = r"^Section \d{3}(\.\d{2})*\. .+$"

_H1 = re.compile(r"(?is)<h1\b[^>]*>(.*?)</h1>")
_SECTION = re.compile(r"^(?:Section\s+)?(\d{3}(?:\.\d{2})*)\.?\s+(.+?)\.?$")
_ARTICLE = re.compile(r"^ARTICLE\s+(\d+)\s*-\s*(.+)$")


def _bold_label(text: str, bold: list[str]) -> str:
    """The run of bold pieces that opens a paragraph (a section's number and catchline)."""
    label = ""
    for piece in bold:
        candidate = f"{label} {piece}".strip()
        if not text.startswith(candidate):
            break
        label = candidate
    return label


def parse(page: str) -> tuple[str, list[str], int]:
    """Return (bounded source fragment, lines, number of articles)."""
    heads = [(m.start(), m.end(), strip_tags(m.group(1))) for m in _H1.finditer(page)]
    try:
        start = next(i for i, h in enumerate(heads) if h[2] == "PREAMBLE")
        end = next(i for i, h in enumerate(heads) if i > start and h[2] == "RESOLUTION")
    except StopIteration:
        raise LayoutError("PREAMBLE and RESOLUTION headings not found") from None
    fragment = page[heads[start][0] : heads[end][0]]

    lines: list[str] = []
    articles = 0
    for n in range(start, end):
        title = heads[n][2]
        content = page[heads[n][1] : heads[n + 1][0]]
        m = _ARTICLE.match(title)
        if m:
            articles += 1
            if int(m.group(1)) != articles:
                raise LayoutError(f"article {m.group(1)} found where article {articles} was expected")
            lines.append(f"## Article {m.group(1)} - {m.group(2)}")
        elif title == "PREAMBLE":
            lines.append("## Preamble")
        else:
            raise LayoutError(f"unexpected division {title!r}")
        for para in annotated_paragraphs(content):
            label = _bold_label(para.text, para.bold)
            if not label:
                if _SECTION.match(para.text) and para.text[0].isdigit():
                    raise LayoutError(f"numbered paragraph without a bold catchline: {para.text[:60]!r}")
                lines.append(para.text)
                continue
            m = _SECTION.match(label)
            if not m:
                raise LayoutError(f"bold text that is not a section heading: {label[:60]!r}")
            if m.group(1)[0] != str(articles):
                raise LayoutError(f"section {m.group(1)} inside article {articles}")
            lines.append(f"### Section {m.group(1)}. {m.group(2)}")
            body = para.text[len(label):].strip()
            if body:  # catchline and text share a paragraph in the source
                lines.append(body)
    return fragment, lines, articles


def _header_date(page: str) -> tuple[str, str]:
    """The 'UPDATED: January 10, 2023' line at the top of the page, as (text, ISO date)."""
    top = html_to_paragraphs(page[page.find("<body") : page.find("<body") + 20000])[:6]
    for para in top:
        m = re.match(r"(?i)^UPDATED:\s*(.+)$", para)
        if m:
            return m.group(1).strip(), datetime.strptime(m.group(1).strip(), "%B %d, %Y").date().isoformat()
    raise LayoutError("no UPDATED line at the top of the charter page")


def _index_date() -> str | None:
    """What the county's code index says next to the Charter link, e.g. '1/10/2024'. Best effort."""
    try:
        page = fetch_source(INDEX_URL, retries=2).text
    except RuntimeError:
        return None
    m = re.search(r'(?is)03_Charter\.htm"[^>]*>Charter</a>\s*</h3>(.*?)<h3', page)
    d = re.search(r"\(Updated:?\s*(\d{1,2}/\d{1,2}/\d{4})\)", strip_tags(m.group(1))) if m else None
    return d.group(1) if d else None


def main() -> int:
    source = fetch_source(URL, encoding="cp1252")
    fragment, lines, articles = parse(source.text)
    markup = require_handled(fragment, HANDLED)
    units = sum(1 for line in lines if line.startswith("### "))
    if articles != 9 or units < 100:
        raise LayoutError(f"parsed {articles} articles and {units} sections")
    expect_edges(lines, first="We, the people of King County, Washington", last="2009).")

    stated, iso = _header_date(source.text)
    index = _index_date()
    signals = [f'The page header reads "UPDATED: {stated}".']
    if index:
        signals.append(f"The county's code index lists the Charter as updated {index}.")
    if source.last_modified:
        signals.append(f"The file's HTTP Last-Modified is {source.last_modified}.")
    if len(signals) > 1:
        signals.append("source_updated records the page header; where the signals differ, treat the text as "
                       "current only to the earliest of them and check the amendment table on the source page.")
    currency = " ".join(signals)

    draft = build_document(
        CORPUS_DIR,
        "charter",
        title="King County Charter",
        citation="King County Charter",
        doc_type="charter",
        text_status="consolidated",
        language="en",
        sources=[source],
        fragments=[fragment],
        lines=lines,
        header=[f"Source: {URL}", f"Source header: UPDATED: {stated}",
                f"Articles: {articles}; numbered sections and subsections: {units}"],
        notice=verbatim_notice(
            "the King County Council clerk (aqua.kingcounty.gov)",
            "Ordinance histories in parentheses are as published.",
        ),
        source_updated=iso,
        currency_note=currency,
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
