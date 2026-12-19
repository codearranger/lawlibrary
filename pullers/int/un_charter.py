#!/usr/bin/env python3
"""Pull the Charter of the United Nations from un.org into library/int/corpora/un-charter/.

Source: https://www.un.org/en/about-us/un-charter/full-text (English text, one page).
Output: charter.md with one ``##`` heading per chapter and ``###`` per article, plus the
UN's "Note on Amendments" as a trailing section.
"""

from __future__ import annotations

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

URL = "https://www.un.org/en/about-us/un-charter/full-text"
JURISDICTION = "int"
CORPUS = "un-charter"
CORPUS_DIR = _ROOT / "library" / JURISDICTION / "corpora" / CORPUS


def main() -> int:
    page = fetch(URL)
    start = page.find('<h2 class="heading-underlined-blue">Preamble')
    end = page.find("</div>\n</div>\n</div></div></div>", start + 1)
    if start == -1:
        print("could not locate Preamble heading; page layout changed", file=sys.stderr)
        return 1
    body_html = page[start : end if end != -1 else len(page)]

    lines: list[str] = []
    articles = 0
    for tag, heading, content in split_by_headings(body_html, ("h2", "h3")):
        paras = html_to_paragraphs(content)
        if tag == "h2":
            lines.append(f"## {heading}")
        elif tag == "h3" and heading.startswith("Article "):
            articles += 1
            lines.append(f"### {heading}")
        elif tag == "h3":
            # Preamble sub-headings ("WE THE PEOPLES ..."): keep as bold text, not headings.
            lines.append(f"**{heading}**")
        lines.extend(paras)
    if articles < 111:
        print(f"expected 111 articles, parsed {articles}; refusing to write", file=sys.stderr)
        return 1

    retrieved = today()
    header = [
        "# Charter of the United Nations",
        "",
        "- Citation: U.N. Charter",
        "- Signed: San Francisco, 26 June 1945; entered into force 24 October 1945",
        f"- Source: {URL}",
        f"- Retrieved: {retrieved}",
        f"- Articles: {articles}",
        "",
        verbatim_notice("the United Nations (un.org), English text"),
        "",
    ]
    write_document(
        CORPUS_DIR / "charter.md",
        {
            "id": f"{JURISDICTION}/{CORPUS}/charter",
            "title": "Charter of the United Nations",
            "citation": "U.N. Charter",
            "jurisdiction": JURISDICTION,
            "corpus": CORPUS,
            "type": "charter",
            "source_url": URL,
            "retrieved": retrieved,
            "as_of": "Text as amended (Articles 23, 27, 61, 109); see Note on Amendments",
            "verbatim": True,
            "language": "en",
            "sections": articles,
        },
        "\n".join(header) + "\n" + "\n\n".join(lines),
    )
    update_corpus(CORPUS_DIR, retrieved=retrieved, status="complete", documents=["charter.md"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
