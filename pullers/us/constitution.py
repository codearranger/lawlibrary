#!/usr/bin/env python3
"""Pull the U.S. Constitution and its 27 amendments from the National Archives.

Sources (National Archives transcriptions, spelling and punctuation of the originals):
  https://www.archives.gov/founding-docs/constitution-transcript
  https://www.archives.gov/founding-docs/bill-of-rights-transcript   (Amendments I-X)
  https://www.archives.gov/founding-docs/amendments-11-27            (Amendments XI-XXVII)

Output (library/us/corpora/constitution/):
  constitution.md  Preamble and Articles I-VII (``## Article I`` / ``### Article I, Section 1``)
  amendments.md    Amendments I-XXVII (``## Amendment XIV`` / ``### Amendment XIV, Section 1``)

The text is the Constitution as engrossed in 1787 and each amendment as ratified. The source
marks the passages that later amendments changed in two ways, and both are kept:

  * In the Constitution, the passage is a hyperlink to the amending amendment. It is kept as
    a Markdown link to that amendment in amendments.md.
  * In the amendments, the Archives adds its own lines (dates of passage and ratification,
    "Note:" lines, "*" footnotes). They are placed under a notes heading, apart from the text.

Signatures after Article VII are not reproduced.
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
    markup_census,
    notes_heading,
    require_handled,
    run,
    split_by_headings,
    strip_tags,
    text_heading,
    verbatim_notice,
    write_corpus,
)

BASE = "https://www.archives.gov/founding-docs/"
URL_CONST = BASE + "constitution-transcript"
URL_BOR = BASE + "bill-of-rights-transcript"
URL_AMEND = BASE + "amendments-11-27"
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "constitution"

HANDLED = {
    "a": "In constitution.md a hyperlinked passage is one a later amendment changed or superseded "
         "(the source says the blue hyperlinked text indicates subsequent amendments). It is kept as "
         "a Markdown link to that amendment in amendments.md. Any other link stops the puller.",
    "em": "Italics in the amendments pages mark the National Archives' own annotations (dates of passage "
          "and ratification, footnotes). Those paragraphs are placed under a notes heading.",
}
UNIT_HEADING = r"^(Article [IVX]+|Amendment [IVX]+), Section \d+$"
NO_REVISION_DATE = "The source page states no revision date."

# Paragraphs in the amendments pages that are the Archives' annotations, not amendment text.
_ANNOTATION = re.compile(r"^(Passed by Congress|Originally proposed|Note:|\*)")


def _norm_heading(text: str) -> tuple[str, str]:
    """Return (kind, normalized) for 'Article. I.', 'Section. 2.', 'AMENDMENT XIV', 'Section 1.'."""
    t = text.strip().rstrip(".").replace(". ", " ").strip()
    m = re.match(r"(?i)^(article|section|amendment)\s+([0-9IVXLC]+)$", t)
    if not m:
        raise LayoutError(f"unexpected heading in the source: {text!r}")
    kind = m.group(1).lower()
    return kind, f"{kind.capitalize()} {m.group(2) if kind == 'section' else m.group(2).upper()}"


def _amendment_link(href: str, text: str) -> str:
    m = re.fullmatch(r"/founding-docs/amendments-11-27#toc-amendment-([ivxl]+)", href)
    if not m:
        raise LayoutError(f"unexpected link in the Constitution text: {href!r} on {text[:50]!r}")
    return f"amendments.md#amendment-{m.group(1)}"


def _has_italic_text(fragment: str) -> bool:
    return any(strip_tags(inner) for inner in re.findall(r"(?is)<em\b[^>]*>(.*?)</em>", fragment))


def _render(fragment: str, top: str, link=None) -> tuple[list[str], int]:
    """Turn a fragment into heading lines and paragraphs. Returns (lines, number of top-level headings)."""
    lines: list[str] = []
    count = 0
    current = ""
    for tag, heading, content in split_by_headings(fragment, ("h2", "h3")):
        in_notes = False
        if tag:
            kind, norm = _norm_heading(heading)
            if kind == top:
                count += 1
                current = norm
                lines.append(f"## {norm}")
            elif kind == "section" and current:
                # "Article I, Section 8" so a search lands on the right article.
                lines.append(f"### {current}, {norm}")
            else:
                raise LayoutError(f"heading {heading!r} is out of place")
        for para_html in re.findall(r"(?is)<p\b[^>]*>.*?</p>", content):
            for para in html_to_paragraphs(para_html, link=link):
                annotation = bool(_ANNOTATION.match(para))
                if _has_italic_text(para_html) and not annotation:
                    raise LayoutError(f"italic text that is not a known annotation: {para[:80]!r}")
                if annotation and not in_notes:
                    lines.append(notes_heading())
                elif in_notes and not annotation:
                    lines.append(text_heading())
                in_notes = annotation
                lines.append(para)
    return lines, count


def main() -> int:
    # --- Constitution -------------------------------------------------------------------
    const = fetch_source(URL_CONST)
    const_html = between(
        const.text,
        "<p><span class=\"larger\"><strong>We the People",
        '<p><a href="/founding-docs/founding-fathers-virginia#washington">',
    )
    markup = require_handled(const_html, HANDLED)
    preamble, sep, rest = const_html.partition('<h2 id="1">')
    if not sep:
        raise LayoutError("Article I heading not found")
    lines = ["## Preamble", *html_to_paragraphs(preamble)]
    art_lines, articles = _render(sep + rest, "article", link=_amendment_link)
    lines += art_lines
    if articles != 7:
        raise LayoutError(f"expected 7 articles, parsed {articles}")
    links = sum(line.count("](amendments.md#amendment-") for line in lines)
    if links != markup_census(const_html).get("a", 0) or links == 0:
        raise LayoutError(f"{links} amended passages linked, source marks {markup_census(const_html).get('a', 0)}")
    expect_edges(lines, first="We the People", last="subscribed our Names,")
    drafts = [build_document(
        CORPUS_DIR,
        "constitution",
        title="Constitution of the United States",
        citation="U.S. Const.",
        doc_type="constitution",
        text_status="as-enacted",
        language="en",
        sources=[const],
        fragments=[const_html],
        lines=lines,
        header=[f"Source: {URL_CONST}", f"Amended passages marked by the source: {links}"],
        notice=verbatim_notice(
            "the National Archives transcription (spelling and punctuation of the original)",
            "This is the text as signed in 1787. A passage shown as a link was later changed or",
            "superseded by the linked amendment (the source marks these passages as hyperlinks).",
            "Read the amendment before relying on a linked passage.",
        ),
        source_updated=None,
        currency_note="Text as signed on September 17, 1787; later changes are in amendments.md. " + NO_REVISION_DATE,
        record_validators=False,
    )]

    # --- Amendments ---------------------------------------------------------------------
    bor = fetch_source(URL_BOR)
    bor_html = between(
        bor.text,
        "<h3>Amendment I</h3>",
        '<p><a class="btn btn-default active" href="/founding-docs/amendments-11-27" role="button">',
    )
    amend = fetch_source(URL_AMEND)
    amend_html = between(
        amend.text,
        '<h3><a id="xi" name="xi"></a>AMENDMENT XI</h3>',
        '<p><a class="btn btn-default active space-above" href="/founding-docs/constitution">',
    )
    markup.update(require_handled(bor_html, HANDLED))
    markup.update(require_handled(amend_html, HANDLED))
    l1, n1 = _render(bor_html, "amendment")
    l2, n2 = _render(amend_html, "amendment")
    if (n1, n2) != (10, 17):
        raise LayoutError(f"expected 10 + 17 amendments, parsed {n1} + {n2}")
    lines = l1 + l2
    expect_edges(lines, first="Congress shall make no law", last="shall have intervened.")
    drafts.append(build_document(
        CORPUS_DIR,
        "amendments",
        title="Amendments to the Constitution of the United States",
        citation="U.S. Const. amend.",
        doc_type="constitution",
        text_status="as-enacted",
        language="en",
        sources=[bor, amend],
        fragments=[bor_html, amend_html],
        lines=lines,
        header=[f"Source: {URL_BOR} (Amendments I-X)", f"Source: {URL_AMEND} (Amendments XI-XXVII)"],
        notice=verbatim_notice(
            "the National Archives transcriptions",
            "Each amendment is the text as ratified. The National Archives' own lines (dates, notes on",
            "what an amendment changed, footnotes on what later changed it) sit under the notes headings.",
        ),
        source_updated=None,
        currency_note="Amendments I to XXVII, each as ratified. " + NO_REVISION_DATE,
        notes=f"Amendments I-X are from {URL_BOR}; Amendments XI-XXVII are from {URL_AMEND}.",
    ))
    write_corpus(
        CORPUS_DIR,
        drafts,
        status="complete",
        text_status="as-enacted",
        source_updated=None,
        currency_note="Original 1787 text and each amendment as ratified. " + NO_REVISION_DATE
        + " The server's Last-Modified header only records when the page was generated.",
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
