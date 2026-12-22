"""The puller rails: bounding, markup accounting, extraction, the verbatim check, writing."""

import io
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from conftest import FakeResponse
from helpers import build_tree, corpus, read_yaml

from lib import pull
from lib.pull import (
    BOLD,
    ITALIC,
    FetchError,
    LayoutError,
    Source,
    annotated_paragraphs,
    between,
    build_document,
    expect_edges,
    fetch_source,
    html_to_paragraphs,
    marked_spans,
    markup_census,
    plain_text,
    require_handled,
    robots_allowed,
    same_page,
    split_by_headings,
    strip_tags,
    user_agent,
    verbatim_check,
    verbatim_notice,
    write_corpus,
)
from lib.library import read_document

PAGE = (Path(__file__).parent / "fixtures" / "statute.html").read_text(encoding="utf-8")
START, END = '<div id="content">', "<footer>"
FRAGMENT = between(PAGE, START, END)

PARAGRAPHS = [
    "Example Code",
    "Chapter 1 General Provisions",
    "Section 1. Short title",
    "This code may be cited as the Example Code.",
    "Section 2. Definitions",
    "In this code:",
    '1. "Court" means a court of record.',
    '2. "Person" includes a corporation.',
    "History: Amended 1999.",
    "Chapter 2 Fees",
    "Section 3. Filing fees",
    "The clerk collects the fees in the table.1",
    "Filing | Fee",
    "Complaint | $240",
    "Answer & counterclaim | $50",
    "A fee of ~~$20~~ $25 applies to copies.",
    "Copies are certified on request.",
]


# ----------------------------------------------------------------------------- bounding


def test_between_returns_the_bounded_fragment():
    assert FRAGMENT.startswith(START)
    assert "Site footer" not in FRAGMENT and "Home" not in FRAGMENT


def test_between_refuses_a_missing_marker():
    with pytest.raises(LayoutError, match="start marker not found"):
        between(PAGE, '<div id="main">', END)
    # The case that once leaked a site footer into a document: the end marker is gone.
    with pytest.raises(LayoutError, match="end marker not found"):
        between(PAGE.replace(END, "<div>"), START, END)


def test_between_looks_for_the_end_after_the_start():
    assert between("END a START b END c", "START", "END") == "START b "


# ----------------------------------------------------------------------------- markup


def test_markup_census_counts_meaningful_tags():
    assert markup_census(FRAGMENT) == {"a": 1, "i": 1, "sup": 1, "table": 1, "s": 1}
    assert markup_census('<a name="x">anchor without href</a> <A HREF="/y">link</A>') == {"a": 1}
    assert markup_census("<p>plain <b>bold</b> <span>x</span></p>") == {}


def test_require_handled_refuses_markup_the_puller_has_not_accounted_for():
    with pytest.raises(LayoutError, match=r"<i> x1.*<s> x1.*<sup> x1.*<table> x1"):
        require_handled(FRAGMENT, {"a": "Links are dropped; the text is kept."})


def test_require_handled_returns_only_what_occurs():
    handled = {t: f"{t} handled" for t in ("a", "i", "s", "sup", "table", "ins", "img")}
    assert require_handled(FRAGMENT, handled) == {t: f"{t} handled" for t in ("a", "i", "s", "sup", "table")}
    assert require_handled("<p>plain</p>", {}) == {}


# ----------------------------------------------------------------------------- extraction


def test_html_to_paragraphs_on_the_fixture():
    assert html_to_paragraphs(FRAGMENT) == PARAGRAPHS


def test_links_are_kept_only_when_the_puller_asks():
    kept = html_to_paragraphs(FRAGMENT, link=lambda href, text: "https://law.example" + href)
    assert kept[7] == '2. "Person" includes a [corporation](https://law.example/codes/3#corp).'
    dropped = html_to_paragraphs(FRAGMENT, link=lambda href, text: None)
    assert dropped == PARAGRAPHS


def test_link_function_sees_href_and_text():
    seen = []
    html_to_paragraphs('<p>See <a href="/r/7">Rule  7</a>.</p>', link=lambda href, text: seen.append((href, text)))
    assert seen == [("/r/7", "Rule 7")]


def test_links_resolve_against_the_base_address_a_page_declares():
    """A page may declare where its relative links start. A browser follows that, so the
    tools must too, or they print addresses that the publisher never wrote."""
    url = "https://law.example.gov/courts/rules/local"
    plain = '<html><body><a href="fees">Fees</a> <a href="/forms">Forms</a> <a href="https://other.example.gov/x">X</a></body></html>'
    assert pull.link_base(plain, url) == url
    assert pull.page_links(plain, url) == [
        ("https://law.example.gov/courts/rules/fees", "Fees"),
        ("https://law.example.gov/forms", "Forms"),
        ("https://other.example.gov/x", "X"),
    ]
    based = plain.replace("<body>", '<head><base target="_top"><base href="/" /></head><body>')
    assert pull.link_base(based, url) == "https://law.example.gov/"
    assert pull.page_links(based, url) == [
        ("https://law.example.gov/fees", "Fees"),
        ("https://law.example.gov/forms", "Forms"),
        ("https://other.example.gov/x", "X"),
    ]
    elsewhere = plain.replace("<body>", "<base href='https://cdn.example.gov/site/'><body>")
    assert pull.page_links(elsewhere, url)[0] == ("https://cdn.example.gov/site/fees", "Fees")
    assert pull.page_links('<a href="a&amp;b">A &amp; <b>B</b></a><a href="open">', url) == [
        ("https://law.example.gov/courts/rules/a&b", "A & B"),
        ("https://law.example.gov/courts/rules/open", ""),
    ]


def test_links_are_read_the_way_a_browser_reads_them():
    """An address may stand without quotes, as it does on a court's page that links its rules.
    Only the href attribute is an address, and a script or a comment holds no link."""
    url = "https://law.example.gov/rules/"
    page = (
        '<a href=https://cdn.example.gov/files/rules%202026.pdf class="button" target=_blank>DOWNLOAD PDF</a>'
        "<a class='x' href='one.html'>One</a>"
        '<a data-href="not-this.html" title="t">No address</a>'
        '<A HREF="two.html">Two <span>more</span></A>'
        '<a href="  ">Empty</a>'
        "<script>var s = '<a href=\"in-a-script.html\">x</a>';</script>"
        '<!-- <a href="in-a-comment.html">x</a> -->'
    )
    assert pull.page_links(page, url) == [
        ("https://cdn.example.gov/files/rules%202026.pdf", "DOWNLOAD PDF"),
        ("https://law.example.gov/rules/one.html", "One"),
        ("https://law.example.gov/rules/two.html", "Two more"),
    ]
    assert pull.link_base("<base target=_top><base href=https://cdn.example.gov/site/ target=_top>", url) == "https://cdn.example.gov/site/"


def test_struck_text_is_marked_or_left_plain():
    assert html_to_paragraphs("<p>fee of <del>$20</del> $25</p>") == ["fee of ~~$20~~ $25"]
    assert html_to_paragraphs("<p>fee of <strike>$20</strike> $25</p>", strike=False) == ["fee of $20 $25"]


def test_a_span_across_paragraphs_is_marked_in_each():
    assert html_to_paragraphs("<del><p>One.</p><p>Two.</p></del>") == ["~~One.~~", "~~Two.~~"]


