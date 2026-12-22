#!/usr/bin/env python3
"""Pull the Federal Rules of Appellate Procedure into library/us/corpora/frap/.

Source: the appendix of Title 28 of the United States Code, in which the Office of the Law
Revision Counsel of the House of Representatives prints the rules, as the archive of one HTML
file that the office offers for download (https://uscode.house.gov/download.html):
  https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc28a@119-162not155.zip
The address names the release of the Code. For a refresh, take the address of the new release
from the download page.

Output (library/us/corpora/frap/): one document, ``rules.md``. Its divisions are
``## Title I. APPLICABILITY OF RULES``, and a rule is a ``### Rule 1. ...`` unit.

Coverage: every rule, with every note the source prints, and the forms the source sets as
text. The matter the source prints as pictures (Forms 4 and 6, a part of Form 5 and the
appendix of length limits) holds no text and is left out, and so is the table of contents.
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
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "frap"
TITLE = "Federal Rules of Appellate Procedure"
CITATION = "Fed. R. App. P."
DOC_TYPE = "court-rule"
LANGUAGE = "en"
PUBLISHER = "the Office of the Law Revision Counsel, United States House of Representatives (uscode.house.gov)"

# The rules are the items of the file under this name.
SET = "FEDERAL RULES OF APPELLATE PROCEDURE"
MIN_UNITS = 64
FIRST_WORDS = "(As amended to December 1, 2026)"
LAST_WORDS = "(As added Apr. 28, 2016, eff. Dec. 1, 2016; amended Apr. 2, 2024, eff. Dec. 1, 2024.)"
STATUS = "partial"
NOTICE = (
    "Under the notes headings are the notes the publisher prints with the rules: historical notes,",
    "the source credit of each rule, the notes of the advisory committees and of Congress, amendment",
    "notes, references and footnotes. The table of contents is left out.",
)

HANDLED: dict[str, str] = dict(usc.MARKUP)

VOLATILE: list[str] = []

UNIT_HEADING = r"^(Rule|Form) \d+(\.\d+)?[A-Z]?(\. .+)?$"
MIN_COVERAGE = 0.9

AS_AMENDED = re.compile(r"\(As amended to December 1, (\d{4})\)")


def main() -> int:
    source = fetch_source(URL)
    release = usc.release(source.text)
    body = between(source.text, usc.START_MARKER, usc.END_MARKER)
    parts = [item for item in usc.items(body) if len(item.path) > 1 and item.path[1] == SET]
    if not parts:
        raise LayoutError(f"no items under {SET!r}")
    fragment = "".join(item.html for item in parts)
    amended = AS_AMENDED.findall(fragment)
    if len(amended) != 1:
        raise LayoutError("the file does not say once to which day the rules are as amended")
    markup = require_handled(fragment, HANDLED)
    lines, units = usc.document_lines(parts)
    if units < MIN_UNITS:
        raise LayoutError(f"parsed {units} units, expected at least {MIN_UNITS}")
    expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)
    note = usc.currency_note(release, f"(As amended to December 1, {amended[0]})")
    draft = build_document(
        CORPUS_DIR,
        "rules",
        title=TITLE,
        citation=CITATION,
        doc_type=DOC_TYPE,
        text_status="consolidated",
        language=LANGUAGE,
        sources=[source],
        fragments=[fragment],
        # A comment can stand inside a word of the source, so the comparison text is the text
        # of the items without their comments. It is read from the source, never from the lines.
        verify_text=usc.check_text(parts),
        left_out=usc.left_out(parts),
        lines=lines,
        header=[f"Source: {URL}", f"Units: {units}"],
        notice=verbatim_notice(PUBLISHER, *NOTICE),
        source_updated=f"{amended[0]}-12-01",
        currency_note=note,
        min_coverage=MIN_COVERAGE,
        volatile=VOLATILE,
        record_validators=False,
    )
    write_corpus(
        CORPUS_DIR,
        [draft],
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
