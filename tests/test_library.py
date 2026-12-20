"""The tree model: IDs, anchors, references, relations."""

import pytest
from helpers import build_tree, court, jur

from lib.library import (
    all_courts,
    anchor,
    ancestors,
    applicable,
    court_relations,
    courts_serving,
    load_tree,
    owner_of,
    parse_headings,
    puller_path,
    read_document,
    resolve_ref,
    section_lines,
    slugify,
    split_frontmatter,
)

TRIAL = "xx/north/alpha-county/courts/trial-court"


@pytest.mark.parametrize(
    "heading, expected",
    [
        ("Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED", "article-i-section-7"),
        ("Section 230.40. Referendum", "section-230-40"),
        ("Chapter VII: Action with Respect to Threats to the Peace", "chapter-vii"),
        ("Article 2 - THE LEGISLATIVE BRANCH", "article-2"),
        ("LCR 7. Civil Motions", "lcr-7"),
        ("LCR 4.2. Pretrial Conferences", "lcr-4-2"),
        ("LGR 2(d). Judicial Day", "lgr-2-d"),
        ("Article 51", "article-51"),
        ("Amendment XIV, Section 1", "amendment-xiv-section-1"),
        ("Preamble", "preamble"),
    ],
)
def test_anchor_is_the_slug_of_the_identifier(heading, expected):
    assert anchor(heading) == expected


def test_anchor_survives_a_change_of_catchline():
    assert anchor("Section 5. Old title") == anchor("Section 5. A different title")


def test_slugify_handles_unicode_and_punctuation():
    assert slugify("  Île-de-France / Région  ") == "île-de-france-région"


def test_parse_headings_levels_and_lines():
    heads = parse_headings("# T\n\ntext\n## A\n### A, 1. X\n#### Text\n#not a heading\n")
    assert [(h.level, h.text, h.line) for h in heads] == [(1, "T", 1), (2, "A", 4), (3, "A, 1. X", 5), (4, "Text", 6)]


def test_split_frontmatter_turns_dates_into_strings():
    fm, body = split_frontmatter("---\nretrieved: 2026-12-19\n---\n\n# T\n")
    assert fm == {"retrieved": "2026-12-19"}
    assert body.strip() == "# T"
    assert split_frontmatter("# no frontmatter\n") == (None, "# no frontmatter\n")


def test_owner_of_and_puller_path():
    assert owner_of("us/wa/corpora/constitution") == ("us/wa", None)
    assert owner_of("us/courts/wawd/corpora/local-rules/lcr") == ("us", "us/courts/wawd")
    assert puller_path("int/corpora/un-charter") == "pullers/int/un_charter.py"
    assert puller_path("us/wa/king-county/corpora/charter") == "pullers/us/wa/king-county/charter.py"
    assert puller_path("us/courts/wawd/corpora/local-rules") == "pullers/us/courts/wawd/local_rules.py"


def test_load_tree_reads_courts_and_their_corpora(tmp_path):
    tree = load_tree(build_tree(tmp_path))
    assert sorted(tree) == ["int", "int/eu", "xx", "xx/north", "xx/north/alpha-city", "xx/north/alpha-county"]
    assert tree["int"].children == ["int/eu", "xx"]
    county = tree["xx/north/alpha-county"]
    assert [c.id for c in county.courts] == [TRIAL]
    assert [c.id for c in county.all_corpora()] == [f"{TRIAL}/corpora/local-rules"]
    assert county.courts[0].corpora[0].court == TRIAL
    assert set(all_courts(tree)) == {"xx/courts/supreme-court", "xx/north/courts/appeals", TRIAL}


def test_resolve_ref(tmp_path):
    lib = build_tree(tmp_path)
    doc = "xx/corpora/constitution/constitution"
    for ref in ("xx/north", TRIAL, "xx/corpora/constitution", doc, f"{doc}#article-i-section-2", f"{doc}#article-ii"):
        assert resolve_ref(ref, lib) is None, ref
    assert "no heading with anchor" in resolve_ref(f"{doc}#article-i-section-9", lib)
    assert "does not exist" in resolve_ref("xx/corpora/constitution/missing#article-i", lib)
    assert "does not exist" in resolve_ref("xx/west", lib)
    assert resolve_ref("../etc/passwd", lib) == "not a library path"
    assert resolve_ref("/etc/passwd", lib) == "not a library path"


