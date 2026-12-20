"""The PDF reader and its rails: two readings that must agree, marks that are drawings, page
furniture, and what is refused outright. Every file here is made by ``conftest.make_pdf``."""

import hashlib
import io
from pathlib import Path

import pytest
from conftest import make_pdf

from tools.lib import pdf, pull
from tools.lib.pull import LayoutError, Source

ROOT = Path(__file__).resolve().parents[1]

RULE = [
    ("text", 100, 700, "RULE 1. SCOPE", {"face": "F2"}),
    ("text", 90, 680, "(a) Filing. A motion (and its copies) shall be filed"),
    ("text", 72, 666, "with the clerk within ten days."),
    ("text", 90, 652, "(b) Service. Copies are served on every party."),
]


def source(data: bytes, url: str = "https://law.example.gov/rule.pdf") -> Source:
    return Source(url=url, text="", data=data)


# ----------------------------------------------------------------------------- reading


def test_a_page_is_read_as_lines_with_what_a_puller_tells_paragraphs_apart_by():
    read = pdf.read_pdf(make_pdf(RULE, [("text", 72, 700, "Second page.", {"size": 9, "face": "F3"})]))
    assert (read.pages, read.disagreements, read.empty_pages) == (2, [], [])
    assert [line.text for line in read.lines] == [
        "RULE 1. SCOPE",
        "(a) Filing. A motion (and its copies) shall be filed",
        "with the clerk within ten days.",
        "(b) Service. Copies are served on every party.",
        "Second page.",
    ]
    head, first, second, third, last = read.lines
    assert (head.page, head.indent, head.bold, head.size, head.gap) == (1, 100.0, True, 11.0, None)
    assert (first.indent, first.bold, first.gap) == (90.0, False, 9.0)
    assert (second.indent, second.gap) == (72.0, 3.0)  # 14 points from line to line, less the 11 of the type
    assert (last.page, last.size, last.italic, last.gap) == (2, 9.0, True, None)
    assert read.census == {"italic": 10}
    assert read.text == (
        "RULE 1. SCOPE (a) Filing. A motion (and its copies) shall be filed with the clerk within ten days. "
        "(b) Service. Copies are served on every party.\n\nSecond page."
    )
    # The second reading comes from another library. It is what a document is compared with.
    assert pdf._dense(read.check_text) == pdf._dense(read.text)


def test_pieces_on_one_line_are_one_line_and_a_ligature_is_its_letters():
    # A tab leaves the number and the words of a paragraph as two pieces of text.
    read = pdf.read_pdf(make_pdf([("text", 90, 700, "(1)"), ("text", 126, 700, "Words after a tab."), ("text", 72, 686, "The next line.")]))
    assert [(line.text, line.indent) for line in read.lines] == [("(1) Words after a tab.", 90.0), ("The next line.", 72.0)]
    assert pdf.normal("o\ufb03ce \ufb01led\u00a0here\u00ad \u200bnow") == "office filed here now"


def test_a_rule_through_text_is_struck_text_and_a_rule_under_it_is_underlined():
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "probate, and receiverships and"),
        ("rule", 72, 703.5, 113),  # through "probate,"
        ("rule", 115, 698.5, 133),  # under "and"
        ("text", 72, 686, "unlawful detainer matters"),
        ("rule", 72, 689.5, 156),  # through "unlawful detainer"
        ("rule", 72, 600, 540),  # a separator that touches no text
    ]))
    first, second = read.lines
    assert first.text == "~~probate,~~ and receiverships and"
    assert (first.struck, first.underlined) == (8, 3)
    assert second.text == "~~unlawful detainer~~ matters"
    assert first.plain == "probate, and receiverships and"
    assert read.census == {"struck": 24, "underlined": 3, "rule": 1}
    assert read.disagreements == []  # the second reading holds the same words: a rule is not text


