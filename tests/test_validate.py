"""The validator: a clean fixture tree passes, and each rule catches its own violation.

Every case breaks one thing in the fixture tree and names the errors that must result, all of
them: a rule that stays silent fails the case, and so does one that also trips other rules.
"""

import shutil

import pytest
from helpers import LAW, build_tree, corpus, court, document_text, edit_frontmatter, edit_yaml, jur, read_yaml, replace_in

import validate as V
from lib.library import LIBRARY_DIR, NOTES_HEADING, REPO_ROOT, TEXT_HEADING

TRIAL = "xx/north/alpha-county/courts/trial-court"
FULL_AUTHORITY = [{"supports": ["system", "kind", "territory", "divisions", "appeals_to", "rules"], "sources": [LAW]}]


def check(root):
    return V.validate(root / "library", repo_root=root)


# ----------------------------------------------------------------------------- the clean trees


def test_the_fixture_tree_is_valid(tmp_path):
    build_tree(tmp_path)
    assert check(tmp_path) == []


def test_the_real_library_is_valid():
    assert V.validate(LIBRARY_DIR, repo_root=REPO_ROOT) == []


def test_a_missing_library_is_one_error(tmp_path):
    assert V.validate(tmp_path / "library", repo_root=tmp_path) == [f"{tmp_path / 'library'}: library directory missing"]


def test_the_root_jurisdiction_is_required(tmp_path):
    jur(tmp_path / "library", "xx", "country")
    assert check(tmp_path) == ["library/int: root international jurisdiction missing"]


# ----------------------------------------------------------------------------- one break per rule


def touch(rel, text="x\n"):
    def mutate(root):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return mutate


def mkdir(rel):
    return lambda root: (root / rel).mkdir(parents=True)


def remove(rel):
    return lambda root: (root / rel).unlink()


def record(rel, **changes):
    """Edit a jurisdiction.yaml, court.yaml or corpus.yaml under library/."""
    return lambda root: edit_yaml(root / "library" / rel, **changes)


def frontmatter(rel, **changes):
    return lambda root: edit_frontmatter(root / "library" / rel, **changes)


def text(rel, old, new):
    return lambda root: replace_in(root / "library" / rel, old, new)


def both(*mutations):
    def mutate(root):
        for m in mutations:
            m(root)
    return mutate


def divisions(*entries):
    return record("xx/north/courts/appeals/court.yaml", divisions=list(entries))


XX = "xx/jurisdiction.yaml"
NORTH = "xx/north/jurisdiction.yaml"
COUNTY = "xx/north/alpha-county/jurisdiction.yaml"
CITY = "xx/north/alpha-city/jurisdiction.yaml"
SUPREME = "xx/courts/supreme-court/court.yaml"
APPEALS = "xx/north/courts/appeals/court.yaml"
TRIAL_COURT = f"{TRIAL}/court.yaml"
CONST = "xx/corpora/constitution/corpus.yaml"
CONST_DOC = "xx/corpora/constitution/constitution.md"
STUB = "xx/north/corpora/court-rules/corpus.yaml"
RULES = f"{TRIAL}/corpora/local-rules/corpus.yaml"
RULES_DOC = f"{TRIAL}/corpora/local-rules/rules.md"
PLANNED = {"name": "Planned", "level": "state"}
NOTE = {"topic": "hierarchy", "text": "A claim.", "verified": "2026-01-01"}

