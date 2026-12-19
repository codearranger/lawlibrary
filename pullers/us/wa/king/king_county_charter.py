#!/usr/bin/env python3
"""Pull the King County Charter from the King County Council clerk's code site.

Source: https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm (Word-exported HTML,
windows-1252). Output: library/us/wa/king/corpora/king-county-charter/charter.md with
``## Article 2 - THE LEGISLATIVE BRANCH`` headings and ``### Section 220.10. ...`` headings for
every numbered section and subsection (so ``grep "Section 230.40"`` lands on it).

Coverage: Preamble and Articles 1-9 including the ordinance histories in parentheses. The
1968 adoption resolution, disposition table of former sections, subject index, and amendment
table that follow Article 9 on the source page are not reproduced.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    fetch,
    html_to_paragraphs,
    today,
    update_corpus,
    verbatim_notice,
    write_document,
)

URL = "https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm"
JURISDICTION = "us/wa/king"
CORPUS = "king-county-charter"
CORPUS_DIR = _ROOT / "library" / JURISDICTION / "corpora" / CORPUS

SECTION_RE = re.compile(r"^(?:Section\s+)?(\d{3}(?:\.\d{2})*)\.?\s+(.+)$")
ARTICLE_RE = re.compile(r"^ARTICLE\s+(\d+)\s*-\s*(.+)$")


def main() -> int:
    page = fetch(URL, encoding="cp1252")
    paras = html_to_paragraphs(page[page.find("<body") :])

    updated = next((p.split(":", 1)[1].strip() for p in paras[:5] if p.upper().startswith("UPDATED")), None)
    try:
        # The table of contents repeats the headings; the text starts at the second PREAMBLE.
        start = [i for i, p in enumerate(paras) if p == "PREAMBLE"][1]
        end = next(i for i in range(start, len(paras)) if paras[i] == "RESOLUTION")
    except (IndexError, StopIteration):
        print("layout changed: PREAMBLE/RESOLUTION markers not found", file=sys.stderr)
        return 1

    lines: list[str] = []
    articles = sections = 0
    for p in paras[start:end]:
        if p == "PREAMBLE":
            lines.append("## Preamble")
            continue
        m = ARTICLE_RE.match(p)
        if m:
            articles += 1
            lines.append(f"## Article {m.group(1)} - {m.group(2)}")
            continue
        m = SECTION_RE.match(p)
        if m and m.group(1)[0] in "123456789":
            num, rest = m.group(1), m.group(2).strip()
            title, body = rest, ""
            if len(rest) > 110:  # heading and body share one paragraph in the source
                title, _, body = rest.partition(". ")
            sections += 1
            lines.append(f"### Section {num}. {title.rstrip('.')}")
            if body:
                lines.append(body)
            continue
        lines.append(p)
    if articles != 9 or sections < 100:
        print(f"parsed {articles} articles / {sections} sections; refusing to write", file=sys.stderr)
        return 1

    retrieved = today()
    as_of = f"Updated {updated} (per source)" if updated else None
    header = "\n".join(
        [
            "# King County Charter",
            "",
            "- Citation: King County Charter",
            "- Adopted: November 5, 1968 (home rule charter under Wash. Const. art. XI, sec. 4)",
            f"- Source: {URL}",
            f"- Source updated: {updated or 'not stated'}",
            f"- Retrieved: {retrieved}",
            f"- Articles: {articles}; numbered sections and subsections: {sections}",
            "",
            verbatim_notice("the King County Council clerk (aqua.kingcounty.gov)"),
            "> Ordinance histories in parentheses are as published.",
            "",
        ]
    )
    write_document(
        CORPUS_DIR / "charter.md",
        {
            "id": f"{JURISDICTION}/{CORPUS}/charter",
            "title": "King County Charter",
            "citation": "King County Charter",
            "jurisdiction": JURISDICTION,
            "corpus": CORPUS,
            "type": "charter",
            "source_url": URL,
            "retrieved": retrieved,
            "as_of": as_of,
            "verbatim": True,
            "language": "en",
            "sections": sections,
        },
        header + "\n" + "\n\n".join(lines),
    )
    update_corpus(CORPUS_DIR, retrieved=retrieved, as_of=as_of, status="complete", documents=["charter.md"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
