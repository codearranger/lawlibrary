#!/usr/bin/env python3
"""Pull the Federal Rules of Criminal Procedure into library/us/corpora/frcrp/.

Source: the appendix of Title 18 of the United States Code, in which the Office of the Law
Revision Counsel of the House of Representatives prints the rules, as the archive of one HTML
file that the office offers for download (https://uscode.house.gov/download.html):
  https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc18a@119-162not155.zip
The address names the release of the Code. For a refresh, take the address of the new release
from the download page.

Output (library/us/corpora/frcrp/): one document per title of the rules, ``title-i.md``
to ``title-ix.md``.
A rule is a ``### Rule 1. ...`` unit.

Coverage: every rule, with every note the source prints. The table of contents is left out.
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

URL = "https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc18a@119-162not155.zip"
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "frcrp"
TITLE = "Federal Rules of Criminal Procedure"
CITATION = "Fed. R. Crim. P."
DOC_TYPE = "court-rule"
LANGUAGE = "en"
PUBLISHER = "the Office of the Law Revision Counsel, United States House of Representatives (uscode.house.gov)"

# The rules are the items of the file under this name.
SET = "FEDERAL RULES OF CRIMINAL PROCEDURE"
# One document per title. "divisions" are the ways the names of its divisions begin in the file.
DOCUMENTS = {
    "title-i": {
        "title": "Title I. APPLICABILITY",
        "divisions": ("TITLE I. ",),
        "min_units": 2,
        "first": "(As amended to December 1, 2026)",
        "last": "of the drafters and more accurately reflects the purpose of the rules.",
    },
    "title-ii": {
        "title": "Title II. PRELIMINARY PROCEEDINGS",
        "divisions": ("TITLE II. ",),
        "min_units": 5,
        "first": "The complaint is a written statement of the essential facts constituting the offense charged.",
        "last": "to 14 or 21 days. See the Committee Note to Rule 45(a).",
    },
    "title-iii": {
        "title": "Title III. THE GRAND JURY, THE INDICTMENT, AND THE INFORMATION",
        "divisions": ("TITLE III. ",),
        "min_units": 4,
        "first": "(a) Summoning a Grand Jury.",
        "last": "94–64, set out as a note under rule 4 of these rules.",
    },
    "title-iv": {
        "title": "Title IV. ARRAIGNMENT AND PREPARATION FOR TRIAL",
        "divisions": ("TITLE IV. ",),
        "min_units": 14,
        "first": "(a) In General. An arraignment must be conducted in open court and must consist",
        "last": "particularly useful in those cases where the defendant is proceeding pro se.",
    },
    "title-v": {
        "title": "Title V. VENUE",
        "divisions": ("TITLE V. ",),
        "min_units": 5,
        "first": "Unless a statute or these rules permit otherwise, the government must prosecute an offense",
        "last": "Rule 22 has been abrogated. The substance of the rule is now located in Rule 21(d).",
    },
    "title-vi": {
        "title": "Title VI. TRIAL",
        "divisions": ("TITLE VI. ",),
        "min_units": 13,
        "first": "(a) Jury Trial. If the defendant is entitled to a jury trial, the trial",
        "last": "verdicts on multiple defendants and counts). No change in practice is intended.",
    },
    "title-vii": {
        "title": "Title VII. POST-CONVICTION PROCEDURES",
        "divisions": ("TITLE VII. ",),
        "min_units": 10,
        "first": "(a) [Reserved.]",
        "last": "Rule 39. [Reserved]",
    },
    "title-viii": {
        "title": "Title VIII. SUPPLEMENTARY AND SPECIAL PROCEEDINGS",
        "divisions": ("TITLE VIII. ",),
        "min_units": 3,
        "first": "(a) In General. A person must be taken without unnecessary delay before a magistrate",
        "last": "of a court (other than a magistrate judge) and a magistrate judge.",
    },
    "title-ix": {
        "title": "Title IX. GENERAL PROVISIONS",
        "divisions": ("TITLE IX. ",),
        "min_units": 21,
        "first": "(a) When Required. Unless this rule, Rule 5, or Rule 10 provides otherwise, the",
        "last": "Federal Rules of Criminal Procedure, which are set out in this Appendix.",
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

UNIT_HEADING = r"^Rule \d+(\.\d+)?[A-Z]?(\. .+)?$"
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