CASES = {
    # ---- the tree
    "stray file in library/": (touch("library/notes.txt"), ["library/notes.txt: stray file (library/ holds"]),
    "reserved name at the top": (mkdir("library/courts"), ["library/courts: 'courts' is a reserved name"]),
    "stray file in a jurisdiction": (touch("library/xx/notes.md"), ["library/xx/notes.md: stray file in a jurisdiction directory"]),
    "stray file in corpora/": (touch("library/xx/corpora/README.md"), ["library/xx/corpora/README.md: stray file (corpora/ holds only directories)"]),
    "stray file in courts/": (touch("library/xx/courts/list.txt"), ["library/xx/courts/list.txt: stray file (courts/ holds only directories)"]),
    "stray file in a corpus": (
        touch("library/xx/corpora/constitution/source.html"),
        ["library/xx/corpora/constitution/source.html: stray file (a corpus holds corpus.yaml and its documents)"],
    ),
    "README.md in a corpus": (
        touch("library/xx/corpora/constitution/README.md"),
        ["library/xx/corpora/constitution/README.md: stray file (a corpus holds"],
    ),
    "stray file in a court": (touch("library/xx/courts/supreme-court/notes.txt"), ["supreme-court/notes.txt: stray file in a court directory"]),
    "stray directory in a court": (mkdir("library/xx/courts/supreme-court/forms"), ["supreme-court/forms: a court directory holds only court.yaml and corpora/"]),
    "stray file in a court's corpora/": (touch(f"library/{TRIAL}/corpora/x.txt"), ["trial-court/corpora/x.txt: stray file (corpora/ holds only directories)"]),
    "empty courts/": (mkdir("library/xx/north/alpha-city/courts"), ["library/xx/north/alpha-city/courts: empty directory"]),
    "court without a record": (mkdir("library/xx/courts/tax-court"), ["library/xx/courts/tax-court/court.yaml: missing"]),
    "corpus without a record": (mkdir("library/xx/corpora/statutes"), ["library/xx/corpora/statutes/corpus.yaml: missing"]),
    "jurisdiction without a record": (mkdir("library/xx/east"), ["library/xx/east/jurisdiction.yaml: missing"]),
    "directory name with capitals": (
        lambda root: jur(root / "library", "xx/East_Side", "state"),
        ["library/xx/East_Side: directory name must be lowercase", "xx/East_Side/jurisdiction.yaml: id: 'xx/East_Side' does not match"],
    ),
    # ---- jurisdictions
    "jurisdiction id": (record(NORTH, id="xx/nord"), ["id 'xx/nord' does not match path 'xx/north'"]),
    "jurisdiction parent": (record(NORTH, parent="int"), ["parent 'int' should be 'xx'"]),
    "top-level directory is a country": (record(XX, level="state"), ["a top-level directory is a country (level 'country'), got 'state'"]),
    "child of int is supranational": (
        record("int/eu/jurisdiction.yaml", level="country"),
        ["a child of int is a supranational body", "member_of 'int/eu' is not a supranational body"],
    ),
    "country level below the top": (record(NORTH, level="country"), ["level 'country' cannot be used at this depth"]),
    "root level": (record("int/jurisdiction.yaml", level="country"), ["level must be 'international' for int"]),
    "within a missing place": (record(CITY, within=["xx/north/beta-county"]), ["within 'xx/north/beta-county' is not a jurisdiction in the library"]),
    "within an ancestor": (record(CITY, within=["xx/north"]), ["within 'xx/north' is this jurisdiction or one of its ancestors"]),
    "within a place inside it": (
        record(COUNTY, within=["xx/north/alpha-city"]),
        ["alpha-county/jurisdiction.yaml: within 'xx/north/alpha-city' lies inside", "alpha-city/jurisdiction.yaml: within 'xx/north/alpha-county' lies inside"],
    ),
    "within a descendant": (record(NORTH, within=["xx/north/alpha-county"]), ["within 'xx/north/alpha-county' lies inside this jurisdiction"]),
    "member of a missing body": (record(XX, member_of=["int/nato"]), ["member_of 'int/nato' is not a jurisdiction in the library"]),
    "member of a place that is not a body": (record(NORTH, member_of=["xx/north/alpha-county"]), ["member_of 'xx/north/alpha-county' is not a supranational body"]),
    "member of an ancestor": (record(XX, member_of=["int"]), ["member_of 'int' is this jurisdiction or one of its ancestors"]),
    "planned child that is not a child": (
        record(XX, children_planned=[{"id": "xx/north/gamma-county", **PLANNED}]),
        ["children_planned 'xx/north/gamma-county' is not a direct child of 'xx'"],
    ),
    "planned child with a reserved name": (record(XX, children_planned=[{"id": "xx/courts", **PLANNED}]), ["children_planned 'xx/courts' uses a reserved name"]),
    "planned child that exists": (record(XX, children_planned=[{"id": "xx/north", **PLANNED}]), ["children_planned 'xx/north' already exists; remove it from the list"]),
    "planned child listed twice": (
        record(XX, children_planned=[{"id": "xx/south", **PLANNED}, {"id": "xx/south", **PLANNED}]),
        ["children_planned lists 'xx/south' twice"],
    ),
    "planned grandchild of int": (
        record("int/jurisdiction.yaml", children_planned=[{"id": "yy/zz", **PLANNED}]),
        ["children_planned 'yy/zz' is not a direct child of 'int'"],
    ),
    "note citing a missing heading": (
        record(XX, notes=[{**NOTE, "sources": ["xx/corpora/constitution/constitution#article-ix-section-9"]}]),
        ["notes[0]: source 'xx/corpora/constitution/constitution#article-ix-section-9': no heading with anchor 'article-ix-section-9'"],
    ),
    "note citing a missing document": (
        record(XX, notes=[{**NOTE, "sources": ["xx/corpora/constitution/amendments#amendment-i"]}]),
        ["notes[0]: source 'xx/corpora/constitution/amendments#amendment-i': document 'xx/corpora/constitution/amendments' does not exist"],
    ),
    "note citing a plain http URL": (record(XX, notes=[{**NOTE, "sources": ["http://law.example.gov/"]}]), ["notes[0]: source 'http://law.example.gov/': use an https URL"]),
    "note citing a path outside the library": (record(XX, notes=[{**NOTE, "sources": ["../tools/validate.py"]}]), ["notes[0]: source '../tools/validate.py': not a library path"]),
    "jurisdiction missing a required field": (record(NORTH, name=...), ["xx/north/jurisdiction.yaml: (root): 'name' is a required property"]),
    "jurisdiction with an unknown field": (record(NORTH, summary="A state."), ["xx/north/jurisdiction.yaml: (root): Additional properties are not allowed ('summary' was unexpected)"]),
    # ---- courts
    "court id": (record(SUPREME, id="xx/courts/high-court"), ["id 'xx/courts/high-court' does not match path 'xx/courts/supreme-court'"]),
    "court jurisdiction": (record(TRIAL_COURT, jurisdiction="xx/north"), ["jurisdiction 'xx/north' should be 'xx/north/alpha-county'"]),
    "court system that does not exist": (record(SUPREME, system="yy"), ["system 'yy' is not a jurisdiction in the library"]),
    "court system that does not apply there": (
        record(TRIAL_COURT, system="xx/north/alpha-city"),
        [
            "system 'xx/north/alpha-city' is not 'xx/north/alpha-county' or a jurisdiction whose law applies there",
            "territory 'xx/north/alpha-county' lies outside the court's system 'xx/north/alpha-city'",
        ],
    ),
    "territory that does not exist": (record(SUPREME, territory=["xx", "yy"]), ["territory 'yy' is not a jurisdiction in the library"]),
    "territory outside the system": (record(APPEALS, territory=["xx"]), ["territory 'xx' lies outside the court's system 'xx/north'"]),
    "division listed twice": (
        divisions({"name": "First Division", "territory": ["xx/north/alpha-county"]}, {"name": "First Division", "territory": [], "territory_note": "Beta County."}),
        ["division 'First Division' is listed twice"],
    ),
    "division territory outside the system": (
        divisions({"name": "First Division", "territory": ["xx"], "territory_note": "Beta County."}),
        ["division 'First Division' territory 'xx' lies outside the court's system 'xx/north'"],
    ),
    "open territory without a note": (
        divisions({"name": "First Division", "territory": ["xx/north/alpha-county"]}, {"name": "Second Division", "territory": []}),
        ["territory_complete is false, so territory_note must name the places not held"],
    ),
    "appeal to itself": (
        record(SUPREME, appeals_to=[{"court": "xx/courts/supreme-court", "route": "Rehearing."}], authority=FULL_AUTHORITY),
        ["appeals_to[0] is the court itself"],
    ),
    "appeal to a missing court": (
        record(SUPREME, appeals_to=[{"court": "xx/courts/privy-council", "route": "By leave."}], authority=FULL_AUTHORITY),
        ["appeals_to[0] court 'xx/courts/privy-council' is not a court in the library"],
    ),
    "rule set that does not exist": (
        record(SUPREME, rules=[{"ref": "xx/corpora/civil-rules", "scope": "All."}], authority=FULL_AUTHORITY),
        ["rules[0] ref 'xx/corpora/civil-rules' is not a corpus in the library"],
    ),
    "rule set that is a document, not a corpus": (
        record(SUPREME, rules=[{"ref": "xx/corpora/constitution/constitution", "scope": "All."}], authority=FULL_AUTHORITY),
        ["rules[0] ref 'xx/corpora/constitution/constitution' is not a corpus in the library"],
    ),
    "rule set listed twice": (
        record(APPEALS, rules=[{"ref": "xx/north/corpora/court-rules", "scope": "A."}, {"ref": "xx/north/corpora/court-rules", "scope": "B."}]),
        ["rules lists a corpus twice"],
    ),
    "court's own rules left out of rules": (
        record(TRIAL_COURT, rules=[{"ref": "xx/north/corpora/court-rules", "scope": "Statewide rules."}]),
        [f"the court's own rule corpus '{TRIAL}/corpora/local-rules' is not listed in rules"],
    ),
    "authority that skips a field": (
        record(TRIAL_COURT, authority=[{"supports": ["system", "kind", "territory", "rules"], "sources": [LAW]}]),
        ["no authority entry supports 'appeals_to'"],
    ),
    "authority citing a missing heading": (
        record(SUPREME, authority=[{"supports": ["system", "kind", "territory"], "sources": ["xx/corpora/constitution/constitution#article-ix"]}]),
        ["authority[0]: source 'xx/corpora/constitution/constitution#article-ix': no heading with anchor"],
    ),
    "court note citing a missing heading": (
        record(TRIAL_COURT, notes=[{**NOTE, "topic": "filing", "sources": [f"{TRIAL}/corpora/local-rules/rules#lr-9"]}]),
        ["trial-court/court.yaml: notes[0]: source"],
    ),
    "court missing a required field": (record(SUPREME, verified=...), ["supreme-court/court.yaml: (root): 'verified' is a required property"]),
    # ---- corpora
    "corpus id": (record(CONST, id="xx/corpora/basic-law"), ["id 'xx/corpora/basic-law' does not match path 'xx/corpora/constitution'"]),
    "corpus jurisdiction": (record(CONST, jurisdiction="xx/north"), ["corpus.yaml: jurisdiction 'xx/north' should be 'xx'"]),
    "court-owned corpus without its court": (record(RULES, court=...), [f"corpus.yaml: court None should be '{TRIAL}'"]),
    "jurisdiction corpus naming a court": (record(CONST, court="xx/courts/supreme-court"), ["corpus.yaml: court 'xx/courts/supreme-court' should be None"]),
    "listed document that is missing": (record(CONST, documents=["constitution.md", "amendments.md"]), ["listed document 'amendments.md' not found"]),
    "document that is not listed": (
        lambda root: (root / "library/xx/corpora/constitution/extra.md").write_text(
            document_text("xx/corpora/constitution", "extra", "### Article I, Section 9. Extra\n\nText.\n"), encoding="utf-8"
        ),
        ["library/xx/corpora/constitution/extra.md: not listed in corpus.yaml"],
    ),
    "complete corpus without documents": (record(STUB, status="complete"), ["status 'complete' but no documents"]),
    "stub that holds documents": (record(CONST, status="stub"), ["status 'stub' but the corpus holds documents"]),
    "text under an unknown licence": (
        record(CONST, license={"status": "unknown", "basis": "unknown"}),
        ["documents under license status 'unknown' need license.needs_review: true"],
    ),
    "pointer-only corpus holding text": (
        record(CONST, license={"status": "restricted-pointer-only", "basis": "none"}),
        ["a restricted-pointer-only corpus must not hold documents", "a restricted-pointer-only corpus is always status 'stub'"],
    ),
    "open licence with no basis": (
        record(CONST, license={"status": "public-domain", "basis": "none"}),
        ["license status 'public-domain' needs a basis that says why the text may be held, not 'none'"],
    ),
    "puller at the wrong path": (
        record(CONST, puller="pullers/xx/const.py"),
        ["puller 'pullers/xx/const.py' should be 'pullers/xx/constitution.py'", "pullers/xx/constitution.py: no corpus names this puller"],
    ),
    "puller that does not exist": (remove("pullers/xx/constitution.py"), ["puller 'pullers/xx/constitution.py' does not exist"]),
    "text without a puller": (
        record(CONST, puller=...),
        ["a corpus that holds documents needs puller", "pullers/xx/constitution.py: no corpus names this puller"],
    ),
    "text without a retrieval date": (record(CONST, retrieved=...), ["a corpus that holds documents needs retrieved"]),
    "text without a text status": (record(CONST, text_status=...), ["a corpus that holds documents needs text_status"]),
    "puller no corpus names": (touch("pullers/xx/statutes.py"), ["pullers/xx/statutes.py: no corpus names this puller"]),
    "unit_heading that is not a pattern": (record(CONST, unit_heading="^(Article"), ["corpus.yaml: unit_heading is not a valid regular expression"]),
    "corpus missing a required field": (record(STUB, authority=...), ["court-rules/corpus.yaml: (root): 'authority' is a required property"]),
    # ---- documents
    "document without frontmatter": (
        lambda root: (root / "library" / CONST_DOC).write_text(
            (root / "library" / CONST_DOC).read_text(encoding="utf-8").split("---\n", 2)[2], encoding="utf-8"
        ),
        ["constitution.md: missing or unparseable YAML frontmatter"],
    ),
    "document id": (frontmatter(CONST_DOC, id="xx/corpora/constitution/const"), ["id 'xx/corpora/constitution/const' should be 'xx/corpora/constitution/constitution'"]),
    "document corpus": (frontmatter(CONST_DOC, corpus="xx/corpora/basic-law"), ["corpus 'xx/corpora/basic-law' should be 'xx/corpora/constitution'"]),
    "document jurisdiction": (frontmatter(CONST_DOC, jurisdiction="xx/north"), ["constitution.md: jurisdiction 'xx/north' should be 'xx'"]),
    "document court": (frontmatter(RULES_DOC, court=...), [f"rules.md: court None should be '{TRIAL}'"]),
    "document type": (frontmatter(CONST_DOC, type="statute"), ["type 'statute' should be the corpus type 'constitution'"]),
    "document that is not verbatim": (
        frontmatter(CONST_DOC, verbatim=False),
        ["constitution.md: verbatim must be true; the library holds no paraphrased text"],
    ),
    "document over the size cap": (
        lambda root: (root / "library" / CONST_DOC).open("a", encoding="utf-8").write("The seat of government.\n" * 50_000),
        ["bytes is over the 1,048,576 byte cap; split the document"],
    ),
    "document with a wrong unit count": (frontmatter(CONST_DOC, units=4), ["units is 4 but the document has 3 ### headings"]),
    "document with leftover markup": (
        text(CONST_DOC, "The judicial power is vested", "The judicial power is <b>vested</b>"),
        ["constitution.md: line 37: leftover HTML tag '<b>'"],  # the line of the file, counting its frontmatter
    ),
    "unit heading that does not fit the corpus": (
        text(RULES_DOC, "### LR 2(a). Filing", "### Rule 2(a). Filing"),
        ["rules.md: line 30: heading 'Rule 2(a). Filing' does not match unit_heading", "court.yaml: notes[0]: source"],
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_one_break_gives_its_errors(name, tmp_path):
    mutate, expected = CASES[name]
    build_tree(tmp_path)
    mutate(tmp_path)
    errors = check(tmp_path)
    assert len(errors) == len(expected), errors
    for fragment in expected:
        assert any(fragment in e for e in errors), (fragment, errors)


def test_unknown_licence_is_allowed_while_flagged_for_review(tmp_path):
    build_tree(tmp_path)
    edit_yaml(tmp_path / "library" / CONST, license={"status": "unknown", "basis": "unknown", "needs_review": True})
    assert check(tmp_path) == []


def test_a_pointer_only_stub_is_valid(tmp_path):
    build_tree(tmp_path)
    edit_yaml(tmp_path / "library" / STUB, license={"status": "restricted-pointer-only", "basis": "none"})
    assert check(tmp_path) == []


def test_int_may_plan_countries_and_bodies(tmp_path):
    build_tree(tmp_path)
    planned = [{"id": "int/coe", "name": "Council", "level": "supranational"}, {"id": "yy", "name": "Wyland", "level": "country"}]
    edit_yaml(tmp_path / "library/int/jurisdiction.yaml", children_planned=planned)
    assert check(tmp_path) == []


def test_a_new_court_and_corpus_keep_the_tree_valid(tmp_path):
    lib = build_tree(tmp_path)
    corpus(tmp_path, "xx/north/courts/appeals/corpora/orders", type="court-order", title="General Orders")
    court(lib, "xx/north/alpha-city/courts/municipal-court", "xx/north", "trial-limited", ["xx/north/alpha-city"])
    assert check(tmp_path) == []


def test_main_checks_a_library_against_the_pullers_beside_it(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert V.main([str(lib)]) == 0
    assert capsys.readouterr().out == "OK: 6 jurisdiction(s), 3 court(s), 3 corpora, 2 document(s) valid.\n"
    shutil.rmtree(tmp_path / "pullers")
    assert V.main([str(lib)]) == 1
    out = capsys.readouterr().out
    assert "ERROR library/xx/corpora/constitution/corpus.yaml: puller 'pullers/xx/constitution.py' does not exist" in out
    assert "2 error(s) in 6 jurisdiction(s)" in out


# ----------------------------------------------------------------------------- the body checks

FM = {"title": "Code", "divisions": 1, "units": 2}
UNIT = r"^Section \d+\. .+$"
BODY = """\
# Code

## Chapter 1

### Section 1. Scope

Text of section 1.

### Section 2. Terms

Text of section 2.
"""


def problems(body=BODY, unit=UNIT, **fm):
    return V.body_problems(body, {**FM, **fm}, unit)


def test_a_clean_body_has_no_problems():
    assert problems() == []


def test_title_rules():
    assert problems(BODY.replace("# Code\n", "")) == ["expected exactly one '# ' title, found 0"]
    assert problems(BODY + "\n# Code\n") == ["expected exactly one '# ' title, found 2"]
    assert problems("## Chapter 1\n\n# Code\n\n### Section 1. Scope\n\n### Section 2. Terms\n") == ["the '# ' title must be the first heading"]
    assert problems(title="Statutes") == ["title heading 'Code' differs from frontmatter title 'Statutes'"]


def test_anchors_are_unique_across_divisions_and_units():
    twice = BODY.replace("### Section 2. Terms", "### Section 1. Definitions")
    assert problems(twice) == ["line 9: anchor 'section-1' repeats the heading on line 5"]
    clash = BODY.replace("## Chapter 1", "## Section 1")
    assert problems(clash) == ["line 5: anchor 'section-1' repeats the heading on line 3"]


def test_units_must_match_the_corpus_pattern():
    assert problems(BODY.replace("### Section 2. Terms", "### Sec. 2 Terms")) == ["line 9: heading 'Sec. 2 Terms' does not match unit_heading"]
    assert problems(unit=None) == ["line 5: the document has ### headings but the corpus has no unit_heading"]
    # A pattern that does not compile is the corpus's error, reported there.
    assert problems(unit="^(Section") == []


def test_counts_must_equal_the_headings():
    assert problems(divisions=2) == ["divisions is 2 but the document has 1 ## headings"]
    assert problems(units=None) == ["units is None but the document has 2 ### headings"]


def test_only_two_minor_headings_exist():
    notes = BODY.replace("Text of section 1.", f"Text of section 1.\n\n#### {NOTES_HEADING}\n\nAmended 1999.")
    assert problems(notes) == []
    lead = BODY.replace("Text of section 1.", f"#### {NOTES_HEADING}\n\nSuspended.\n\n#### {TEXT_HEADING}\n\nText of section 1.")
    assert problems(lead) == []
    assert problems(BODY.replace("Text of section 1.", "#### History\n\nAmended 1999.")) == [
        f"line 7: '#### History' is not allowed; the only #### headings are '{NOTES_HEADING}' and '{TEXT_HEADING}'"
    ]
    orphan = BODY.replace("Text of section 1.", f"#### {TEXT_HEADING}\n\nText of section 1.")
    assert problems(orphan) == [f"line 7: '#### {TEXT_HEADING}' must follow a notes heading in the same unit"]
    # A notes heading in one unit does not license a text heading in the next.
    carried = notes.replace("Text of section 2.", f"#### {TEXT_HEADING}\n\nText of section 2.")
    assert problems(carried) == [f"line 15: '#### {TEXT_HEADING}' must follow a notes heading in the same unit"]
    assert problems(BODY + "\n##### Deep\n") == ["line 13: heading level 5 is not used in library documents"]


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        ("A fee of <del>$20</del> applies.", "leftover HTML tag '<del>'"),
        ("See <a href=\"/x\">the rule</a>.", "leftover HTML tag '<a href=\"/x\">'"),
        ("Line one<br/>line two", "leftover HTML tag '<br/>'"),
        ("Smith &amp; Jones", "leftover HTML entity '&amp;'"),
        ("Section&#167;5", "leftover HTML entity '&#167;'"),
        ("Art.&nbsp;1", "leftover HTML entity '&nbsp;'"),
        ("Art.\u00a01", "no-break space (U+00A0)"),
        ("co\u00adoperate", "soft hyphen (U+00AD)"),
        ("zero\u200bwidth", "zero width space (U+200B)"),
        ("\ufeffStart", "byte order mark (U+FEFF)"),
        ("caf\ufffd", "replacement character (the source was decoded with the wrong encoding) (U+FFFD)"),
        ("form\x0cfeed", "control or private-use character U+000C"),
        ("tab\tstop", "control or private-use character U+0009"),
        ("line\u2028separator", "line separator (U+2028)"),
        ("para\u2029graph", "paragraph separator (U+2029)"),
        ("private \ue000 use", "control or private-use character U+E000"),
    ],
)
def test_leftovers_from_the_source_format_are_caught(line, problem):
    assert problems(BODY.replace("Text of section 2.", line)) == [f"line 11: {problem}"]


def test_one_tag_is_reported_per_line_and_every_entity():
    assert problems(BODY.replace("Text of section 2.", "<b>A</b> &amp; <i>B</i> &lt; C")) == [
        "line 11: leftover HTML tag '<b>'",
        "line 11: leftover HTML entity '&amp;'",
        "line 11: leftover HTML entity '&lt;'",
    ]


def test_line_numbers_are_the_file_lines():
    bad = BODY.replace("### Section 2. Terms", "### Sec. 2 Terms").replace("Text of section 2.", "Text&nbsp;2.")
    assert V.body_problems(bad, FM, UNIT, first_line=21) == [
        "line 29: heading 'Sec. 2 Terms' does not match unit_heading",
        "line 31: leftover HTML entity '&nbsp;'",
    ]


def test_carriage_returns_are_reported_once():
    assert problems(BODY.replace("\n", "\r\n")) == [
        "carriage returns in the text; documents end their lines with a line feed only"
    ]


@pytest.mark.parametrize(
    "line",
    [
        "The fee is < $5 and > $1.",  # comparison signs are text
        "Smith & Jones; AT&T; R&D;",  # an ampersand that is not an entity
        "See &sect 5 and &c.",  # no closing semicolon, or not an entity name
        "Text <as amended> stays.",  # angle brackets around words that are not tags
        "A [link](https://law.example.gov/a?b=1&c=2) and ~~struck~~ text.",
        "Accents and symbols: caf\u00e9, \u00a7 5, \u201cquoted\u201d, 1 \u2013 2.",  # typographic characters are text
        "Filing | Fee",
    ],
)
def test_ordinary_text_is_not_mistaken_for_leftovers(line):
    assert problems(BODY.replace("Text of section 2.", line)) == []
