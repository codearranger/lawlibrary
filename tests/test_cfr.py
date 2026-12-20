"""The reader of the Code of Federal Regulations XML (tools/lib/cfr.py). No test here touches
the network: the files are small pieces written in GPO's layout."""

import xml.etree.ElementTree as ET

import pytest

from lib.cfr import (
    appendix_lines,
    appendix_name,
    census,
    check_text,
    dedent,
    markup,
    part_lines,
)
from lib.pull import LayoutError, notes_heading, text_heading


def test_dedent_takes_out_the_indentation_and_keeps_the_text_space():
    xml = "<P>\n    (a) \n    <E T=\"03\">Purpose.</E>\n     The purpose\n</P>"
    assert dedent(xml) == '<P>(a) <E T="03">Purpose.</E> The purpose</P>'


def test_dedent_joins_what_an_inline_element_parts():
    assert dedent("§ 35.151(\n        <E T=\"01\">c</E>\n        )") == '§ 35.151(<E T="01">c</E>)'
    assert dedent("coun\n    <PRTPAGE P=\"7\"/>\n    ties") == 'coun<PRTPAGE P="7"/>ties'


def test_dedent_parts_a_fraction_and_a_superscript_from_the_word_before():
    assert dedent("up to 12\n        <FR>1/2</FR>\n         miles") == "up to 12 <FR>1/2</FR> miles"
    assert dedent("See id.\n        <SU>3</SU>\n        <FTREF/>") == "See id. <SU>3</SU><FTREF/>"


def test_check_text_ends_a_word_at_a_block_and_drops_graphics():
    piece = '<P>coun<PRTPAGE P="7"/>ties</P><P>next</P><GPH><GID>ER15SE10.000</GID></GPH>'
    assert check_text(piece) == "counties next"


PART = dedent("""<PART>
    <EAR>Pt. 99</EAR>
    <HD SOURCE="HED">PART 99—EXAMPLE RULES</HD>
    <CONTENTS>
        <SECHD>Sec.</SECHD>
        <SECTNO>99.1</SECTNO>
        <SUBJECT>Purpose.</SUBJECT>
    </CONTENTS>
    <AUTH>
        <HD SOURCE="HED">Authority:</HD>
        <P>5 U.S.C. 301.</P>
    </AUTH>
    <SUBPART>
        <HD SOURCE="HED">Subpart A—General</HD>
        <SECTION>
            <SECTNO>§ 99.1</SECTNO>
            <SUBJECT>Purpose.</SUBJECT>
            <P>(a) First.</P>
            <CITA>[1 FR 2, Jan. 3, 2000]</CITA>
            <P>(b) After the note.</P>
        </SECTION>
        <SECTION>
            <SECTNO>§§ 99.2-99.9</SECTNO>
            <RESERVED>[Reserved]</RESERVED>
        </SECTION>
        <APPENDIX>
            <EAR>Pt. 99, App. A</EAR>
            <HD SOURCE="HED">Appendix A to Part 99—Guidance</HD>
            <P>Some guidance.</P>
        </APPENDIX>
    </SUBPART>
</PART>""")


def test_part_lines():
    lines, units = part_lines(ET.fromstring(PART), 99)
    assert units == 2
    assert lines == [
        "## Part 99. EXAMPLE RULES",
        notes_heading(),
        "Authority:",
        "5 U.S.C. 301.",
        "## Part 99, Subpart A. General",
        "### 99 CFR 99.1. Purpose.",
        "(a) First.",
        notes_heading(),
        "[1 FR 2, Jan. 3, 2000]",
        text_heading(),
        "(b) After the note.",
        "### 99 CFR 99.2-99.9",
        "[Reserved]",
    ]


def test_part_lines_refuses_a_section_out_of_order():
    xml = PART.replace("§§ 99.2-99.9", "§ 99.1")
    with pytest.raises(LayoutError, match="does not come after"):
        part_lines(ET.fromstring(xml), 99)


def test_a_reserved_range_may_begin_at_the_section_before_it():
    xml = PART.replace("§§ 99.2-99.9", "§§ 99.1-99.9")
    _, units = part_lines(ET.fromstring(xml), 99)
    assert units == 2


def test_an_unknown_element_stops_the_reader():
    xml = PART.replace("<P>(a) First.</P>", "<P>(a) <XYZ>First.</XYZ></P>")
    with pytest.raises(LayoutError, match="XYZ"):
        census(ET.fromstring(xml))
    with pytest.raises(LayoutError, match="XYZ"):
        part_lines(ET.fromstring(xml), 99)


def test_census_leaves_out_the_table_of_contents():
    counts = census(ET.fromstring(PART))
    assert "SECHD" not in counts and counts["CONTENTS"] == 1
    assert set(markup(counts)) == {"CITA", "EAR"}


def test_appendix():
    app = ET.fromstring(PART).find(".//APPENDIX")
    assert appendix_name(app, "99") == ("part-99-appendix-a", "Appendix A to Part 99", "Guidance")
    lines, ear, gap = appendix_lines(app, "99")
    assert lines == ["## Appendix A to Part 99. Guidance", notes_heading(), "Some guidance."]
    assert ear == "Pt. 99, App. A"
    assert gap == 10


def test_an_appendix_without_a_letter_and_a_heading_of_another_shape():
    app = ET.fromstring(dedent("""<APPENDIX>
    <EAR>Pt. 99, App.</EAR>
    <HD SOURCE="HED">Appendix to Partt 99—Guidance</HD>
</APPENDIX>"""))
    assert appendix_name(app, "99") == ("part-99-appendix", "Appendix to Part 99", "Appendix to Partt 99—Guidance")
    with pytest.raises(LayoutError, match="running head"):
        appendix_name(app, "98")
