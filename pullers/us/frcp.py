#!/usr/bin/env python3
"""Pull the Federal Rules of Civil Procedure into library/us/corpora/frcp/.

Source: the appendix of Title 28 of the United States Code, in which the Office of the Law
Revision Counsel of the House of Representatives prints the rules, as the archive of one HTML
file that the office offers for download (https://uscode.house.gov/download.html):
  https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc28a@119-162not155.zip
The address names the release of the Code. For a refresh, take the address of the new release
from the download page.

Output (library/us/corpora/frcp/): one document per title of the rules, ``title-i.md``
to ``title-xi.md``, and one for each set of supplemental rules.
A rule is a ``### Rule 1. ...`` unit.

Coverage: every rule and both sets of supplemental rules, with every note the source prints. The table of contents is left out.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib import usc  # noqa: E402
from lib.pull import (  # noqa: E402
    LayoutError,
    between,
    build_document,
    expect_edges,
    fetch_source,
    require_handled,
    run,
    verbatim_notice,
    write_corpus,
)

URL = "https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc28a@119-162not155.zip"
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "frcp"
TITLE = "Federal Rules of Civil Procedure"
CITATION = "Fed. R. Civ. P."
DOC_TYPE = "court-rule"
LANGUAGE = "en"
PUBLISHER = "the Office of the Law Revision Counsel, United States House of Representatives (uscode.house.gov)"

# The rules are the items of the file under this name.
SET = "FEDERAL RULES OF CIVIL PROCEDURE"
# One document per title. "divisions" are the ways the names of its divisions begin in the file.
DOCUMENTS = {
    "title-i": {
        "title": "Title I. SCOPE OF RULES; FORM OF ACTION",
        "divisions": ("TITLE I. ",),
        "min_units": 2,
        "first": "(As amended to December 1, 2026)",
        "last": "consistent throughout the rules. These changes are intended to be stylistic only.",
    },
    "title-ii": {
        "title": "Title II. COMMENCING AN ACTION; SERVICE OF PROCESS, PLEADINGS, MOTIONS, AND ORDERS",
        "divisions": ("TITLE II. ",),
        "min_units": 7,
        "first": "A civil action is commenced by filing a complaint with the court.",
        "last": "Juneteenth National Independence Day Act, P.L. 117–17 (2021) (amending 5 U.S.C. §6103(a)).",
    },
    "title-iii": {
        "title": "Title III. PLEADINGS AND MOTIONS",
        "divisions": ("TITLE III. ",),
        "min_units": 12,
        "first": "(a) Pleadings. Only these pleadings are allowed:",
        "last": "leadership counsel is appointed after the initial management conference under Rule 16.1(a).",
    },
    "title-iv": {
        "title": "Title IV. PARTIES",
        "divisions": ("TITLE IV. ",),
        "min_units": 11,
        "first": "(a) Real Party in Interest.",
        "last": "Changes Made After Publication and Comment. See Note to Rule 1, supra.",
    },
    "title-v": {
        "title": "Title V. DISCLOSURES AND DISCOVERY",
        "divisions": ("TITLE V. ",),
        "min_units": 12,
        "first": "Notes of Advisory Committee on Rules—1970 Amendments to Discovery Rules",
        "last": "out as an Effective Date note under section 504 of Title 5.",
    },
    "title-vi": {
        "title": "Title VI. TRIALS",
        "divisions": ("TITLE VI. ",),
        "min_units": 17,
        "first": "(a) Right Preserved. The right of trial by jury as declared by the Seventh",
        "last": "has been revised to 21 days. See the Note to Rule 6.",
    },
    "title-vii": {
        "title": "Title VII. JUDGMENT",
        "divisions": ("TITLE VII. ",),
        "min_units": 11,
        "first": '(a) Definition; Form. "Judgment" as used in these rules includes a decree and any',
        "last": "consistent throughout the rules. These changes are intended to be stylistic only.",
    },
    "title-viii": {
        "title": "Title VIII. PROVISIONAL AND FINAL REMEDIES",
        "divisions": ("TITLE VIII. ",),
        "min_units": 9,
        "first": "(a) Remedies Under State Law—In General. At the commencement of and throughout an action,",
        "last": "consistent throughout the rules. These changes are intended to be stylistic only.",
    },
    "title-ix": {
        "title": "Title IX. SPECIAL PROCEEDINGS",
        "divisions": ("TITLE IX. ",),
        "min_units": 7,
        "first": "(a) Applicability of Other Rules. These rules govern proceedings to condemn real and personal",
        "last": "the district court. The rule number is reserved for possible future use.",
    },
    "title-x": {
        "title": "Title X. DISTRICT COURTS AND CLERKS: CONDUCTING BUSINESS; ISSUING ORDERS",
        "divisions": ("TITLE X. ",),
        "min_units": 4,
        "first": "(a) When Court Is Open. Every district court is considered always open for filing",
        "last": "consistent throughout the rules. These changes are intended to be stylistic only.",
    },
    "title-xi": {
        "title": "Title XI. GENERAL PROVISIONS",
        "divisions": ("TITLE XI. ", "APPENDIX OF FORMS"),
        "min_units": 7,
        "first": "(a) Applicability to Particular Proceedings.",
        "last": "[Abrogated (Apr. 29, 2015, eff. Dec. 1, 2015).]",
    },
    "supplemental-admiralty-rules": {
        "title": "SUPPLEMENTAL RULES FOR ADMIRALTY OR MARITIME CLAIMS AND ASSET FORFEITURE ACTIONS",
        "divisions": ("SUPPLEMENTAL RULES FOR ADMIRALTY",),
        "prefix": "Supplemental ",
        "min_units": 7,
        "first": "Notes of Advisory Committee on Rules",
        "last": "have been revised to 21 days. See the Note to Rule 6.",
    },
    "supplemental-social-security-rules": {
        "title": "SUPPLEMENTAL RULES FOR SOCIAL SECURITY ACTIONS UNDER 42 U.S.C. §405(g)",
        "divisions": ("SUPPLEMENTAL RULES FOR SOCIAL SECURITY",),
        "prefix": "Supplemental ",
        "min_units": 8,
        "first": "1 Title is set out as presented for Congressional review; see House Document 117–110.",
        "last": "to conform with 42 U.S.C. §405(g) was not presented for Congressional review.",
    },
}
FIRST_DIVISION = "TITLE I. "
STATUS = "complete"
NOTICE = (
    "Under the notes headings are the notes the publisher prints with the rules: historical notes,",
    "the source credit of each rule, the notes of the advisory committees and of Congress, amendment",
    "notes, references and footnotes. The table of contents is left out.",
)

HANDLED: dict[str, str] = dict(usc.MARKUP)

VOLATILE: list[str] = []

UNIT_HEADING = r"^(Rule \d+(\.\d+)?[A-Z]?|Supplemental Rule ([A-Z]|\d+))(\. .+)?$"
MIN_COVERAGE = 0.9

AS_AMENDED = re.compile(r"\(As amended to December 1, (\d{4})\)")


def main() -> int:
    source = fetch_source(URL)
    release = usc.release(source.text)
    body = between(source.text, usc.START_MARKER, usc.END_MARKER)
    parts = [item for item in usc.items(body) if len(item.path) > 1 and item.path[1] == SET]
    amended = AS_AMENDED.findall("".join(item.html for item in parts))
    if len(amended) != 1:
        raise LayoutError("the file does not say once to which day the rules are as amended")
    note = usc.currency_note(release, f"(As amended to December 1, {amended[0]})")

    # What stands before the first title goes with it.
    groups: dict[str, list[usc.Item]] = {stem: [] for stem in DOCUMENTS}
    for item in parts:
        division = item.path[2] if len(item.path) > 2 else FIRST_DIVISION
        stems = [stem for stem, spec in DOCUMENTS.items() if division.startswith(spec["divisions"])]
        if len(stems) != 1:
            raise LayoutError(f"no document is named for the division {division!r}")
        groups[stems[0]].append(item)

    drafts = []
    markup: dict[str, str] = {}
    for stem, spec in DOCUMENTS.items():
        group = groups[stem]
        fragment = "".join(item.html for item in group)
        markup.update(require_handled(fragment, HANDLED))
        lines, units = usc.document_lines(group, spec.get("prefix", ""))
        if units < spec["min_units"]:
            raise LayoutError(f"{stem}: parsed {units} units, expected at least {spec['min_units']}")
        expect_edges(lines, first=spec["first"], last=spec["last"])
        drafts.append(build_document(
            CORPUS_DIR,
            stem,
            title=f"{TITLE}, {spec['title']}",
            citation=CITATION,
            doc_type=DOC_TYPE,
            text_status="consolidated",
            language=LANGUAGE,
            sources=[source],
            fragments=[fragment],
            # A comment can stand inside a word of the source, so the comparison text is the text
            # of the items without their comments. It is read from the source, never from the lines.
            verify_text=usc.check_text(group),
            left_out=usc.left_out(group),
            lines=lines,
            header=[f"Source: {URL}", f"Units: {units}"],
            notice=verbatim_notice(PUBLISHER, *NOTICE),
            source_updated=f"{amended[0]}-12-01",
            currency_note=note,
            min_coverage=MIN_COVERAGE,
            volatile=VOLATILE,
            record_validators=False,
        ))
    write_corpus(
        CORPUS_DIR,
        drafts,
        status=STATUS,
        text_status="consolidated",
        source_updated=f"{amended[0]}-12-01",
        currency_note=note,
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
