#!/usr/bin/env python3
"""Pull United States Code, Title 28: Judiciary and Judicial Procedure into library/us/corpora/usc-title-28/.

Source: the archive of one HTML file that the Office of the Law Revision Counsel of the House
of Representatives offers for the title (https://uscode.house.gov/download.html):
  https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc28@119-162not155.zip
The address names the release of the Code. For a refresh, take the address of the new release
from the download page.

Output (library/us/corpora/usc-title-28/): one document per chapter, ``chapter-5.md``. A chapter
is a ``## Chapter 5. DISTRICT COURTS`` division; a section is a ``### Section 81. Alabama`` unit.
What the source prints with the title or with a part stands in the document of the chapter that
follows it. A repealed or omitted section keeps its bracketed line as its text. Chapter 123 has
two sections 1932: the heading of the second is ``### Section 1932 (second). ...``.

Coverage: every chapter, with every note the source prints. The tables of contents are left out.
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

URL = "https://uscode.house.gov/download/releasepoints/us/pl/119/162not155/htm_usc28@119-162not155.zip"
CORPUS_DIR = _ROOT / "library" / "us" / "corpora" / "usc-title-28"
TITLE = "United States Code, Title 28: Judiciary and Judicial Procedure"
CITATION = "28 U.S.C."
DOC_TYPE = "code"
LANGUAGE = "en"
PUBLISHER = "the Office of the Law Revision Counsel, United States House of Representatives (uscode.house.gov)"

# Each chapter: the least number of units it holds (a run of repealed sections under one heading
# is one unit), and how its text ends.
CHAPTERS = {
    "1": (6, 'Archives of the United States" in first sentence.'),
    "3": (9, "a note under section 591 of this title."),
    "5": (65, "see sections 138 and 139 of this title."),
    "6": (9, 'of enactment of this Act [Apr. 20, 2005]."'),
    "7": (10, "Amendment note under section 371 of this title."),
    "9": (1, "a note under section 171 of this title."),
    "11": (8, 'section 258(a) of title 28, United States Code."'),
    "13": (7, 'of a court" for "circuit or district judge".'),
    "15": (5, "Amendment note under section 331 of this title."),
    "16": (14, "I, §11042(a), Nov. 2, 2002, 116 Stat. 1855.)"),
    "17": (7, '1 So in original. Probably should be "receive—".'),
    "19": (5, "Amendment note under section 171 of this title."),
    "21": (13, "Amendment note under section 171 of this title."),
    "23": (12, "a note under section 631 of this title."),
    "31": (38, 'the date of the enactment of this Act."'),
    "33": (14, "1 So in original."),
    "35": (10, "Date note under section 3001 of this title."),
    "37": (13, "[§§575, 576. Renumbered §§568, 569]"),
    "39": (11, "Amendment note under section 101 of Title 11."),
    "40": (9, "a note under section 591 of this title."),
    "40A": (2, '2 So in original. Probably should be "112".'),
    "41": (13, 'be effective for fiscal year 2001 and hereafter."'),
    "42": (10, "1978, 92 Stat. 2665, effective Nov. 6, 1978."),
    "43": (9, "a note under section 631 of this title."),
    "44": (8, "relating to district courts that may authorize arbitration."),
    "45": (7, "1998—Subsec. (c). Pub. L. 105–233 added subsec. (c)."),
    "47": (5, "Amendment note under section 171 of this title."),
    "49": (6, "Minor changes in phraseology were made."),
    "50": (0, "note preceding section 101 of Title 11, Bankruptcy."),
    "51": (8, "a note under section 171 of this title."),
    "53": (1, "Amendment note under section 171 of this title."),
    "55": (3, "[§873. Renumbered §872]"),
    "57": (13, "610 of this title and reviser's note thereunder."),
    "58": (8, "3551 of Title 18, Crimes and Criminal Procedure."),
    "81": (9, 'the enactment of this Act [Dec. 28, 2012]."'),
    "83": (6, 'title] shall take effect on October 1, 1997."'),
    "85": (40, 'the enactment of this Act [Nov. 2, 2002]."'),
    "87": (24, "a note under section 1296 of this title."),
    "89": (16, "Amendment note under section 1332 of this title."),
    "90": (0, "98 Stat. 343, 346, eff. July 10, 1984."),
    "91": (19, 'the enactment of this Act [July 18, 1984]."'),
    "93": (1, "Amendment note under section 171 of this title."),
    "95": (5, "(Added Pub. L. 96–417, title II, §201, Oct. 10, 1980, 94 Stat. 1730.)"),
    "97": (12, "a note under section 1602 of this title."),
    "99": (1, "Amendment note under section 171 of this title."),
    "111": (9, "Amendment note under section 1337 of Title 19."),
    "113": (7, "a note under section 1369 of this title."),
    "114": (5, "Amendment note under section 1332 of this title."),
    "115": (19, "A prior section 1746 was renumbered section 1745 of this title."),
    "117": (5, "a note under section 1369 of this title."),
    "119": (8, "Amendment note under section 602 of this title."),
    "121": (18, 'be effective on and after January 1, 1992."'),
    "123": (24, "1 Another section 1932 is set out preceding this section."),
    "125": (5, 'of enactment of this Act [Aug. 20, 1958]."'),
    "127": (7, "chapter 43 (§631 et seq.) of this title."),
    "129": (5, "(Added Pub. L. 110–406, §8(a), Oct. 13, 2008, 122 Stat. 4293.)"),
    "131": (7, "Amendment note under section 171 of this title."),
    "133": (13, "Amendment note under section 1257 of this title."),
    "151": (2, "Changes were made in phraseology."),
    "153": (16, "III, §314(j), Nov. 6, 1978, 92 Stat. 2677."),
    "154": (6, "a note under section 2261 of this title."),
    "155": (3, 'before the date of enactment [Aug. 12, 1976]."'),
    "157": (4, "Amendment note under section 2321 of this title."),
    "158": (13, "Amendment note under section 171 of this title."),
    "159": (1, 'inserted "or prosecuting" between "instituting" and "any proceeding".'),
    "161": (17, "(Added Pub. L. 89–505, §1, July 18, 1966, 80 Stat. 305.)"),
    "163": (7, 'words "of the proceedings" probably should not appear.'),
    "165": (22, "Amendment note under section 171 of this title."),
    "167": (1, "Amendment note under section 171 of this title."),
    "169": (17, "Date note under section 1657 of this title."),
    "171": (10, "2 See References in Text note below."),
    "173": (9, "11 of Pub. L. 86–682, 74 Stat. 708."),
    "175": (1, "commitment not being reviewable on appeal or otherwise."),
    "176": (34, "a note under section 3001 of this title."),
    "178": (4, "a note under section 3701 of this title."),
    "179": (8, "a note under section 1296 of this title."),
    "180": (1, "out under section 108 of Title 17, Copyrights."),
    "181": (5, "(Added Pub. L. 111–223, §3(a), Aug. 10, 2010, 124 Stat. 2383.)"),
    "190": (1, "with other titles of the United States Code."),
}
# Chapter 190 is one section of two sentences under two headings: they are more than a tenth of its words.
SHORT = {"190": 0.85}

HANDLED: dict[str, str] = dict(usc.MARKUP)

VOLATILE: list[str] = []

UNIT_HEADING = r"^(Section \d+[A-Za-z]*( \(second\))?|Sections \d+[a-z]?( to |, )\d+)(\. .+)?$"
MIN_COVERAGE = 0.9

CHAPTER = re.compile(r"\[?CHAPTER (\d+[A-Z]?)-")


def main() -> int:
    source = fetch_source(URL)
    release = usc.release(source.text)
    note = usc.currency_note(release)
    day = re.match(r"(\d{4})(\d\d)(\d\d)_", release["current"])
    if not day:
        raise LayoutError(f"the mark {release['current']!r} does not begin with a day")
    updated = "-".join(day.groups())

    # The items of each chapter. What stands before a chapter (the title, a part) goes with it.
    groups: dict[str, list[usc.Item]] = {}
    before: list[usc.Item] = []
    for item in usc.items(between(source.text, usc.START_MARKER, usc.END_MARKER)):
        if len(item.path) < 3:
            before.append(item)
            continue
        m = CHAPTER.match(item.path[2])
        if not m:
            raise LayoutError(f"no chapter in {item.path[2]!r}")
        groups.setdefault(m.group(1), []).extend([*before, item])
        before = []
    if before or list(groups) != list(CHAPTERS):
        raise LayoutError(f"the file holds other chapters than expected: {sorted(set(groups) ^ set(CHAPTERS))}")

    drafts = []
    markup: dict[str, str] = {}
    for number, (min_units, last) in CHAPTERS.items():
        group = groups[number]
        fragment = "".join(item.html for item in group)
        markup.update(require_handled(fragment, HANDLED))
        lines, units = usc.document_lines(group)
        if units < min_units:
            raise LayoutError(f"chapter {number}: parsed {units} units, expected at least {min_units}")
        expect_edges(lines, last=last)
        heading = next(line[3:] for line in lines if line.startswith(f"## Chapter {number}"))
        drafts.append(build_document(
            CORPUS_DIR,
            f"chapter-{number.lower()}",
            title=f"{TITLE}, {heading}",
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
            notice=verbatim_notice(
                PUBLISHER,
                "Under the notes headings are the notes the publisher prints with the chapter and with each",
                "section (historical and revision notes, editorial notes, amendments, statutory notes), the",
                "section's source credit and the footnotes. The chapter's table of contents is left out.",
            ),
            source_updated=updated,
            currency_note=note,
            min_coverage=SHORT.get(number, MIN_COVERAGE),
            volatile=VOLATILE,
            record_validators=False,
        ))
    write_corpus(
        CORPUS_DIR,
        drafts,
        status="complete",
        text_status="consolidated",
        source_updated=updated,
        currency_note=note,
        unit_heading=UNIT_HEADING,
        markup=markup,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