def test_lists_keep_their_numbering():
    html = '<ol><li>first</li><li>second</li></ol><ol class="lower-alpha"><li>x</li><li>y</li></ol><ul><li>dot</li></ul>'
    assert html_to_paragraphs(html) == ["1. first", "2. second", "a. x", "b. y", "- dot"]


def test_a_list_item_that_opens_with_a_block_keeps_its_marker():
    html = "<ol><li>one</li><li><p>two, first</p><blockquote><p>two, second</p></blockquote></li><li>three</li></ol>"
    assert html_to_paragraphs(html) == ["1. one", "2. two, first", "two, second", "3. three"]


def test_lists_numbered_another_way_are_refused():
    # The extractor writes the numbers itself, so no check against the source can catch a
    # wrong one. A list it cannot number as a browser would is refused.
    for html in (
        '<ol start="4"><li>x</li></ol>',
        '<ol type="i"><li>x</li></ol>',
        '<ol type="A"><li>x</li></ol>',
        "<ol reversed><li>x</li></ol>",
        '<ol class="upper-roman"><li>x</li></ol>',
    ):
        with pytest.raises(LayoutError, match="numbered in a way the extractor does not reproduce"):
            html_to_paragraphs(html)
    with pytest.raises(LayoutError, match="sets its own number"):
        html_to_paragraphs('<ol><li>a</li><li value="7">b</li></ol>')
    with pytest.raises(LayoutError, match="more than 26 items"):
        html_to_paragraphs('<ol type="a">' + "<li>x</li>" * 27 + "</ol>")
    assert html_to_paragraphs('<ol type="a" start="1"><li>x</li></ol><ol type="1"><li>y</li></ol>') == ["a. x", "1. y"]
    assert html_to_paragraphs('<ul><li value="3">dot</li></ul>') == ["- dot"]


def test_a_table_row_is_one_paragraph():
    html = "<table><tr><td><p>Filing</p><p>of complaint</p></td><td>Fee<br>due</td></tr><tr><td>A</td><td>B</td></tr></table>"
    assert html_to_paragraphs(html) == ["Filing of complaint | Fee due", "A | B"]


def test_br_is_a_paragraph_break_outside_tables():
    assert html_to_paragraphs("<p>(a) One.<br>(b) Two.</p>") == ["(a) One.", "(b) Two."]


def test_white_space_entities_and_invisible_characters():
    html = "<p>Art.&nbsp;1 &amp; 2\n\n  cont\u00adinued\u200b here\ufeff.</p><script>var x = '<p>no</p>';</script><style>p{}</style>"
    assert html_to_paragraphs(html) == ["Art. 1 & 2 continued here."]
    assert plain_text(html) == "Art. 1 & 2 continued here."
    assert strip_tags("<b>Art.&nbsp;1</b>  \n x") == "Art. 1 x"


def test_marks_show_where_the_source_used_a_tag():
    paras = html_to_paragraphs("<p><b>Sec. 1.</b> Text <i>as amended</i>.</p>", mark={"i": ITALIC, "b": BOLD})
    (text, italic), = marked_spans(paras, ITALIC)
    assert italic == ["as amended"]
    (clean, bold), = marked_spans([text], BOLD)
    assert (clean, bold) == ("Sec. 1. Text as amended.", ["Sec. 1."])


def test_annotated_paragraphs_report_italic_and_bold():
    paras = annotated_paragraphs(FRAGMENT)
    assert [p.text for p in paras] == PARAGRAPHS
    assert [p.text for p in paras if p.italic] == ["History: Amended 1999."]
    para, = annotated_paragraphs("<p><strong>220.10</strong> <b>Title.</b> Body <em>note</em></p>")
    assert (para.text, para.bold, para.italic) == ("220.10 Title. Body note", ["220.10", "Title."], ["note"])


def test_split_by_headings():
    parts = split_by_headings(FRAGMENT, ("h2", "h3"))
    assert [(tag, head) for tag, head, _ in parts] == [
        ("", ""),
        ("h2", "Chapter 1 General Provisions"),
        ("h3", "Section 1. Short title"),
        ("h3", "Section 2. Definitions"),
        ("h2", "Chapter 2 Fees"),
        ("h3", "Section 3. Filing fees"),
    ]
    assert "Example Code" in parts[0][2]
    assert html_to_paragraphs(parts[2][2]) == ["This code may be cited as the Example Code."]


# ----------------------------------------------------------------------------- verbatim check

SOURCE_TEXT = plain_text(FRAGMENT)
BODY = [p for p in PARAGRAPHS if not p.startswith(("Example Code", "Chapter", "Section"))]


def _document() -> list[str]:
    """The fixture as a document body: our headings, and the source's paragraphs under them."""
    return ["# Example Code", *LINES]


def test_verbatim_check_passes_for_faithful_text():
    stats = verbatim_check(SOURCE_TEXT, _document(), min_coverage=0.6)
    assert stats["document_words"] < stats["source_words"]  # headings were left out
    assert stats["exact_characters"] < stats["source_characters"]
    # The longest run of source words not in the document is the three headings at the top:
    # "Example Code", "Chapter 1 General Provisions", "Section 1. Short title".
    assert stats["longest_gap"] == 10
    with pytest.raises(LayoutError, match="10 consecutive source words are missing.*example code chapter 1"):
        verbatim_check(SOURCE_TEXT, _document(), min_coverage=0.6, max_gap=9)


def test_verbatim_check_ignores_what_the_extractor_adds():
    # List markers and link targets are ours; the words inside them are not source words.
    paras = ['1. "Court" means a court of record.', '2. "Person" includes a [corporation](https://law.example/codes/3#corp).']
    source = '"Court" means a court of record. "Person" includes a corporation.'
    assert verbatim_check(source, paras)["coverage"] == 1.0


def test_a_mark_that_begins_inside_a_word_parts_the_word_or_not_as_the_source_has_it():
    # A redline can strike the last letter of a word, and a link can lie on part of one.
    paras = ["In probate and receivership~~s and unlawful detainer~~ matters, see the web[page](https://law.example/hearings)."]
    # A page has a gap where a tag stood. A PDF has none.
    page = "In probate and receivership s and unlawful detainer matters, see the web page ."
    pdf = "In probate and receiverships and unlawful detainer matters, see the webpage."
    for source in (page, pdf):
        stats = verbatim_check(source, paras)
        assert stats["coverage"] == 1.0 and stats["exact_characters"] == stats["source_characters"]
    # The words are still the source's, read either way.
    for source in (page, pdf):
        with pytest.raises(LayoutError, match=r"document word 'receiver' \(#3\) is not in the source at this point"):
            verbatim_check(source, [paras[0].replace("receivership~~s", "receiver~~s")])
    # A space the source does not have, put before the mark, changes the words.
    with pytest.raises(LayoutError, match=r"document word 'receivership' \(#3\) is not in the source at this point"):
        verbatim_check(pdf, [paras[0].replace("receivership~~s", "receivership ~~s")])
    # And a paragraph is not found further on in another reading while it stands here in the first.
    twice = pdf + " Later: receivership s and unlawful detainer."
    assert verbatim_check(twice, [*paras, "Later: receivership ~~s and~~ unlawful detainer."])["coverage"] == 1.0