def test_a_rule_that_cannot_be_seen_is_no_mark():
    """A file made from a table draws the borders of its cells, and often in white. A white
    rule under a line of text underlines nothing that a reader of the page sees."""
    white, red = {"colour": (1, 1, 1)}, {"colour": (1, 0, 0)}
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "probate, and receiverships and"),
        ("rule", 72, 698.5, 225, white),  # under the whole line
        ("rule", 72, 703.5, 113, white),  # through "probate,"
        ("rule", 72, 600, 540, white),  # touches no text
        ("text", 72, 686, "unlawful detainer matters"),
        ("rule", 72, 684.5, 113, red),  # under "unlawful"
    ]))
    first, second = read.lines
    assert (first.text, first.struck, first.underlined) == ("probate, and receiverships and", 0, 0)
    assert second.underlined == 8
    assert read.census == {"underlined": 8}


def test_a_line_says_how_much_of_it_is_italic_raised_and_coloured():
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "See"),
        ("text", 93, 700, "State v. Roe,", {"face": "F3"}),
        ("text", 158, 704, "1", {"size": 7}),
        ("text", 166, 700, "a red word.", {"colour": (1, 0, 0)}),
        ("text", 72, 686, "A plain line."),
    ]))
    first, second = read.lines
    assert first.text == "See State v. Roe, 1 a red word."
    # Counts, so that a reader can see which words a mark lies on. The line as a whole is not italic.
    assert (first.slanted, first.raised, first.coloured, first.italic) == (9, 1, 9, False)
    assert (second.slanted, second.raised, second.coloured) == (0, 0, 0)
    assert read.census == {"coloured": 9, "italic": 9, "raised": 1}


def test_a_strike_can_end_inside_a_word():
    # The source strikes the s of "receiverships" and the word after it.
    read = pdf.read_pdf(make_pdf([("text", 72, 700, "receiverships and matters"), ("rule", 132.5, 703.5, 160)]))
    assert read.lines[0].text == "receivership~~s and~~ matters"


def test_colour_pictures_links_notes_and_form_fields_are_counted():
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "Added words.", {"colour": (1, 0, 0)}),
        ("text", 72, 686, "Pasted from a web page.", {"colour": (0.137, 0.133, 0.122)}),  # a tone near black
        ("image", 500, 740, 40, 20),
        ("link", 72, 686, 200, 698, "https://www.example.gov/"),
        ("note", 300, 700, 320, 720, "A reviewer's remark"),
    ], form=True))
    assert read.census == {"coloured": 11, "image": 1, "link": 1, "note": 1, "form": 1}
    assert [line.coloured for line in read.lines] == [11, 0]


def test_the_words_under_a_link_carry_its_address():
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "Set the hearing on the scheduling page, then file."),
        ("link", 182, 697, 267, 710, "https://www.example.gov/hearings (civil)"),
        ("image", 500, 740, 40, 20),
        ("link", 500, 740, 540, 760, "https://www.example.gov/"),  # on the picture: no words under it
    ]))
    assert read.census == {"image": 1, "link": 2}
    line = read.lines[0]
    assert line.text == "Set the hearing on the [scheduling page,](https://www.example.gov/hearings%20%28civil%29) then file."
    assert line.plain == "Set the hearing on the scheduling page, then file."
    assert read.text == line.plain  # a quote is words: the text for quotes carries no address
    assert [(link.page, link.words, link.target) for link in read.links] == [
        (1, "scheduling page,", "https://www.example.gov/hearings (civil)"),
        (1, "", "https://www.example.gov/"),
    ]


def test_a_struck_run_inside_a_link_is_marked_inside_it():
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "See the old form and the new one."),
        ("rule", 95, 703.5, 152),
        ("link", 94, 697, 241, 710, "https://www.example.gov/forms"),
    ]))
    assert read.lines[0].text == "See [~~the old form~~ and the new one.](https://www.example.gov/forms)"
    assert read.text == "See ~~the old form~~ and the new one."  # the strike stays: a quote may not rest on it


