#!/usr/bin/env python3
"""Pull Titles 2 to 6 of the Revised Code of Washington into library/us/wa/corpora/rcw/.

Source: https://app.leg.wa.gov/RCW/default.aspx?cite=2 to ...?cite=6, the Legislature's pages
for the titles on courts, civil procedure, evidence and the enforcement of judgments. A title
page lists its chapters.
Each chapter's own page links its "HTML" view of the whole chapter (``&full=true``), which holds
every section with its history in brackets and its notes. The addresses of those pages are taken
from the links of the pages fetched, never built.

Output: one document per title, ``title-2.md`` to ``title-6.md``. ``## Chapter 2.06. COURT OF
APPEALS`` is a division, and ``### RCW 2.06.020. Divisions—Locations—...`` is a citable unit, one
per section. A section the source shows as repealed or recodified is kept as the source prints it
(none of the 543 sections of Titles 2 and 3 was so shown on 2026-12-20: the pages list sections in
force). When the source prints a section twice, as two versions with different effective dates, each
version is a unit, headed ``### RCW 2.10.155 (version 1 of 2). ...`` so that the anchors differ.

What goes under a notes heading, because it is not operative text:

* the bracketed history line that closes a section (its session laws), when the section has other
  text. When the history line is all the source prints, it is the unit's text;
* the "NOTES:" block of a section: the Legislature's cross-references, reviser's notes, effective
  dates and the like;
* the "Notes:" block that stands between a chapter's list of sections and its first section.

Links are not kept: a cross-reference or a session-law citation keeps its words and loses its
address. The "PDF" button that heads every section is page furniture, not law: the verbatim
check compares the document with the page's text without those buttons.

Coverage: Titles 2 to 6 only. Not covered: every other title of the RCW, the Washington
Administrative Code, the dispositions tables, the title digest, the notes that stand under a title
page's list of chapters, and the lists of sections at the head of each chapter page (the headings
of the document carry them).
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    LayoutError,
    between,
    build_document,
    fetch_source,
    html_to_paragraphs,
    notes_heading,
    page_links,
    plain_text,
    require_handled,
    run,
    verbatim_notice,
    write_corpus,
)

BASE = "https://app.leg.wa.gov/RCW/default.aspx?cite="
TITLES = [2, 3, 4, 5, 6]
CORPUS_DIR = _ROOT / "library" / "us" / "wa" / "corpora" / "rcw"
CITATION = "RCW"
DOC_TYPE = "code"
LANGUAGE = "en"
PUBLISHER = "the Washington State Legislature's Revised Code of Washington pages (app.leg.wa.gov)"
DELAY = 0.5  # seconds between requests; pages are fetched one after another

# The law text of a chapter page: from the opening of the sections to the footer. The chapter's own
# "Notes:" block stands between the list of sections and the sections.
CONTENT = "id='contentWrapper'"
NOTES_END = '<div id="ContentPlaceHolder1_pnlExpanded">'
START_MARKER = '<span id="ContentPlaceHolder1_dlSectionContent">'
END_MARKER = '<div class="block-dark-green">'

HANDLED = {
    "a": "Links are not kept: a cross-reference, a session-law citation and the PDF button keep their words and "
         "lose their address.",
    "table": "A table sets a form or a notice the section prescribes. It is kept as paragraphs, one per row, with the "
             "cells separated by a vertical bar. The brace that the caption of some forms draws is left out.",
}

VOLATILE: list[str] = []

UNIT_HEADING = r"^RCW \d+[A-Z]?\.\d+[A-Z]?\.\d+[A-Z]?( \(version \d+ of \d+\))?(\. .+)?$"
MIN_UNITS = {2: 380, 3: 120, 4: 400, 5: 90, 6: 165}  # floors below what the pages held when each was added
MIN_CHAPTERS = {2: 25, 3: 12, 4: 28, 5: 16, 6: 14}
MIN_COVERAGE = 0.9

CURRENCY_NOTE_TAIL = (
    "The pages state no revision date and send no Last-Modified header."
)

_OPENING = re.compile(
    r"""<div><h3><a class="btn btn-outline hidden-print"[^>]*>PDF</a>RCW\s+<a href='[^']*'>([^<]+)</a></h3></div>"""
)
_NUMBER = re.compile(r"^[0-9]+[A-Z]?\.[0-9]+[A-Z]?(\.[0-9]+[A-Z]?)?$")
_PDF_BUTTON = re.compile(r'(?s)<a class="btn btn-outline hidden-print"[^>]*>PDF</a>')
# The captions of some forms draw a tall brace out of four glyphs of the Symbol face (its top, its
# middle, its bottom and the piece between). They are a drawing, not text. The fingerprint still
# covers them, and any other character of that kind stops the validator.
_BRACE = re.compile(r'<span style="font-family:symbol;">[\uf0fc\uf0ef\uf0fd\uf0fe]</span>')
_PARTS = re.compile(
    r'(?=<div style="margin-top:(?:15pt;margin-bottom:0pt|0\.25in;margin-bottom:0\.25in);">)'
)
_HISTORY = '<div style="margin-top:15pt;margin-bottom:0pt;">'
_LABEL = re.compile(r"(?i)^notes:$")
_SESSION_YEAR = re.compile(r"\b(19\d\d|20\d\d) (?:ex\.s\. )?c \d+ ")