def test_every_kind_of_added_syntax_is_set_aside_and_a_printed_number_is_not():
    source = (
        '"Court" means a court of record. "Person" includes a corporation. '
        "Filing Fee A fee of $20 $25. 3. Third, as printed."
    )
    paras = [
        '1. "Court" means a court of record.',
        '2. "Person" includes a [corporation](https://law.example/codes/3#corp).',
        "Filing | Fee",
        "| |",  # a row of empty cells holds no text
        "A fee of ~~$20~~ $25.",
        "3. Third, as printed.",  # this number is in the source, so it is compared
    ]
    stats = verbatim_check(source, paras)
    assert stats["exact_characters"] == stats["source_characters"]
    # Renumber it and the document's "4." reads as an added marker, with the source's "3." left out.
    with pytest.raises(LayoutError, match=r"leaves out: '3\.', before the paragraph '4\. Third, as printed\.'"):
        verbatim_check(source, [*paras[:-1], "4. Third, as printed."])


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Answer & counterclaim", "Answer counterclaim"),  # a mark lost inside a paragraph
        ("In this code:", "In this code;"),  # one mark for another
        ("$240", "240"),  # a symbol lost
        ('"Person"', "'Person'"),  # quotation marks changed
        ("The clerk collects", "The Clerk collects"),  # a capital letter added
    ],
)
def test_punctuation_symbols_and_capitals_count(old, new):
    altered = [line.replace(old, new) for line in _document()]
    assert altered != _document()
    with pytest.raises(LayoutError, match="not the source's text at this point.*Punctuation, symbols and capital"):
        verbatim_check(SOURCE_TEXT, altered, min_coverage=0.6)


def test_a_full_stop_lost_at_the_end_of_a_paragraph_is_left_out_text():
    clipped = [line.replace("a court of record.", "a court of record") for line in _document()]
    with pytest.raises(LayoutError, match=r"leaves out: '\.', before the paragraph '2\. \"Person\" includes"):
        verbatim_check(SOURCE_TEXT, clipped, min_coverage=0.6)


def test_marks_next_to_a_heading_belong_to_the_paragraphs():
    # The end of the paragraph before a heading, and the start of the one after it, are the
    # places where a lost mark could pass for part of the heading the document rewrote.
    before = [line.replace("History: Amended 1999.", "History: Amended 1999") for line in _document()]
    with pytest.raises(LayoutError, match=r"leaves out: '\. Chapter 2 Fees Section 3\. Filing fees'.*it begins with '\.'"):
        verbatim_check(SOURCE_TEXT, before, min_coverage=0.6)
    source = "Section 1. Scope. (a) This rule applies. Section 2. [Reserved]"
    lines = ["### Section 1. Scope", "(a) This rule applies.", "### Section 2. [Reserved]"]
    assert verbatim_check(source, lines, min_coverage=0.4)
    after = [lines[0], "a) This rule applies.", lines[2]]
    with pytest.raises(LayoutError, match=r"leaves out: 'Section 1\. Scope\. \('.*it ends with '\.\('"):
        verbatim_check(source, after, min_coverage=0.4)


def test_a_heading_accounts_for_the_marks_it_keeps():
    source = 'Definition of "court" "Court" means a court of record. * Note * Not operative.'
    lines = ['### Definition of "court"', '"Court" means a court of record.', "### * Note *", "Not operative."]
    assert verbatim_check(source, lines, min_coverage=0.5)
    # Write the headings without those marks and the marks are unaccounted for.
    with pytest.raises(LayoutError, match="it ends with '\"', which reads as the start of the paragraph after it"):
        verbatim_check(source, ["### Definition of court", *lines[1:]], min_coverage=0.5)
    with pytest.raises(LayoutError, match=r"it begins with '\*', which reads as the end of the paragraph before it"):
        verbatim_check(source, [*lines[:2], "### Note", lines[3]], min_coverage=0.5)


def test_white_space_is_not_compared_but_word_boundaries_are():
    # The source is read with every tag turned into a space, so a space next to punctuation
    # cannot be compared. A space lost between two words changes the words, which is caught.
    loose = [line.replace("the table.1", "the table. 1") for line in _document()]
    assert loose != _document()
    assert verbatim_check(SOURCE_TEXT, loose, min_coverage=0.6)
    joined = [line.replace("on request", "onrequest") for line in _document()]
    with pytest.raises(LayoutError, match="'onrequest'.*invented, altered or reordered"):
        verbatim_check(SOURCE_TEXT, joined, min_coverage=0.6)


def test_a_short_paragraph_left_out_fails():
    # A few words are far inside max_gap, so the word limits alone let this through.
    short = [line for line in _document() if line != "Copies are certified on request."]
    with pytest.raises(LayoutError, match=r"leaves out: 'Copies are certified on request\.', after the last paragraph"):
        verbatim_check(SOURCE_TEXT, short, min_coverage=0.6)
    middle = [line for line in _document() if line != "In this code:"]
    with pytest.raises(
        LayoutError,
        match=r"leaves out: 'Section 2\. Definitions In this code:', before the paragraph '1\. \"Court\".*"
        r"'in' is not in the headings there \(### Section 2\. Definitions\)",
    ):
        verbatim_check(SOURCE_TEXT, middle, min_coverage=0.6)


def test_source_text_is_left_out_only_as_a_heading_or_by_name():
    source = SOURCE_TEXT + " Back to top"
    with pytest.raises(LayoutError, match="leaves out: 'Back to top', after the last paragraph; there is no heading there"):
        verbatim_check(source, _document(), min_coverage=0.6)
    assert verbatim_check(source, _document(), left_out=["Back to top"], min_coverage=0.6)
    with pytest.raises(LayoutError, match="left_out names 'Back to top', but the document does not pass over"):
        verbatim_check(SOURCE_TEXT, _document(), left_out=["Back to top"], min_coverage=0.6)
    with pytest.raises(LayoutError, match="has no words in it"):
        verbatim_check(SOURCE_TEXT, _document(), left_out=["* * *"], min_coverage=0.6)
    # Naming one passage does not cover another.
    with pytest.raises(LayoutError, match="leaves out: 'Back to top Print', after the last paragraph; 'print' is not named"):
        verbatim_check(source + " Print", _document(), left_out=["Back to top"], min_coverage=0.6)
    # A heading we did not write does not account for the source's heading.
    renamed = [line.replace("## Chapter 2 Fees", "## Part 2 Fees") for line in _document()]
    with pytest.raises(LayoutError, match="leaves out: 'Chapter 2 Fees Section 3. Filing fees'"):
        verbatim_check(SOURCE_TEXT, renamed, min_coverage=0.6)


def test_a_heading_the_source_prints_twice_has_to_be_named():
    source = "CERTIFICATE. Certificate. We, the undersigned, do declare."
    lines = ["## Certificate", "We, the undersigned, do declare."]
    with pytest.raises(LayoutError, match="leaves out: 'CERTIFICATE. Certificate.'"):
        verbatim_check(source, lines, min_coverage=0.5)
    assert verbatim_check(source, lines, left_out=["Certificate."], min_coverage=0.5)


def test_text_that_repeats_its_heading_is_found_after_it():
    source = "Section 1. Repealed. Repealed. Section 2. Reserved. Reserved."
    lines = ["### Section 1. Repealed", "Repealed.", "### Section 2. Reserved", "Reserved."]
    assert verbatim_check(source, lines, min_coverage=0.2)["exact_characters"] == len("Repealed.Reserved.")
    # Leave the second body out and its words are not all in the heading: one is there twice.
    with pytest.raises(LayoutError, match=r"leaves out: 'Section 2\. Reserved\. Reserved\.', after the last paragraph"):
        verbatim_check(source, lines[:-1], min_coverage=0.1)