def test_a_small_raised_glyph_is_counted():
    read = pdf.read_pdf(make_pdf([("text", 72, 700, "the court"), ("text", 117, 704, "1", {"size": 7}), ("text", 124, 700, "may order")]))
    assert read.lines[0].text == "the court 1 may order" and read.census == {"raised": 1}


# ----------------------------------------------------------------------------- what is refused


SYMBOLS = [
    ("text", 72, 700, "prescribed by 28 U.S.C."),
    ("text", 200, 700, "'", {"face": "F4"}),  # the page shows a section sign here
    ("text", 214, 700, "636(a) and the judge"),
    ("text", 330, 700, "=", {"face": "F4"}),  # and an apostrophe here
    ("text", 344, 700, "s order."),
    ("text", 72, 686, "Notice", {"face": "F2"}),
    ("text", 112, 686, ".", {"face": "F3"}),  # a full stop in the italic form of the face the words are in
    ("text", 72, 672, "five days"),
    ("text", 122, 672, "=", {"face": "F5"}),  # a face the file sets nothing else in
]


def test_glyphs_in_a_face_of_symbols_are_counted_with_what_the_file_calls_them():
    """A file made in WordPerfect sets its section signs in a face of symbols and calls each
    one an apostrophe. Both libraries read the apostrophe, so the two readings agree: only
    the count says that someone must look at the page."""
    read = pdf.read_pdf(make_pdf(SYMBOLS))
    assert read.disagreements == []
    assert read.lines[0].text == "prescribed by 28 U.S.C. ' 636(a) and the judge = s order."
    assert read.census == {"symbol": 3}
    assert read.symbols == {"Courier": {"=": 1}, "WPTypographicSymbols": {"'": 1, "=": 1}}
    assert [line.symbol for line in read.lines] == [2, 0, 1]
    assert pdf.given(read.symbols["WPTypographicSymbols"]) == "' (U+0027) x1, = (U+003D) x1"


def test_which_faces_hold_symbols():
    import collections

    seen = {
        "TimesNewRomanPSMT": collections.Counter("the words of a rule"),
        "TimesNewRomanPS-BoldMT": collections.Counter("."),  # the bold form of the face the words are in
        "Arial-BoldItalicMT": collections.Counter("."),  # no face of that family holds words here
        "SymbolMT": collections.Counter("abcdefgh"),  # its name says what it is, whatever the file takes from it
        "ZapfDingbats": collections.Counter("x"),
        "SpecV01": collections.Counter('"!'),
        "BGsddV01": collections.Counter("\u00c6"),  # one letter is not words
        "Calibri": collections.Counter("CONTENTS"),
    }
    assert pdf.symbol_faces(seen) == {"Arial-BoldItalicMT", "SymbolMT", "ZapfDingbats", "SpecV01", "BGsddV01"}
    assert pdf.face_name("HLIOYP+WPTypographicSymbols") == "WPTypographicSymbols"
    assert pdf.face_name(None) == "(no name)"


def test_a_puller_says_what_the_page_shows_for_each_face_of_symbols(capsys):
    with pytest.raises(LayoutError, match=r"symbol x3 \(glyphs in a face of symbols"):
        pull.pdf_text(source(make_pdf(SYMBOLS)), {})
    text = pull.pdf_text(source(make_pdf(SYMBOLS)), {"symbol": "Two signs, which the page shows as the file gives them."})
    assert text.markup == {"symbol": "Two signs, which the page shows as the file gives them."}
    out = capsys.readouterr().out
    assert "face of symbols WPTypographicSymbols in https://law.example.gov/rule.pdf: the file gives ' (U+0027) x1, = (U+003D) x1. Each must be what the page shows" in out
    assert "face of symbols Courier in https://law.example.gov/rule.pdf: the file gives = (U+003D) x1" in out


NO_CHARACTER = [
    ("text", 72, 700, "see the form [5]"),
    ("text", 148.5, 700, "\x01", {"face": "F6"}),  # a glyph the file draws and gives no character for
    ("text", 72, 680, "A second line."),
]


