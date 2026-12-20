#!/usr/bin/env python3
"""Pull the King County Superior Court Local Rules from the Clerk's pages on kingcounty.gov.

Source: https://kingcounty.gov/en/dept/dja/courts-jails-legal-system/superior-court-local-rules
The index page links nine rule sets. Each set has an index page, and each rule is one page:
``<h1>LCR 7. Civil Motions</h1>`` and the rule text in ``<div class="rich-text ">``.

Output: one document per rule set in
library/us/wa/king-county/courts/superior-court/corpora/local-rules/ (lgr.md, lcr.md, ...),
with a ``### LCR 7. Civil Motions`` heading per rule.

What goes under a notes heading, because it is not operative rule text:

* a notice at the top of a rule that emergency changes have been adopted (the changes
  themselves are published as a PDF, which the notice links to);
* a block that begins with a paragraph reading "Comment" or "Official Comment" and runs to the
  end of the rule (true of every such block on the pages checked on 2026-12-19);
* the bracketed lines that close a rule: its adoption and amendment history, and bracketed
  notes next to it.

A one-paragraph "Comment: ..." in the middle of a rule stays where the source has it.

Not covered: the emergency-change PDFs, the page of rescinded "Local Zero Rules", proposed rules
out for comment, and the administrative orders listed on the index page.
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
    Source,
    between,
    build_document,
    fetch_source,
    html_to_paragraphs,
    notes_heading,
    plain_text,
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

HANDLED = {
    "a": "Kept as a Markdown link. A link to another rule in this corpus points at that rule's heading here; "
         "any other link keeps the source's address.",
    "em": "Italic type sets off subsection captions and signals such as See. Kept as plain text.",
    "i": "Italic type, used like em. Kept as plain text.",
    "table": "Each table row is one paragraph, cells separated by ' | '.",
}
UNIT_HEADING = r"^L[A-Za-z]+ \d+(\.\d+)*(\([a-z0-9]+\))?\. .+$"

_H1 = re.compile(r"^(?P<abbr>L[A-Za-z]+)\s+(?P<num>\d+(?:\.\d+)*(?:\([a-z0-9]+\))?)\.?\s+(?P<title>\S.*)$")
_LINK = re.compile(r'(?is)<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>')
_IN_EFFECT = re.compile(r"(\d{4}) Local Rules are in effect as of ([A-Z][a-z]+ \d{1,2}, \d{4})")
_EMERGENCY = re.compile(r"(?i)\badopted emergency changes\b")
_COMMENT_LABEL = re.compile(r"^(Official )?Comment:?$")
_INLINE_COMMENT = re.compile(r"^Comment:")
_BRACKETED = re.compile(r"(?s)^\[(?!\s*\]).+\]\.?$")  # a whole paragraph in brackets, not a "[ ]" check box
_RESCINDED = re.compile(r"(?i)^\[Rescinded\.?\]$")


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

    kept_links = 0

    def link(href: str, text: str) -> str | None:
        nonlocal kept_links
        url = urllib.parse.urljoin(INDEX_URL + "/", href.strip())
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https"):
            raise LayoutError(f"link with an unexpected scheme: {href!r}")
        kept_links += 1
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
        if doc_emergency:
            currency += (f" {', '.join(doc_emergency)}: the rule's page carries a notice that emergency changes were "
                         "adopted under GR 7 and links to them as a PDF. The notice is kept under the rule's first "
                         "notes heading. The PDF is not reproduced here, and the page does not say whether its text "
                         "already includes the changes.")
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

    if total < 150:
        raise LayoutError(f"only {total} rules found; the sets held 170 on 2026-12-19")
    if with_history < 0.85 * total:
        raise LayoutError(f"only {with_history} of {total} rules end with a history line; the page layout changed")

    currency = f'The index page states: "{in_effect}."'
    coverage = (f"All {len(SETS)} rule sets on the index page, {total} rules, one document per set, from the rule "
                "pages. Not reproduced: the page of rescinded Local Zero Rules, proposed rules out for comment, "
                "the administrative orders listed on the index page, and the yearly PDF compilations.")
    if emergency:
        currency += (f" Emergency changes adopted under GR 7 to {', '.join(emergency)} are published as separate "
                     "PDFs linked from those rules. They are not reproduced here, and the rule pages do not say "
                     "whether their text already includes them.")
        coverage += f" Emergency-change PDFs for {', '.join(emergency)} are linked, not reproduced."
    write_corpus(
        CORPUS_DIR,
        drafts,
        status="partial" if emergency else "complete",
        text_status="consolidated",
        source_updated=source_updated,
        currency_note=currency,
        coverage_notes=coverage,
        unit_heading=UNIT_HEADING,
        markup=dict(sorted(markup.items())),
    )
    print(f"  {total} rules in {len(drafts)} documents; {with_history} with closing notes; "
          f"{kept_links} links kept; emergency notices: {', '.join(emergency) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