def test_identical_lines_after_a_heading_keep_their_places():
    source = "Signatures ____ ____ ____ Done."
    lines = ["## Signatures", "____", "____", "____", "Done."]
    assert verbatim_check(source, lines, min_coverage=0.4)["exact_characters"] == 17
    with pytest.raises(LayoutError, match="leaves out: '____', before the paragraph 'Done.'"):
        verbatim_check(source, [*lines[:3], lines[4]], min_coverage=0.4)


def test_punctuation_on_its_own_is_text_too():
    with pytest.raises(LayoutError, match=r"leaves out: '\* \* \*', before the paragraph 'Two\.'"):
        verbatim_check("One. * * * Two.", ["One.", "Two."])
    assert verbatim_check("One. * * * Two.", ["One.", "* * *", "Two."])["exact_characters"] == 11
    # A heading of ours does not turn a line of asterisks into heading text.
    with pytest.raises(LayoutError, match=r"leaves out: '\* \* \*'.*it has no words, so it is not a heading"):
        verbatim_check("One. * * * Two.", ["One.", "## Part Two", "Two."])
    with pytest.raises(LayoutError, match=r"leaves out: '\* \* \* Part Two'.*it begins with '\*\*\*'"):
        verbatim_check("One. * * * Part Two Two.", ["One.", "## Part Two", "Two."], min_coverage=0.4)


def test_a_minor_heading_of_ours_accounts_for_nothing():
    source = "One. Notes Two."
    with pytest.raises(LayoutError, match="leaves out: 'Notes', before the paragraph 'Two.'; there is no heading there"):
        verbatim_check(source, ["One.", "#### Notes (not operative text)", "Two."], min_coverage=0.5)
    assert verbatim_check(source, ["One.", "### Notes", "Two."], min_coverage=0.5)


def test_an_altered_sentence_fails():
    altered = [p.replace("court of record", "court of law") for p in BODY]
    with pytest.raises(LayoutError, match="'law'.*invented, altered or reordered"):
        verbatim_check(SOURCE_TEXT, altered, min_coverage=0.6)


def test_an_invented_sentence_fails():
    with pytest.raises(LayoutError, match="not in the source"):
        verbatim_check(SOURCE_TEXT, BODY + ["This section is repealed."], min_coverage=0.6)


def test_reordered_text_fails():
    swapped = [BODY[1], BODY[0], *BODY[2:]]
    with pytest.raises(LayoutError, match="invented, altered or reordered"):
        verbatim_check(SOURCE_TEXT, swapped, min_coverage=0.6)


def test_a_dropped_passage_fails():
    source = " ".join(f"word{n}" for n in range(200))
    kept = [" ".join(f"word{n}" for n in range(200) if not 60 <= n < 110)]
    with pytest.raises(LayoutError, match="50 consecutive source words are missing.*word60"):
        verbatim_check(source, kept)
    # Raising the word limits does not let a hole in a paragraph through.
    with pytest.raises(LayoutError, match="word59 word' the document has '110 .* where the source has '60 "):
        verbatim_check(source, kept, max_gap=50, min_coverage=0.7)


def test_low_coverage_fails_even_without_one_long_gap():
    source = " ".join(f"word{n}" for n in range(300))
    thin = [" ".join(f"word{n}" for n in range(300) if n % 3 == 0)]
    with pytest.raises(LayoutError, match="33.3% of the source words"):
        verbatim_check(source, thin)


def test_empty_sides_fail():
    with pytest.raises(LayoutError, match="source fragment has no text"):
        verbatim_check("", ["text"])
    with pytest.raises(LayoutError, match="document has no text"):
        verbatim_check("text", [])


def test_expect_edges():
    lines = ["## Preamble", "We the People ordain.", "### Article 1", "Done in Convention."]
    expect_edges(lines, first="We the People", last="Convention.")
    with pytest.raises(LayoutError, match="does not begin with"):
        expect_edges(lines, first="Whereas")
    with pytest.raises(LayoutError, match="does not end with"):
        expect_edges(lines, last="Site footer.")


# ----------------------------------------------------------------------------- fetching

URL = "https://law.example.gov/code"
ROBOTS = "https://law.example.gov/robots.txt"


def test_fetch_source_records_validators(web):
    web[URL] = FakeResponse(PAGE, URL, ETag='"abc"', Last_Modified="Thu, 11 Jan 2024 00:04:18 GMT")
    source = fetch_source(URL)
    assert source.text == PAGE
    assert (source.etag, source.last_modified, source.final_url) == ('"abc"', "2024-01-11T00:04:18Z", None)
    assert web.fetched == [ROBOTS, URL]  # the site's rules are read before its pages
    assert {r.get_header("User-agent") for r in web.requests} == {"lawlibrary-puller/0.2"}


def test_user_agent_is_generic_unless_set(monkeypatch):
    monkeypatch.delenv("LAWLIBRARY_USER_AGENT", raising=False)
    assert user_agent() == pull.DEFAULT_USER_AGENT
    assert "@" not in user_agent() and "github" not in user_agent().lower()
    monkeypatch.setenv("LAWLIBRARY_USER_AGENT", "example-agent/1.0")
    assert user_agent() == "example-agent/1.0"


def test_a_page_robots_txt_disallows_is_not_fetched(web):
    web[ROBOTS] = "User-agent: *\nDisallow: /private/\n"
    web[URL] = PAGE
    web["https://law.example.gov/private/draft"] = "Draft."
    assert fetch_source(URL).text == PAGE
    with pytest.raises(LayoutError, match="robots.txt on law.example.gov does not allow this client"):
        fetch_source("https://law.example.gov/private/draft")
    assert web.fetched == [ROBOTS, URL]  # robots.txt is read once; the disallowed page never
    assert robots_allowed(URL) and not robots_allowed("https://law.example.gov/private/draft")


def test_rules_addressed_to_this_client_are_followed(web):
    web[ROBOTS] = "User-agent: lawlibrary-puller\nDisallow: /\n\nUser-agent: *\nDisallow:\n"
    web[URL] = PAGE
    with pytest.raises(LayoutError, match="does not allow this client"):
        fetch_source(URL)


def test_a_site_without_robots_txt_disallows_nothing(web):
    web[URL] = PAGE  # robots.txt answers 404
    assert fetch_source(URL).text == PAGE
    # The 404 is final: no retry, no backoff. The one pause is the least gap between two requests.
    assert web.fetched == [ROBOTS, URL] and web.slept == [pull.MIN_GAP]


@pytest.mark.parametrize("answer", [503, OSError("connection refused")])
def test_a_site_whose_rules_cannot_be_read_is_left_alone(web, answer):
    web[ROBOTS] = answer
    web[URL] = PAGE
    with pytest.raises(FetchError, match="could not read https://law.example.gov/robots.txt, so nothing is fetched"):
        fetch_source(URL)
    assert URL not in web.fetched


