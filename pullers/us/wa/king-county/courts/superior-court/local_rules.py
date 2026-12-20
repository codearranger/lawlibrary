#!/usr/bin/env python3
"""Pull the King County Superior Court Local Rules from the Clerk's pages on kingcounty.gov.

Source: https://kingcounty.gov/en/dept/dja/courts-jails-legal-system/superior-court-local-rules
The index page links nine rule sets. Each set has an index page, and each rule is one page:
``<h1>LCR 7. Civil Motions</h1>`` and the rule text in ``<div class="rich-text ">``.

Output: one document per rule set in
library/us/wa/king-county/courts/superior-court/corpora/local-rules/ (lgr.md, lcr.md, ...),
with a ``### LCR 7. Civil Motions`` heading per rule, and emergency-changes.md.

What goes under a notes heading, because it is not operative rule text:

* a notice at the top of a rule that emergency changes have been adopted;
* a block that begins with a paragraph reading "Comment" or "Official Comment" and runs to the
  end of the rule (true of every such block on the pages checked on 2026-12-19);
* the bracketed lines that close a rule: its adoption and amendment history, and bracketed
  notes next to it.

A one-paragraph "Comment: ..." in the middle of a rule stays where the source has it.

Emergency changes. A rule's notice links to a PDF on cdn.kingcounty.gov that gives the whole
rule with its changes marked: text taken out has a line through it, and text put in is
underlined. Each file becomes one unit of emergency-changes.md, with struck text written
``~~like this~~``, and the notice's link points at that unit. The rule's own page is pulled as
it stands, and the puller records whether it still holds the passages the changes strike out.

A PDF holds lines, not paragraphs. ``change_paragraphs`` reads where a paragraph begins from
the layout of the three files seen on 2026-12-20: its first line is set in from the margin,
or stands below a gap, or is set in another size, or follows a line that ended with room to
spare. No check can see a wrong paragraph break, so after a change to these files compare
the paragraphs of emergency-changes.md with the files by eye.

Not covered: the page of rescinded "Local Zero Rules", proposed rules out for comment, and the
administrative orders listed on the index page.
"""

from __future__ import annotations

import re
import sys
import urllib.parse
from datetime import datetime
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.library import anchor  # noqa: E402
from lib.pull import (  # noqa: E402
    LayoutError,
    PdfLine,
    Source,
    between,
    build_document,
    expect_edges,
    fetch_source,
    html_to_paragraphs,
    notes_heading,
    pdf_join,
    pdf_paragraphs,
    pdf_room_left,
    pdf_text,
    plain_text,
    read_pdf,
    require_handled,
    run,
    strip_tags,
    text_heading,
    verbatim_notice,
    write_corpus,
)

BASE = "https://kingcounty.gov"
ROOT = "/en/dept/dja/courts-jails-legal-system/superior-court-local-rules"
INDEX_URL = BASE + ROOT
CORPUS_DIR = (_ROOT / "library" / "us" / "wa" / "king-county" / "courts" / "superior-court"
              / "corpora" / "local-rules")
DELAY = 0.5  # seconds between page requests; the rule pages are fetched one after another

# Rule sets on the index page: (page name, document stem, abbreviation the rules use).
SETS = [
    ("local-general-rules", "lgr", "LGR"),
    ("local-civil-rules", "lcr", "LCR"),
    ("local-rules-civil-arbitration", "lcar", "LCAR"),
    ("local-guardian-ad-litem-rules", "lgalr", "LGALR"),
    ("local-criminal-rules", "lcrr", "LCrR"),
    ("local-mental-proceedings-rules", "lmpr", "LMPR"),
    ("local-juvenile-court-rules", "ljucr", "LJuCR"),
    ("local-ralj", "lralj", "LRALJ"),
    ("local-family-law-rules", "lflr", "LFLR"),
]
# Pages under the index that are not rule sets in force.
NOT_PULLED = {
    "local-zero-rules-rescinded": "rescinded rules",
    "local-rules-comment-period": "proposed rules out for comment",
}

CHANGES = "emergency-changes"  # the document that holds the emergency-change files