def _flat(fragment: str) -> str:
    """The text of a heading, its tags taken out with nothing put in their place."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).replace("\xa0", " ").split())


def _heading_of(page: str, tag: str) -> str:
    m = re.search(rf"(?s)<{tag}>(.*?)</{tag}>", page[page.find('class="title-block'):])
    if not m:
        raise LayoutError(f"no <{tag}> in the title block of a page")
    return _flat(re.sub(r"<!--.*?-->", "", m.group(1)))


class Chapter:
    def __init__(self, number: str, listing_url: str) -> None:
        listing = fetch_source(listing_url, delay=DELAY)
        full = [a for a, _ in page_links(listing.text, listing.url)
                if re.fullmatch(re.escape(BASE + number) + r"&full=true", a)]
        if len(set(full)) != 1:
            raise LayoutError(f"{listing.url}: expected one link to the whole chapter, found {sorted(set(full))}")
        self.source = fetch_source(full[0], delay=DELAY)
        page = self.source.text
        h1 = _heading_of(page, "h1")
        if h1 != f"Chapter {number} RCW":
            raise LayoutError(f"{self.source.url}: heading {h1!r} is not Chapter {number} RCW")
        self.number = number
        self.caption = _heading_of(page, "h2")
        start = page.find(CONTENT)
        if start < 0:
            raise LayoutError(f"{self.source.url}: no {CONTENT}")
        self.listed = re.findall(r'href="#([0-9A-Z.]+)">HTML</a>', page[start:page.find(NOTES_END)])
        self.notes_html = between(page, "</table>", NOTES_END, after=start)
        self.sections_html = between(page, START_MARKER, END_MARKER)
        self.fragments = [self.notes_html, self.sections_html]

    def lines(self) -> tuple[list[str], int, int]:
        """The document lines of the chapter, the number of sections and the number with a closing history line."""
        out = [f"## Chapter {self.number}. {self.caption}"]
        notes = html_to_paragraphs(self.notes_html)
        if notes:
            if not _LABEL.match(notes[0]):
                raise LayoutError(f"Chapter {self.number}: text between the sections' list and the first section "
                                  f"does not open with a Notes label: {notes[0][:60]!r}")
            out += [notes_heading(), *notes]
        pieces = _OPENING.split(_BRACE.sub("", self.sections_html))
        if html_to_paragraphs(pieces[0]):
            raise LayoutError(f"Chapter {self.number}: text before the first section")
        names = pieces[1::2]
        once = [n for i, n in enumerate(names) if i == 0 or n != names[i - 1]]
        if once != self.listed or len(set(once)) != len(once):
            raise LayoutError(f"Chapter {self.number}: the list of sections {self.listed} is not the sections {names}")
        versions = {n: names.count(n) for n in set(names)}
        seen: dict[str, int] = {}
        units = with_history = 0
        for name, blob in zip(names, pieces[2::2]):
            if not _NUMBER.match(name):
                raise LayoutError(f"section number {name!r} of a shape not seen before")
            m = re.match(r"(?s)\s*(?:<div><h3>(?P<cap>.*?)</h3></div>)?(?P<rest>.*)", blob)
            if not m:
                raise LayoutError(f"Chapter {self.number}: section {name} does not open with a caption")
            caption = _flat(m.group("cap") or "")
            ident = f"RCW {name}"
            if versions[name] > 1:
                # The source prints a section twice when it has two versions in turn: each is a unit.
                seen[name] = seen.get(name, 0) + 1
                ident += f" (version {seen[name]} of {versions[name]})"
            heading = f"### {ident}. {caption}" if caption else f"### {ident}"
            body, *later = _PARTS.split(m.group("rest"))
            text = html_to_paragraphs(body)
            parts = [html_to_paragraphs(piece) for piece in later]
            out.append(heading)
            units += 1
            if later and later[0].startswith(_HISTORY):
                with_history += 1
            if not text and later and later[0].startswith(_HISTORY):
                text = parts.pop(0)  # a history line that is all the source prints is the unit's text
                later.pop(0)
            out += text
            tail = [p for piece in parts for p in piece]
            if tail:
                out += [notes_heading(), *tail]
        return out, units, with_history

    def history_years(self) -> list[int]:
        return [int(y) for y in _SESSION_YEAR.findall(plain_text(self.sections_html))]


def main() -> int:
    drafts = []
    markup: dict[str, str] = {}
    total_units = total_chapters = 0
    latest = 0
    for n in TITLES:
        title_page = fetch_source(BASE + str(n), delay=DELAY)
        h1 = _heading_of(title_page.text, "h1")
        if h1 != f"Title {n} RCW":
            raise LayoutError(f"{title_page.url}: heading {h1!r} is not Title {n} RCW")
        caption = _heading_of(title_page.text, "h2")
        start = title_page.text.find("id='contentWrapper'")
        listing = between(title_page.text, "<table", "</table>", after=start)
        chapters = []
        for address, words in page_links(listing, title_page.url):
            number = words.strip()
            if address != f"http://app.leg.wa.gov/RCW/default.aspx?cite={number}" or not _NUMBER.match(number):
                raise LayoutError(f"{title_page.url}: a chapter link of a shape not seen before: {address!r} {words!r}")
            if not number.startswith(f"{n}."):
                raise LayoutError(f"{title_page.url}: chapter {number} is not in Title {n}")
            chapters.append((number, address))
        if len(chapters) < MIN_CHAPTERS[n] or len({c[0] for c in chapters}) != len(chapters):
            raise LayoutError(f"Title {n}: {len(chapters)} chapters listed")
        pulled = [Chapter(number, address) for number, address in chapters]
        lines: list[str] = []
        units = with_history = 0
        years: list[int] = []
        for chapter in pulled:
            markup.update(require_handled(chapter.notes_html + chapter.sections_html, HANDLED))
            more, u, h = chapter.lines()
            lines += more
            units += u
            with_history += h
            years += chapter.history_years()
        print(f"  Title {n}: {len(pulled)} chapters, {units} sections, {with_history} with a closing history line")
        if units < MIN_UNITS[n]:
            raise LayoutError(f"Title {n}: only {units} sections; expected at least {MIN_UNITS[n]}")
        if with_history < 0.8 * units:
            raise LayoutError(f"Title {n}: only {with_history} of {units} sections end with a history line")
        if not lines[0].startswith(f"## Chapter {n}.") or lines[-1].startswith("#"):
            raise LayoutError(f"Title {n}: the document does not begin with a chapter or end with text")
        latest = max([latest, *years])
        title_currency = (f"{CURRENCY_NOTE_TAIL} The latest session law that a section's history line cites in "
                          f"this title is from {max(years)}.")
        total_units += units
        total_chapters += len(pulled)
        sources = [title_page, *[c.source for c in pulled]]
        # The "PDF" button that heads each section is page furniture. The fingerprint still covers the page.
        verify = " ".join(_BRACE.sub("", _PDF_BUTTON.sub("", f)) for c in pulled for f in c.fragments)
        drafts.append(build_document(
            CORPUS_DIR,
            f"title-{n}",
            title=f"Revised Code of Washington, Title {n}: {caption}",
            citation=f"RCW Title {n}",
            doc_type=DOC_TYPE,
            text_status="consolidated",
            language=LANGUAGE,
            sources=sources,
            fragments=[f for c in pulled for f in c.fragments],
            verify_text=plain_text(verify),
            lines=lines,
            header=[f"Source: {title_page.url} (the title page; each chapter has its own page)",
                    f"Chapters: {len(pulled)}", f"Sections: {units}"],
            notice=verbatim_notice(
                PUBLISHER,
                "A section's closing history line and the Legislature's notes are under the notes headings.",
                "Links are not kept.",
            ),
            currency_note=title_currency,
            min_coverage=MIN_COVERAGE,
            # A section's caption is our heading, and the longest run to more than 40 words.
            max_gap=max(40, *[len(line.split()) + 5 for line in lines if line.startswith("### ")]),
            volatile=VOLATILE,
        ))

    currency = (f"{CURRENCY_NOTE_TAIL} The latest session law that a section's history line cites in these "
                f"titles is from {latest}.")
    write_corpus(
        CORPUS_DIR,
        drafts,
        status="partial",
        text_status="consolidated",
        source_updated=None,
        currency_note=currency,
        coverage_notes=(
            "Holds Titles 2 to 6 only, one document per title, from the "
            "Legislature's whole-chapter pages at app.leg.wa.gov. Every other title of the Revised Code of "
            "Washington is not held, so a search here that finds nothing proves nothing about the rest of the code. "
            "Not reproduced: the notes under each title page's list of chapters, the title digests and the "
            "dispositions tables. A section's closing history line and the Legislature's notes are kept under notes "
            "headings, and links are not kept. The brace drawn in the caption of some forms of Title 6 is left out. A section that the source prints twice, as two versions with "
            "different effective dates, is two units, each headed with its version."
        ),
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    print(f"  {total_chapters} chapters, {total_units} sections in {len(drafts)} documents")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
