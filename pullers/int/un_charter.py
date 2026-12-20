#!/usr/bin/env python3
"""Pull the Charter of the United Nations from un.org into library/int/corpora/un-charter/.

Source: https://www.un.org/en/about-us/un-charter/full-text (English text, one page).
Output: charter.md with ``## Chapter VII: ...`` per chapter and ``### Article 51`` per article.
The source's sub-headings inside a chapter (COMPOSITION, VOTING ...) become
``## Chapter V, VOTING``. The UN's "Note on Amendments" at the end of the page is read for the
currency note but not held: it is commentary, not Charter text, and the licence basis recorded in
corpus.yaml covers the treaty text only.

Licence: un.org's terms of use allow personal, non-commercial use only. A person decided that
the text of the Charter, as law, is in the public domain; see the license record in corpus.yaml.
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
    require_handled,
    run,
    split_by_headings,
    verbatim_notice,
    write_corpus,
)

URL = "https://www.un.org/en/about-us/un-charter/full-text"
CORPUS_DIR = _ROOT / "library" / "int" / "corpora" / "un-charter"

HANDLED: dict[str, str] = {}  # the Charter text uses none of the reported markup; a new kind stops the puller
UNIT_HEADING = r"^Article \d+$"

_CHAPTER = re.compile(r"^Chapter ([IVXL]+): .+$")
_ARTICLE = re.compile(r"^Article (\d+)$")
_NOTE = "Note on Amendments"
_NOTE_HEADING = re.compile(r"<h2[^>]*>(?:\s|<br>)*" + _NOTE)


def parse(fragment: str) -> tuple[list[str], int, int]:
    """Return (lines, chapters, articles)."""
    lines: list[str] = []
    chapters = articles = 0
    division = ""  # "Preamble" or "Chapter IV"
    for tag, heading, content in split_by_headings(fragment, ("h2", "h3")):
        paragraphs = html_to_paragraphs(content)
        if tag == "h2":
            if heading == "Preamble":
                division = "Preamble"
            elif _CHAPTER.match(heading):
                chapters += 1
                division = heading.split(":", 1)[0]
            else:
                raise LayoutError(f"unexpected division {heading!r}")
            lines.append(f"## {heading}")
        elif tag == "h3":
            m = _ARTICLE.match(heading)
            if m:
                articles += 1
                if int(m.group(1)) != articles or not division.startswith("Chapter"):
                    raise LayoutError(f"{heading} is out of sequence (expected Article {articles} inside a chapter)")
                lines.append(f"### {heading}")
            elif division == "Preamble":
                lines.append(heading)  # the Preamble's capitalised lines are Charter text
            elif division.startswith("Chapter") and heading.isupper():
                lines.append(f"## {division}, {heading}")  # sub-heading inside a chapter
            else:
                raise LayoutError(f"unexpected heading {heading!r} in {division or 'the page'}")
        elif paragraphs:
            raise LayoutError("text before the first heading")
        lines.extend(paragraphs)
    return lines, chapters, articles


def main() -> int:
    source = fetch_source(URL)
    page = between(source.text, '<h2 class="heading-underlined-blue">Preamble', '<div id="sharing_widget"')
    notes = list(_NOTE_HEADING.finditer(page))
    if len(notes) != 1:
        raise LayoutError(f"expected one Note on Amendments heading after the Charter, found {len(notes)}")
    fragment, note = page[: notes[0].start()], page[notes[0].start() :]
    markup = require_handled(fragment, HANDLED)
    lines, chapters, articles = parse(fragment)
    if (chapters, articles) != (19, 111):
        raise LayoutError(f"expected 19 chapters and 111 articles, parsed {chapters} and {articles}")
    expect_edges(
        lines,
        first="WE THE PEOPLES OF THE UNITED NATIONS DETERMINED",
        last="DONE at the city of San Francisco the twenty-sixth day of June, one thousand nine hundred and forty-five.",
    )

    currency = (
        "The page states no revision date. Its closing note, which is not held, records amendments to "
        "Articles 23, 27, 61 and 109, the latest in force from 24 September 1973; the article text shown "
        "includes them."
    )
    if "24 September 1973" not in " ".join(html_to_paragraphs(note)):
        raise LayoutError("the amendments note no longer mentions 24 September 1973; rewrite the currency note")

    draft = build_document(
        CORPUS_DIR,
        "charter",
        title="Charter of the United Nations",
        citation="U.N. Charter",
        doc_type="treaty",
        text_status="consolidated",
        language="en",
        sources=[source],
        fragments=[fragment],
        lines=lines,
        header=[f"Source: {URL}", f"Chapters: {chapters}; articles: {articles}"],
        notice=verbatim_notice(
            "the United Nations (un.org), English text",
            "Numbers and letters at the start of list items come from the source's list markup.",
            "The UN's Note on Amendments, which follows the Charter on the page, is commentary and is not held.",
            "Licence: the treaty text is in the public domain. See corpus.yaml.",
        ),
        source_updated=None,
        currency_note=currency,
        record_validators=False,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="complete",
        text_status="consolidated",
        source_updated=None,
        currency_note=currency + " The server's Last-Modified header only records when the page was generated.",
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
