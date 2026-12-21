#!/usr/bin/env python3
"""Pull parts of the Code of Federal Regulations, Title 28: Judicial Administration into library/us/corpora/cfr-title-28/.

Source: the annual edition of the Code of Federal Regulations, as the U.S. Government Publishing
Office (govinfo.gov) publishes it in XML, one file per part:
  https://www.govinfo.gov/content/pkg/CFR-2025-title28-vol1/xml/CFR-2025-title28-vol1-part35.xml
  https://www.govinfo.gov/content/pkg/CFR-2025-title28-vol1/xml/CFR-2025-title28-vol1-part36.xml
  https://www.govinfo.gov/content/pkg/CFR-2025-title28-vol1/xml/CFR-2025-title28-vol1-part37.xml
The file is read with tools/lib/cfr.py, whose docstring says how its indentation and elements
are treated.

Output (library/us/corpora/cfr-title-28/): one document per part for its regulatory text,
``part-35.md``, and one document per appendix, ``part-35-appendix-a.md``. In a part, a subpart
is a ``## Part 35, Subpart A. General`` division and a section a ``### 28 CFR 35.101. Purpose
and broad coverage.`` unit. The authority and source notes of a part or subpart, and the
source note (Federal Register citations) and approval note of a section, sit under the notes
headings. An appendix is a ``## Appendix A to Part 35. Guidance ...`` division whose whole text
sits under a notes heading: by their headings, the appendices hold guidance and analysis, not
regulatory text.

Coverage: Parts 35, 36 and 37 and no other part of Title 28. Each part's table of contents is
left out; the headings stand in for it. Graphics (figures and drawings) are left out, because
the library holds no images. Appendix D to Part 36, which the file holds only as graphics (the
pages of the 1991 Standards for Accessible Design), is not held. The file of Part 37 also holds
Part 38, which is left out.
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

BASE = "https://www.govinfo.gov/content/pkg/CFR-2025-title28-vol1/xml/"
TITLE_NUMBER = 28
VOLUME = "Title 28, Volume 1"
# Each part: its address, the least number of sections it holds, how its regulatory text begins
# and ends, and its appendices in the order the file prints them, by the letter of their
# running head. An appendix named in IMAGES_ONLY is graphics only and is not held.
PARTS = {
    "35": {
        "url": BASE + "CFR-2025-title28-vol1-part35.xml",
        "min_units": 56,
        "first": "Authority:",
        "last": "[Reserved]",
        "appendices": ["a", "b", "c", "d", "e"],
    },
    "36": {
        "url": BASE + "CFR-2025-title28-vol1-part36.xml",
        "min_units": 55,
        "first": "Authority:",
        "last": "[Order No. 1513-91, 56 FR 35592, July 26, 1991, redesignated by AG Order No. 3181-2010, 75 FR 56258, Sept. 15, 2010]",
        "appendices": ["e", "a", "b", "c", "d", "f"],
    },
    "37": {
        "url": BASE + "CFR-2025-title28-vol1-part37.xml",
        "min_units": 13,
        "first": "Authority:",
        "last": "dual filed under both section 504 and title I of the ADA by the section 504 agency.",
        "appendices": [],
        # The file of Part 37 holds Part 38 after it, which is left out.
        "also": ["38"],
    },
}
IMAGES_ONLY = {"part-36-appendix-d"}
# Appendix E to Part 36 is one sentence that points to Appendix C to Part 35, under a heading
# of 40 words: the heading is half its words.
SHORT = {"part-36-appendix-e": 0.45}
URL = PARTS["35"]["url"]
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "cfr-title-28"
TITLE = "Code of Federal Regulations, Title 28: Judicial Administration"
CITATION = "28 CFR"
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

UNIT_HEADING = r"^28 CFR \d+\.\d+[a-z]?([-–]\d+\.\d+[a-z]?)?(\. .+)?$"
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
            raise LayoutError("the file is not of Title 28")
        dates.add(root.findtext("FDSYS/DATE") or "")
        if source.last_modified:
            modified.add(source.last_modified[:10])
        part = root.find("PART")
        if part is None:
            raise LayoutError("the file holds no part")
        found, catch = part_heading(part)
        if found != number:
            raise LayoutError(f"the file is part {found}, not part {number}")
        # A file may hold other parts after the one it is named for. They are left out: what is
        # read from here on is the text of the first part only.
        also = [part_heading(p)[0] for p in root.findall("PART")[1:]]
        if also != spec.get("also", []):
            raise LayoutError(f"the file of part {number} also holds parts {also}, expected {spec.get('also', [])}")
        text = text[: text.index(PART_END) + len(PART_END)]
        markup.update(cfr_markup(census(part)))
        # The file is XML: no HTML tag may occur in it.
        markup.update(require_handled(text, {}))

        # The regulatory text.
        if text.count(START_MARKER) != 1:
            raise LayoutError("the end of the table of contents must occur exactly once")
        apps = list(part.iter("APPENDIX"))
        end = END_MARKER if apps else PART_END
        fragment = between(text, START_MARKER, end)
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
        expected = [f"part-{number}-appendix" + (f"-{x}" if x else "") for x in spec["appendices"]]
        if stems != expected:
            raise LayoutError(f"part {number}: appendices {stems}, expected {expected}")
        if text[text.rfind("</APPENDIX>"):].find("<P>") != -1:
            raise LayoutError(f"part {number}: text after the last appendix")
        for app, piece in zip(apps, pieces):
            stem, ident, catch = appendix_name(app, number)
            if stem in IMAGES_ONLY:
                if app.find(".//P") is not None:
                    raise LayoutError(f"{ident} holds text, but the puller leaves it out as images only")
                continue
            if app.find(".//GPH") is not None and stem not in ("part-36-appendix-b",):
                raise LayoutError(f"{ident} holds graphics that the coverage notes do not name")
            alines, ear, gap, _ = appendix_lines(app, number)
            if len(alines) < 3:
                raise LayoutError(f"{ident} holds no text")
            pending.append(dict(
                stem=stem,
                title=f"{TITLE}, {ident}. {catch}",
                source=source,
                fragment=piece,
                lines=alines,
                units=0,
                left_out=(ear,),
                max_gap=max(40, gap),
                min_coverage=SHORT.get(stem, MIN_COVERAGE),
                notice=(
                    "The appendix is the guidance and analysis printed with the part, as its heading",
                    "says. All of it stands under a notes heading. Graphics are left out.",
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
