#!/usr/bin/env python3
"""Pull the U.S. Constitution and its 27 amendments from the National Archives.

Sources (National Archives transcriptions, spelling and punctuation of the originals):
  https://www.archives.gov/founding-docs/constitution-transcript
  https://www.archives.gov/founding-docs/bill-of-rights-transcript   (Amendments I-X)
  https://www.archives.gov/founding-docs/amendments-11-27            (Amendments XI-XXVII)

Output (library/us/corpora/us-constitution/):
  constitution.md  Preamble and Articles I-VII (``## Article I`` / ``### Article I, Section 1``)
  amendments.md    Amendments I-XXVII (``## Amendment XIV`` / ``### Amendment XIV, Section 1``)

Headings are normalized for grep-ability ("Article. I." -> "Article I"); body text is as
published. Signatures after Article VII are not reproduced.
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

BASE = "https://www.archives.gov/founding-docs/"
URL_CONST = BASE + "constitution-transcript"
URL_BOR = BASE + "bill-of-rights-transcript"
URL_AMEND = BASE + "amendments-11-27"
JURISDICTION = "us"
CORPUS = "us-constitution"
CORPUS_DIR = _ROOT / "library" / JURISDICTION / "corpora" / CORPUS


def _between(page: str, start_marker: str, end_marker: str) -> str:
    i = page.find(start_marker)
    j = page.find(end_marker, i + 1)
    if i == -1 or j == -1:
        raise SystemExit(f"layout changed: markers not found ({start_marker!r} .. {end_marker!r})")
    return page[i:j]


def _norm_heading(text: str) -> tuple[str, str]:
    """Return (kind, normalized) for 'Article. I.', 'Section. 2.', 'AMENDMENT XIV', 'Section 1.'."""
    t = text.strip().rstrip(".").replace(". ", " ").strip()
    m = re.match(r"(?i)^(article|section|amendment)\s+([0-9IVXLC]+)$", t)
    if not m:
        return "other", text.strip()
    kind = m.group(1).lower()
    return kind, f"{kind.capitalize()} {m.group(2).upper() if kind != 'section' else m.group(2)}"


def _render(fragment: str, tags: tuple[str, ...], top: str) -> tuple[list[str], int]:
    lines: list[str] = []
    count = 0
    current = ""
    for tag, heading, content in split_by_headings(fragment, tags):
        if tag:
            kind, norm = _norm_heading(heading)
            if kind == top:
                count += 1
                current = norm
                lines.append(f"## {norm}")
            elif kind == "section":
                # "Article I, Section 8" so a grep lands on the right article.
                lines.append(f"### {current}, {norm}" if current else f"### {norm}")
            else:
                lines.append(f"**{norm}**")
        lines.extend(html_to_paragraphs(content))
    return lines, count


def _header(title: str, citation: str, urls: list[str], retrieved: str, count_line: str) -> str:
    return "\n".join(
        [
            f"# {title}",
            "",
            f"- Citation: {citation}",
            *[f"- Source: {u}" for u in urls],
            f"- Retrieved: {retrieved}",
            f"- {count_line}",
            "",
            verbatim_notice("the National Archives transcription (spelling and punctuation of the original)"),
            "",
        ]
    )


def main() -> int:
    retrieved = today()

    const_html = _between(fetch(URL_CONST), "<strong>We the People", 'founding-fathers-virginia#washington"')
    const_html = const_html[: const_html.rfind("<p>")]
    preamble, _, rest = const_html.partition('<h2 id="1">')
    lines = ["## Preamble", *html_to_paragraphs("<p>" + preamble)]
    art_lines, articles = _render('<h2 id="1">' + rest, ("h2", "h3"), "article")
    lines += art_lines
    if articles != 7:
        print(f"expected 7 articles, parsed {articles}", file=sys.stderr)
        return 1
    body = _header("Constitution of the United States", "U.S. Const.", [URL_CONST], retrieved,
                   "Articles: 7 (signatures not reproduced; see source)")
    write_document(
        CORPUS_DIR / "constitution.md",
        {
            "id": f"{JURISDICTION}/{CORPUS}/constitution",
            "title": "Constitution of the United States",
            "citation": "U.S. Const.",
            "jurisdiction": JURISDICTION,
            "corpus": CORPUS,
            "type": "constitution",
            "source_url": URL_CONST,
            "retrieved": retrieved,
            "as_of": "Original 1787 text; see amendments.md for changes",
            "verbatim": True,
            "language": "en",
            "sections": articles,
        },
        body + "\n" + "\n\n".join(lines),
    )

    bor_html = _between(fetch(URL_BOR), "<h3>Amendment I</h3>", 'href="/founding-docs/amendments-11-27" role="button"')
    bor_html = bor_html[: bor_html.rfind("<p>")]
    amend_html = _between(fetch(URL_AMEND), '<a id="xi" name="xi"></a>AMENDMENT XI<', "Back to Constitution Main Page")
    amend_html = "<h3>" + amend_html[amend_html.find("AMENDMENT XI<"):]
    amend_html = amend_html[: amend_html.rfind("<p>")]
    l1, n1 = _render(bor_html, ("h2", "h3", "h4"), "amendment")
    l2, n2 = _render(amend_html, ("h2", "h3", "h4"), "amendment")
    if n1 + n2 != 27:
        print(f"expected 27 amendments, parsed {n1 + n2}", file=sys.stderr)
        return 1
    body = _header("Amendments to the Constitution of the United States", "U.S. Const. amend.",
                   [URL_BOR, URL_AMEND], retrieved, "Amendments: 27")
    write_document(
        CORPUS_DIR / "amendments.md",
        {
            "id": f"{JURISDICTION}/{CORPUS}/amendments",
            "title": "Amendments to the Constitution of the United States",
            "citation": "U.S. Const. amend.",
            "jurisdiction": JURISDICTION,
            "corpus": CORPUS,
            "type": "constitution",
            "source_url": URL_AMEND,
            "retrieved": retrieved,
            "as_of": "Amendments I-XXVII (XXVII ratified May 7, 1992)",
            "verbatim": True,
            "language": "en",
            "sections": n1 + n2,
            "notes": f"Amendments I-X from {URL_BOR}",
        },
        body + "\n" + "\n\n".join(l1 + l2),
    )
    update_corpus(CORPUS_DIR, retrieved=retrieved, status="complete",
                  documents=["constitution.md", "amendments.md"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