def test_a_glyph_the_file_gives_no_character_for_is_counted_and_written_as_not_known():
    """A pamphlet set wholly in faces that the file draws itself gave no character for any of
    its 88,406 glyphs. The first library writes ``(cid:4)`` for such a glyph. After a bracket
    that read as one of this module's own link marks, and the reading stopped with an error."""
    read = pdf.read_pdf(make_pdf(NO_CHARACTER))
    assert [(line.text, line.nameless) for line in read.lines] == [("see the form [5]" + pdf.NAMELESS, 1), ("A second line.", 0)]
    assert read.nameless == 1
    assert read.census == {} and read.symbols == {}  # there is no character to hold against the page
    # The second library gives the name of the glyph, so the page is one the two read differently.
    assert len(read.disagreements) == 1 and "/g1" in read.disagreements[0]
    with pytest.raises(LayoutError, match=r"rule\.pdf: the file draws 1 glyph\(s\) and gives no character for them, on 1 of 1 page\(s\) \(the first is page 1\)"):
        pull.pdf_text(source(make_pdf(NO_CHARACTER)), {})


def test_a_file_that_is_unreadable_twice_over_says_both():
    with pytest.raises(pdf.PdfError, match=r"page 2 is a picture of a page \(a scan\)\..*On the pages before it the file draws 1 glyph\(s\) and gives no character"):
        pdf.read_pdf(make_pdf(NO_CHARACTER, [("image", 0, 0, 612, 792)]))


def test_brackets_a_page_prints_are_not_read_as_a_link():
    """The marks are never read back out of the text. A page that prints ``[(b)](1)`` used to
    have the second link of the page written into it."""
    marks = [
        ("text", 72, 700, "Subsection [(b)](1) is renumbered."),
        ("text", 72, 680, "See the first page and the second page."),
        ("link", 105, 677, 150, 690, "https://www.example.gov/one"),
        ("link", 195, 677, 255, 690, "https://www.example.gov/two"),
    ]
    read = pdf.read_pdf(make_pdf(marks))
    assert read.lines[0].text == "Subsection [(b)](1) is renumbered."
    assert [link.target for link in read.links] == ["https://www.example.gov/one", "https://www.example.gov/two"]
    assert all(link.words for link in read.links)
    assert pdf.reads_as_a_mark(read.lines[0].words) and not pdf.reads_as_a_mark(read.lines[1].words)
    assert pdf.reads_as_a_mark("a line of ~~~~~~ to sign on") and not pdf.reads_as_a_mark("[Reserved] (see Rule 2)")
    # A puller could not tell such a line from one with a link, so the rail stops.
    with pytest.raises(LayoutError, match=r"page 1: the line 'Subsection \[\(b\)\]\(1\) is renumbered\.' prints the characters .* could not be told from a mark"):
        pull.pdf_text(source(make_pdf(marks)), {"link": "Kept as links."})


def second_library_reads(monkeypatch, was: str, now: str) -> None:
    """Make the second library read ``was`` as ``now``, in every page it reads from here on."""
    import pypdf

    real = pypdf.PageObject.extract_text
    monkeypatch.setattr(pypdf.PageObject, "extract_text", lambda self, *a, **k: real(self, *a, **k).replace(was, now))


def test_words_the_two_libraries_split_differently_are_reported_and_stop_a_puller(monkeypatch):
    """A PDF does not say where a word ends, and each library works it out in its own way. An
    older release of the second library read ``ve rify`` where three courts' pages show
    ``verify``. Which library is wrong cannot be told from the file, so the reader stops."""
    data = make_pdf([("text", 72, 700, "the affiant is authorized so to verify the oath."), ("text", 72, 680, "A second line of plain text.")])
    assert pdf.read_pdf(data).split_words == []
    second_library_reads(monkeypatch, "verify", "ve rify")
    read = pdf.read_pdf(data)
    assert read.lines[0].text == "the affiant is authorized so to verify the oath."
    assert read.check_pages[0].startswith("the affiant is authorized so to ve rify the oath.")
    assert read.disagreements == []  # the characters are the same
    assert read.split_words == ["page 1: one library reads 'verify', the other 've rify'"]
    with pytest.raises(LayoutError, match=r"rule\.pdf: the two libraries read the same characters and split 1 word\(s\) differently\. page 1: one library reads 'verify', the other 've rify'\."):
        pull.pdf_text(source(data), {})