def test_crawl_delay_and_delay_space_out_requests_to_one_site(web):
    web[ROBOTS] = "User-agent: *\nCrawl-delay: 10\n"
    web[URL] = PAGE
    web[URL + "/2"] = PAGE
    web["https://other.example.gov/a"] = PAGE
    fetch_source(URL)
    assert web.slept == [10]  # after robots.txt, before the first page
    web.now += 4  # the puller spends four seconds parsing
    fetch_source(URL + "/2")
    assert web.slept == [10, 6]
    fetch_source("https://other.example.gov/a")  # another site, with no robots.txt: the least gap
    assert web.slept == [10, 6, pull.MIN_GAP]
    fetch_source("https://other.example.gov/a", delay=2.5)
    fetch_source("https://other.example.gov/a", delay=0.2)  # a delay cannot shorten the least gap
    assert web.slept == [10, 6, pull.MIN_GAP, 2.5, pull.MIN_GAP]
    web.now += 60
    fetch_source(URL, delay=2.5)  # long enough ago already
    assert web.slept == [10, 6, pull.MIN_GAP, 2.5, pull.MIN_GAP]


def test_processes_on_one_machine_take_turns_at_a_site(web, monkeypatch):
    """The time of the last request to a site is kept on disk, so a second puller or probe
    started while the first is working waits like the first."""
    web[URL] = PAGE
    fetch_source(URL)
    state = Path(os.environ["LAWLIBRARY_FETCH_STATE"]) / "law.example.gov.last"
    assert float(state.read_text()) == web.now
    monkeypatch.setattr(pull, "_ROBOTS", {})  # a new process knows nothing of the first one
    web[ROBOTS] = "User-agent: *\nCrawl-delay: 5\n"
    web.slept.clear()
    web.now += 2
    fetch_source(URL)
    assert web.slept == [5]  # robots.txt needed no wait; the page waits for the crawl delay
    state.write_text("not a number")  # a damaged file does not stop a fetch
    fetch_source(URL)
    state.write_text(repr(web.now + 3600))  # nor does a clock that was set back make it wait an hour
    web.slept.clear()
    fetch_source(URL)
    assert web.slept == [5]


@pytest.mark.skipif(pull.fcntl is None, reason="no file locks on this platform")
def test_a_second_process_waits_for_the_first_to_finish(tmp_path):
    """Two real processes and the real lock: the second request starts after the first ends."""
    script = (
        "import sys, time; sys.path.insert(0, sys.argv[1]); from lib import pull\n"
        "with pull._turn('law.example.gov', 0.3):\n"
        "    print(f'{time.time():.3f} start', flush=True); time.sleep(0.4); print(f'{time.time():.3f} end', flush=True)\n"
    )
    env = {**os.environ, "LAWLIBRARY_FETCH_STATE": str(tmp_path)}
    args = [sys.executable, "-c", script, str(Path(pull.__file__).resolve().parents[1])]
    first = subprocess.Popen(args, stdout=subprocess.PIPE, text=True, env=env)
    time.sleep(0.15)
    second = subprocess.Popen(args, stdout=subprocess.PIPE, text=True, env=env)
    a = [float(line.split()[0]) for line in first.communicate(timeout=20)[0].splitlines()]
    b = [float(line.split()[0]) for line in second.communicate(timeout=20)[0].splitlines()]
    assert first.returncode == 0 and second.returncode == 0
    assert b[0] >= a[1] + 0.29, (a, b)  # after the first ended, and the gap later


SIGNALS = (
    "# As a condition of accessing this website, you agree to abide by the following content signals\n"
    "User-agent: *\n"
    "Content-Signal: search=yes,ai-train=no,use=reference\n"
    "Allow: /\n"
)


def test_pages_reserved_from_training_are_open_and_the_signal_is_still_reported(web):
    web[ROBOTS] = SIGNALS
    web[URL] = PAGE
    assert pull.reader_rules(URL)["signals"]["ai-train"] == "no"
    assert robots_allowed(URL) and fetch_source(URL).text == PAGE  # the library trains no model


def test_a_signal_against_training_opens_no_other_door(web):
    web[URL] = PAGE
    web[ROBOTS] = SIGNALS + "\nUser-agent: ClaudeBot\nDisallow: /\n"
    with pytest.raises(LayoutError, match="to AI readers"):
        fetch_source(URL)
    assert web.fetched == [ROBOTS]


def test_a_use_the_publisher_reserves_stops_the_fetch(web):
    web[ROBOTS] = SIGNALS.replace("ai-train=no", "ai-train=no,ai-input=no")
    web[URL] = PAGE
    assert pull.reader_rules(URL)["signals"] == {"search": "yes", "ai-train": "no", "ai-input": "no", "use": "reference"}
    assert pull.reader_rules(URL)["allowed"]  # robots.txt alone would let the page through
    with pytest.raises(LayoutError, match=r"reserves a use of its pages \(Content-Signal: ai-input=no\).*let a person decide"):
        fetch_source(URL)
    assert web.fetched == [ROBOTS] and not robots_allowed(URL)


@pytest.mark.parametrize(
    "robots, signals",
    [
        ("User-agent: *\nContent-Signal: search=yes, ai-input=yes\nAllow: /\n", {"search": "yes", "ai-input": "yes"}),
        ("User-agent: *\nAllow: /\n", {}),
        # A group that names this client is the one that applies to it.
        ("User-agent: *\nContent-Signal: ai-input=no\n\nUser-agent: lawlibrary-puller\nContent-Signal: ai-input=yes\nAllow: /\n", {"ai-input": "yes"}),
        ("User-agent: SomeBot\nContent-Signal: ai-input=no\nDisallow: /\n\nUser-agent: *\nAllow: /\n", {}),
        # Two names over one set of rules are one group.
        ("User-agent: SomeBot\nUser-agent: *\nContent-Signal: search=yes\n", {"search": "yes"}),
    ],
)
def test_content_signals_that_do_not_stop_a_fetch(web, robots, signals):
    web[ROBOTS] = robots
    web[URL] = PAGE
    assert pull.reader_rules(URL)["signals"] == signals
    assert fetch_source(URL).text == PAGE


@pytest.mark.parametrize(
    "robots",
    [
        "Content-Signal: ai-input=no\n\nUser-agent: *\nAllow: /\n",  # written before any group: for everyone
        "User-agent: *\nAllow: /\ncontent-signal : SEARCH=No  # in any letter case\n",
        "User-agent: lawlibrary-puller\nContent-Signal: ai-input=no\n\nUser-agent: *\nContent-Signal: ai-input=yes\n",
    ],
)
def test_content_signals_that_stop_a_fetch(web, robots):
    web[ROBOTS] = robots
    web[URL] = PAGE
    with pytest.raises(LayoutError, match="reserves a use"):
        fetch_source(URL)


def test_a_page_closed_to_an_ai_reader_is_closed_to_a_puller(web):
    web[ROBOTS] = "User-agent: *\nAllow: /\n\nUser-agent: GPTBot\nUser-agent: ClaudeBot\nDisallow: /code\n"
    web[URL] = PAGE
    web["https://law.example.gov/about"] = "About."
    assert pull.reader_rules(URL)["closed_to"] == ["ClaudeBot", "GPTBot"]
    with pytest.raises(LayoutError, match=r"closes https://law.example.gov/code to AI readers \(ClaudeBot, GPTBot\).*read by AI agents"):
        fetch_source(URL)
    assert fetch_source("https://law.example.gov/about").text == "About."  # only the pages it names
    assert web.fetched == [ROBOTS, "https://law.example.gov/about"]


