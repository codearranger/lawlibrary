#!/usr/bin/env python3
"""Pull a subpart of the Code of Federal Regulations, Title 47: Telecommunication into library/us/corpora/cfr-title-47/.

Source: the annual edition of the Code of Federal Regulations, as the U.S. Government Publishing
Office (govinfo.gov) publishes it in XML, one file per part:
  https://www.govinfo.gov/content/pkg/CFR-2025-title47-vol3/xml/CFR-2025-title47-vol3-part64.xml
The file is read with tools/lib/cfr.py, whose docstring says how its indentation and elements
are treated.

Output (library/us/corpora/cfr-title-47/): one document per subpart held, ``part-64-subpart-f.md``.
The part's heading and the subpart's are the ``## Part 64. ...`` and ``## Part 64, Subpart F.
...`` divisions, and a section is a ``### 47 CFR 64.601. Definitions ...`` unit. The authority
and source notes of the subpart, and the source note, editorial note and effective date note of a
section, sit under the notes headings.

Coverage: Subpart F of Part 64 (telecommunications relay services) and nothing else of Title 47.
The part's own authority and source notes, which stand above its first subpart, and its table of
contents are left out.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.cfr import HANDLED as CFR_HANDLED  # noqa: E402
from lib.cfr import (  # noqa: E402
    SUBPART_HEAD,
    census,
    check_text,
    dedent,
    markup as cfr_markup,
    part_heading,
    part_lines,
)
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

URL = "https://www.govinfo.gov/content/pkg/CFR-2025-title47-vol3/xml/CFR-2025-title47-vol3-part64.xml"
TITLE_NUMBER = 47
PART = "64"
VOLUME = "Title 47, Volume 3"
# Each subpart held: the least number of sections it holds, and how its text begins and ends.
SUBPARTS = {
    "F": {"min_units": 26, "first": "Authority:", "last": "[88 FR 72006, Oct. 19, 2023]"},
}
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "cfr-title-47"
TITLE = "Code of Federal Regulations, Title 47: Telecommunication"
CITATION = "47 CFR"
DOC_TYPE = "regulation"
LANGUAGE = "en"
PUBLISHER = "the U.S. Government Publishing Office (govinfo.gov), Code of Federal Regulations, annual edition"

# A subpart runs from its heading in the text of the part (the second time the heading occurs:
# the first is in the table of contents) to the heading of the subpart after it.
START_MARKER = "</CONTENTS>"
NEXT_SUBPART = {"F": "G"}

# The elements of the file that carry meaning, with what the reader does with each
# (tools/lib/cfr.py). A corpus records those that occur in it as its markup.
HANDLED: dict[str, str] = dict(CFR_HANDLED)

VOLATILE: list[str] = []

UNIT_HEADING = r"^47 CFR \d+\.\d+[a-z]?([-–]\d+\.\d+[a-z]?)?(\. .+)?$"
MIN_COVERAGE = 0.9


def currency_note(date: str, modified: str | None) -> str:
    note = (
        f"The file's metadata gives the date \"{date}\" for its volume, {VOLUME}, of the 2025 "
        "edition of the Code of Federal Regulations. The file states no other date."
    )
    if modified:
        note += f" The server's Last-Modified header gives {modified[:10]}."
    return note


def main() -> int:
    source = fetch_source(URL, delay=2)
    text = dedent(source.text)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise LayoutError(f"the file is not whole XML: {exc}") from exc
    if root.findtext("FDSYS/CFRTITLE") != str(TITLE_NUMBER):
        raise LayoutError(f"the file is not of Title {TITLE_NUMBER}")
    date = root.findtext("FDSYS/DATE") or ""
    part = root.find("PART")
    if part is None:
        raise LayoutError("the file holds no part")
    found, catch = part_heading(part)
    if found != PART:
        raise LayoutError(f"the file is part {found}, not part {PART}")
    # The file is XML: no HTML tag may occur in it.
    markup = dict(require_handled(text, {}))
    if text.count(START_MARKER) != 1:
        raise LayoutError("the end of the table of contents must occur exactly once")
    body = text[text.index(START_MARKER):]

    note = currency_note(date, source.last_modified)
    drafts = []
    for letter, spec in SUBPARTS.items():
        elements = [
            sp for sp in part.findall("SUBPART")
            if sp.find("HD") is not None and (m := SUBPART_HEAD.match(sp.findtext("HD") or "")) and m.group(1) == letter
        ]
        if len(elements) != 1:
            raise LayoutError(f"part {PART}: {len(elements)} subparts {letter}")
        sub = elements[0]
        if sub.find(".//APPENDIX") is not None:
            raise LayoutError(f"subpart {letter} holds an appendix, which the puller does not hold")
        markup.update(cfr_markup(census(sub)))
        start = f'<HD SOURCE="HED">Subpart {letter}\u2014'
        end = f'<HD SOURCE="HED">Subpart {NEXT_SUBPART[letter]}\u2014'
        fragment = between(body, start, end)
        lines, units = part_lines(part, TITLE_NUMBER, subparts={letter})
        if units < spec["min_units"]:
            raise LayoutError(f"subpart {letter}: parsed {units} units, expected at least {spec['min_units']}")
        expect_edges(lines, first=spec["first"], last=spec["last"])
        subject = SUBPART_HEAD.match(sub.findtext("HD") or "").group(2)
        drafts.append(build_document(
            CORPUS_DIR,
            f"part-{PART}-subpart-{letter.lower()}",
            title=f"{TITLE}, Part {PART}, Subpart {letter}. {subject}",
            citation=CITATION,
            doc_type=DOC_TYPE,
            text_status="consolidated",
            language=LANGUAGE,
            sources=[source],
            fragments=[fragment],
            # The comparison text is the fragment's text read by regular expression from the
            # file without its indentation (tools/lib/cfr.py), never from the document.
            verify_text=check_text(start + fragment),
            lines=lines,
            # The part's heading, "PART 64—MISCELLANEOUS RULES RELATING TO COMMON CARRIERS",
            # stands above the subpart, outside the fragment.
            left_out=(),
            max_gap=40,
            header=[f"Source: {source.url}", f"Units: {units}"],
            notice=verbatim_notice(
                PUBLISHER,
                f"Only Subpart {letter} of Part {PART} is held. Under the notes headings are the",
                "authority and source notes of the subpart, and the source note, editorial note",
                "and effective date note of each section. The part's table of contents is left out.",
            ),
            source_updated=None,
            currency_note=note,
            min_coverage=MIN_COVERAGE,
            volatile=VOLATILE,
            record_validators=False,
        ))
    write_corpus(
        CORPUS_DIR,
        drafts,
        status="partial",
        text_status="consolidated",
        source_updated=None,
        currency_note=note,
        unit_heading=UNIT_HEADING,
        markup=dict(sorted(markup.items())),
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
