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
    paragraphs,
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


def test_check_text_drops_a_soft_hyphen_as_the_extractor_does():
    assert check_text("<P>(See \u00adFig. 1.)</P>") == "(See Fig. 1.)"
    assert paragraphs(ET.fromstring("<P>(See \u00adFig. 1.)</P>")) == ["(See Fig. 1.)"]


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
    lines, ear, gap, units = appendix_lines(app, "99")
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


def test_part_lines_reads_only_the_subparts_asked_for():
    assert "</SUBPART></PART>" in PART
    xml = PART.replace("</SUBPART></PART>", "</SUBPART>\n<SUBPART>\n<HD SOURCE=\"HED\">Subpart B—Other</HD>\n<SECTION>\n<SECTNO>§ 99.20</SECTNO>\n<SUBJECT>Other.</SUBJECT>\n<P>Text.</P>\n</SECTION>\n</SUBPART>\n</PART>")
    lines, units = part_lines(ET.fromstring(dedent(xml)), 99, {"B"})
    assert lines == ["## Part 99. EXAMPLE RULES", "## Part 99, Subpart B. Other", "### 99 CFR 99.20. Other.", "Text."]
    assert units == 1
    with pytest.raises(LayoutError, match="asked for"):
        part_lines(ET.fromstring(dedent(xml)), 99, {"C"})


def test_the_names_of_other_appendices():
    def app(ear, hd):
        return ET.fromstring(f"<APPENDIX><EAR>{ear}</EAR><HD SOURCE=\"HED\">{hd}</HD></APPENDIX>")

    assert appendix_name(app("Pt. 37, Subpt. H, App. A", "Appendix A to Subpart H of Part 37—Service Request Form"), "37") == (
        "part-37-subpart-h-appendix-a", "Appendix A to Subpart H of Part 37", "Service Request Form")
    assert appendix_name(app("Pt. 38, Figures", "Figures to Part 38"), "38") == ("part-38-figures", "Figures to Part 38", "Figures to Part 38")
    assert appendix_name(app("Pt. 1192, Figs.", "Figures to Part 1192"), "1192")[0] == "part-1192-figures"
    reserved = ET.fromstring("<APPENDIX><RESERVED>Appendix E to Part 1191 [Reserved]</RESERVED></APPENDIX>")
    assert appendix_name(reserved, "1191") == ("part-1191-appendix-e", "Appendix E to Part 1191", "[Reserved]")


OPERATIVE = dedent("""<APPENDIX>
    <EAR>Pt. 99, App. B</EAR>
    <HD SOURCE="HED">Appendix B to Part 99—Guidelines</HD>
    <HD SOURCE="HD1">Table of Contents</HD>
    <HD SOURCE="HD1">Chapter 1: Application</HD>
    <FP>T101 Purpose</FP>
    <HD SOURCE="HD1">Chapter 1: Application</HD>
    <HD SOURCE="HD1">T101 Purpose</HD>
    <P>T101.1 General. Text.</P>
    <HD SOURCE="HD1">Figure T101 A drawing</HD>
    <GPH><GID>X.000</GID></GPH>
    <EDNOTE><HD SOURCE="HED">Editorial Note:</HD><P>A note.</P></EDNOTE>
    <CITA>[1 FR 2, Jan. 3, 2000]</CITA>
</APPENDIX>""")


def test_an_operative_appendix_has_divisions_and_units():
    lines, ear, gap, units = appendix_lines(ET.fromstring(OPERATIVE), "99", operative=True)
    assert lines == [
        "## Appendix B to Part 99. Guidelines",
        "Table of Contents",
        "Chapter 1: Application",
        "T101 Purpose",
        "## Appendix B to Part 99, Chapter 1: Application",
        "### Appendix B to Part 99, T101. Purpose",
        "T101.1 General. Text.",
        "Figure T101 A drawing",
        notes_heading(),
        "Editorial Note:",
        "A note.",
        "[1 FR 2, Jan. 3, 2000]",
    ]
    assert units == 1 and ear == "Pt. 99, App. B"


