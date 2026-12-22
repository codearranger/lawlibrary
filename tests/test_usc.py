"""The reader of the House's United States Code files (tools/lib/usc.py). No test here touches
the network: the files are small pieces written in the publisher's layout."""

import pytest

from lib import usc
from lib.pull import LayoutError, between, notes_heading, verbatim_check

HEAD = (
    "<html><head><!-- CONVERSION-DATETIME:20260102101112 -->"
    "<!-- SEARCHABLE-LAWS-ENACTED-THROUGH:Public Law 1-2, January 1st, 2026 --></head><body>\n"
)
TAIL = "\n</body></html>"


def field(name, content):
    return f"<!-- field-start:{name} -->\n{content}\n<!-- field-end:{name} -->\n"


def item(path, *fields):
    return f"<!-- documentid:x currentthrough:20260101_1-2 -->\n<!-- expcite:{'!@!'.join(path)} -->\n" + "".join(fields)


def section(number, catch, text, *more):
    return item(
        ["TITLE 99", "CHAPTER 1-COURTS", f"Sec. {number}"],
        field("head", f'<h3 class="section-head">&sect;{number}. {catch}</h3>'),
        field("statute", f'<p class="statutory-body">{text}</p>'),
        *more,
    )


CHAPTER = item(
    ["TITLE 99", "CHAPTER 1-COURTS"],
    field("structuralhead", '<h3 class="chapter-head"><strong>CHAPTER 1&mdash;COURTS</strong></h3>'),
    field("analysis", '<div class="analysis">\n<div><div class="l">Sec.</div><div class="r"></div></div>\n'
                      '<div><div class="l">1.</div><div class="r">Seat.</div></div>\n</div>'),
)
CREDIT = field("sourcecredit", '<p class="source-credit">(June 1, 1948, ch. 1, 62 Stat. 1.)</p>')
REPEALED = item(
    ["TITLE 99", "CHAPTER 1-COURTS", "[Sec. 2"],
    field("repealedhead", '<h3 class="section-head">[&sect;2. Repealed. Pub. L. 1&ndash;1, Jan. 1, 1990]</h3>'),
    field("repealsummary", '<p class="note-body">Section related to clerks.</p>'),
)


def read(*pieces):
    return usc.items(between(HEAD + "".join(pieces) + TAIL, usc.START_MARKER, usc.END_MARKER))


def test_a_chapter_is_read_into_headings_text_and_notes():
    parts = read(CHAPTER, section(1, "Seat", "The court sits in one place.", CREDIT), REPEALED)
    lines, units = usc.document_lines(parts)
    assert lines == [
        "## Chapter 1. COURTS",
        "### Section 1. Seat",
        "The court sits in one place.",
        notes_heading(),
        "(June 1, 1948, ch. 1, 62 Stat. 1.)",
        "### Section 2",
        "[§2. Repealed. Pub. L. 1–1, Jan. 1, 1990]",
        notes_heading(),
        "Section related to clerks.",
    ]
    assert units == 2
    assert verbatim_check(usc.check_text(parts), ["# Title", *lines], min_coverage=0.5)


def test_the_second_of_two_sections_with_one_number_has_its_own_heading():
    lines, units = usc.document_lines(read(section(5, "Panel", "One."), section(5, "Credit", "Two.")))
    assert [line for line in lines if line.startswith("###")] == ["### Section 5. Panel", "### Section 5 (second). Credit"]
    assert units == 2
    with pytest.raises(LayoutError, match="three times"):
        usc.document_lines(read(*[section(5, "Panel", "One.")] * 3))


def test_a_footnote_mark_on_a_heading_is_left_out_and_named():
    parts = read(section(7, "Seat<sup>1</sup>", "Text."))
    assert parts[0].head == "§7. Seat"
    assert usc.left_out(parts) == ["1"]


def test_the_release_is_read_from_the_file():
    text = HEAD + section(1, "Seat", "Text.") + TAIL
    assert usc.release(text) == {
        "through": "Public Law 1-2, January 1st, 2026", "current": "20260101_1-2", "converted": "20260102",
    }
    note = usc.currency_note(usc.release(text), "(As amended to December 1, 2026)")
    assert '"Public Law 1-2, January 1st, 2026"' in note and note.endswith('"(As amended to December 1, 2026)".')
    with pytest.raises(LayoutError, match="different"):
        usc.release(text.replace("</body>", "<!-- currentthrough:20270101_9-9 --></body>"))


@pytest.mark.parametrize(
    "piece, message",
    [
        (item(["T", "Sec. 1"], "<p>Loose.</p>", field("statute", "<p>x</p>")), "text outside the fields"),
        (item(["T", "Sec. 1"], field("head", '<h3 class="section-head">&sect;1. Seat</h3>'),
              field("statute", '<p class="strange">x</p>')), "class 'strange'"),
        (section(1, "Seat", ""), "caption and no text"),
        (item(["T", "Sec. 1"], field("head", '<h3 class="section-head">Seat of court</h3>'),
              field("statute", "")), "unknown shape"),
        (item(["T", "Sec. 1"], field("head", '<h3 class="section-head">&sect;1. Seat</h3>'), CREDIT,
              field("statute", '<p class="statutory-body">x</p>')), "after notes"),
        (item(["T", "CHAPTER 1"], field("structuralhead", '<h3 class="chapter-head">CHAPTER 1&mdash;X</h3>'),
              field("analysis", "<p>A sentence that is no list.</p>")), "text in a table of contents"),
    ],
)
def test_a_layout_that_is_not_known_stops_the_reader(piece, message):
    with pytest.raises(LayoutError, match=message):
        usc.document_lines(read(piece))


def test_a_body_without_items_is_refused():
    with pytest.raises(LayoutError, match="no items"):
        read("<p>The page has moved.</p>")
