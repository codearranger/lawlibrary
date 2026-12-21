"""Read a part of the Code of Federal Regulations from the XML the U.S. Government Publishing
Office publishes on govinfo.gov, one file per part:

    https://www.govinfo.gov/content/pkg/CFR-2025-title28-vol1/xml/CFR-2025-title28-vol1-part36.xml

A puller fetches the file through ``fetch_source`` as usual and hands its text to the functions
here. They turn the part's regulatory text into one document body and each appendix into one
more; ``build_document`` then checks every paragraph against the source as for any page.

**Indentation.** GPO writes the file indented: every line break between two elements is
followed by four spaces per level of nesting. Where the text itself has a space at that place,
the line carries one space more than its level. ``dedent()`` takes the line break and the
whole steps of four spaces out and leaves the one space of the text, so that "§ 35.151(" and
an italic "c" and ")" read "§ 35.151(c)" as printed, and a word that a page break element
interrupts reads whole. Before a fraction (``FR``) or a superscript (``SU``), the indentation
becomes one space instead: run together with what comes before it, "12" and a fraction "1/2"
would read "121/2", and a footnote mark "3" after "id." would read "id.3".

**Elements.** Every element that occurs must be known here: ``ELEMENTS`` says what each is
and what the reader does with it. An element that is not listed stops the puller.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from collections import Counter

from lib.pull import LayoutError, html_to_paragraphs, notes_heading, text_heading

_INDENT = re.compile(r"\n(?:    )*(<FR>|<SU>)?")


def dedent(text: str) -> str:
    """The file without its indentation (see the module docstring)."""
    return _INDENT.sub(lambda m: " " + m.group(1) if m.group(1) else "", text)


# How each element becomes HTML for ``html_to_paragraphs``: a block tag, ``""`` for an element
# whose content runs on in the line, or None for one that is dropped with its content (its tail,
# the text that follows it, is kept).
_HTML: dict[str, str | None] = {
    "P": "p", "FP": "p", "HD": "p", "TTITLE": "p", "CITA": "p", "APPRO": "p", "RESERVED": "p",
    "PARAUTH": "p", "TNOTE": "p", "SECAUTH": "p", "SECTNO": "p", "SUBJECT": "p", "EAR": "p",
    "NOTE": "div", "EDNOTE": "div", "EFFDNOTP": "div", "EXTRACT": "div", "EXAMPLE": "div", "FTNT": "div", "AUTH": "div", "SOURCE": "div",
    "GPOTABLE": "table", "BOXHD": "tr", "ROW": "tr", "CHED": "td", "ENT": "td", "LI": "li",
    "E": "", "SU": "", "FTREF": "", "FR": "",
    "PRTPAGE": None, "GPH": None, "GID": None,
}

# Elements that carry meaning a reader of the print sees, with what the reader does with each.
# A corpus records the sentences of those that occur in it as its ``markup``.
HANDLED: dict[str, str] = {
    "E": "Emphasis (a change of type face) sets, for example, paragraph headings and defined terms. "
         "The words are kept as plain text.",
    "SU": "A superscript is a footnote mark in the text or at the head of a footnote. Its digits stay "
          "in the text; where the file sets the mark on a line of its own, a space parts it from the "
          "word before.",
    "FTREF": "Marks a superscript as a reference to a footnote. Nothing is added for it.",
    "FTNT": "A footnote. It is kept as paragraphs at the place the file gives it.",
    "FR": "A fraction after a whole number. It is kept as the file writes it (1/2), parted from the "
          "whole number by a space.",
    "GPOTABLE": "A table is kept as paragraphs: its title, then one paragraph per row with the cells "
                "separated by a vertical bar. Column headings are the first row.",
    "GPH": "A graphic (a figure or a drawing). The library holds no images: the graphic and the name "
           "of its image file are left out.",
    "PRTPAGE": "A page break of the printed volume, with its page number. It is left out.",
    "EAR": "The running head of a part or an appendix (\"Pt. 36, App. A\"). It is left out; the "
           "heading says the same.",
    "CITA": "The source note of a section or an appendix (the Federal Register citations that made "
            "and amended it). It is kept under a notes heading.",
    "APPRO": "The note of the Office of Management and Budget's approval of a collection of "
             "information. It is kept under a notes heading.",
    "NOTE": "A note printed in the text of a section or an appendix is kept in place, as the text "
            "around it is.",
    "EDNOTE": "An editorial note printed with a section or an appendix. It is kept under a notes heading.",
    "EFFDNOTP": "An effective date note printed with a section (\"At 89 FR 20132, Mar. 21, 2024, "
                "§ 64.604 was amended, delayed indefinitely.\"). It is kept under a notes heading.",
    "PARAUTH": "A citation the file sets as a paragraph of its own after the paragraph it supports "
               "(\"(S. Rept. 101-116 at 54).\"). It is kept as a paragraph in place.",
    "SECAUTH": "The authority note of a section (the statute it was made under). It is kept under "
               "a notes heading.",
    "TNOTE": "A note under a table, which a footnote mark in its cells refers to. It is kept as a "
             "paragraph after the rows of the table.",
}

# Structural elements: read by the functions here, never recorded as markup.
STRUCTURE = {"PART", "SUBPART", "SUBJGRP", "SECTION", "APPENDIX", "CONTENTS"}

_NOTE_IN_SECTION = {"CITA", "APPRO", "EDNOTE", "EFFDNOTP", "SECAUTH"}
_TEXT_IN_SECTION = {"P", "FP", "HD", "NOTE", "EXTRACT", "EXAMPLE", "GPOTABLE", "RESERVED", "FTNT"}

SECTNO = re.compile(r"^§§?\s?(\d+\.\d+[a-z]?(?:[-–]\d+\.\d+[a-z]?)?)$")
SUBPART_HEAD = re.compile(r"^Subpart ([A-Z]+)\u2014(.+)$")
SUBPART_RESERVED = re.compile(r"^Subpart ([A-Z]+)(?:\u2014(.+?))? \[Reserved\]$")
PART_HEAD = re.compile(r"^PART (\d+)\u2014(.+)$")
APPENDIX_HEAD = re.compile(r"^Appendix (?:([A-Z]) )?to (?:Subpart ([A-Z]+) of )?Part (\d+)\u2014 ?(.+)$")
APPENDIX_EAR = re.compile(r"^Pt\. (\d+), (?:Subpt\. ([A-Z]+), )?(?:App\.(?: ([A-Z]))?|(Figures|Figs\.))$")
APPENDIX_RESERVED = re.compile(r"^Appendix ([A-Z]) to Part (\d+) \[Reserved\]$")
# In an appendix that holds requirements: a chapter heading becomes a division, a numbered
# section heading ("302 Floor or Ground Surfaces", "F101 Purpose", "T101 Purpose") a unit.
APPENDIX_CHAPTER = re.compile(r"^((?:ADA |ABA )?Chapter \d+): (.+)$")
APPENDIX_UNIT = re.compile(r"^([A-Z]?\d{3,4}) (.+)$")
# A provision that modifies one of another appendix: "206.3 Location—Modification to 206.3 of
# Appendix B to 36 CFR Part 1191", "406.8—Modification to 406 of Appendix D to 36 CFR Part 1191".
APPENDIX_MODIFICATION = re.compile(r"^([A-Z]?\d{3,4}(?:\.\d+)+)[ \u2014]((?:[^\u2014]+\u2014)?Modification to .+)$")


def _text(e: ET.Element) -> str:
    return " ".join("".join(e.itertext()).split())


def element_html(e: ET.Element) -> str:
    """The element as HTML: block elements become paragraphs, inline ones run on."""
    if e.tag not in _HTML:
        raise LayoutError(f"an element the CFR reader does not know: <{e.tag}>")
    tag = _HTML[e.tag]
    tail = html.escape(e.tail or "", quote=False)
    if tag is None:
        return tail
    inner = html.escape(e.text or "", quote=False) + "".join(element_html(c) for c in e)
    if tag == "":
        return inner + tail
    return f"<{tag}>{inner}</{tag}>{tail}"


def paragraphs(e: ET.Element) -> list[str]:
    """The paragraphs of one element."""
    return html_to_paragraphs(element_html(e))


_INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\ufeff"))


def check_text(fragment: str) -> str:
    """The text of a piece of the dedented file, for the verbatim check, by regular expression
    and independent of ``paragraphs``: graphics are taken out whole, a block element ends a word,
    and any other tag joins what is on either side of it. A soft hyphen, a zero width space and
    a byte order mark are layout, not text: the extractor removes them (tools/lib/pull.py), and
    so does this."""
    fragment = re.sub(r"(?s)<GPH\b.*?</GPH>", " ", fragment)
    blocks = "|".join(t for t, h in _HTML.items() if h not in ("", None))
    fragment = re.sub(rf"</?(?:{blocks})\b[^>]*>", " ", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return re.sub(r"\s+", " ", html.unescape(fragment).translate(_INVISIBLE)).strip()


def census(e: ET.Element) -> Counter:
    """How often each element occurs in ``e``, outside its table of contents, which no document
    holds; an unknown element stops the reader."""
    counts = Counter()

    def walk(x: ET.Element) -> None:
        counts[x.tag] += 1
        if x.tag != "CONTENTS":
            for c in x:
                walk(c)

    walk(e)
    unknown = sorted(t for t in counts if t not in _HTML and t not in STRUCTURE)
    if unknown:
        raise LayoutError("elements the CFR reader does not know: " + ", ".join(f"<{t}>" for t in unknown))
    return counts


def markup(counts: Counter) -> dict[str, str]:
    """The ``HANDLED`` sentences of the elements in ``counts``."""
    return {t: HANDLED[t] for t in sorted(counts) if t in HANDLED}


def part_heading(part: ET.Element) -> tuple[str, str]:
    """(number, catchline) of a part, from its heading."""
    hd = part.find("HD")
    m = PART_HEAD.match(_text(hd)) if hd is not None else None
    if not m:
        raise LayoutError(f"a part heading of an unknown shape: {_text(hd)[:80] if hd is not None else None!r}")
    return m.group(1), m.group(2)


def part_lines(part: ET.Element, title: int, subparts: set[str] | None = None) -> tuple[list[str], int]:
    """The body of the part's regulatory text, from the end of its table of contents to its
    first appendix: (lines, units). The appendices are left to ``appendix_lines``. With
    ``subparts``, only those subparts are read, under the part's heading; the part's own
    authority and source notes, which stand outside them, are then left out too."""
    number, catch = part_heading(part)
    lines = [f"## Part {number}. {catch}"]
    units = 0
    last: tuple[int, ...] = ()
    seen_contents = False

    def notes(e: ET.Element, open_: list[bool]) -> None:
        if not open_[0]:
            lines.append(notes_heading())
            open_[0] = True
        lines.extend(paragraphs(e))

    def section(s: ET.Element) -> None:
        nonlocal units, last
        no = s.find("SECTNO")
        m = SECTNO.match(_text(no)) if no is not None else None
        if not m:
            raise LayoutError(f"a section number of an unknown shape: {_text(no) if no is not None else None!r}")
        ident = m.group(1)
        if not ident.startswith(f"{number}."):
            raise LayoutError(f"section {ident} in part {number}")
        key = tuple(int(x) for x in re.findall(r"\d+", ident.split("-")[0].split("–")[0]))
        # A reserved range may begin at the section printed just before it: the source prints
        # "§ 35.152" and then "§§ 35.152-35.159 [Reserved]".
        ranged = bool(re.search(r"[-–]", ident))
        if key < last or (key == last and not ranged):
            raise LayoutError(f"section {ident} does not come after the section before it")
        last = key
        subject = s.find("SUBJECT")
        head = f"### {title} CFR {ident}"
        if subject is not None and _text(subject):
            head += f". {_text(subject)}"
        lines.append(head)
        units += 1
        in_notes = [False]
        for c in s:
            if c.tag in ("SECTNO", "SUBJECT", "PRTPAGE"):
                continue
            if c.tag in _NOTE_IN_SECTION:
                notes(c, in_notes)
            elif c.tag in _TEXT_IN_SECTION:
                paras = paragraphs(c)
                if paras and in_notes[0]:
                    lines.append(text_heading())
                    in_notes[0] = False
                lines.extend(paras)
            else:
                raise LayoutError(f"<{c.tag}> in section {ident}, which the CFR reader does not expect")

    def container(e: ET.Element, label: str = "") -> None:
        in_notes = [False]
        sections = 0
        grouped = False
        for c in e:
            if c.tag in ("PRTPAGE", "APPENDIX"):
                continue
            if c.tag == "SECTION":
                if subparts is not None and e.tag == "PART":
                    raise LayoutError("a section outside the subparts of a part read by subpart")
                if grouped:
                    raise LayoutError(f"a section after the subject groups of {label}")
                section(c)
                sections += 1
            elif c.tag == "SUBJGRP" and e.tag == "SUBPART":
                # An undesignated heading over a group of sections in a subpart ("Investigation
                # of a Charge"). It is a division qualified by its subpart; every later section
                # of the subpart must stand in a group too, so that none sits under the wrong one.
                hd = c.find("HD")
                if hd is None or not _text(hd):
                    raise LayoutError(f"a subject group without a heading in {label}")
                lines.append(f"## {label}, {_text(hd)}")
                grouped = True
                for cc in c:
                    if cc.tag == "SECTION":
                        section(cc)
                    elif cc.tag not in ("HD", "PRTPAGE"):
                        raise LayoutError(f"<{cc.tag}> in a subject group, which the CFR reader does not expect")
                sections += 1
            elif c.tag == "SUBPART":
                hd = c.find("HD")
                if hd is None:
                    # A reserved subpart prints its heading as its one [Reserved] element:
                    # "Subpart E—Accessibility of Vessels [Reserved]".
                    # "Subpart G [Reserved]" names no subject.
                    kids = [cc for cc in c if cc.tag != "PRTPAGE"]
                    rm = SUBPART_RESERVED.match(_text(kids[0])) if len(kids) == 1 and kids[0].tag == "RESERVED" else None
                    if rm:
                        if subparts is None or rm.group(1) in subparts:
                            catch = f"{rm.group(2)} [Reserved]" if rm.group(2) else "[Reserved]"
                            lines.append(f"## Part {number}, Subpart {rm.group(1)}. {catch}")
                        continue
                    # Any other subpart with no heading holds only appendices, and at most an
                    # empty [Reserved] element.
                    for cc in c:
                        if cc.tag == "RESERVED" and not _text(cc):
                            continue
                        if cc.tag not in ("APPENDIX", "PRTPAGE"):
                            raise LayoutError(f"<{cc.tag}> in a subpart without a heading")
                    continue
                m = SUBPART_HEAD.match(_text(hd))
                if not m:
                    raise LayoutError(f"a subpart heading of an unknown shape: {_text(hd)[:80]!r}")
                if subparts is not None and m.group(1) not in subparts:
                    continue
                lines.append(f"## Part {number}, Subpart {m.group(1)}. {m.group(2)}")
                container(c, f"Part {number}, Subpart {m.group(1)}")
                sections += 1
            elif c.tag in ("AUTH", "SOURCE"):
                # The authority and source notes of a part or subpart stand under its heading.
                if subparts is not None and e.tag == "PART":
                    continue
                if sections:
                    raise LayoutError(f"<{c.tag}> after the sections of a part or subpart")
                notes(c, in_notes)
            elif c.tag == "HD":
                continue  # the heading of the part or subpart, written above
            else:
                raise LayoutError(f"<{c.tag}> in a part or subpart, which the CFR reader does not expect")

    for c in part:
        if c.tag == "CONTENTS":
            seen_contents = True
    if not seen_contents:
        raise LayoutError("the part has no table of contents, so its text has no start marker")
    container(_without(part, {"EAR", "CONTENTS"}))
    if subparts is not None:
        found = {m.group(1) for l in lines if (m := re.match(rf"^## Part {number}, Subpart ([A-Z]+)\. ", l))}
        if found != subparts:
            raise LayoutError(f"part {number}: subparts {sorted(found)} read, {sorted(subparts)} asked for")
    return lines, units


def _without(e: ET.Element, tags: set[str]) -> ET.Element:
    copy = ET.Element(e.tag, e.attrib)
    copy.text = e.text
    copy.extend(c for c in e if c.tag not in tags)
    return copy


def appendix_name(app: ET.Element, part: str) -> tuple[str, str, str]:
    """(stem, identifier, catchline) of an appendix: ``part-35-appendix-a``, ``Appendix A to
    Part 35`` and the rest of its heading. The letter comes from the running head, which the
    heading must agree with; a heading of another shape is kept whole as the catchline. An
    appendix to a subpart is ``part-37-subpart-h-appendix-a``, ``Appendix A to Subpart H of
    Part 37``; the figures of a part are ``part-38-figures``, ``Figures to Part 38``. An appendix
    that the file prints only as reserved ("Appendix E to Part 1191 [Reserved]") has the
    catchline ``[Reserved]``."""
    ear = app.find("EAR")
    if ear is None:
        children = [c for c in app if c.tag != "PRTPAGE"]
        rm = APPENDIX_RESERVED.match(_text(children[0])) if len(children) == 1 and children[0].tag == "RESERVED" else None
        if not rm or rm.group(2) != part:
            raise LayoutError("an appendix with no running head that is not a reserved appendix")
        return f"part-{part}-appendix-{rm.group(1).lower()}", f"Appendix {rm.group(1)} to Part {part}", "[Reserved]"
    em = APPENDIX_EAR.match(_text(ear))
    if not em or em.group(1) != part:
        raise LayoutError(f"an appendix running head of an unknown shape: {_text(ear)!r}")
    subpart, letter, figures = em.group(2), em.group(3), em.group(4)
    if figures:
        return f"part-{part}-figures", f"Figures to Part {part}", _text(app.find("HD"))
    ident = "Appendix" + (f" {letter}" if letter else "") + " to" + (f" Subpart {subpart} of" if subpart else "") + f" Part {part}"
    stem = f"part-{part}" + (f"-subpart-{subpart.lower()}" if subpart else "") + "-appendix" + (f"-{letter.lower()}" if letter else "")
    head = _text(app.find("HD"))
    hm = APPENDIX_HEAD.match(head)
    if hm and hm.group(1) == letter and hm.group(2) == subpart and hm.group(3) == part:
        return stem, ident, hm.group(4)
    return stem, ident, head


def appendix_lines(app: ET.Element, part: str, *, operative: bool = False) -> tuple[list[str], str, int, int]:
    """The body of one appendix: (lines, running head, gap, units). The appendix's first heading
    becomes the division heading; the running head is left out. ``gap`` is the number of words
    in the two together, which the verbatim check sees as one run of source words that no
    paragraph holds: an appendix heading can be longer than the check's usual limit.

    An appendix stands whole under a notes heading, unless ``operative``: an appendix in which a
    section of the part sets its requirements. Then its text is text, its chapter headings
    divisions and its numbered section headings units (``### Appendix D to Part 1191, 302.
    Floor or Ground Surfaces``), as are the headings of provisions that modify another
    appendix (``### Appendix A to Part 37, 406.8. Modification to 406 of ...``), and its source note and editorial note stand under a notes
    heading. A table of contents at its head (a heading "Table of Contents", then chapter
    headings) is kept as text, up to the heading of a chapter it has already listed."""
    stem, ident, catch = appendix_name(app, part)
    lines = [f"## {ident}. {catch}"]
    if not operative:
        lines.append(notes_heading())
    units = 0
    in_notes = not operative
    toc: set[str] | None = None
    first = True
    for c in app:
        if c.tag in ("EAR", "PRTPAGE", "GPH"):
            continue
        if c.tag == "HD" and first:
            first = False
            continue
        if c.tag not in _HTML or _HTML[c.tag] in ("", None):
            raise LayoutError(f"<{c.tag}> in {ident}, which the CFR reader does not expect")
        if operative:
            if c.tag in ("CITA", "EDNOTE"):
                if not in_notes:
                    lines.append(notes_heading())
                    in_notes = True
                lines.extend(paragraphs(c))
                continue
            if c.tag == "HD":
                text = _text(c)
                cm = APPENDIX_CHAPTER.match(text)
                if text == "Table of Contents" and toc is None and not units:
                    toc = set()
                elif toc is not None and cm and text in toc:
                    toc = None
                elif toc is not None and cm:
                    toc.add(text)
                if toc is None and cm:
                    lines.append(f"## {ident}, {cm.group(1)}: {cm.group(2)}")
                    in_notes = False
                    continue
                um = (APPENDIX_UNIT.match(text) or APPENDIX_MODIFICATION.match(text)) if toc is None else None
                if um:
                    lines.append(f"### {ident}, {um.group(1)}. {um.group(2)}")
                    units += 1
                    in_notes = False
                    continue
            paras = paragraphs(c)
            if paras and in_notes:
                lines.append(text_heading())
                in_notes = False
            lines.extend(paras)
        else:
            lines.extend(paragraphs(c))
    if toc is not None:
        raise LayoutError(f"{ident}: its table of contents never ends")
    ear = _text(app.find("EAR"))
    gap = len(re.findall(r"[^\W_]+", ear + " " + _text(app.find("HD"))))
    return lines, ear, gap, units