def test_an_appendix_is_notes_unless_operative():
    lines, _, _, units = appendix_lines(ET.fromstring(OPERATIVE), "99")
    assert lines[:2] == ["## Appendix B to Part 99. Guidelines", notes_heading()]
    assert units == 0 and not any(line.startswith("### ") for line in lines)


def test_a_reserved_subpart_without_a_heading():
    xml = PART.replace(
        "</PART>",
        "<SUBPART><RESERVED>Subpart B\u2014Vessels [Reserved]</RESERVED></SUBPART></PART>",
    )
    lines, units = part_lines(ET.fromstring(xml), 99)
    assert lines[-1] == "## Part 99, Subpart B. Vessels [Reserved]"
    assert units == 2
    bare = xml.replace("Subpart B\u2014Vessels [Reserved]", "Subpart B [Reserved]")
    assert part_lines(ET.fromstring(bare), 99)[0][-1] == "## Part 99, Subpart B. [Reserved]"
    bad = xml.replace("Vessels [Reserved]", "Vessels")
    with pytest.raises(LayoutError, match="without a heading"):
        part_lines(ET.fromstring(bad), 99)


def test_an_operative_appendix_that_modifies_another():
    xml = (
        "<APPENDIX><EAR>Pt. 99, App. A</EAR><HD>Appendix A to Part 99\u2014Modifications</HD>"
        "<P>Intro.</P>"
        "<HD>206.3 Location\u2014Modification to 206.3 of Appendix B to 36 CFR Part 1191</HD><P>One.</P>"
        "<HD>406.8\u2014Modification to 406 of Appendix D to 36 CFR Part 1191</HD><P>Two.</P>"
        "<HD>408.1 General, Limited-use elevators shall comply with 408.</HD>"
        "</APPENDIX>"
    )
    lines, _, _, units = appendix_lines(ET.fromstring(xml), "99", operative=True)
    assert lines == [
        "## Appendix A to Part 99. Modifications",
        "Intro.",
        "### Appendix A to Part 99, 206.3. Location\u2014Modification to 206.3 of Appendix B to 36 CFR Part 1191",
        "One.",
        "### Appendix A to Part 99, 406.8. Modification to 406 of Appendix D to 36 CFR Part 1191",
        "Two.",
        "408.1 General, Limited-use elevators shall comply with 408.",
    ]
    assert units == 2


def test_a_table_note_follows_the_rows():
    xml = "<GPOTABLE><ROW><ENT>4 receivers.<SU>1</SU></ENT></ROW><TNOTE><SU>1</SU> Or fraction thereof.</TNOTE></GPOTABLE>"
    assert paragraphs(ET.fromstring(dedent(xml))) == ["4 receivers.1", "1 Or fraction thereof."]


def test_an_effective_date_note_stands_under_notes():
    xml = PART.replace(
        "<P>(b) After the note.</P>",
        "<P>(b) After the note.</P><EFFDNOTP><HD>Effective Date Note:</HD><P>At 2 FR 3, delayed.</P></EFFDNOTP>",
    )
    lines, _ = part_lines(ET.fromstring(xml), 99)
    at = lines.index("(b) After the note.")
    assert lines[at + 1 : at + 4] == [notes_heading(), "Effective Date Note:", "At 2 FR 3, delayed."]


def test_a_subject_group_is_a_division_of_its_subpart():
    xml = PART.replace(
        "</SUBPART>",
        "<SUBJGRP><HD>Charges</HD><SECTION><SECTNO>§ 99.10</SECTNO><SUBJECT>Filing.</SUBJECT>"
        "<P>Text.</P><SECAUTH>(42 U.S.C. 1)</SECAUTH></SECTION></SUBJGRP></SUBPART>",
    )
    lines, units = part_lines(ET.fromstring(xml), 99)
    at = lines.index("## Part 99, Subpart A, Charges")
    assert lines[at + 1 :] == ["### 99 CFR 99.10. Filing.", "Text.", notes_heading(), "(42 U.S.C. 1)"]
    assert units == 3
    bad = xml.replace("</SUBJGRP></SUBPART>", "</SUBJGRP><SECTION><SECTNO>§ 99.11</SECTNO><P>X.</P></SECTION></SUBPART>")
    with pytest.raises(LayoutError, match="after the subject groups"):
        part_lines(ET.fromstring(bad), 99)
