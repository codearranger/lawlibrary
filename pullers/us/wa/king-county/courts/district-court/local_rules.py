#!/usr/bin/env python3
"""Pull the King County District Court Local Rules into library/us/wa/king-county/courts/district-court/corpora/local-rules/.

Source: https://kingcounty.gov/en/court/district-court/about-king-county/about-district-court/local-rules
The page holds every rule in one accordion per set of rules: an ``<h2>`` names the set, and each
rule is a card with an ``<h3>`` (the rule's identifier and catchline, followed by the name of an
icon, ``expand_more``, which is not part of the title) and a card body with the text. The
icon's name is left out of each heading and named in ``left_out``, once for each rule, so the
verbatim check counts every one. The server builds the ids of each accordion anew for every
request; ``VOLATILE`` keeps them out of the fingerprint of the source.

Output: one document, local-rules.md, with a ``## Local Civil Rules`` division per set and a
``### LCRLJ 4(d)(2). Service; Personal in State`` heading per rule: the identifier the page
prints, then the catchline the page prints. The page prints the two Local Judicial Information
System Rules as "Rule 8" and "Rule 15", so those headings are qualified with the name of their
set: ``### Local Judicial Information System Rules, Rule 8. Retention``.

What goes under a notes heading, because it is not operative rule text: the bracketed
paragraphs that close a rule, which give its adoption and amendment history. A bracketed
paragraph anywhere else in a rule stays where the source has it. A rule whose only text is a
bracketed line (a repeal, for example) keeps that line as its text.

Coverage: all seven sets of rules on the page and every rule under them. Not reproduced: the
notice at the top of the page about the Auburn courthouse, the navigation and the footer.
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
    notes_heading,
    require_handled,
    run,
    split_by_headings,
    verbatim_notice,
    write_corpus,
)

URL = 'https://kingcounty.gov/en/court/district-court/about-king-county/about-district-court/local-rules'
CORPUS_DIR = _ROOT / "library" / "us" / "wa" / "king-county" / "courts" / "district-court" / "corpora" / "local-rules"
DOC_STEM = 'local-rules'
TITLE = 'King County District Court Local Rules'
CITATION = 'King County District Court Local Rules'
DOC_TYPE = 'court-rule'
LANGUAGE = 'en'
PUBLISHER = "the King County District Court local rules page (kingcounty.gov)"

# The first set's anchor span opens the rules; the end of <main> closes them. The notice at
# the top of the page, the navigation and the footer are outside both.
START_MARKER = '<span id="Local-administrative-rules"'
END_MARKER = "</main>"

# The arrow beside each rule's title is drawn with an icon font: the heading ends with the
# icon's name, which is not part of the title.
ICON = "expand_more"

# Each accordion gets a new id from the server on every request, and every card repeats it.
VOLATILE = [r"accordion-[0-9a-f]{32}"]

# The rules use no markup that carries meaning. A link, italic type or a table would stop the
# puller. (Links on the page are in the navigation and the footer, outside the markers.)
HANDLED: dict[str, str] = {}

# The set names the page prints and how many rules each holds on 2026-12-20.
SETS = {
    "Local Administrative Rules": 19,
    "Local Civil Rules": 11,
    "Local Criminal Rules": 18,
    "Local General Rules": 3,
    "Local Infraction Rules": 7,
    "Local Judicial Information System Rules": 2,
    "Local Rules on Small Claims": 3,
}

_ID = r"(?:L[A-Za-z]+ \d+(?:\.\d+)?(?:\([a-z0-9]+\))*|Rule \d+)"
_RULE = re.compile(rf"^(?P<id>{_ID}) -\s*(?P<title>\S.*?)\s+{ICON}$")
_BRACKETED = re.compile(r"(?s)^\[.+\]\.?$")

UNIT_HEADING = (r"^(L[A-Za-z]+ \d+(\.\d+)?(\([a-z0-9]+\))*|Local Judicial Information System Rules, Rule \d+)"
                r"\. .+$")

MIN_UNITS = 63
MIN_COVERAGE = 0.9

FIRST_WORDS = "(a) GENERAL. The responsibility to set policy"
LAST_WORDS = "[Adopted effective September 1, 2020.]"

CURRENCY_NOTE = ("The page states no date for when the rules were last updated. Each rule closes with a bracketed "
                 "history of its adoption and amendments, kept under the rule's notes heading.")


def parse(fragment: str) -> tuple[list[str], dict[str, int], int, int]:
    """Return (body lines, rules per set, rules that end with a bracketed history, rules that are only a bracketed line)."""
    lines: list[str] = []
    counts: dict[str, int] = {}
    with_history = bracket_only = 0
    current: str | None = None
    for tag, heading, content in split_by_headings(fragment, ("h2", "h3")):
        if tag == "":
            if html_to_paragraphs(content):
                raise LayoutError(f"text before the first heading: {content[:80]!r}")
        elif tag == "h2":
            if heading not in SETS or heading in counts:
                raise LayoutError(f"unexpected or repeated set of rules: {heading!r}")
            current = heading
            counts[heading] = 0
            lines.append(f"## {heading}")
            if html_to_paragraphs(content):
                raise LayoutError(f"text between the heading {heading!r} and its first rule")
        else:
            if current is None:
                raise LayoutError(f"rule heading {heading!r} before any set of rules")
            m = _RULE.match(heading)
            if not m:
                raise LayoutError(f"a rule heading of an unknown shape: {heading!r}")
            ident = m.group("id")
            if ident.startswith("Rule "):
                ident = f"{current}, {ident}"
            counts[current] += 1
            lines.append(f"### {ident}. {m.group('title').strip()}")
            paras = html_to_paragraphs(content)
            if not paras:
                raise LayoutError(f"no text under {heading!r}")
            start = len(paras)
            while start > 0 and _BRACKETED.match(paras[start - 1]):
                start -= 1
            if start == 0:  # a repealed or reserved rule: the bracketed line is all the source prints
                bracket_only += 1
                lines += paras
                continue
            lines += paras[:start]
            if start < len(paras):
                with_history += 1
                lines += [notes_heading(), *paras[start:]]
    return lines, counts, with_history, bracket_only


def main() -> int:
    source = fetch_source(URL)
    fragment = between(source.text, START_MARKER, END_MARKER)
    markup = require_handled(fragment, HANDLED)
    lines, counts, with_history, bracket_only = parse(fragment)
    units = sum(1 for line in lines if line.startswith("### "))
    if counts != SETS:
        raise LayoutError(f"rules per set changed: found {counts}, expected {SETS}")
    if units < MIN_UNITS:
        raise LayoutError(f"parsed {units} units, expected at least {MIN_UNITS}")
    if with_history < 0.85 * (units - bracket_only):
        raise LayoutError(f"only {with_history} of {units - bracket_only} rules with text end with a bracketed "
                          "history; the layout changed")
    expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)

    draft = build_document(
        CORPUS_DIR,
        DOC_STEM,
        title=TITLE,
        citation=CITATION,
        doc_type=DOC_TYPE,
        text_status="consolidated",
        language=LANGUAGE,
        sources=[source],
        fragments=[fragment],
        lines=lines,
        header=[f"Source: {URL}", f"Sets of rules: {len(counts)}", f"Rules: {units}"],
        notice=verbatim_notice(
            PUBLISHER,
            "The bracketed adoption and amendment history that closes a rule is under its notes heading.",
        ),
        source_updated=None,
        currency_note=CURRENCY_NOTE,
        min_coverage=MIN_COVERAGE,
        left_out=[ICON] * units,  # the icon's name, once in each rule's heading
        volatile=VOLATILE,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
        status="complete",
        text_status="consolidated",
        source_updated=None,
        currency_note=CURRENCY_NOTE,
        coverage_notes=(f"All {len(counts)} sets of rules on the page and all {units} rules under them, in one "
                        "document. Not reproduced: the notice at the top of the page about the Auburn courthouse, "
                        "the navigation and the footer."),
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    print(f"  {units} rules in {len(counts)} sets; {with_history} with a closing history; "
          f"{bracket_only} only a bracketed line")
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