HANDLED = {
    "a": "Kept as a Markdown link. A link to another rule in this corpus points at that rule's heading here, and a "
         "link to an emergency-change file at the unit of emergency-changes.md that holds the file; any other link "
         "keeps the source's address.",
    "em": "Italic type sets off subsection captions and signals such as See. Kept as plain text.",
    "i": "Italic type, used like em. Kept as plain text.",
    "table": "Each table row is one paragraph, cells separated by ' | '.",
}
# The marks of an emergency-change file, which is a PDF.
PDF_HANDLED = {
    "struck": "In an emergency-change file, text with a line through it is text the change takes out. Kept, and "
              "written ~~like this~~.",
    "underlined": "In an emergency-change file, underlining marks text the change puts in, and also a web address "
                  "and the line of underscores that closes a file. The file for LJuCR 3.4 underlined nothing on "
                  "2026-12-20. Kept as plain text: added text carries no mark here.",
    "coloured": "In an emergency-change file, struck text and the underlined text a change puts in are printed in red, "
                "a web address in blue-green and the closing line of underscores in gray. Colour is not kept.",
    "image": "A logo at the head of an emergency-change file. Not text, and left out.",
    "link": "In an emergency-change file, kept as a Markdown link on the words the file lays the link over, with the "
            "address the file gives.",
}
# Lines of an emergency-change file that are no part of the rule. Each is taken out only at
# the top or the bottom of a page, and the run prints what it took.
PDF_FURNITURE = [
    r"Superior Court Emergency Local Rule Amendments",  # printed over the rule, beside the logo
    r"_{20,}",  # a line of underscores that closes a file
]
SET_IN = 8.0  # points: a paragraph's first line is set in from the margin by 18 or more; other lines wander by less than one
BLOCK_GAP = 9.0  # points: lines of one paragraph lie 1 to 5 apart in these files, and a block is set off by 9 or more
LONGEST = 3000  # characters: the longest paragraph of the three files has under 1,500
LONG = 12  # letters and digits: a struck passage this long can be looked for in the rule's own page
UNIT_HEADING = r"^L[A-Za-z]+ \d+(\.\d+)*(\([a-z0-9]+\))?\. .+$"

_H1 = re.compile(r"^(?P<abbr>L[A-Za-z]+)\s+(?P<num>\d+(?:\.\d+)*(?:\([a-z0-9]+\))?)\.?\s+(?P<title>\S.*)$")
_LINK = re.compile(r'(?is)<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>')
_IN_EFFECT = re.compile(r"(\d{4}) Local Rules are in effect as of ([A-Z][a-z]+ \d{1,2}, \d{4})")
_EMERGENCY = re.compile(r"(?i)\badopted emergency changes\b")
_COMMENT_LABEL = re.compile(r"^(Official )?Comment:?$")
_INLINE_COMMENT = re.compile(r"^Comment:")
_BRACKETED = re.compile(r"(?s)^\[(?!\s*\]).+\]\.?$")  # a whole paragraph in brackets, not a "[ ]" check box
_RESCINDED = re.compile(r"(?i)^\[Rescinded\.?\]$")
_MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
_STRUCK = re.compile(r"~~(.+?)~~")


def _main(page: str) -> str:
    return between(page, "<main", "</main>")


def _links(fragment: str, prefix: str) -> list[tuple[str, str]]:
    """(page path, link text) for each link one level below ``prefix``, in page order."""
    out, seen = [], set()
    for m in _LINK.finditer(fragment):
        href = urllib.parse.urlsplit(m.group(1)).path.rstrip("/")
        if href.startswith(prefix + "/") and "/" not in href[len(prefix) + 1:] and href not in seen:
            seen.add(href)
            out.append((href, strip_tags(m.group(2))))
    return out


