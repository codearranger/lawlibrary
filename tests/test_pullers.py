"""The pullers in the repository: each agrees with the corpus it fills, and the pure parsing
helpers behave. No test here touches the network."""

import importlib.util
import re

import pytest

from lib.library import LIBRARY_DIR, REPO_ROOT, load_yaml, puller_path
from lib.pull import LayoutError, PdfLine, Source, plain_text

PULLERS = sorted(p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "pullers").rglob("*.py"))


def load(rel):
    spec = importlib.util.spec_from_file_location("puller_" + re.sub(r"\W", "_", rel), REPO_ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_there_are_pullers():
    assert len(PULLERS) >= 5


@pytest.mark.parametrize("rel", PULLERS)
def test_a_puller_agrees_with_its_corpus(rel):
    module = load(rel)
    corpus_id = module.CORPUS_DIR.relative_to(LIBRARY_DIR).as_posix()
    assert puller_path(corpus_id) == rel
    meta = load_yaml(module.CORPUS_DIR / "corpus.yaml")
    assert meta["puller"] == rel
    # A skeleton whose corpus is still a stub has not been run. Finish it, or delete it and the
    # corpus's puller line: the stub alone is the honest record.
    assert meta["status"] != "stub", f"{rel} has not produced its corpus; a puller stays in the repository only once it has"
    # The pattern the puller writes is the one the validator holds its headings to.
    assert meta["unit_heading"] == module.UNIT_HEADING
    re.compile(module.UNIT_HEADING)
    # Every kind of markup the corpus records was one the puller had declared: the tags of a
    # page in HANDLED, the marks of a PDF in PDF_HANDLED. The two name different things (a tag
    # such as "a", a mark such as "link"), so one puller can hold both tables.
    assert hasattr(module, "HANDLED") or hasattr(module, "PDF_HANDLED"), f"{rel} declares neither HANDLED nor PDF_HANDLED"
    tags, marks = getattr(module, "HANDLED", {}), getattr(module, "PDF_HANDLED", {})
    assert not set(tags) & set(marks)
    assert set(meta.get("markup") or {}) <= set(tags) | set(marks)
    assert all(isinstance(v, str) and v.endswith(".") for v in [*tags.values(), *marks.values()])


@pytest.mark.parametrize("rel", PULLERS)
def test_a_puller_uses_the_rails(rel):
    source = (REPO_ROOT / rel).read_text(encoding="utf-8")
    assert source.startswith("#!/usr/bin/env python3\n\"\"\"")
    assert "sys.exit(run(main))" in source
    for rail in ("fetch_source(", "build_document(", "write_corpus("):
        assert rail in source, rail
    # What can carry meaning is accounted for: the tags of a page, or the marks of a PDF.
    assert "require_handled(" in source or "pdf_text(" in source
    # The text is bounded on both sides: by between(), or by two headings the parser requires.
    # A PDF is a whole file, refused when it is cut short, and the puller says how its text
    # begins and ends.
    assert "between(" in source or "headings not found" in source or ("pdf_text(" in source and "expect_edges(" in source)
    for bypass in ("import requests", "urlopen(", ".write_text(", "open("):
        assert bypass not in source, bypass


# ----------------------------------------------------------------------------- King County Superior Court local rules

LOCAL_RULES = "pullers/us/wa/king-county/courts/superior-court/local_rules.py"


def test_split_rule_separates_notice_text_and_notes():
    split = load(LOCAL_RULES).split_rule
    paras = [
        "The court adopted emergency changes to this rule; see the order.",
        "(a) Scope. This rule applies to civil cases.",
        "(b) Time. Motions are noted for hearing.",
        "[Adopted effective September 1, 1996; amended effective September 1, 2026.]",
    ]
    assert split(paras) == (paras[:1], paras[1:3], paras[3:])
    assert split(paras[1:3]) == ([], paras[1:3], [])


def test_split_rule_puts_comments_and_their_history_in_the_notes():
    split = load(LOCAL_RULES).split_rule
    labelled = ["(a) Text.", "[Amended effective September 1, 2008.]", "Official Comment", "This rule was changed to match practice."]
    assert split(labelled) == ([], ["(a) Text."], labelled[1:])
    inline = ["(a) Text.", "Comment: See also LCR 7.", "[Adopted effective September 1, 2001.]"]
    assert split(inline) == ([], ["(a) Text."], inline[1:])


def test_split_rule_keeps_brackets_that_are_part_of_the_rule():
    split = load(LOCAL_RULES).split_rule
    # A rescinded rule's only text is its bracketed status; a check box is form text.
    assert split(["[Rescinded.]"]) == ([], ["[Rescinded.]"], [])
    form = ["The order shall state:", "[ ] The motion is granted.", "[Amended effective September 1, 2019.]"]
    assert split(form) == ([], form[:2], form[2:])
    # A bracketed paragraph in the middle of a rule stays where it is.
    middle = ["(a) Text.", "[Reserved.]", "(c) More text."]
    assert split(middle) == ([], middle, [])


def test_local_rule_headings_fit_the_unit_pattern():
    unit = re.compile(load(LOCAL_RULES).UNIT_HEADING)
    for heading in ("LCR 7. Civil Motions", "LCR 40.1. Ex Parte and Probate Department", "LGR 2(d). Judicial Day", "LJuCR 3.10. Modification of Order (rescinded)"):
        assert unit.fullmatch(heading), heading
    for heading in ("CR 7. Motions", "LCR 7 Civil Motions", "LCR. Civil Motions"):
        assert not unit.fullmatch(heading), heading


def _pdf_line(text, indent=72.0, right=540.0, gap=3.0, size=11.0, bold=False):
    """One line of a PDF, made by hand: where it starts and ends, the gap above it, its type."""
    return PdfLine(page=1, text=text, indent=indent, right=right, top=0.0, size=size, gap=gap, bold=bold, italic=False, first=30.0)


def test_emergency_change_paragraphs_are_read_from_the_layout():
    module = load(LOCAL_RULES)
    lines = [
        _pdf_line("LCR 99. A RULE WITH A TITLE THAT RUNS", indent=150.0, right=460.0, gap=None, size=12.0, bold=True),
        _pdf_line("OVER TWO LINES", indent=250.0, right=360.0, gap=2.0, size=12.0, bold=True),
        _pdf_line("This rule governs all matters.", right=300.0, gap=16.0),
        _pdf_line("(a) Scope. A first line is set in from the margin, and the paragraph", indent=90.0, gap=13.0),  # set in
        _pdf_line("runs on at the margin and ends short.", right=280.0),
        _pdf_line("(B) Agreed orders start at the margin, below a line that ended early,", right=538.0),  # room left above
        _pdf_line("and take receivership~~s and~~", right=539.0),
        _pdf_line("~~unlawful detainer~~ matters.", right=220.0),
        _pdf_line("Official Comment", indent=260.0, right=350.0, gap=12.0, bold=True),  # below a gap
        _pdf_line("[Adopted effective September 1, 2026.]", right=260.0, gap=4.0, size=9.0),  # in another size
    ]
    title, paragraphs = module.change_paragraphs(lines)
    assert title == "LCR 99. A RULE WITH A TITLE THAT RUNS OVER TWO LINES"
    assert paragraphs == [
        "This rule governs all matters.",
        "(a) Scope. A first line is set in from the margin, and the paragraph runs on at the margin and ends short.",
        "(B) Agreed orders start at the margin, below a line that ended early, and take receivership~~s and unlawful detainer~~ matters.",
        "Official Comment",
        "[Adopted effective September 1, 2026.]",
    ]
    # The paragraphs then split as a rule page's do: text, and the notes that close it.
    assert module.split_rule(paragraphs) == ([], paragraphs[:3], paragraphs[3:])


def test_emergency_change_paragraphs_refuse_a_layout_they_cannot_read():
    module = load(LOCAL_RULES)
    title = _pdf_line("LCR 99. A RULE", gap=None, size=12.0, bold=True)
    with pytest.raises(LayoutError, match="does not open with a heading in bold type"):
        module.change_paragraphs([_pdf_line("This rule governs all matters.", gap=None)])
    with pytest.raises(LayoutError, match="a heading and no text"):
        module.change_paragraphs([title])
    # Lines that give no sign of where a paragraph starts would all run into one.
    wall = [title, *[_pdf_line("word " * 15 + "end", right=539.0) for _ in range(50)]]
    with pytest.raises(LayoutError, match="not laid out the way this puller reads paragraphs from"):
        module.change_paragraphs(wall)


def test_emergency_changes_are_compared_with_the_rules_own_page():
    module = load(LOCAL_RULES)
    long = "(A) Orders to show cause shall be presented in a manner that either party may see [online](https://www.example.gov/a-long-address)."
    paragraphs = [
        "(2) In probate and receivership~~s and unlawful detainer~~ matters, under title ~~chapter~~ 59~~.18~~ RCW.",
        f"~~{long}~~",
    ]
    struck = module.struck_passages(paragraphs)
    assert struck == ["s and unlawful detainer", long]  # "chapter" and ".18" are too short to look for
    passages = "passages of 12 letters or more that the changes strike out"
    still = "letter for letter, in the rule's page as retrieved, so the page still gives text that the changes take out."
    gone = "letter for letter, in the rule's page as retrieved, so the page may already give the rule with the changes."

    before = ("(2) In probate and receiverships and unlawful detainer matters. (A) Orders to show cause shall be "
              "presented in a manner that either party may see online.")
    assert module.not_in_page(struck, before) == []
    assert module.page_state("LCR 99", struck, before) == f"LCR 99: all 2 {passages} stood, {still}"
    # One letter of a passage differs on the page: the passage does not count.
    nearly = before.replace("manner that either", "manner than either")
    assert module.not_in_page(struck, nearly) == [long]
    assert module.page_state("LCR 99", struck, nearly) == f"LCR 99: 1 of the 2 {passages} stood, {still}"
    after = "(2) In probate and receivership matters, under title 59 RCW."
    assert module.page_state("LCR 99", struck, after) == f"LCR 99: none of the 2 {passages} stood, {gone}"

    one = passages.replace("passages", "passage")
    assert module.page_state("LCR 99", struck[:1], before) == f"LCR 99: the one {one} stood, {still}"
    assert module.page_state("LCR 99", struck[:1], after) == f"LCR 99: the one {one} did not stand, {gone}"
    assert module.page_state("LCR 99", [], before) == (
        "LCR 99: the changes strike out no passage of 12 letters or more, so the rule's page could not be compared with them.")


def _kcsc_rule(module, body):
    page = f'<html><body><main><h1>LCR 99. A Rule</h1><div class="rich-text ">{body}</div><aside>Related</aside></main></body></html>'
    return module.Rule(Source("https://www.example.gov/rules/lcr-99", page), "lcr", "LCR", "LCR 99. A Rule")


def test_a_rules_emergency_notice_names_the_one_file_it_links_to():
    module = load(LOCAL_RULES)
    said = "<p>In accordance with GR 7, the King County Superior Court has adopted emergency changes to LCR 99. The changes can be found here: "
    file = '<a href="https://www.example.gov/-/media/rules/lcr 99.pdf?rev=1&amp;hash=AB">Local Civil Rule 99 - emergency changes</a>'
    text = "<p>(a) Text. See the <a href=\"https://www.example.gov/forms/order.pdf\">form of order</a>.</p>"
    assert module.change_file(_kcsc_rule(module, said + file + "</p>" + text)) == "https://www.example.gov/-/media/rules/lcr%2099.pdf?rev=1&hash=AB"
    # A rule with no notice has no file, whatever its text links to.
    assert module.change_file(_kcsc_rule(module, text)) is None
    # A notice that links to a page, or to two files, names no one file: the changes stay announced and not held.
    page = '<a href="https://www.example.gov/rules/emergency">the emergency rules page</a>'
    assert module.change_file(_kcsc_rule(module, said + page + "</p>" + text)) is None
    assert module.change_file(_kcsc_rule(module, said + file + " and " + file.replace("lcr 99", "lcr 99b") + "</p>" + text)) is None


# ----------------------------------------------------------------------------- UN Charter

UN = "pullers/int/un_charter.py"


def test_un_charter_structure_is_checked_while_parsing():
    un = load(UN)
    page = (
        "<h2>Preamble</h2><h3>WE THE PEOPLES OF THE UNITED NATIONS DETERMINED</h3><p>to save succeeding generations.</p>"
        "<h2>Chapter I: Purposes and Principles</h2><h3>Article 1</h3><p>The Purposes of the United Nations are:</p>"
        "<h3>Article 2</h3><p>The Organization shall act in accordance with the following Principles.</p>"
    )
    lines, chapters, articles = un.parse(page)
    assert (chapters, articles) == (1, 2)
    assert lines == [
        "## Preamble",
        "WE THE PEOPLES OF THE UNITED NATIONS DETERMINED",  # Charter text, not one of our headings
        "to save succeeding generations.",
        "## Chapter I: Purposes and Principles",
        "### Article 1",
        "The Purposes of the United Nations are:",
        "### Article 2",
        "The Organization shall act in accordance with the following Principles.",
    ]
    with pytest.raises(LayoutError, match="Article 3 is out of sequence"):
        un.parse(page.replace("<h3>Article 2</h3>", "<h3>Article 3</h3>"))
    with pytest.raises(LayoutError, match="unexpected division 'Related links'"):
        un.parse(page + "<h2>Related links</h2><p>Footer.</p>")
    with pytest.raises(LayoutError, match="text before the first heading"):
        un.parse("<p>Cookie notice.</p>" + page)


# ----------------------------------------------------------------------------- U.S. Constitution

US = "pullers/us/constitution.py"


def test_us_headings_are_normalised():
    norm = load(US)._norm_heading
    assert norm("Article. I.") == ("article", "Article I")
    assert norm("Section. 2.") == ("section", "Section 2")
    assert norm("AMENDMENT XIV") == ("amendment", "Amendment XIV")
    assert norm("Section 1.") == ("section", "Section 1")
    with pytest.raises(LayoutError, match="unexpected heading"):
        norm("Signers")


def test_us_links_must_point_at_an_amendment():
    link = load(US)._amendment_link
    assert link("/founding-docs/amendments-11-27#toc-amendment-xiv", "three fifths") == "amendments.md#amendment-xiv"
    with pytest.raises(LayoutError, match="unexpected link"):
        link("https://example.com/", "text")


def test_us_unit_pattern():
    unit = re.compile(load(US).UNIT_HEADING)
    assert unit.fullmatch("Article I, Section 8") and unit.fullmatch("Amendment XIV, Section 1")
    assert not unit.fullmatch("Section 8") and not unit.fullmatch("Article I, Section 8. Powers")


# ----------------------------------------------------------------------------- Washington Constitution

WA = "pullers/us/wa/constitution.py"


def test_wa_section_headings():
    wa = load(WA)
    assert wa._section_heading("Article I", "7", "INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED.") == (
        "### Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED"
    )
    assert wa._section_heading("Article IV", "2(a)", "TEMPORARY PERFORMANCE OF JUDICIAL DUTIES") == (
        "### Article IV, Section 2(a). TEMPORARY PERFORMANCE OF JUDICIAL DUTIES"
    )
    assert wa._section_heading("Article II", "1A", "") == "### Article II, Section 1A"
    m = wa._SECTION_ID.match("SECTION 2(a) TEMPORARY PERFORMANCE OF JUDICIAL DUTIES.")
    assert m.groups() == ("2(a)", "TEMPORARY PERFORMANCE OF JUDICIAL DUTIES.")
    assert wa._SECTION_ID.match("SECTION 1A").groups() == ("1A", None)
    unit = re.compile(wa.UNIT_HEADING)
    for heading in ("Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED", "Article IV, Section 2(a). TEMPORARY PERFORMANCE OF JUDICIAL DUTIES", "Article XXVI, First"):
        assert unit.fullmatch(heading), heading
    assert not unit.fullmatch("First")


def test_wa_superseded_text_is_recognised_as_history():
    wa = load(WA)
    assert wa._HISTORY.match("Amendment 34 (1958) \u2014 Art. 1 Section 11 RELIGIOUS FREEDOM \u2014 Absolute freedom")
    assert wa._HISTORY.match("Original text \u2014 Art. 1 Section 11 RELIGIOUS FREEDOM \u2014 Absolute freedom")
    assert not wa._HISTORY.match("Absolute freedom of conscience in all matters of religious sentiment")
    assert wa._NOTE_LABEL.match("NOTES:") and wa._NOTE_LABEL.match("Reviser's note: The section was renumbered.")
    assert wa._AMENDED.search("[AMENDMENT 88, 1993 House Joint Resolution No. 4200, p 3062. Approved November 2, 1993.]").groups() == (
        "88", "November 2, 1993"
    )


# ----------------------------------------------------------------------------- King County Charter

KC = "pullers/us/wa/king-county/charter.py"


def test_charter_section_label_is_the_bold_run_that_opens_the_paragraph():
    kc = load(KC)
    text = "220.10 Composition and Terms of Office. The county council shall consist of nine members."
    assert kc._bold_label(text, ["220.10", "Composition and Terms of Office."]) == "220.10 Composition and Terms of Office."
    # Bold type later in the paragraph is not part of the label.
    assert kc._bold_label(text, ["220.10", "nine members"]) == "220.10"
    assert kc._bold_label(text, []) == ""
    assert kc._SECTION.match("220.10 Composition and Terms of Office.").groups() == ("220.10", "Composition and Terms of Office")
    assert kc._ARTICLE.match("ARTICLE 2 - THE LEGISLATIVE BRANCH").groups() == ("2", "THE LEGISLATIVE BRANCH")


def test_charter_text_is_bounded_by_two_required_headings():
    kc = load(KC)
    page = (
        "<h1>KING COUNTY CHARTER</h1><p>UPDATED: January 10, 2023</p>"
        "<h1>PREAMBLE</h1><p>We, the people.</p>"
        "<h1>ARTICLE 1 - POWERS</h1><p><b>110</b> <b>General Powers.</b> The county has all powers.</p>"
        "<p>(Ord. 1 \u00a7 1, 1968).</p>"
        "<h1>RESOLUTION</h1><p>Not charter text.</p>"
    )
    fragment, lines, articles = kc.parse(page)
    assert lines == [
        "## Preamble",
        "We, the people.",
        "## Article 1 - POWERS",
        "### Section 110. General Powers",
        "The county has all powers.",
        "(Ord. 1 \u00a7 1, 1968).",
    ]
    assert articles == 1 and "Not charter text" not in fragment and "UPDATED" not in fragment
    with pytest.raises(LayoutError, match="PREAMBLE and RESOLUTION headings not found"):
        kc.parse(page.replace("<h1>RESOLUTION</h1>", ""))
    with pytest.raises(LayoutError, match="article 3 found where article 2 was expected"):
        kc.parse(page.replace("<h1>RESOLUTION</h1>", "<h1>ARTICLE 3 - LATER</h1><h1>RESOLUTION</h1>"))
    with pytest.raises(LayoutError, match="section 210 inside article 1"):
        kc.parse(page.replace("<b>110</b>", "<b>210</b>"))


def test_charter_page_date():
    kc = load(KC)
    assert kc._header_date("<html><body><p>UPDATED: January 10, 2023</p><p>CHARTER</p></body></html>") == ("January 10, 2023", "2023-01-10")
    with pytest.raises(LayoutError, match="no UPDATED line"):
        kc._header_date("<html><body><p>CHARTER</p></body></html>")


# ----------------------------------------------------------------------------- King County District Court local rules

KCDC = "pullers/us/wa/king-county/courts/district-court/local_rules.py"


def _kcdc_rule(title, *paragraphs):
    icon = '<span class="material-icons scroll-down-arrow" translate="no">expand_more</span>'
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return f"<div class='card'><h3 class='mb-0 h5'><button>{title} {icon}</button></h3><div class='card-body'>{body}</div></div>"


def test_district_court_rules_are_split_into_sets_rules_and_closing_history():
    kcdc = load(KCDC)
    fragment = (
        "<h2 class=''>Local Administrative Rules</h2>"
        + _kcdc_rule("LARLJ 0.1 - Administration", "(a) GENERAL. The judges set policy.", "[See also LARLJ 0.2.]", "(b) More.",
                     "[Adopted effective January 1, 1991.]")
        + _kcdc_rule("LARLJ 0.2 - Appeals", "[Repealed effective September 1, 2020]")
        + "<h2 class=''>Local Judicial Information System Rules</h2>"
        + _kcdc_rule("Rule 8 - Retention", "Records are kept.", "[Adopted effective September 1, 2020.]", "[Amended effective June 1, 2021.]")
    )
    lines, counts, with_history, bracket_only = kcdc.parse(fragment)
    assert lines == [
        "## Local Administrative Rules",
        "### LARLJ 0.1. Administration",
        "(a) GENERAL. The judges set policy.",
        "[See also LARLJ 0.2.]",  # a bracketed paragraph inside a rule stays where the source has it
        "(b) More.",
        "#### Notes (not operative text)",
        "[Adopted effective January 1, 1991.]",
        "### LARLJ 0.2. Appeals",
        "[Repealed effective September 1, 2020]",  # all the source prints for the rule: its text, not a note
        "## Local Judicial Information System Rules",
        "### Local Judicial Information System Rules, Rule 8. Retention",
        "Records are kept.",
        "#### Notes (not operative text)",
        "[Adopted effective September 1, 2020.]",
        "[Amended effective June 1, 2021.]",
    ]
    assert counts == {"Local Administrative Rules": 2, "Local Judicial Information System Rules": 1}
    assert (with_history, bracket_only) == (2, 1)
    unit = re.compile(kcdc.UNIT_HEADING)
    assert all(unit.fullmatch(line[4:]) for line in lines if line.startswith("### "))
    assert unit.fullmatch("LCRLJ 4(d)(2). Service; Personal in State") and not unit.fullmatch("Rule 8. Retention")


def test_district_court_rules_refuse_a_layout_they_do_not_know():
    kcdc = load(KCDC)
    head = "<h2>Local Civil Rules</h2>"
    with pytest.raises(LayoutError, match="unexpected or repeated set of rules"):
        kcdc.parse("<h2>Local Rules of Something Else</h2>" + _kcdc_rule("LCRLJ 10 - Form", "Text."))
    with pytest.raises(LayoutError, match="unexpected or repeated set of rules"):
        kcdc.parse(head + _kcdc_rule("LCRLJ 10 - Form", "Text.") + head)
    with pytest.raises(LayoutError, match="before any set of rules"):
        kcdc.parse(_kcdc_rule("LCRLJ 10 - Form", "Text."))
    with pytest.raises(LayoutError, match="a rule heading of an unknown shape"):
        kcdc.parse(head + _kcdc_rule("Form of Pleadings", "Text."))
    # The icon's name closes every rule heading. A heading without it is a layout the puller
    # has not seen, and the count of names it leaves out would no longer be the count of rules.
    with pytest.raises(LayoutError, match="a rule heading of an unknown shape"):
        kcdc.parse(head + "<h3>LCRLJ 10 - Form of Pleadings</h3><p>Text.</p>")
    with pytest.raises(LayoutError, match="no text under"):
        kcdc.parse(head + _kcdc_rule("LCRLJ 10 - Form"))
    with pytest.raises(LayoutError, match="text between the heading"):
        kcdc.parse(head + "<p>Stray words.</p>" + _kcdc_rule("LCRLJ 10 - Form", "Text."))


# ----------------------------------------------------------------------------- Seattle Municipal Court local rules

SMC = "pullers/us/wa/seattle/courts/municipal-court/local_rules.py"


def _smc_rule(title, body):
    icon = '<i class="far fa-plus" title="collapsed accordion"></i>'
    return f'<h2 class="accordion-toggle">{icon}<button type="button">{title}</button></h2><div class="content">{body}</div>'


def test_seattle_rules_take_the_courts_designation_and_keep_the_pages_order():
    smc = load(SMC)
    fragment = (
        _smc_rule("SMCLR 8.2.1 MOTIONS",
                  '<p>(a) Filed under <a href="/courts/for-attorneys/local-court-rules">SMCLR 8.4.1</a> and '
                  '<a href="documents/Departments/Court/form (1).docx">the form</a>.</p><p>[Effective June 13, 1989.]</p>')
        + _smc_rule("SMCLR 3.2.1: ELECTRONIC FILING", "<p>Text.</p><p>[Effective May 2, 1988.]</p>")
        + _smc_rule("SMCLR 74 - RULES ON APPEAL", "<p>Text.</p>")
        + _smc_rule("SMCLR 7.3 (k)(1) JUDGMENT (RESTITUTION)", "<p>Text.</p>")
        + _smc_rule("SMCLR 8.4.1 SERVICE, FILING AND SIGNING OF PAPERS", "<p>Text.</p>")
        + _smc_rule("SMCLIR 2.6.1 CONTINUANCES - CONTESTED HEARINGS", "<p>Text.</p>")
    )
    lines, numbers = smc.parse(fragment)
    assert numbers == ["SMCLR 8.2.1", "SMCLR 3.2.1", "SMCLR 74", "SMCLR 7.3 (k)(1)", "SMCLR 8.4.1", "SMCLIR 2.6.1"]
    assert lines[:4] == [
        "### SMCLR 8.2.1. MOTIONS",
        # A link to the page itself whose words are a rule's designation points at that rule
        # here. A relative address is read against the base address the page declares.
        "(a) Filed under [SMCLR 8.4.1](local-rules.md#smclr-8-4-1) and "
        "[the form](https://www.seattle.gov/documents/Departments/Court/form%20%281%29.docx).",
        "#### Notes (not operative text)",
        "[Effective June 13, 1989.]",
    ]
    headings = [line for line in lines if line.startswith("### ")]
    assert headings[1:] == [
        "### SMCLR 3.2.1. ELECTRONIC FILING",
        "### SMCLR 74. RULES ON APPEAL",
        "### SMCLR 7.3 (k)(1). JUDGMENT (RESTITUTION)",
        "### SMCLR 8.4.1. SERVICE, FILING AND SIGNING OF PAPERS",
        "### SMCLIR 2.6.1. CONTINUANCES - CONTESTED HEARINGS",
    ]
    unit = re.compile(smc.UNIT_HEADING)
    assert all(unit.fullmatch(h[4:]) for h in headings)
    assert not unit.fullmatch("SMCLR MOTIONS") and not unit.fullmatch("LCR 7. Civil Motions")


def test_seattle_rules_refuse_a_layout_they_do_not_know():
    smc = load(SMC)
    with pytest.raises(LayoutError, match="rule heading of an unknown shape"):
        smc.parse(_smc_rule("Municipal Court", "<p>Text.</p>"))
    with pytest.raises(LayoutError, match="SMCLR 4.1 appears twice"):
        smc.parse(_smc_rule("SMCLR 4.1 ARRAIGNMENT", "<p>Text.</p>") + _smc_rule("SMCLR 4.1 ARRAIGNMENT", "<p>Text.</p>"))
    with pytest.raises(LayoutError, match="text before the first rule heading"):
        smc.parse("<p>Stray words.</p>" + _smc_rule("SMCLR 4.1 ARRAIGNMENT", "<p>Text.</p>"))
    with pytest.raises(LayoutError, match="SMCLR 4.1: no text"):
        smc.parse(_smc_rule("SMCLR 4.1 ARRAIGNMENT", ""))
    with pytest.raises(LayoutError, match="unexpected scheme"):
        smc.parse(_smc_rule("SMCLR 4.1 ARRAIGNMENT", '<p><a href="mailto:clerk@example.gov">Write</a></p>'))


def test_seattle_rules_put_only_the_closing_brackets_under_notes():
    split = load(SMC).split_notes
    assert split(["(a) Text.", "[Effective May 2, 1988.]"]) == (["(a) Text."], ["[Effective May 2, 1988.]"])
    assert split(["(a) Text.", "[Reserved.]", "(c) More."]) == (["(a) Text.", "[Reserved.]", "(c) More."], [])
    assert split(["(a) Text."]) == (["(a) Text."], [])


# ----------------------------------------------------------------------------- W.D. Wash. local rules (admiralty rules)

WAWD_RULES = "pullers/us/courts/wawd/local_rules.py"


def _admiralty_line(text, indent=72.0, right=540.0, gap=1.8, bold=False):
    """One line laid out the way the admiralty rules file lays its lines out: 12-point type, the lines
    of a paragraph 1.8 points apart, from 72.0 to 540.0."""
    return _pdf_line(text, indent=indent, right=right, gap=gap, size=12.0, bold=bold)


def _centred(text, gap):
    return _admiralty_line(text, indent=200.0, right=410.0, gap=gap, bold=True)


def test_admiralty_rules_take_headings_from_bold_lines_and_paragraphs_from_the_layout():
    module = load(WAWD_RULES)
    lines = [
        _centred("SUPPLEMENTAL ADMIRALTY RULES", gap=None),
        _centred("LAR 100", gap=15.5),
        _centred("TITLE OF THESE RULES", gap=15.6),
        _admiralty_line("These rules have a first line that is set in from the margin, and the", indent=98.4, gap=15.5),
        _admiralty_line("paragraph runs on at the margin and ends short.", right=300.0),
        _centred("LAR102 THROUGH 104", gap=28.6),  # the file prints one identifier without the space
        _centred("RESERVED", gap=15.6),
        _centred("LAR 105", gap=28.7),
        _centred("A CATCHLINE THAT RUNS", gap=15.6),
        _centred("OVER TWO LINES", gap=1.8),
        _admiralty_line("(a) A Caption in Bold Type", right=230.0, gap=15.6, bold=True),
        _admiralty_line("The paragraph under a caption starts on the next line, set in, and", indent=98.4, gap=1.7),
        _admiralty_line("ends with room to spare for the first word of the line below it.", right=504.9),
        # The top of a page: no gap is known there. The caption is in plain type and at the margin,
        # so only the room left on the line above says that it begins a paragraph.
        _admiralty_line("(b) A Caption in Plain Type at the Top of a Page", right=380.0, gap=None),
        _admiralty_line("(1) An item is set in, and its last line on the page runs to the", indent=98.4, gap=1.7),
        _admiralty_line("right edge, so the line at the top of the next page belongs to it and", right=539.9),
        _admiralty_line("ends the item.", right=150.0, gap=None),
        _admiralty_line("(A) A lettered item is set in further.", indent=123.0, right=330.0),
    ]
    body, left_out = module.parse(lines)
    assert body == [
        "### LAR 100. TITLE OF THESE RULES",
        "These rules have a first line that is set in from the margin, and the paragraph runs on at the margin and ends short.",
        "### LAR 102 THROUGH 104. RESERVED",
        "### LAR 105. A CATCHLINE THAT RUNS OVER TWO LINES",
        "(a) A Caption in Bold Type",
        "The paragraph under a caption starts on the next line, set in, and ends with room to spare for the first word of the line below it.",
        "(b) A Caption in Plain Type at the Top of a Page",
        "(1) An item is set in, and its last line on the page runs to the right edge, so the line at the top of the next page belongs to it and ends the item.",
        "(A) A lettered item is set in further.",
    ]
    # The file's own title is passed over, since the document's title carries its words. The one
    # identifier that the file prints in another form than the heading gives it is named.
    assert left_out == ["LAR102 THROUGH 104"]
    unit = re.compile(module.UNIT_HEADING)
    assert all(unit.fullmatch(line[4:]) for line in body if line.startswith("### "))


def test_admiralty_rules_refuse_a_layout_they_do_not_know():
    module = load(WAWD_RULES)
    title = _centred("SUPPLEMENTAL ADMIRALTY RULES", gap=None)
    rule = [_centred("LAR 100", gap=15.5), _centred("TITLE OF THESE RULES", gap=15.6)]
    text = _admiralty_line("These rules have text.", indent=98.4, right=250.0, gap=15.5)
    with pytest.raises(LayoutError, match="gave no lines"):
        module.parse([])
    # The file opens with its own title in bold type. Text or a rule in that place is another file.
    with pytest.raises(LayoutError, match="does not open with its own title"):
        module.parse([_admiralty_line("These rules have text.", gap=None), *rule, text])
    with pytest.raises(LayoutError, match="does not open with its own title"):
        module.parse([_centred("LAR 100", gap=None), _centred("TITLE OF THESE RULES", gap=15.6), text])
    with pytest.raises(LayoutError, match="text before the first rule heading"):
        module.parse([title, _admiralty_line("A paragraph with no rule over it.", indent=98.4, right=300.0, gap=15.5), *rule, text])
    with pytest.raises(LayoutError, match="not followed by a catchline in bold type"):
        module.parse([title, _centred("LAR 100", gap=15.5), text])
    with pytest.raises(LayoutError, match="rule numbers do not increase"):
        module.parse([title, *rule, text, _centred("LAR 100", gap=28.7), _centred("AGAIN", gap=15.6)])
    with pytest.raises(LayoutError, match="rule numbers do not increase"):
        module.parse([title, *rule, text, _centred("LAR 110 THROUGH 108", gap=28.7), _centred("RESERVED", gap=15.6)])
    # Lines that give no sign of where a paragraph starts would all run into one.
    wall = [title, *rule, text, *[_admiralty_line("word " * 15 + "end") for _ in range(50)]]
    with pytest.raises(LayoutError, match="not laid out the way this puller reads paragraphs from"):
        module.parse(wall)


def test_admiralty_rules_take_the_date_the_page_prints_between_the_heading_and_the_link():
    module = load(WAWD_RULES)
    page = (
        '<p><strong>Local Civil Rules</strong><br /> Effective 1/13/2026.</p> <ul> <li><a href="/files/civil.pdf">Local Civil Rules</a></li> </ul> '
        '<p><strong>Local Supplemental Admiralty Rules</strong><br /> Effective of 3/17/2014.</p> '
        '<ul> <li><a href="/files/admiralty.pdf">Local Supplemental Admiralty Rules</a></li> </ul>'
    )
    found = module._EFFECTIVE.search(plain_text(page))
    # The note quotes the words the page prints, so the pattern keeps them whole.
    assert found.group(1) == "Effective of 3/17/2014."
    assert [int(found.group(i)) for i in (2, 3, 4)] == [3, 17, 2014]
    # The date of another set is not taken when this set's own date is gone.
    assert not module._EFFECTIVE.search(plain_text(page.replace(" Effective of 3/17/2014.", "")))
    # The file states no date of its own. A word that states one stops the puller.
    assert module._DATE_WORDS.search("Effective March 17, 2014")
    assert not module._DATE_WORDS.search("service was effected by mail")