def test_the_reader_runs_only_with_the_releases_it_is_checked_with(monkeypatch, capsys):
    """What a reading finds depends on the release of each library. A machine with an older
    release of the second one found 34 split words in a file where the release that
    requirements.txt names finds none, and a morning's findings were built on it. So the
    reader and requirements.txt name the same releases, and the reader stops on any other."""
    from importlib import metadata

    named = dict(line.split("==") for line in (ROOT / "requirements.txt").read_text(encoding="utf-8").split() if "==" in line)
    assert {name: named.get(name) for name in pdf.LIBRARIES} == pdf.LIBRARIES
    assert {name: metadata.version(name) for name in pdf.LIBRARIES} == pdf.LIBRARIES, "run pip install -r requirements.txt"

    real = metadata.version
    monkeypatch.setattr(metadata, "version", lambda name: "6.17.0" if name == "pypdf" else real(name))
    with pytest.raises(pdf.ReaderError, match=r"this machine has pypdf 6\.17\.0, and the PDF reader is checked with pypdf 7\.4\.2\. .* run pip install -r requirements\.txt"):
        pdf.read_pdf(make_pdf(RULE))
    # A puller says so in one line and writes nothing.
    assert pull.run(lambda: pull.pdf_text(source(make_pdf(RULE)), {}) and 0) == 1
    assert "REFUSING TO WRITE: this machine has pypdf 6.17.0" in capsys.readouterr().err

    def gone(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", gone)
    with pytest.raises(pdf.ReaderError, match=r"this machine has no pdfminer\.six, and the PDF reader is checked with pdfminer\.six 20260107"):
        pdf.read_pdf(make_pdf(RULE))


def test_which_words_two_readings_split_differently():
    split = pdf.split_differently
    assert split("so to verify. If the judicial officer finds", "so to ve rify. If the judicial o fficer finds") == [("verify", "ve rify"), ("officer", "o fficer")]
    assert split("Rule 4 applies", "Rule4 applies") == [("Rule 4", "Rule4")]  # one word of two counts as well
    assert split("pre trial order", "pretrial or der") == [("pre trial", "pretrial"), ("order", "or der")]
    assert split("in rem, which", "in rem , which") == []  # a space next to a punctuation mark changes no word
    assert split("that party\u2019s claim", "that party \u2019s claim") == []
    assert split("one two three", "one\ntwo \n three") == []  # a line end is a space
    with pytest.raises(ValueError, match="do not hold the same characters"):
        split("one two", "one too")


def test_a_file_cut_short_is_refused():
    whole = make_pdf(RULE)
    for cut in (0.9, 0.5, 0.1):
        with pytest.raises(pdf.PdfError, match="does not end the way a PDF ends"):
            pdf.read_pdf(whole[: int(len(whole) * cut)])
    with pytest.raises(pdf.PdfError, match="does not begin the way a PDF does"):
        pdf.read_pdf(b"<html><body>Not found</body></html>")


def test_an_encrypted_file_is_refused():
    import pypdf

    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(io.BytesIO(make_pdf(RULE))))
    writer.encrypt("", owner_password="owner", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    with pytest.raises(pdf.PdfError, match="encrypted"):
        pdf.read_pdf(out.getvalue())


def test_a_picture_of_a_page_is_refused():
    with pytest.raises(pdf.PdfError, match=r"page 2 is a picture of a page \(a scan\)"):
        pdf.read_pdf(make_pdf(RULE, [("image", 0, 0, 612, 792), ("text", 72, 700, "Text that character recognition made.")]))
    # A page with no text at all is named, and it is not an error.
    assert pdf.read_pdf(make_pdf(RULE, [])).empty_pages == [2]


def test_readings_that_differ_are_reported(monkeypatch):
    import pypdf

    monkeypatch.setattr(pypdf.PageObject, "extract_text", lambda self, *a, **k: "RULE 1. SCOPE (a) Filing. A motion shall be filed")
    read = pdf.read_pdf(make_pdf(RULE))
    assert len(read.disagreements) == 1 and read.disagreements[0].startswith("page 1: the two readings differ after ")
    monkeypatch.setattr(pypdf.PageObject, "extract_text", lambda self, *a, **k: "Second line. First line.")
    read = pdf.read_pdf(make_pdf([("text", 72, 700, "First line."), ("text", 72, 686, "Second line.")]))
    assert read.disagreements == ["page 1: the two readings hold the same words in a different order (columns, or a table)"]


# ----------------------------------------------------------------------------- page furniture

PAGED = (
    [("text", 250, 760, "Local Rules of the Court"), *RULE, ("text", 290, 40, "Page 1 of 2")],
    [("text", 250, 760, "Local Rules of the Court"), ("text", 72, 700, "(c) Time. The time runs from service."), ("text", 290, 40, "Page 2 of 2")],
)


def test_furniture_is_taken_out_of_both_readings():
    read = pdf.read_pdf(make_pdf(*PAGED))
    lines, check_pages, report = pdf.without_furniture(read, [r"Local Rules of the Court", r"Page \d+ of \d+"])
    assert [line.text for line in lines] == [
        "RULE 1. SCOPE",
        "(a) Filing. A motion (and its copies) shall be filed",
        "with the clerk within ten days.",
        "(b) Service. Copies are served on every party.",
        "(c) Time. The time runs from service.",
    ]
    assert lines[0].gap is None and lines[4].gap is None  # the line above each of them is gone
    assert "Page" not in " ".join(check_pages) and "Local Rules" not in " ".join(check_pages)
    assert pdf._dense(" ".join(check_pages)) == pdf._dense(" ".join(line.text for line in lines))
    assert report == [
        "2 line(s) matching 'Local Rules of the Court': 'Local Rules of the Court'",
        "2 line(s) matching 'Page \\\\d+ of \\\\d+': 'Page 1 of 2', 'Page 2 of 2'",
    ]


def test_a_furniture_pattern_must_match_at_the_edge_of_a_page_and_nowhere_else():
    read = pdf.read_pdf(make_pdf(*PAGED))
    with pytest.raises(pdf.PdfError, match="matches no line at the top or bottom of a page"):
        pdf.without_furniture(read, [r"Local Rules of the Court", r"Seite \d+"])
    with pytest.raises(pdf.PdfError, match="has text between it and both edges of the page. Tighten the pattern"):
        pdf.without_furniture(read, [r"Local Rules of the Court", r"Page \d+ of \d+", r"\(a\) Filing.*"])
    with pytest.raises(pdf.PdfError, match="matches no line"):  # a pattern must match the whole line
        pdf.without_furniture(read, [r"Local Rules"])


# ----------------------------------------------------------------------------- paragraphs


def test_the_puller_says_which_lines_start_a_paragraph():
    read = pdf.read_pdf(make_pdf(RULE))
    groups = pdf.paragraphs(read.lines, lambda previous, line: line.indent > 72.0)
    assert [pdf.join(group) for group in groups] == [
        "RULE 1. SCOPE",
        "(a) Filing. A motion (and its copies) shall be filed with the clerk within ten days.",
        "(b) Service. Copies are served on every party.",
    ]


def test_room_left_at_the_end_of_a_line_tells_a_paragraph_end_from_a_wrapped_line():
    read = pdf.read_pdf(make_pdf([
        ("text", 72, 700, "A motion shall be filed with the clerk of the court within ten days of"),
        ("text", 72, 686, "service."),
        ("text", 72, 672, "(B) Agreed orders are presented to the clerk."),  # starts at the margin, like the lines above
    ]))
    wrapped, last, unindented = read.lines
    right = max(line.right for line in read.lines)
    assert (wrapped.first, last.first, unindented.first) == (7.3, 37.9, 14.7)  # "A", "service.", "(B)"
    assert not pdf.room_left(wrapped, last, right)  # "service." would not have fitted: the line was wrapped
    assert pdf.room_left(last, unindented, right)  # "(B)" would have: the break was made on purpose
    groups = pdf.paragraphs(read.lines, lambda previous, line: pdf.room_left(previous, line, right))
    assert [len(group) for group in groups] == [2, 1]


def test_joining_keeps_a_hyphen_and_makes_one_run_of_a_strike_that_goes_over_a_line_end():
    def line(text):
        return pdf.Line(page=1, text=text, indent=72.0, right=500.0, top=0.0, size=11.0, gap=None, bold=False, italic=False)

    assert pdf.join([line("the fact-"), line("finding hearing")]) == "the fact-finding hearing"
    assert pdf.join([line("under RCW 26-"), line("28 and")]) == "under RCW 26- 28 and"  # only a small letter joins on
    assert pdf.join([line("receivership~~s and~~"), line("~~unlawful detainer~~ matters")]) == "receivership~~s and unlawful detainer~~ matters"
    assert pdf.join([line("~~a struck fact-~~"), line("~~finding~~ hearing")]) == "~~a struck fact-finding~~ hearing"


def test_joining_makes_one_link_of_a_link_that_goes_over_a_line_end():
    def line(text):
        return pdf.Line(page=1, text=text, indent=72.0, right=500.0, top=0.0, size=11.0, gap=None, bold=False, italic=False)

    address = "https://www.example.gov/court-forms"
    assert pdf.join([line(f"online at [https://www.example.gov/court-]({address})"), line(f"[forms]({address}) and on paper")]) == (
        f"online at [https://www.example.gov/court-forms]({address}) and on paper")
    assert pdf.join([line(f"see the [scheduling]({address})"), line(f"[page]({address}) [and this](https://www.example.gov/other)")]) == (
        f"see the [scheduling page]({address}) [and this](https://www.example.gov/other)")
    assert line("a [linked [sic] word](https://www.example.gov/a) and ~~struck~~").plain == "a linked [sic] word and struck"


# ----------------------------------------------------------------------------- the rail a puller uses


def test_a_puller_must_account_for_every_kind_of_mark(capsys):
    data = make_pdf([("text", 72, 700, "kept and gone"), ("rule", 117, 703.5, 142), ("text", 72, 686, "Red.", {"colour": (1, 0, 0)})])
    with pytest.raises(LayoutError, match=r"rule\.pdf: the file uses marks this puller does not account for: coloured x4 \(.*\); struck x4 \(glyphs with a rule drawn through them"):
        pull.pdf_text(source(data), {})
    handled = {"struck": "Text the order deletes. Kept, marked as struck.", "coloured": "Changes are printed in red. Kept as plain text.", "image": "Not used."}
    text = pull.pdf_text(source(data), handled)
    assert [line.text for line in text.lines] == ["kept and ~~gone~~", "Red."]
    assert text.markup == {"struck": handled["struck"], "coloured": handled["coloured"]}  # only the kinds that occur
    assert (text.pages, text.census) == (1, {"struck": 4, "coloured": 4})
    assert pdf._dense(text.check_text) == "keptandgoneRed."


def test_the_rail_writes_a_link_it_can_place_and_names_one_it_cannot(capsys):
    data = make_pdf([
        ("text", 72, 700, "Set the hearing on the scheduling page, then file."),
        ("link", 182, 697, 267, 710, "https://www.example.gov/hearings"),
        ("link", 400, 100, 440, 120, "https://www.example.gov/seal"),
    ])
    with pytest.raises(LayoutError, match=r"does not account for: link x2 \(links laid over a page"):
        pull.pdf_text(source(data), {})
    text = pull.pdf_text(source(data), {"link": "Kept as a Markdown link on the words the file puts it on."})
    assert text.lines[0].text == "Set the hearing on the [scheduling page,](https://www.example.gov/hearings) then file."
    assert [link.words for link in text.links] == ["scheduling page,", ""]
    assert ("not written: a link on page 1 of https://law.example.gov/rule.pdf to https://www.example.gov/seal, "
            "which lies on no text") in capsys.readouterr().out


def test_the_rail_refuses_what_is_not_a_readable_pdf(monkeypatch):
    with pytest.raises(LayoutError, match="did not answer with a PDF"):
        pull.pdf_text(Source(url="https://law.example.gov/rule.pdf", text="<html>Access denied</html>"), {})
    with pytest.raises(LayoutError, match=r"rule\.pdf: the file does not end the way a PDF ends"):
        pull.pdf_text(source(make_pdf(RULE)[:400]), {})
    with pytest.raises(LayoutError, match="the file holds no text"):
        pull.pdf_text(source(make_pdf([])), {})
    import pypdf

    monkeypatch.setattr(pypdf.PageObject, "extract_text", lambda self, *a, **k: "Other words.")
    with pytest.raises(LayoutError, match="the two libraries read the file differently. page 1: the two readings differ"):
        pull.pdf_text(source(make_pdf(RULE)), {})


def test_the_rail_takes_furniture_out_and_says_so(capsys):
    text = pull.pdf_text(source(make_pdf(*PAGED)), {}, furniture=[r"Local Rules of the Court", r"Page \d+ of \d+"])
    assert len(text.lines) == 5 and "Page" not in text.check_text
    assert "left out as page furniture: 2 line(s) matching 'Page \\\\d+ of \\\\d+': 'Page 1 of 2', 'Page 2 of 2'" in capsys.readouterr().out
    with pytest.raises(LayoutError, match="matches no line at the top or bottom of a page"):
        pull.pdf_text(source(make_pdf(*PAGED)), {}, furniture=[r"Seite \d+"])


# ----------------------------------------------------------------------------- fetching and fingerprinting


def test_a_pdf_is_fetched_as_a_file_and_kept_in_the_cache(web, tmp_path, monkeypatch):
    url = "https://law.example.gov/rule.pdf"
    data = make_pdf(RULE)
    web[url] = data
    web["https://law.example.gov/page"] = "<html><body><p>A page.</p></body></html>"
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    first = pull.fetch_source(url)
    assert (first.data, first.text) == (data, "")
    again = pull.fetch_source(url)
    assert again == first and web.fetched.count(url) == 1  # the second time from the cache, the same bytes
    page = pull.fetch_source("https://law.example.gov/page")
    assert page.data is None and "A page." in page.text
    assert pull.read_cached(tmp_path / "cache" / pull.cache_name(url)).data == data


def test_a_pdf_document_is_fingerprinted_by_its_bytes_and_checked_against_the_second_reading(tmp_path, capsys):
    data = make_pdf(RULE)
    src = source(data)
    text = pull.pdf_text(src, {})
    corpus = tmp_path / "library" / "xx" / "corpora" / "rules"
    body = [pdf.join(group) for group in pdf.paragraphs(text.lines, lambda previous, line: line.indent > 72.0)]
    lines = ["### Rule 1. Scope", *body[1:]]

    def build(**kwargs):
        return pull.build_document(
            corpus, "rules", title="Rules", citation="Rules", doc_type="court-rule", text_status="consolidated", language="en",
            sources=[src], fragments=[data], lines=lines, header=[], notice="notice", library_dir=tmp_path / "library", min_coverage=0.8, **kwargs,
        )

    with pytest.raises(LayoutError, match="a file given as bytes has no text to compare with: pass verify_text"):
        build()
    draft = build(verify_text=text.check_text)
    assert draft.frontmatter["source_sha256"] == hashlib.sha256(data).hexdigest()
    assert draft.frontmatter["units"] == 1
    lines[1] = lines[1].replace("ten days", "five days")
    with pytest.raises(LayoutError, match="verbatim check"):
        build(verify_text=text.check_text)