def test_section_lines_with_and_without_notes(tmp_path):
    lib = build_tree(tmp_path)
    _, body = read_document(lib / "xx/corpora/constitution/constitution.md")
    full = section_lines(body, "article-i-section-1")
    assert full[0] == "### Article I, Section 1. Powers"
    assert "Amended 1900. Original text: All power is in the people." in full
    operative = section_lines(body, "article-i-section-1", notes=False)
    assert operative == ["### Article I, Section 1. Powers", "", "All power is inherent in the people."]
    # A division runs to the next division and includes its units.
    assert section_lines(body, "article-i")[-1] == "The judicial power is vested in the courts."
    assert section_lines(body, "nope") is None


def test_section_lines_text_heading_resumes_operative_text():
    body = (
        "### R 1. A\n\n#### Notes (not operative text)\n\nA notice.\n\n#### Text\n\nThe rule.\n\n"
        "#### Notes (not operative text)\n\n[Adopted 2020.]\n\n### R 2. B\n\nNext.\n"
    )
    assert section_lines(body, "r-1", notes=False) == ["### R 1. A", "", "The rule."]
    assert "A notice." in section_lines(body, "r-1")


def test_applicable_orders_self_within_ancestors_members(tmp_path):
    tree = load_tree(build_tree(tmp_path))
    assert ancestors("xx/north/alpha-city", tree) == ["xx/north", "xx", "int"]
    assert applicable("xx/north/alpha-city", tree) == [
        {"id": "xx/north/alpha-city", "relation": "self"},
        {"id": "xx/north/alpha-county", "relation": "within"},
        {"id": "xx/north", "relation": "ancestor"},
        {"id": "xx", "relation": "ancestor"},
        {"id": "int", "relation": "ancestor"},
        {"id": "int/eu", "relation": "member"},
    ]
    assert applicable("int", tree) == [{"id": "int", "relation": "self"}]
    assert applicable("nowhere", tree) == []


def test_courts_serving_goes_system_by_system_lowest_first(tmp_path):
    tree = load_tree(build_tree(tmp_path))
    assert courts_serving("xx/north/alpha-county", tree) == [
        {"court": TRIAL, "via": "xx/north/alpha-county"},
        {"court": "xx/north/courts/appeals", "via": "xx/north/alpha-county", "divisions": ["First Division"]},
        {"court": "xx/courts/supreme-court", "via": "xx"},
    ]
    # A city picks up its county's courts through ``within``.
    assert [e["court"] for e in courts_serving("xx/north/alpha-city", tree)] == [
        TRIAL, "xx/north/courts/appeals", "xx/courts/supreme-court",
    ]
    assert courts_serving("xx/north/alpha-city", tree)[1]["divisions"] == ["First Division"]


def test_a_places_own_court_comes_before_another_court_of_the_same_kind(tmp_path):
    """A city court and the county's court can be of one kind. The city's own court is listed
    first for the city, whatever the two IDs are."""
    lib = build_tree(tmp_path)
    kind = load_tree(lib)["xx/north/alpha-county"].courts[0].meta["kind"]
    own = "xx/north/zeta-city/courts/city-court"
    jur(lib, "xx/north/zeta-city", "municipality", name="Zeta City", within=["xx/north/alpha-county"])
    court(lib, own, "xx/north", kind, ["xx/north/zeta-city"])
    tree = load_tree(lib)
    assert TRIAL < own  # the order of the IDs alone would put the county's court first
    assert courts_serving("xx/north/zeta-city", tree)[:2] == [
        {"court": own, "via": "xx/north/zeta-city"},
        {"court": TRIAL, "via": "xx/north/alpha-county"},
    ]
    assert [e["court"] for e in courts_serving("xx/north/alpha-county", tree)][0] == TRIAL


def test_court_with_divisions_but_no_matching_division_says_so(tmp_path):
    tree = load_tree(build_tree(tmp_path))
    state = courts_serving("xx/north", tree)
    assert state[0] == {"court": "xx/north/courts/appeals", "via": "xx/north", "divisions": []}
    assert state[1] == {"court": "xx/courts/supreme-court", "via": "xx"}


def test_courts_within_lists_courts_of_the_applicable_systems_only(tmp_path):
    tree = load_tree(build_tree(tmp_path))
    _, within = court_relations(tree)
    assert within["xx/north"] == [TRIAL]
    # The state's courts are not courts of the country's system, so the country does not list them.
    assert within["xx"] == []
    assert within["xx/north/alpha-county"] == []
    assert within["int"] == []