def _loose(text: str) -> str:
    """A title reduced to its words, for telling a real difference from punctuation and case."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("&", " and ")))


class Rule:
    def __init__(self, source: Source, stem: str, abbr: str, label: str) -> None:
        self.source = source
        self.stem = stem
        main = _main(source.text)
        self.h1_html = between(main, "<h1>", "</h1>") + "</h1>"
        if main.count('<div class="rich-text') != 1:
            raise LayoutError(f"{source.url}: expected one rule text block, found {main.count('<div class=\"rich-text')}")
        self.fragment = between(main, '<div class="rich-text', "<aside")
        h1 = strip_tags(self.h1_html)
        m = _H1.match(h1)
        if not m or m.group("abbr") != abbr:
            raise LayoutError(f"{source.url}: heading {h1!r} is not a {abbr} rule heading")
        self.number = f"{m.group('abbr')} {m.group('num')}"
        self.title = m.group("title").strip()
        self.heading = f"{self.number}. {self.title}"
        self.anchor = anchor(self.heading)
        # The set's index page sometimes titles a rule differently from the rule's own page.
        lm = _H1.match(label)
        index_title = lm.group("title").strip() if lm else label
        self.index_title = index_title if _loose(index_title) != _loose(self.title) else None


def split_rule(paras: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Split a rule's paragraphs into (notice at the top, operative text, notes at the end)."""
    paras = list(paras)
    lead: list[str] = []
    while paras and _EMERGENCY.search(paras[0]):
        lead.append(paras.pop(0))
    start = next((i for i, p in enumerate(paras) if _COMMENT_LABEL.match(p)), len(paras))

    def closing(p: str) -> bool:
        return bool(_INLINE_COMMENT.match(p) or (_BRACKETED.match(p) and not _RESCINDED.match(p)))

    while start > 0 and closing(paras[start - 1]):
        start -= 1
    return lead, paras[:start], paras[start:]


def change_paragraphs(lines: list[PdfLine]) -> tuple[str, list[str]]:
    """The heading and the paragraphs of one emergency-change file, from its lines.

    The heading is the bold line the file opens with, and the bold lines of the same size
    close under it. A later line begins a paragraph when it is set in from the margin, stands
    below a gap, is set in another size than the line above, or follows a line that ended
    with room to spare for its first word.
    """
    if not lines or not lines[0].bold:
        raise LayoutError("an emergency-change file does not open with a heading in bold type")
    margin = min(line.indent for line in lines)
    right = max(line.right for line in lines)
    n = 1
    while (n < len(lines) and lines[n].bold and lines[n].size == lines[0].size and lines[n].gap is not None
           and lines[n].gap < BLOCK_GAP and not lines[n].plain.startswith("(")):
        n += 1
    if n == len(lines):
        raise LayoutError("an emergency-change file holds a heading and no text")

    def starts(previous: PdfLine, line: PdfLine) -> bool:
        return (line.size != previous.size
                or (line.gap is not None and line.gap >= BLOCK_GAP)
                or line.indent >= margin + SET_IN
                or pdf_room_left(previous, line, right))

    paragraphs = [pdf_join(group) for group in pdf_paragraphs(lines[n:], starts)]
    longest = max(paragraphs, key=len)
    if len(longest) > LONGEST:
        raise LayoutError(
            f"a paragraph of {len(longest):,} characters, beginning {longest[:60]!r}: the file is not laid out the way "
            "this puller reads paragraphs from"
        )
    return pdf_join(lines[:n]), paragraphs


def _letters(text: str) -> str:
    """A text as its letters and digits alone, so that a passage is found whatever its spacing, case and marks."""
    return "".join(re.findall(r"[a-z0-9]+", _MD_LINK.sub("]", text).lower()))


def struck_passages(paragraphs: list[str]) -> list[str]:
    """The passages a change strikes out that are long enough to look for in the rule's own page."""
    return [run for p in paragraphs for run in _STRUCK.findall(p) if len(_letters(run)) >= LONG]


def not_in_page(struck: list[str], page: str) -> list[str]:
    """The struck passages that do not stand in the rule's page, letter for letter."""
    letters = _letters(page)
    return [run for run in struck if _letters(run) not in letters]


