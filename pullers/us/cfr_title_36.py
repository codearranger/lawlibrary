#!/usr/bin/env python3
"""Pull parts of the Code of Federal Regulations, Title 36: Parks, Forests, and Public Property into library/us/corpora/cfr-title-36/.

Source: the annual edition of the Code of Federal Regulations, as the U.S. Government Publishing
Office (govinfo.gov) publishes it in XML, one file per part:
  https://www.govinfo.gov/content/pkg/CFR-2025-title36-vol3/xml/CFR-2025-title36-vol3-part1190.xml
  https://www.govinfo.gov/content/pkg/CFR-2025-title36-vol3/xml/CFR-2025-title36-vol3-part1191.xml
  https://www.govinfo.gov/content/pkg/CFR-2025-title36-vol3/xml/CFR-2025-title36-vol3-part1192.xml
The file is read with tools/lib/cfr.py, whose docstring says how its indentation and elements
are treated.

Output (library/us/corpora/cfr-title-36/): one document per part for its regulatory text,
``part-1191.md``, and one document per appendix, ``part-1191-appendix-b.md``. In a part, a
subpart is a ``## Part 1192, Subpart A. General`` division and a section a ``### 36 CFR
1192.1. Purpose.`` unit. The authority and source notes of a part or subpart, and the source
note of a section, sit under the notes headings.

An appendix in which a section of the part sets out the guidelines (OPERATIVE, with the section
that does) is held as text: its chapters are divisions and its numbered sections units
(``### Appendix D to Part 1191, 302. Floor or Ground Surfaces``). Every other appendix stands
whole under a notes heading.

Coverage: Parts 1190, 1191 and 1192 and no other part of Title 36. Each part's table of contents
is left out; the headings stand in for it. Appendix E to Part 1191 is reserved and holds no text,
so no document is written for it. Graphics are left out, because the library holds no images:
the "Figures to Part 1192", which the file holds only as graphics, are not held, and the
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

BASE = "https://www.govinfo.gov/content/pkg/CFR-2025-title36-vol3/xml/"
TITLE_NUMBER = 36
VOLUME = "Title 36, Volume 3"
# Each part: its address, the least number of sections it holds, how its regulatory text begins
# and ends, and its appendices in the order the file prints them.
PARTS = {
    "1190": {
        "url": BASE + "CFR-2025-title36-vol3-part1190.xml",
        "min_units": 1,
        "first": "Authority:",
        "last": "compliance with the accessibility standards is mandatory.",
        "appendices": ["part-1190-appendix"],
    },
    "1191": {
        "url": BASE + "CFR-2025-title36-vol3-part1191.xml",
        "min_units": 1,
        "first": "Authority:",
        # The last words of the part are the source note of section 1191.1.
        "last": "78 FR 59493, Sept. 26, 2013]",
        "appendices": [
            "part-1191-appendix-a", "part-1191-appendix-b", "part-1191-appendix-c",
            "part-1191-appendix-d", "part-1191-appendix-e", "part-1191-appendix-f",
        ],
    },
    "1192": {
        "url": BASE + "CFR-2025-title36-vol3-part1192.xml",
        "min_units": 45,
        "first": "Authority:",
        "last": "at least two wheelchair or mobility aid users.",
        "appendices": ["part-1192-figures", "part-1192-appendix-a"],
    },
}
# Appendices held as text, with the section of the part that sets out the guidelines in each.
OPERATIVE = {
    "part-1190-appendix": "36 CFR 1190.1 says the guidelines for pedestrian facilities in the public right-of-way \"are set forth in the appendix to this part\"",
    "part-1191-appendix-b": "36 CFR 1191.1(a) says the guidelines for buildings and facilities covered by the Americans with Disabilities Act \"are set forth in Appendices B and D to this part\"",
    "part-1191-appendix-c": "36 CFR 1191.1(b) says the guidelines for buildings and facilities covered by the Architectural Barriers Act \"are set forth in Appendices C and D to this part\"",
    "part-1191-appendix-d": "36 CFR 1191.1(a) and (b) say the guidelines are set forth in Appendices B and D, and in Appendices C and D, to the part",
    "part-1191-appendix-f": "a note to 36 CFR 1191.1(a) says entities that must comply with the Department of Transportation's standards \"must comply with the modified sections adopted by the Department of Transportation that are reprinted in Appendix F to this part\"",
    "part-1192-appendix-a": "36 CFR 1192.21 says the guidelines for buses, over-the-road buses, and vans \"are set forth in Appendix A to this part\"",
}
# Appendices the file holds only as graphics: not held.
IMAGES_ONLY = {"part-1192-figures"}
# Reserved appendices, which hold no text: not held.
RESERVED = {"part-1191-appendix-e"}
# Appendices whose graphics are left out, as the coverage notes say.
GRAPHICS = {"part-1190-appendix", "part-1191-appendix-d", "part-1192-appendix-a"}
SHORT: dict[str, float] = {}
URL = PARTS["1190"]["url"]
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "cfr-title-36"
TITLE = "Code of Federal Regulations, Title 36: Parks, Forests, and Public Property"
CITATION = "36 CFR"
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

# A section, or a numbered section of an appendix held as text ("Appendix D to Part 1191, 302.
# Floor or Ground Surfaces", "Appendix to Part 1190, R302. Pedestrian Access Routes").
UNIT_HEADING = (
    r"^(36 CFR \d+\.\d+[a-z]?([-–]\d+\.\d+[a-z]?)?(\. .+)?"
    r"|Appendix( [A-Z])? to Part \d+, [A-Z]?\d{3,4}(\.\d+)*\. .+)$"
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
                "subparts, and the source note of each section. The part's table of contents is",
                "left out.",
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
            if stem in RESERVED:
                if [c.tag for c in app if c.tag != "PRTPAGE"] != ["RESERVED"]:
                    raise LayoutError(f"{ident} holds more than its [Reserved] heading")
                continue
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
                        "Its source note and editorial note stand under a notes heading."
                        + (" Graphics are left out." if stem in GRAPHICS else ""),
                    ) if operative else (
                        "The appendix is printed with the part. No section of the part sets requirements",
                        "in it, so all of it stands under a notes heading.",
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
