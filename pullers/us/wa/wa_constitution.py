#!/usr/bin/env python3
"""Pull the Washington State Constitution from the Legislature's website.

Source: https://leg.wa.gov/state-laws-and-rules/washington-state-constitution/?showall=true
Output: library/us/wa/corpora/wa-constitution/constitution.md with ``## Article I. ...`` and
``### Article I, Section 1. ...`` headings. Each section keeps the Legislature's amendment history as
published (current text first, then "[AMENDMENT n ...]" citations and prior versions).
The Legislature's table of amendments and subject index are not reproduced.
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
    split_by_headings,
    today,
    update_corpus,
    verbatim_notice,
    write_document,
)

URL = "https://leg.wa.gov/state-laws-and-rules/washington-state-constitution/?showall=true"
JURISDICTION = "us/wa"
CORPUS = "wa-constitution"
CORPUS_DIR = _ROOT / "library" / JURISDICTION / "corpora" / CORPUS


def _heading(text: str) -> str:
    text = re.sub(r"\s+\.", ".", text).strip()
    m = re.match(r"^(ARTICLE|SECTION)\s+([0-9IVXLC]+[A-Z]?)\.?\s*(.*)$", text)
    if m:
        kind = m.group(1).capitalize()
        rest = m.group(3).strip().rstrip(".")
        return f"{kind} {m.group(2)}" + (f". {rest}" if rest else "")
    return text.rstrip(". ").title()


def main() -> int:
    page = fetch(URL)
    start = page.find('<div class="main-chapter-content">')
    end = page.find('<span class="section-number">CONSTITUTIONAL AMENDMENTS')
    if start == -1 or end == -1:
        print("layout changed: content markers not found", file=sys.stderr)
        return 1
    fragment = page[start:end]
    fragment = fragment[: fragment.rfind("<h3")]

    lines: list[str] = []
    articles = sections = 0
    current = ""
    for tag, heading, content in split_by_headings(fragment, ("h3", "h4")):
        if tag == "h3":
            h = _heading(heading)
            current = h.split(".")[0] if h.startswith("Article ") else ""
            if current:
                articles += 1
            lines.append(f"## {h}")
        elif tag == "h4":
            sections += 1
            h = _heading(heading)
            # "Article I, Section 11. RELIGIOUS FREEDOM" so a grep lands on the right article.
            lines.append(f"### {current}, {h}" if current and h.startswith("Section ") else f"### {h}")
        lines.extend(html_to_paragraphs(content))
    if articles < 32 or sections < 250:
        print(f"parsed only {articles} articles / {sections} sections; refusing to write", file=sys.stderr)
        return 1

    retrieved = today()
    header = "\n".join(
        [
            "# Constitution of the State of Washington",
            "",
            "- Citation: Wash. Const.",
            "- Adopted: October 1, 1889",
            f"- Source: {URL}",
            f"- Retrieved: {retrieved}",
            f"- Articles: {articles}; sections: {sections}",
            "",
            verbatim_notice("the Washington State Legislature (leg.wa.gov)"),
            "> Each section shows the current text first, followed by the Legislature's",
            "> amendment citations and superseded versions.",
            "",
        ]
    )
    write_document(
        CORPUS_DIR / "constitution.md",
        {
            "id": f"{JURISDICTION}/{CORPUS}/constitution",
            "title": "Constitution of the State of Washington",
            "citation": "Wash. Const.",
            "jurisdiction": JURISDICTION,
            "corpus": CORPUS,
            "type": "constitution",
            "source_url": URL,
            "retrieved": retrieved,
            "as_of": f"As published by the Legislature on {retrieved}",
            "verbatim": True,
            "language": "en",
            "sections": sections,
        },
        header + "\n" + "\n\n".join(lines),
    )
    update_corpus(CORPUS_DIR, retrieved=retrieved, as_of=f"As published by the Legislature on {retrieved}",
                  status="complete", documents=["constitution.md"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