def page_state(number: str, struck: list[str], page: str) -> str:
    """One sentence on whether a rule's page, as retrieved, still holds what its changes strike out.

    A passage counts only when the page has it letter for letter, so a passage the page words
    a little differently counts as absent. The run prints each passage that does not stand.
    """
    n = len(struck)
    if not n:
        return (f"{number}: the changes strike out no passage of {LONG} letters or more, so the rule's page could not "
                "be compared with them.")
    held = n - len(not_in_page(struck, page))
    passages = f"passage of {LONG} letters or more that the changes strike out"
    if n > 1:
        passages = f"passages of {LONG} letters or more that the changes strike out"
    if held == 0:
        count = "the one" if n == 1 else f"none of the {n}"
        stood = "did not stand" if n == 1 else "stood"
        return (f"{number}: {count} {passages} {stood}, letter for letter, in the rule's page as retrieved, so the page "
                "may already give the rule with the changes.")
    count = "the one" if n == 1 else (f"all {n}" if held == n else f"{held} of the {n}")
    return (f"{number}: {count} {passages} stood, letter for letter, in the rule's page as retrieved, so the page still "
            "gives text that the changes take out.")


class Change:
    """One emergency-change file: the rule it changes, and its text as paragraphs."""

    def __init__(self, rule: Rule, source: Source) -> None:
        self.rule = rule
        self.source = source
        seen = read_pdf(source)
        furniture = [p for p in PDF_FURNITURE if any(re.fullmatch(p, line.plain) for line in seen.lines)]
        text = pdf_text(source, PDF_HANDLED, furniture=furniture)
        self.check_text = text.check_text
        self.markup = text.markup
        for link in text.links:
            if not link.words or urllib.parse.urlsplit(link.target or "").scheme not in ("http", "https"):
                raise LayoutError(f"{source.url}: a link on page {link.page} that cannot be kept: {link.target!r} on {link.words!r}")
        title, paragraphs = change_paragraphs(text.lines)
        m = _H1.match(title)
        if not m or f"{m.group('abbr')} {m.group('num')}" != rule.number:
            raise LayoutError(f"{source.url}: the file linked from {rule.number} opens with {title!r}")
        expect_edges(paragraphs, last="]")  # each file closes with the rule's bracketed history
        self.heading = f"{rule.number}. {m.group('title').strip()}"
        self.anchor = anchor(self.heading)
        lead, self.text, self.tail = split_rule(paragraphs)
        if lead or not self.text:
            raise LayoutError(f"{source.url}: the file does not read as a rule followed by its history")
        struck, page = struck_passages(paragraphs), plain_text(rule.fragment)
        self.state = page_state(rule.number, struck, page)
        print(f"  {rule.number}: emergency changes, {text.pages} page(s), {len(paragraphs)} paragraphs, marks {text.census}")
        for run in not_in_page(struck, page):
            print(f"  {rule.number}: struck out by the changes and not in the rule's page letter for letter: {run[:80]!r}")


def change_file(rule: Rule) -> str | None:
    """The address of the PDF that a rule's emergency notice links to. None when the page
    carries no notice, or a notice that does not link to exactly one PDF."""
    lead, _, _ = split_rule(html_to_paragraphs(
        rule.fragment, link=lambda href, text: urllib.parse.urljoin(INDEX_URL + "/", href.strip()).replace(" ", "%20")))
    files = [url for p in lead for url in _MD_LINK.findall(p) if urllib.parse.urlsplit(url).path.lower().endswith(".pdf")]
    return files[0] if len(files) == 1 else None