def test_a_site_that_names_other_crawlers_is_open(web):
    web[ROBOTS] = "User-agent: *\nDisallow: /search\n\nUser-agent: SemrushBot\nDisallow: /\n"
    web[URL] = PAGE
    assert pull.reader_rules(URL) == {"allowed": True, "crawl_delay": None, "signals": {}, "closed_to": []}
    assert fetch_source(URL).text == PAGE


def test_a_redirect_to_another_page_is_refused(web):
    # Some sites answer a client they do not like with a redirect to an error page that returns 200.
    url = "https://www.courts.example.gov/court_rules/"
    web[url] = FakeResponse("<h1>Error</h1>", "https://www.courts.example.gov/error.html")
    with pytest.raises(LayoutError, match="redirects to https://www.courts.example.gov/error.html"):
        fetch_source(url)
    assert web.fetched.count(url) == 1  # a refusal is not retried
    moved = fetch_source(url, allow_redirect=True)
    assert moved.final_url == "https://www.courts.example.gov/error.html"


def test_same_page_ignores_scheme_www_and_final_slash():
    assert same_page("http://example.gov/a", "https://www.example.gov/a/")
    assert same_page("https://example.gov/a?x=1", "https://example.gov/a?x=1")
    assert not same_page("https://example.gov/a", "https://example.gov/error.html")
    assert not same_page("https://example.gov/a?x=1", "https://example.gov/a")
    assert not same_page("https://example.gov/a", "https://example.org/a")


def test_network_and_server_errors_are_retried_with_backoff(web):
    web[URL] = OSError("connection reset")
    with pytest.raises(FetchError, match="could not fetch https://law.example.gov/code: connection reset") as caught:
        fetch_source(URL)
    assert web.fetched.count(URL) == 3 and web.slept == [pull.MIN_GAP, 1, 2]  # the gap, then the backoff
    assert caught.value.status is None and isinstance(caught.value, RuntimeError)
    web[URL] = 503
    with pytest.raises(FetchError) as caught:
        fetch_source(URL, retries=2)
    assert caught.value.status == 503 and web.fetched.count(URL) == 5


def test_a_missing_page_is_final(web, capsys):
    with pytest.raises(FetchError, match="HTTP Error 404") as caught:
        fetch_source(URL)
    assert caught.value.status == 404
    assert web.fetched == [ROBOTS, URL] and web.slept == [pull.MIN_GAP]
    assert capsys.readouterr().err == f"  fetch failed {URL}: HTTP Error 404: Not Found\n"  # and no noise about robots.txt


def test_fetch_source_uses_the_development_cache(web, tmp_path, monkeypatch):
    web[URL] = PAGE
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    assert fetch_source(URL).text == PAGE
    assert web.fetched == [ROBOTS, URL]
    del web[URL]
    monkeypatch.setattr(pull, "_ROBOTS", {})
    assert fetch_source(URL).text == PAGE  # served from the cache: no request at all
    assert web.fetched == [ROBOTS, URL]
    cached, = (tmp_path / "cache").iterdir()
    assert json.loads(cached.read_text())["url"] == URL


# ----------------------------------------------------------------------------- writing

LINES = [
    "## Chapter 1 General Provisions",
    "### Section 1. Short title",
    "This code may be cited as the Example Code.",
    "### Section 2. Definitions",
    "In this code:",
    '1. "Court" means a court of record.',
    '2. "Person" includes a corporation.',
    "#### Notes (not operative text)",
    "History: Amended 1999.",
    "## Chapter 2 Fees",
    "### Section 3. Filing fees",
    "The clerk collects the fees in the table.1",
    "Filing | Fee",
    "Complaint | $240",
    "Answer & counterclaim | $50",
    "A fee of ~~$20~~ $25 applies to copies.",
    "Copies are certified on request.",
]


def _draft(lib, corpus_id="xx/corpora/code", lines=LINES, sources=None, title="Example Code", fragments=None, **kwargs):
    return build_document(
        lib / corpus_id,
        "code",
        title=title,
        citation="Ex. Code",
        doc_type="code",
        text_status="consolidated",
        language="en",
        sources=sources or [Source("https://law.example.gov/code", PAGE, etag='"abc"', last_modified="2024-01-11T00:04:18Z")],
        fragments=fragments or [FRAGMENT],
        lines=lines,
        header=["Source: https://law.example.gov/code"],
        notice=verbatim_notice("the Example Legislature"),
        min_coverage=0.6,
        library_dir=lib,
        **kwargs,
    )


def test_build_document_fingerprints_and_counts(tmp_path):
    lib = build_tree(tmp_path)
    draft = _draft(lib, source_updated="2024-01-10", currency_note="Current through 2024.")
    fm = draft.frontmatter
    assert fm["id"] == "xx/corpora/code/code"
    assert (fm["jurisdiction"], fm["corpus"], fm.get("court")) == ("xx", "xx/corpora/code", None)
    assert (fm["divisions"], fm["units"], fm["verbatim"]) == (2, 3, True)
    assert (fm["source_updated"], fm["currency_note"]) == ("2024-01-10", "Current through 2024.")
    assert (fm["source_etag"], fm["source_last_modified"]) == ('"abc"', "2024-01-11T00:04:18Z")
    assert len(fm["source_sha256"]) == 64
    assert "source_urls" not in fm and "source_pages" not in fm
    assert draft.body.startswith("# Example Code\n\n- Citation: Ex. Code\n- Source: https://law.example.gov/code\n- Retrieved: ")
    assert not draft.path.exists()  # nothing is written until write_corpus


def test_build_document_for_a_court_and_for_many_sources(tmp_path):
    lib = build_tree(tmp_path)
    court_corpus = "xx/north/alpha-county/courts/trial-court/corpora/orders"
    two = [Source("https://law.example.gov/a", ""), Source("https://law.example.gov/b", "")]
    fm = _draft(lib, court_corpus, sources=two).frontmatter
    assert fm["jurisdiction"] == "xx/north/alpha-county"
    assert fm["court"] == "xx/north/alpha-county/courts/trial-court"
    assert fm["source_urls"] == ["https://law.example.gov/a", "https://law.example.gov/b"]
    assert "source_etag" not in fm
    many = [Source(f"https://law.example.gov/{n}", "") for n in range(6)]
    fm = _draft(lib, sources=many).frontmatter
    assert fm["source_pages"] == 6 and "source_urls" not in fm
    assert fm["source_url"] == "https://law.example.gov/0"


def test_build_document_can_leave_out_volatile_validators(tmp_path):
    fm = _draft(build_tree(tmp_path), record_validators=False).frontmatter
    assert "source_etag" not in fm and "source_last_modified" not in fm


def _served(stamp: str) -> str:
    """The fixture as a server sends it when it builds a new id for each request."""
    return FRAGMENT.replace("<h2>", f'<h2 id="fold-{stamp}" data-target="#fold-{stamp}-1">', 1)


FOLD = r"fold-[0-9a-f]{8}"


