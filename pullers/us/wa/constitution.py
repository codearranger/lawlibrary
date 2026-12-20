#!/usr/bin/env python3
"""Pull the Washington State Constitution from the Legislature's website.

Source: https://leg.wa.gov/state-laws-and-rules/washington-state-constitution/?showall=true
Output: library/us/wa/corpora/constitution/constitution.md with ``## Article I. DECLARATION OF
RIGHTS`` and ``### Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED`` headings.

The Legislature prints the current text of each section and then, usually after a "NOTES:"
line, cross-references and every superseded version of the section. About two fifths of the
page is that history. This puller puts it under a notes heading in each section so superseded
text cannot be read as current, and it stops if it finds an italic passage (how the source
sets superseded text) outside one.

The Legislature's table of amendments and subject index are not reproduced.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    LayoutError,
    annotated_paragraphs,
    between,
    build_document,
    expect_edges,
    fetch_source,
    notes_heading,
    require_handled,
    run,
    strip_tags,
    verbatim_notice,
    write_corpus,
)

URL = "https://leg.wa.gov/state-laws-and-rules/washington-state-constitution/?showall=true"
CORPUS_DIR = _ROOT / "library" / "us" / "wa" / "corpora" / "constitution"

HANDLED = {
    "em": "Italics set superseded versions and cross-references inside the Legislature's notes, and a few "
          "words of current text (Provided, amendment numbers, Anno Domini). Italics are not reproduced. "
          "All notes sit under a notes heading, and the puller stops if an italic passage appears outside one.",
    "table": "Two tables: the 1889 ballot form (Art. XXVII, sec. 18) and the signatures in the certificate. "
             "Each row is one paragraph, with cells separated by ' | '.",
}
UNIT_HEADING = r"^Article [IVXL]+, (Section \d+[A-Z]?(\([a-z]\))?(\. .+)?|First|Second|Third|Fourth)$"

_HEAD = re.compile(r"(?is)<(h3|h4)\b[^>]*>(.*?)</\1\s*>")
_SECTION_ID = re.compile(r"^SECTION (\d+[A-Z]?(?:\([a-z]\))?)(?: (.+))?$")
_ORDINAL = re.compile(r"^(First|Second|Third|Fourth)$")
# Paragraphs that open the Legislature's annotations: a notes label, or the label of a superseded version.
_NOTE_LABEL = re.compile(r"^(NOTES?:|Reviser's note:)")
_HISTORY = re.compile(r"^(Amendment \d+[^\u2014]{0,24}\(\d{4}\)|Original text)\s*\u2014 Art\.? ?\d+")
# Italic words the source uses inside current text.
_ITALIC_OK = re.compile(r"(?i)^(provided(, further)?,?|amendment \d+|anno domini)$")
_AMENDED = re.compile(r"\[AMENDMENT (\d+),?[^\]]*?Approved ([A-Z][a-z]+ \d{1,2}, \d{4})\.?\]")


def _span(inner: str, cls: str) -> str:
    m = re.search(rf'(?is)<span class="{cls}">(.*?)</span>', inner)
    if m is None:
        raise LayoutError(f"heading without a {cls!r} part: {strip_tags(inner)[:60]!r}")
    return strip_tags(m.group(1))


def _section_heading(article: str, number: str, *catch: str) -> str:
    rest = ". ".join(c.strip().rstrip(".") for c in catch if c and c.strip())
    return f"### {article}, Section {number}" + (f". {rest}" if rest else "")


def parse(fragment: str) -> tuple[list[str], int, list[str]]:
    """Return (lines, number of articles, source headings left out on purpose)."""
    lines: list[str] = []
    left_out: list[str] = []
    articles = 0
    article = ""       # "Article IV", or "" in the preamble and certificate
    top = ""           # the source's own name for the current ## division
    last_number = 0    # section numbers must not go backwards inside an article

    def section(number: str, *catch: str) -> None:
        nonlocal last_number
        if not article:
            raise LayoutError(f"section {number} outside an article")
        n = int(re.match(r"\d+", number).group())
        if n < last_number:
            raise LayoutError(f"{article}: section {number} follows section {last_number}")
        last_number = n
        lines.append(_section_heading(article, number, *catch))

    pos = 0
    tag, inner = "", ""
    blocks = []
    for m in _HEAD.finditer(fragment):
        blocks.append((tag, inner, fragment[pos : m.start()]))
        tag, inner, pos = m.group(1).lower(), m.group(2), m.end()
    blocks.append((tag, inner, fragment[pos:]))
    if strip_tags(blocks[0][2]):
        raise LayoutError("text before the first heading")

    for tag, inner, content in blocks[1:]:
        if tag == "h3":
            top = _span(inner, "section-number")
            title = _span(inner, "section-title")
            m = re.match(r"^ARTICLE ([IVXL]+)$", top)
            if m:
                articles += 1
                article, last_number = f"Article {m.group(1)}", 0
                lines.append(f"## {article}" + (f". {title}" if title else ""))
            elif top in ("PREAMBLE", "CERTIFICATE"):
                article = ""
                lines.append(f"## {top.capitalize()}")
            else:
                raise LayoutError(f"unexpected division {top!r}")
        else:
            ident = _span(inner, "chapter-section")
            title = _span(inner, "chapter-title")
            m = _SECTION_ID.match(ident)
            if m:
                section(m.group(1), m.group(2) or "", title)
            elif _ORDINAL.match(ident) and article:
                lines.append(f"### {article}, {ident}")
            elif ident.lower() == top.lower() and not title:
                left_out.append(ident)  # "Certificate" printed again under CERTIFICATE: one heading is enough
            else:
                raise LayoutError(f"unexpected section heading {ident!r}")

        in_notes = False
        for para in annotated_paragraphs(content):
            text = para.text
            label = para.bold[0] if para.bold and text.startswith(para.bold[0]) else ""
            m = _SECTION_ID.match(label.rstrip(". ")) if label else None
            if m:
                # A section printed inside another section's block (Art. II, sec. 1(a), stricken).
                section(m.group(1), m.group(2) or "")
                in_notes = False
                text = text[len(label):].strip()
                if not text:
                    continue
            if not in_notes and (_NOTE_LABEL.match(text) or _HISTORY.match(text)):
                lines.append(notes_heading())
                in_notes = True
            if not in_notes:
                stray = [i for i in para.italic if not _ITALIC_OK.match(i)]
                if stray:
                    raise LayoutError(
                        f"italic passage outside a notes block (superseded text?) under {lines[-1][:70]!r}: "
                        f"{stray[0][:80]!r}"
                    )
            lines.append(text)
    return lines, articles, left_out


def main() -> int:
    source = fetch_source(URL)
    fragment = between(
        source.text,
        '<div class="main-chapter-content">',
        '<h3 class="title"><span class="section-number">CONSTITUTIONAL AMENDMENTS',
    )
    markup = require_handled(fragment, HANDLED)
    lines, articles, left_out = parse(fragment)
    units = sum(1 for line in lines if line.startswith("### "))
    if articles < 32 or units < 270:
        raise LayoutError(f"parsed only {articles} articles and {units} sections")
    expect_edges(
        lines,
        first="We, the people of the State of Washington",
        last="The above names are not in the order in which subscribed to the Constitution.",
    )

    operative, in_notes = [], False
    for line in lines:
        if line.startswith("#"):
            in_notes = line == notes_heading()
        elif not in_notes:
            operative.append(line)
    cited = [(int(n), when) for n, when in _AMENDED.findall(" ".join(operative))]
    if not cited:
        raise LayoutError("no amendment citations found in the current text")
    latest, approved = max(cited)
    currency = (
        "The page states no revision date. The highest-numbered amendment cited in the current text is "
        f"Amendment {latest}, approved {approved}."
    )
    notes_blocks = sum(1 for line in lines if line == notes_heading())

    draft = build_document(
        CORPUS_DIR,
        "constitution",
        title="Constitution of the State of Washington",
        citation="Wash. Const.",
        doc_type="constitution",
        text_status="consolidated",
        language="en",
        sources=[source],
        fragments=[fragment],
        lines=lines,
        left_out=left_out,
        header=[f"Source: {URL}", f"Articles: {articles}; sections: {units}; sections with notes: {notes_blocks}"],
        notice=verbatim_notice(
            "the Washington State Legislature (leg.wa.gov)",
            "Each section gives the current text first. Everything under a notes heading is the",
            "Legislature's annotation: cross-references and superseded versions of the section.",
        ),
        source_updated=None,
        currency_note=currency,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="complete",
        text_status="consolidated",
        source_updated=None,
        currency_note=currency,
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