def main() -> int:
    index = fetch_source(INDEX_URL)
    index_main = _main(index.text)

    listed = [href.rsplit("/", 1)[1] for href, _ in _links(index_main, ROOT)]
    unknown = [s for s in listed if s not in {x[0] for x in SETS} and s not in NOT_PULLED]
    missing = [x[0] for x in SETS if x[0] not in listed]
    if unknown or missing:
        raise LayoutError(f"index page rule sets changed: new {unknown}, missing {missing}")

    m = _IN_EFFECT.search(plain_text(index_main))
    if not m:
        raise LayoutError("the index page no longer states which year's local rules are in effect")
    in_effect = m.group(0)
    source_updated = datetime.strptime(m.group(2), "%B %d, %Y").date().isoformat()

    # Pass 1: fetch every page and read its heading, so links between rules can be resolved.
    sets = []
    targets: dict[str, str] = {}  # page path -> "<stem>.md#<anchor>"
    for name, stem, abbr in SETS:
        set_source = fetch_source(f"{INDEX_URL}/{name}", delay=DELAY)
        set_main = _main(set_source.text)
        set_title = strip_tags(between(set_main, "<h1>", "</h1>"))
        if f"({abbr})" not in set_title:
            raise LayoutError(f"{set_source.url}: heading {set_title!r} does not name the {abbr} rules")
        pages = _links(set_main, f"{ROOT}/{name}")
        if not pages:
            raise LayoutError(f"{set_source.url}: no rule pages listed")
        rules = []
        for href, label in pages:
            rule = Rule(fetch_source(BASE + href, delay=DELAY), stem, abbr, label)
            if any(r.anchor == rule.anchor for r in rules):
                raise LayoutError(f"{rule.number} appears twice in {name}")
            targets[href] = f"{stem}.md#{rule.anchor}"
            rules.append(rule)
        print(f"  {abbr}: {len(rules)} rules")
        sets.append((set_source, set_title, stem, abbr, rules))

    # The emergency-change files, one for each rule whose notice links to a PDF.
    changes: dict[str, Change] = {}  # rule number -> its file
    held: dict[str, str] = {}  # the file's address -> "emergency-changes.md#<anchor>"
    for _, _, _, _, rules in sets:
        for rule in rules:
            url = change_file(rule)
            if url:
                changes[rule.number] = change = Change(rule, fetch_source(url, delay=DELAY))
                held[url] = f"{CHANGES}.md#{change.anchor}"

    kept_links = 0

    def link(href: str, text: str) -> str | None:
        nonlocal kept_links
        url = urllib.parse.urljoin(INDEX_URL + "/", href.strip())
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise LayoutError(f"link with an unexpected scheme: {href!r}")
        kept_links += 1
        if url.replace(" ", "%20") in held:
            return held[url.replace(" ", "%20")]
        if parts.netloc == "kingcounty.gov" and parts.path.rstrip("/") in targets:
            return targets[parts.path.rstrip("/")]
        return url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")

    # Pass 2: build the documents.
    drafts = []
    markup: dict[str, str] = {}
    total = with_history = 0
    emergency: list[str] = []
    for set_source, set_title, stem, abbr, rules in sets:
        lines: list[str] = []
        doc_emergency: list[str] = []
        retitled: list[str] = []
        for rule in rules:
            markup.update(require_handled(rule.fragment, HANDLED))
            lead, text, tail = split_rule(html_to_paragraphs(rule.fragment, link=link))
            if not (lead or text or tail):
                raise LayoutError(f"{rule.source.url}: no text")
            lines.append(f"### {rule.heading}")
            if lead:
                doc_emergency.append(rule.number)
                lines += [notes_heading(), *lead]
                if text:
                    lines.append(text_heading())
            lines += text
            if tail:
                with_history += 1
                lines += [notes_heading(), *tail]
            if rule.index_title:
                retitled.append(f"{rule.number} ({rule.index_title})")
        total += len(rules)
        emergency += doc_emergency

        currency = f'The index page states: "{in_effect}."'
        here = [n for n in doc_emergency if n in changes]
        elsewhere = [n for n in doc_emergency if n not in changes]
        if here:
            currency += (f" {', '.join(here)}: the rule's page carries a notice that emergency changes were adopted "
                         "under GR 7. The notice is kept under the rule's first notes heading, and its link leads to "
                         f"the changes as this corpus holds them, in {CHANGES}.md. "
                         + " ".join(changes[n].state for n in here))
        if elsewhere:
            currency += (f" {', '.join(elsewhere)}: the rule's page carries a notice that emergency changes were "
                         "adopted under GR 7. The notice is kept under the rule's first notes heading. The changes "
                         "are not reproduced here, and the page does not say whether its text already includes them.")
        notes = None
        if retitled:
            notes = ("Headings use the title on each rule's own page. The set's index page titles these rules "
                     "differently: " + "; ".join(retitled) + ".")
        title = f"King County Superior Court {set_title}"
        drafts.append(build_document(
            CORPUS_DIR,
            stem,
            title=title,
            citation=f"{abbr} (King County Superior Court)",
            doc_type="court-rule",
            text_status="consolidated",
            language="en",
            sources=[set_source, *[r.source for r in rules]],
            fragments=[piece for r in rules for piece in (r.h1_html, r.fragment)],
            verify_text=" ".join(plain_text(r.fragment) for r in rules),
            lines=lines,
            header=[f"Source: {set_source.url} (one page per rule)", f"Rules: {len(rules)}",
                    f"Index page: {in_effect}."],
            notice=verbatim_notice(
                "the King County Superior Court Clerk's local rules pages (kingcounty.gov)",
                "Amendment histories, official comments and notices of emergency changes are under",
                "the notes headings.",
            ),
            source_updated=source_updated,
            currency_note=currency,
            notes=notes,
            record_validators=False,
        ))

    if changes:
        lines = []
        for change in changes.values():
            markup.update(change.markup)
            lines += [f"### {change.heading}", *change.text]
            if change.tail:
                lines += [notes_heading(), *change.tail]
        drafts.append(build_document(
            CORPUS_DIR,
            CHANGES,
            title="King County Superior Court Local Rules: Emergency Changes",
            citation="King County Superior Court Local Rules, emergency changes",
            doc_type="court-rule",
            text_status="consolidated",
            language="en",
            sources=[c.source for c in changes.values()],
            fragments=[c.source.data for c in changes.values()],
            verify_text=" ".join(c.check_text for c in changes.values()),
            lines=lines,
            header=[f"Source: {INDEX_URL} (the page of each rule links to its file)",
                    *[f"{c.rule.number}: {c.source.url}" for c in changes.values()]],
            notice=verbatim_notice(
                "the emergency-change files that the King County Superior Court Clerk's local rules pages link to "
                "(cdn.kingcounty.gov)",
                "Each file gives a whole rule with its changes marked. Text written ~~like this~~ is struck",
                "through in the file: the change takes it out. Text the change puts in carries no mark here.",
                "Amendment histories and official comments are under the notes headings.",
            ),
            currency_note=(
                "Each unit is one file. The page of the rule it changes says that emergency changes to the rule were "
                "adopted under GR 7, and links to the file. The files state no date of their own: each closes with "
                "the rule's history line, which is under the unit's notes heading. "
                + " ".join(c.state for c in changes.values())),
        ))

    if total < 150:
        raise LayoutError(f"only {total} rules found; the sets held 170 on 2026-12-19")
    if with_history < 0.85 * total:
        raise LayoutError(f"only {with_history} of {total} rules end with a history line; the page layout changed")

    currency = f'The index page states: "{in_effect}."'
    coverage = (f"All {len(SETS)} rule sets on the index page, {total} rules, one document per set, from the rule "
                "pages.")
    not_held = [n for n in emergency if n not in changes]
    if changes:
        currency += (f" Emergency changes adopted under GR 7 to {', '.join(changes)} are held in {CHANGES}.md, from "
                     "the files those rules' pages link to. The rule-set documents give each rule as its own page "
                     "has it. " + " ".join(c.state for c in changes.values()))
        coverage += (f" The emergency changes to {', '.join(changes)}, one unit for each, from the PDF files those "
                     f"rules' pages link to ({CHANGES}.md). Paragraph breaks in that document are read from the "
                     "layout of the files, which hold lines and not paragraphs.")
    if not_held:
        currency += (f" Emergency changes adopted under GR 7 to {', '.join(not_held)} are announced on those rules' "
                     "pages. They are not reproduced here, and the rule pages do not say whether their text already "
                     "includes them.")
        coverage += f" Emergency changes to {', '.join(not_held)} are announced on the rule's page and not reproduced."
    coverage += (" Not reproduced: the page of rescinded Local Zero Rules, proposed rules out for comment, the "
                 "administrative orders listed on the index page, and the yearly PDF compilations.")
    write_corpus(
        CORPUS_DIR,
        drafts,
        status="partial" if not_held else "complete",
        text_status="consolidated",
        source_updated=source_updated,
        currency_note=currency,
        coverage_notes=coverage,
        unit_heading=UNIT_HEADING,
        markup=dict(sorted(markup.items())),
    )
    print(f"  {total} rules in {len(drafts)} documents; {with_history} with closing notes; "
          f"{kept_links} links kept; emergency notices: {', '.join(emergency) or 'none'}; "
          f"emergency-change files held: {', '.join(changes) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