def test_generated_values_are_left_out_of_the_fingerprint_and_of_nothing_else(tmp_path, capsys):
    """A page can carry an id that its server writes anew on each request. Declared as
    volatile, it no longer changes source_sha256, and everything else still does."""
    lib = build_tree(tmp_path)
    one, two = _served("0f3a9c2e"), _served("77b01d4a")
    undeclared = [_draft(lib, fragments=[copy]) for copy in (one, two)]
    assert undeclared[0].frontmatter["source_sha256"] != undeclared[1].frontmatter["source_sha256"]
    assert undeclared[0].body == undeclared[1].body
    capsys.readouterr()

    declared = [_draft(lib, fragments=[copy], volatile=[FOLD]) for copy in (one, two)]
    assert declared[0].frontmatter["source_sha256"] == declared[1].frontmatter["source_sha256"]
    assert declared[0].body == undeclared[0].body
    assert f"left out of source_sha256: 2 generated value(s) (1 distinct) matching {FOLD!r}" in capsys.readouterr().out

    reworded = _draft(lib, fragments=[two.replace("<h3>Section 1.", '<h3 class="moved">Section 1.')], volatile=[FOLD])
    assert reworded.frontmatter["source_sha256"] != declared[0].frontmatter["source_sha256"]
    # With nothing declared the fingerprint is what it always was.
    assert _draft(lib).frontmatter["source_sha256"] == _draft(lib, volatile=[]).frontmatter["source_sha256"]


@pytest.mark.parametrize(
    ("pattern", "refusal"),
    [
        (r"fold-[0-9a-f]{9}", "matches nothing in the source"),
        (r"court of record", "which is not one generated value"),
        (r'id="[^"]*"', "which is not one generated value"),
        (r"Definitions", "reaches the text or the markup of the source"),
        (r"\bsup\b", "reaches the text or the markup of the source"),
    ],
)
def test_a_volatile_pattern_may_take_out_generated_values_only(tmp_path, pattern, refusal):
    with pytest.raises(LayoutError, match=refusal):
        _draft(build_tree(tmp_path), fragments=[_served("0f3a9c2e")], volatile=[FOLD, pattern])


def test_two_copies_of_a_page_show_what_its_server_generates():
    one, two = _served("0f3a9c2e"), _served("77b01d4a")
    values, other = pull.copies_differ(one, two)
    assert values == {("fold-0f3a9c2e", "fold-77b01d4a"): 1, ("fold-0f3a9c2e-1", "fold-77b01d4a-1"): 1} and other == []
    assert pull.suggest_volatile(values, one, two) == [FOLD]
    assert pull.copies_differ(one, one) == ({}, [])
    # A stamp of digits, and a run that begins before the first character that differs.
    stamped = [FRAGMENT.replace("<h2>", f'<h2 data-built="t={stamp}">', 1) for stamp in ("1766209301", "1766209417")]
    values, other = pull.copies_differ(*stamped)
    assert pull.suggest_volatile(values, *stamped) == [r"t=\d{10}"]
    # Words that differ are not something a server generates: nothing is proposed.
    reworded = FRAGMENT.replace("a court of record", "a court of law")
    values, other = pull.copies_differ(FRAGMENT, reworded)
    assert values and pull.suggest_volatile(values, FRAGMENT, reworded) == []
    # A paragraph that is in one copy only is a difference of another kind.
    values, other = pull.copies_differ(FRAGMENT, FRAGMENT.replace("<p>In this code:</p>", "<p>In this code:</p>\n<p>New.</p>"))
    assert values == {} and len(other) == 1


def _archive(*files) -> bytes:
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files:
            archive.writestr(name, content)
    return packed.getvalue()


def test_an_archive_of_one_file_is_read_as_that_file(web, tmp_path, monkeypatch):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path))
    url = "https://law.example.gov/download/title-1.zip"
    web[url] = FakeResponse(_archive(("title/", ""), ("title/1.htm", PAGE)), url, ETag='"zip"')
    source = fetch_source(url)
    assert (source.text, source.data, source.etag) == (PAGE, None, '"zip"')
    assert fetch_source(url) == source  # the cache keeps the text, so a check can cut it short like a page


