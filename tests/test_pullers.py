"""The pullers in the repository: each agrees with the corpus it fills, and the pure parsing
helpers behave. No test here touches the network."""

import importlib.util
import re

import pytest

from lib.library import LIBRARY_DIR, REPO_ROOT, load_yaml, puller_path
from lib.pull import LayoutError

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
