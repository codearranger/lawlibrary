#!/usr/bin/env python3
"""Pull parts of the Code of Federal Regulations, Title 49: Transportation into library/us/corpora/cfr-title-49/.

Source: the annual edition of the Code of Federal Regulations, as the U.S. Government Publishing
Office (govinfo.gov) publishes it in XML, one file per part:
  https://www.govinfo.gov/content/pkg/CFR-2025-title49-vol1/xml/CFR-2025-title49-vol1-part37.xml
  https://www.govinfo.gov/content/pkg/CFR-2025-title49-vol1/xml/CFR-2025-title49-vol1-part38.xml
  https://www.govinfo.gov/content/pkg/CFR-2025-title49-vol1/xml/CFR-2025-title49-vol1-part39.xml
The file is read with tools/lib/cfr.py, whose docstring says how its indentation and elements
are treated.

Output (library/us/corpora/cfr-title-49/): one document per part for its regulatory text,
``part-37.md``, and one document per appendix, ``part-37-appendix-a.md``. In a part, a subpart
is a ``## Part 37, Subpart A. General`` division and a section a ``### 49 CFR 37.1. Purpose.``
unit. The authority and source notes of a part or subpart, and the source note and approval
note of a section, sit under the notes headings.

An appendix in which a section of the part sets requirements (OPERATIVE, with the section that
does) is held as text. Every other appendix stands whole under a notes heading.

Coverage: Parts 37, 38 and 39 and no other part of Title 49. Each part's table of contents is
left out; the headings stand in for it. Graphics are left out, because the library holds no
images: the "Figures to Part 38", which the file holds only as graphics, are not held, and the
graphics of the appendices in GRAPHICS are left out of them.
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.cfr import HANDLED as CFR_HANDLED  # noqa: E402
from lib.cfr import (  # noqa: E402
    appendix_lines,
    appendix_name,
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

BASE = "https://www.govinfo.gov/content/pkg/CFR-2025-title49-vol1/xml/"
TITLE_NUMBER = 49
VOLUME = "Title 49, Volume 1"
# Each part: its address, the least number of sections it holds, how its regulatory text begins
# and ends, and its appendices in the order the file prints them.
PARTS = {
    "37": {
        "url": BASE + "CFR-2025-title49-vol1-part37.xml",
        "min_units": 98,
        "first": "Authority:",
        "last": "for large and/or small fixed-route operators.",
        "appendices": [
            "part-37-subpart-h-appendix-a", "part-37-appendix-a", "part-37-appendix-b",
            "part-37-appendix-c", "part-37-appendix-d", "part-37-appendix-e",
        ],
    },
    "38": {
        "url": BASE + "CFR-2025-title49-vol1-part38.xml",
        "min_units": 60,
        "first": "Authority:",
        "last": "at least two wheelchair or mobility aid users.",
        "appendices": ["part-38-figures", "part-38-appendix"],
    },
    "39": {
        "url": BASE + "CFR-2025-title49-vol1-part39.xml",
        "min_units": 40,
        "first": "Authority:",
        "last": "violations of this part.",
        "appendices": [],
    },
}
# Appendices held as text, with the section of the part that sets requirements in each.
OPERATIVE = {
    "part-37-subpart-h-appendix-a": "49 CFR 37.213(a)(1) and (b)(1) require the operator to complete the Service Request Form in it",
    "part-37-appendix-a": "49 CFR 37.9(a) holds transportation facilities to it with appendices B and D to 36 CFR part 1191",
}
# Appendices the file holds only as graphics: not held.
IMAGES_ONLY = {"part-38-figures"}
# Appendices whose graphics are left out, as the coverage notes say.
GRAPHICS = {"part-37-appendix-d"}
# Appendices whose words the verbatim check cannot all count, with the floor each needs. The
# Service Request Form numbers its eleven lines "1." to "11."; the check reads a number at the
# head of a line as a list marker and leaves it out, and the form is short enough (about 120
# words, a tenth of them headings) that this takes it under the floor of the corpus. Appendix A
# to Part 37 is about 480 words, and the headings of its four provisions, each naming the
# provision of 36 CFR part 1191 it modifies, are about 50 of them: headings are not compared.
SHORT: dict[str, float] = {"part-37-subpart-h-appendix-a": 0.75, "part-37-appendix-a": 0.85}
URL = PARTS["37"]["url"]
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "cfr-title-49"
TITLE = "Code of Federal Regulations, Title 49: Transportation"
CITATION = "49 CFR"
DOC_TYPE = "regulation"
LANGUAGE = "en"
PUBLISHER = "the U.S. Government Publishing Office (govinfo.gov), Code of Federal Regulations, annual edition"

# The regulatory text of a part starts right after its table of contents and ends at its first
# appendix, or at the end of the part when it has none.
START_MARKER = "</CONTENTS>"
END_MARKER = "<APPENDIX>"
PART_END = "</PART>"

# The elements of the file that carry meaning, with what the reader does with each
# (tools/lib/cfr.py). A corpus records those that occur in it as its markup.
HANDLED: dict[str, str] = dict(CFR_HANDLED)

VOLATILE: list[str] = []

# A section, or a provision of an appendix held as text ("Appendix A to Part 37, 406.8. ...").
UNIT_HEADING = (
    r"^(49 CFR \d+\.\d+[a-z]?([-–]\d+\.\d+[a-z]?)?(\. .+)?"
    r"|Appendix [A-Z] to Part \d+, [A-Z]?\d{3,4}(\.\d+)*\. .+)$"
)
MIN_COVERAGE = 0.9


def currency_note(dates: set[str], modified: set[str]) -> str:
    if len(dates) != 1:
        raise LayoutError(f"the files give {len(dates)} different volume dates")
    note = (
        f"Each file's metadata gives the date \"{next(iter(dates))}\" for its volume, {VOLUME}, "
        "of the 2025 edition of the Code of Federal Regulations. The files state no other date."
    )
    if len(modified) == 1:
        note += f" The server's Last-Modified header gives the same day, {next(iter(modified))}, for every file read."
    return note


def main() -> int:
    drafts = []
    markup: dict[str, str] = {}
    dates: set[str] = set()
    modified: set[str] = set()
    pending = []
    for number, spec in PARTS.items():
        source = fetch_source(spec["url"], delay=2)
        text = dedent(source.text)
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise LayoutError(f"the file is not whole XML: {exc}") from exc
        if root.findtext("FDSYS/CFRTITLE") != str(TITLE_NUMBER):
            raise LayoutError(f"the file is not of Title {TITLE_NUMBER}")
        dates.add(root.findtext("FDSYS/DATE") or "")
        if source.last_modified:
            modified.add(source.last_modified[:10])
        part = root.find("PART")
        if part is None:
            raise LayoutError("the file holds no part")
        found, catch = part_heading(part)
        if found != number:
            raise LayoutError(f"the file is part {found}, not part {number}")
        markup.update(cfr_markup(census(part)))
        # The file is XML: no HTML tag may occur in it.
        markup.update(require_handled(text, {}))

        # The regulatory text.
        if text.count(START_MARKER) != 1:
            raise LayoutError("the end of the table of contents must occur exactly once")
        apps = list(part.iter("APPENDIX"))
        end = END_MARKER if apps else PART_END
        fragment = between(text, START_MARKER, end)
        if apps and re.search(r"<SECTION>", text[text.index(END_MARKER):]):
            raise LayoutError(f"part {number}: a section after the first appendix")
        lines, units = part_lines(part, TITLE_NUMBER)
        if units < spec["min_units"]:
            raise LayoutError(f"part {number}: parsed {units} units, expected at least {spec['min_units']}")
        expect_edges(lines, first=spec["first"], last=spec["last"])
        pending.append(dict(
            stem=f"part-{number}",
            title=f"{TITLE}, Part {number}. {catch}",
            source=source,
            fragment=fragment,
            lines=lines,
            units=units,
            left_out=(),
            max_gap=40,
            min_coverage=MIN_COVERAGE,
            notice=(
                "Under the notes headings are the authority and source notes of the part and its",
                "subparts, and the source note and approval note of each section. The part's table",
                "of contents is left out.",
            ),
        ))

        # The appendices.
        pieces = re.findall(r"(?s)<APPENDIX>.*?</APPENDIX>", text)
        if len(pieces) != len(apps):
            raise LayoutError(f"part {number}: {len(apps)} appendices in the tree, {len(pieces)} in the text")
        stems = [appendix_name(a, number)[0] for a in apps]
        if stems != spec["appendices"]:
            raise LayoutError(f"part {number}: appendices {stems}, expected {spec['appendices']}")
        if apps and text[text.rfind("</APPENDIX>"):].find("<P>") != -1:
            raise LayoutError(f"part {number}: text after the last appendix")
        for app, piece in zip(apps, pieces):
            stem, ident, catch = appendix_name(app, number)
            if stem in IMAGES_ONLY:
                if app.find(".//P") is not None or app.find(".//GPH") is None:
                    raise LayoutError(f"{ident} holds text, but the puller leaves it out as images only")
                continue
            if (app.find(".//GPH") is not None) != (stem in GRAPHICS):
                raise LayoutError(f"{ident}: its graphics and the GRAPHICS list disagree")
            operative = stem in OPERATIVE
            alines, ear, gap, aunits = appendix_lines(app, number, operative=operative)
            if len(alines) < 2 + (not operative):
                raise LayoutError(f"{ident} holds no text")
            pending.append(dict(
                stem=stem,
                title=f"{TITLE}, {ident}. {catch}",
                source=source,
                fragment=piece,
                lines=alines,
                units=aunits,
                left_out=(ear,),
                max_gap=max(40, gap),
                min_coverage=SHORT.get(stem, MIN_COVERAGE),
                notice=(
                    (
                        "The appendix is held as text: " + OPERATIVE[stem] + ".",
                        "Its source note stands under a notes heading. Graphics are left out.",
                    ) if operative else (
                        "The appendix is printed with the part. No section of the part sets requirements",
                        "in it, so all of it stands under a notes heading. Graphics are left out.",
                    )
                ),
            ))

    note = currency_note(dates, modified)
    for p in pending:
        drafts.append(build_document(
            CORPUS_DIR,
            p["stem"],
            title=p["title"],
            citation=CITATION,
            doc_type=DOC_TYPE,
            text_status="consolidated",
            language=LANGUAGE,
            sources=[p["source"]],
            fragments=[p["fragment"]],
            # The comparison text is the fragment's text read by regular expression from the
            # file without its indentation (tools/lib/cfr.py), never from the document.
            verify_text=check_text(p["fragment"]),
            lines=p["lines"],
            left_out=p["left_out"],
            max_gap=p["max_gap"],
            header=[f"Source: {p['source'].url}", f"Units: {p['units']}"],
            notice=verbatim_notice(PUBLISHER, *p["notice"]),
            source_updated=None,
            currency_note=note,
            min_coverage=p["min_coverage"],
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