def test_an_archive_that_is_not_one_text_is_refused(web, monkeypatch):
    url = "https://law.example.gov/download/title-1.zip"
    whole = _archive(("1.htm", PAGE * 50))
    for content, why in (
        (_archive(("1.htm", PAGE), ("2.htm", PAGE)), "an archive of 2 files"),
        (_archive(("1.pdf", b"%PDF-1.7 ...")), "is not a page of text"),
        (_archive(("1.zip", _archive(("1.htm", PAGE)))), "is not a page of text"),
        (whole[: len(whole) // 2], "cannot be read"),
        (whole[:60] + bytes([whole[60] ^ 255]) + whole[61:], "cannot be read"),
    ):
        web[url] = FakeResponse(content, url)
        with pytest.raises(LayoutError, match=why):
            fetch_source(url)
    monkeypatch.setattr(pull, "MAX_UNPACKED", 10)
    web[url] = FakeResponse(whole, url)
    with pytest.raises(LayoutError, match="more than is read"):
        fetch_source(url)


def test_a_second_copy_is_kept_apart_from_the_cache(web, tmp_path, monkeypatch):
    cache, apart = tmp_path / "cache", tmp_path / "cache" / "second-look"
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(cache))
    url = "https://law.example.gov/code"
    stamps = iter(["0f3a9c2e", "77b01d4a", "c0ffee00"])
    web[url] = lambda: _served(next(stamps))
    first = pull.fetch_source(url)
    second = pull.second_copy(url, apart)
    assert "fold-0f3a9c2e" in first.text and "fold-77b01d4a" in second.text
    assert pull.fetch_source(url).text == first.text and pull.second_copy(url, apart).text == second.text
    assert web.fetched.count(url) == 2  # each copy was fetched once
    assert os.environ["LAWLIBRARY_HTTP_CACHE"] == str(cache)
    assert [p.name for p in cache.glob("*.json")] == [pull.cache_name(url)]
    assert [p.name for p in apart.glob("*.json")] == [pull.cache_name(url)]


def test_build_document_runs_the_verbatim_check(tmp_path):
    lib = build_tree(tmp_path)
    altered = [line.replace("court of record", "court of law") for line in LINES]
    with pytest.raises(LayoutError, match="invented, altered or reordered"):
        _draft(lib, lines=altered)
    with pytest.raises(LayoutError, match="would read as a heading"):
        _draft(lib, lines=[*LINES, "#1 is the first item"])
    with pytest.raises(LayoutError, match="not the source's text at this point"):
        _draft(lib, lines=[line.replace("In this code:", "In this code.") for line in LINES])
    with pytest.raises(LayoutError, match="leaves out: 'Copies are certified on request.'"):
        _draft(lib, lines=LINES[:-1])


def test_build_document_accounts_for_the_title_and_for_named_omissions(tmp_path):
    lib = build_tree(tmp_path)
    # The fixture prints "Example Code" above the first chapter. Our title accounts for it.
    with pytest.raises(LayoutError, match="leaves out: 'Example Code Chapter 1 General Provisions"):
        _draft(lib, title="Model Code")
    longer = SOURCE_TEXT + " Back to top"
    with pytest.raises(LayoutError, match="leaves out: 'Back to top'"):
        _draft(lib, verify_text=longer)
    assert _draft(lib, verify_text=longer, left_out=["Back to top"]).frontmatter["units"] == 3


def test_write_corpus_writes_everything_or_nothing(tmp_path):
    lib = build_tree(tmp_path)
    cdir = corpus(tmp_path, "xx/corpora/code", type="code", title="Example Code")
    (cdir / "old.md").write_text("---\nid: x\n---\n\n# Old\n", encoding="utf-8")
    with pytest.raises(LayoutError, match="no documents to write"):
        write_corpus(cdir, [], status="complete")
    assert (cdir / "old.md").exists()

    write_corpus(cdir, [_draft(lib)], status="complete", text_status="consolidated", source_updated=None,
                 unit_heading=r"^Section \d+\. .+$", markup={"s": "Kept as ~~struck~~."})
    assert not (cdir / "old.md").exists()  # a document the puller no longer produces is removed
    fm, body = read_document(cdir / "code.md")
    assert fm["units"] == 3 and "### Section 3. Filing fees" in body
    meta = read_yaml(cdir / "corpus.yaml")
    assert meta["documents"] == ["code.md"] and meta["status"] == "complete"
    assert meta["retrieved"] == fm["retrieved"]
    # corpus.yaml keeps its usual key order, with documents last.
    keys = list(meta)
    assert keys.index("license") < keys.index("text_status") < keys.index("status") < keys.index("unit_heading")
    assert keys[-1] == "documents"


def test_run_turns_a_refusal_into_exit_1(capsys):
    def main():
        raise LayoutError("end marker not found: '<footer>'")

    assert pull.run(main) == 1
    assert "REFUSING TO WRITE: end marker not found" in capsys.readouterr().err
    assert pull.run(lambda: 0) == 0


# ----------------------------------------------------------------------------- via FireCrawl

FIRECRAWL = "https://firecrawl.example.gov/mcp"


def firecrawl_server(web, monkeypatch, pages):
    """Stand in for a FireCrawl MCP server. ``pages`` maps a URL to what FireCrawl reports for it:
    (html, status, final url, content type). Returns the scrape arguments it was sent."""
    monkeypatch.setenv("FIRECRAWL_API_URL", "https://firecrawl.example.gov")
    monkeypatch.setenv("FIRECRAWL_API_KEY", "test-key")
    asked = []

    def answer():
        req = web.requests[-1]
        body = json.loads(req.data)
        if body["method"] == "initialize":
            return FakeResponse(json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": {}}), FIRECRAWL)
        if body["method"] != "tools/call":
            return FakeResponse("", FIRECRAWL)
        args = body["params"]["arguments"]
        asked.append(args)
        html, status, final, kind = pages[args["url"]]
        content = {"rawHtml": html, "metadata": {"statusCode": status, "url": final, "sourceURL": args["url"], "contentType": kind}}
        result = {"content": [{"type": "text", "text": json.dumps(content)}]}
        events = f"event: message\ndata: {json.dumps({'jsonrpc': '2.0', 'id': body['id'], 'result': result})}\n\n"
        return FakeResponse(events, FIRECRAWL, Mcp_Session_Id="s1")

    web[FIRECRAWL] = answer
    return asked


def test_a_page_is_read_through_firecrawl_behind_the_same_rules(web, monkeypatch):
    asked = firecrawl_server(web, monkeypatch, {URL: (PAGE, 200, URL, "text/html")})
    source = fetch_source(URL, via="firecrawl")
    assert (source.text, source.via, source.final_url) == (PAGE, "firecrawl", None)
    assert web.fetched[0] == ROBOTS and URL not in web.fetched  # the rules first; the page only through FireCrawl
    # As an ordinary visitor sees it today: never a proxy built to get past a block, never FireCrawl's cache.
    assert asked == [{"url": URL, **pull.firecrawl.SCRAPE_OPTIONS}]
    assert asked[0]["proxy"] == "basic" and asked[0]["maxAge"] == 0
    key = {r.get_header("Authorization") for r in web.requests if r.full_url == FIRECRAWL}
    assert key == {"Bearer test-key"}


@pytest.mark.parametrize(
    "robots, why",
    [
        ("User-agent: *\nDisallow: /\n", "does not allow this client"),
        ("User-agent: *\nContent-Signal: ai-input=no\nDisallow:\n", "reserves a use"),
        ("User-agent: ClaudeBot\nDisallow: /\n", "closes"),
        ("User-agent: FirecrawlAgent\nDisallow: /\n", "FirecrawlAgent"),
        ("User-agent: FirecrawlAgent\nContent-Signal: ai-input=no\nDisallow:\n", "reserves a use"),
    ],
)
def test_firecrawl_is_never_a_way_past_a_refusal(web, monkeypatch, robots, why):
    asked = firecrawl_server(web, monkeypatch, {URL: (PAGE, 200, URL, "text/html")})
    web[ROBOTS] = robots
    with pytest.raises(LayoutError, match=why):
        fetch_source(URL, via="firecrawl")
    assert asked == [] and FIRECRAWL not in web.fetched


def test_a_rule_for_firecrawl_alone_leaves_a_plain_request_alone(web):
    web[ROBOTS] = "User-agent: FirecrawlAgent\nDisallow: /\n"
    web[URL] = PAGE
    assert fetch_source(URL).text == PAGE


@pytest.mark.parametrize("status", [401, 403, 429])
def test_a_site_that_turns_firecrawl_away_is_a_refusal(web, monkeypatch, status):
    firecrawl_server(web, monkeypatch, {URL: ("Denied", status, URL, "text/html")})
    with pytest.raises(LayoutError, match=f"answered FireCrawl with {status}"):
        fetch_source(URL, via="firecrawl")


def test_firecrawl_keeps_the_rules_on_redirects_missing_pages_and_pdfs(web, monkeypatch):
    moved, gone, file = URL + "/old", URL + "/gone", URL + "/rule.pdf"
    firecrawl_server(web, monkeypatch, {
        moved: ("<p>Error</p>", 200, "https://law.example.gov/error", "text/html"),
        gone: ("Not found", 404, gone, "text/html"),
        file: ("", 200, file, "application/pdf"),
    })
    with pytest.raises(LayoutError, match="redirects to https://law.example.gov/error"):
        fetch_source(moved, via="firecrawl")
    with pytest.raises(FetchError, match="404") as caught:
        fetch_source(gone, via="firecrawl")
    assert caught.value.status == 404
    with pytest.raises(LayoutError, match="is a PDF"):
        fetch_source(file, via="firecrawl")


def test_firecrawl_needs_a_server_a_person_named(web, monkeypatch):
    monkeypatch.delenv("FIRECRAWL_API_URL", raising=False)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    with pytest.raises(FetchError, match="FireCrawl is not configured"):
        fetch_source(URL, via="firecrawl", retries=1)
    with pytest.raises(ValueError, match="via must be one of"):
        fetch_source(URL, via="browser")


def test_the_cache_keeps_which_way_a_page_was_read(web, monkeypatch, tmp_path):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path))
    built = "<main><p>Section 1. Text a browser builds.</p></main>"
    asked = firecrawl_server(web, monkeypatch, {URL: (built, 200, URL, "text/html")})
    web[URL] = "<script>load()</script>"
    assert fetch_source(URL).via is None  # a plain request, cached
    assert fetch_source(URL, via="firecrawl").text == built  # the plain copy does not stand in for this
    assert len(asked) == 1
    assert fetch_source(URL).text == built and fetch_source(URL, via="firecrawl").via == "firecrawl"
    assert len(asked) == 1  # both answered from the cache
