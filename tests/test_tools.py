"""The maintainer tools: the coverage report, the scaffolders, and the lookup tool.

The last tests scaffold a corpus, fill in the generated puller, and run it as a separate
program against a page held in the development cache."""

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
import yaml
from conftest import FakeResponse, make_pdf
from helpers import build_tree, corpus, edit_yaml, jur, read_yaml

import build_index
import check_unit
import coverage_report
import lookup
import new_corpus
import new_court
import new_jurisdiction
import new_puller
import probe
import validate
from lib import pull
from lib.library import REPO_ROOT, read_document

TRIAL = "xx/north/alpha-county/courts/trial-court"
APPEALS = "xx/north/courts/appeals"
PAGE = (Path(__file__).parent / "fixtures" / "statute.html").read_text(encoding="utf-8")
URL = "https://law.example.gov/code"


def check(root):
    return validate.validate(root / "library", repo_root=root)


# ----------------------------------------------------------------------------- coverage report


def test_coverage_report_on_the_fixture_tree(tmp_path):
    lib = build_tree(tmp_path)
    report = coverage_report.report(lib, today=date(2026, 6, 1))
    assert report["incomplete_corpora"] == [
        {"corpus": "xx/north/corpora/court-rules", "status": "stub", "type": "court-rule", "puller": None, "coverage_notes": None}
    ]
    assert report["courts_without_rules"] == [
        {"court": "xx/courts/supreme-court", "name": "Supreme Court", "rules": 0, "not_pulled": []},
        {"court": APPEALS, "name": "Appeals", "rules": 1, "not_pulled": ["xx/north/corpora/court-rules"]},
        {"court": TRIAL, "name": "Trial Court", "rules": 2, "not_pulled": ["xx/north/corpora/court-rules"]},
    ]
    assert report["courts_territory_open"] == [{"court": APPEALS, "name": "Appeals", "notes": ["Beta County."]}]
    # The country has only a court of last resort of its own; its bodies above it are not expected to have trial courts.
    assert report["no_trial_court"] == [{"jurisdiction": "xx", "name": "Exland"}]
    assert report["planned_jurisdictions"] == [{"parent": "xx", "id": "xx/south", "name": "South", "level": "state"}]
    assert [e["jurisdiction"] for e in report["empty_jurisdictions"]] == ["int", "int/eu", "xx/north/alpha-city"]
    assert report["license_review"] == report["stale_corpora"] == report["stale_records"] == report["unfinished_metadata"] == []


def test_coverage_report_lists_a_territory_note_that_names_a_place_the_library_holds(tmp_path):
    lib = build_tree(tmp_path)
    record = lib / APPEALS / "court.yaml"

    def divisions(note, territory=()):
        first, second = read_yaml(record)["divisions"]
        edit_yaml(record, divisions=[first, {**second, "territory_note": note, "territory": list(territory)}])

    def listed():
        return coverage_report.report(lib)["territory_notes_to_update"]

    # The Second Division waits for Beta County, which the library does not hold.
    assert listed() == []
    # The place is added, and nobody touches the court's record.
    jur(lib, "xx/north/beta-county", "county", name="Beta County")
    assert listed() == [{"court": APPEALS, "division": "Second Division", "jurisdiction": "xx/north/beta-county", "name": "Beta County"}]
    line = "- xx/north/courts/appeals, Second Division: the note names Beta County (xx/north/beta-county), which its territory does not list"
    assert line in coverage_report.render_text(coverage_report.report(lib), 180)
    # A note that lists counties by their short names is read too, as whole words only.
    divisions("Beta, Gamma and Delta counties.")
    assert [entry["jurisdiction"] for entry in listed()] == ["xx/north/beta-county"]
    divisions("Betamax County and Alphabeta County.")
    assert listed() == []
    # Once the place is in the territory, the note may go on naming it.
    divisions("Beta County.", territory=["xx/north/beta-county"])
    assert listed() == []
    # A place that lies in the territory is covered: by the place that contains it (the court as a
    # whole serves the state) or by the county a city lies within (the trial court serves Alpha County).
    edit_yaml(record, territory_note="Only Alpha County and Beta County are held so far.")
    edit_yaml(lib / TRIAL / "court.yaml", territory_complete=False, territory_note="Alpha City has a court of its own.")
    assert listed() == []


def test_coverage_report_finds_what_has_aged_and_what_is_unfinished(tmp_path):
    lib = build_tree(tmp_path)
    edit_yaml(lib / "xx/corpora/constitution/corpus.yaml", license={"status": "unknown", "basis": "unknown", "needs_review": True})
    edit_yaml(lib / "xx/north/jurisdiction.yaml", description="TODO: describe")
    report = coverage_report.report(lib, stale_days=180, today=date(2027, 1, 1))
    assert report["license_review"] == [{"corpus": "xx/corpora/constitution", "license": "unknown", "documents": 1, "notes": None}]
    assert [(e["corpus"], e["age_days"]) for e in report["stale_corpora"]] == [
        ("xx/corpora/constitution", 365),
        (f"{TRIAL}/corpora/local-rules", 365),
    ]
    assert [(e["record"], e["item"]) for e in report["stale_records"]] == [
        ("library/xx/jurisdiction.yaml", "notes[0]"),
        ("library/xx/courts/supreme-court/court.yaml", "verified"),
        (f"library/{APPEALS}/court.yaml", "verified"),
        (f"library/{TRIAL}/court.yaml", "verified"),
        (f"library/{TRIAL}/court.yaml", "notes[0]"),
    ]
    assert report["unfinished_metadata"] == [{"file": "library/xx/north/jurisdiction.yaml"}]

    text = coverage_report.render_text(report, 180)
    assert "## Stub or partial corpora (1)\n- xx/north/corpora/court-rules [stub, court-rule] puller=None\n" in text
    assert f"- {APPEALS}: xx/north/corpora/court-rules\n" in text
    assert "- xx/courts/supreme-court: no rule sets listed\n" in text
    assert f"- {APPEALS}: Beta County.\n" in text
    assert "- xx/south: South [state] under xx\n" in text
    assert "## Corpora whose licence needs review (1)\n- xx/corpora/constitution [unknown] documents=1\n" in text
    assert "## Corpora retrieved more than 180 days ago (2)\n- xx/corpora/constitution retrieved 2026-01-01 (365 days) puller=pullers/xx/constitution.py\n" in text
    assert "- library/xx/jurisdiction.yaml notes[0] verified 2026-01-01 (365 days)\n" in text


def test_coverage_report_as_json(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert coverage_report.main(["--library", str(lib), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert list(data) == list(coverage_report.TITLES)


def test_coverage_report_runs_on_the_real_library(capsys):
    assert coverage_report.main([]) == 0
    assert "## Stub or partial corpora (" in capsys.readouterr().out


# ----------------------------------------------------------------------------- new_jurisdiction


def new_j(lib, *args):
    return new_jurisdiction.main([*args, "--library", str(lib)])


def test_new_jurisdiction_writes_a_record_that_inherits_from_its_parent(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert new_j(lib, "xx/north/beta-city", "--name", "Beta City", "--level", "municipality", "--kind", "code city",
                 "--within", "xx/north/alpha-county", "--ocd-id", "ocd-division/country:xx/state:north/place:beta_city") == 0
    meta = read_yaml(lib / "xx/north/beta-city/jurisdiction.yaml")
    assert meta == {
        "id": "xx/north/beta-city",
        "name": "Beta City",
        "description": "TODO: what this entry covers, where its children and courts are filed. Not a statement of law about Beta City.",
        "level": "municipality",
        "kind": "code city",
        "parent": "xx/north",
        "within": ["xx/north/alpha-county"],
        "ocd_id": "ocd-division/country:xx/state:north/place:beta_city",
        "legal_system": "common-law",
        "languages": ["en"],
        "official_sources": [],
    }
    assert "Next: fill description and official_sources" in capsys.readouterr().out
    # The scaffold is not finished until someone names an official source.
    errors = check(tmp_path)
    assert len(errors) == 1 and errors[0].startswith("library/xx/north/beta-city/jurisdiction.yaml: official_sources: [] ")
    assert coverage_report.report(lib)["unfinished_metadata"] == [{"file": "library/xx/north/beta-city/jurisdiction.yaml"}]


def test_new_jurisdiction_takes_the_entry_off_the_parents_planned_list(tmp_path, capsys):
    lib = build_tree(tmp_path)
    parent = lib / "xx/jurisdiction.yaml"
    before = parent.read_text(encoding="utf-8")
    assert "children_planned:\n- id: xx/south\n  name: South\n  level: state\n" in before
    assert new_j(lib, "xx/south", "--name", "South", "--level", "state") == 0
    after = parent.read_text(encoding="utf-8")
    assert after == before.replace("children_planned:\n- id: xx/south\n  name: South\n  level: state\n", "")
    assert "removed xx/south from children_planned" in capsys.readouterr().out


def test_drop_planned_keeps_the_rest_of_the_file_as_it_was(tmp_path):
    record = tmp_path / "jurisdiction.yaml"
    record.write_text(
        "id: us\n"
        "# States are added as they are needed.\n"
        "children_planned:\n"
        "  - id: us/ca\n"
        "    name: California\n"
        "    level: state\n"
        "    notes: >-\n"
        "      Largest state court system.\n"
        "  - id: \"us/or\"\n"
        "    name: Oregon\n"
        "    level: state\n"
        "languages: [en]\n",
        encoding="utf-8",
    )
    assert new_jurisdiction.drop_planned(record, "us/ca") is True
    assert record.read_text(encoding="utf-8") == (
        "id: us\n# States are added as they are needed.\nchildren_planned:\n"
        "  - id: \"us/or\"\n    name: Oregon\n    level: state\nlanguages: [en]\n"
    )
    assert new_jurisdiction.drop_planned(record, "us/ca") is False  # not there any more
    assert new_jurisdiction.drop_planned(record, "us/or") is True
    assert record.read_text(encoding="utf-8") == "id: us\n# States are added as they are needed.\nlanguages: [en]\n"


def test_new_jurisdiction_places_countries_and_bodies(tmp_path):
    lib = build_tree(tmp_path)
    assert new_j(lib, "yy", "--name", "Wyland", "--level", "country", "--iso-code", "YY",
                 "--legal-system", "civil-law", "--languages", "fr", "--member-of", "int/eu") == 0
    assert read_yaml(lib / "yy/jurisdiction.yaml")["parent"] == "int"
    assert new_j(lib, "int/coe", "--name", "Council", "--level", "supranational",
                 "--legal-system", "international-law", "--languages", "en", "fr") == 0
    assert read_yaml(lib / "int/coe/jurisdiction.yaml")["languages"] == ["en", "fr"]


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["xx/North", "--name", "N", "--level", "state"], "invalid id 'xx/North'"),
        (["xx/courts", "--name", "C", "--level", "state"], "invalid id 'xx/courts'"),
        (["xx/north", "--name", "N", "--level", "state"], "already exists"),
        (["zz/east", "--name", "E", "--level", "state"], "parent jurisdiction 'zz' does not exist; create it first"),
        (["yy", "--name", "Y", "--level", "state", "--legal-system", "civil-law", "--languages", "fr"], "'yy' must have level 'country'"),
        (["int/coe", "--name", "C", "--level", "country", "--legal-system", "civil-law", "--languages", "fr"], "'int/coe' must have level 'supranational'"),
        (["xx/north/gamma", "--name", "G", "--level", "country"], "level 'country' cannot be used below 'xx/north'"),
        (["xx/north/gamma", "--name", "G", "--level", "municipality", "--within", "xx/north/zeta-county"], "'xx/north/zeta-county' is not a jurisdiction in the library"),
        (["yy", "--name", "Y", "--level", "country"], "a child of int needs --legal-system and --languages"),
    ],
)
def test_new_jurisdiction_refuses(tmp_path, capsys, args, message):
    lib = build_tree(tmp_path)
    before = sorted(p.as_posix() for p in lib.rglob("*"))
    assert new_j(lib, *args) == 1
    assert message in capsys.readouterr().out
    assert sorted(p.as_posix() for p in lib.rglob("*")) == before


# ----------------------------------------------------------------------------- new_court

COURT_ARGS = ["--name", "Alpha City Municipal Court", "--system", "xx/north", "--kind", "trial-limited",
              "--site-url", "https://courts.example.gov/alpha-city", "--authority", "https://law.example.gov/code/3.50"]


def new_c(lib, *args):
    return new_court.main([*args, "--library", str(lib)])


def test_new_court_writes_a_valid_record(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert new_c(lib, "xx/north/alpha-city", "municipal-court", *COURT_ARGS,
                 "--authority", "xx/corpora/constitution/constitution#article-i-section-2") == 0
    meta = read_yaml(lib / "xx/north/alpha-city/courts/municipal-court/court.yaml")
    assert meta == {
        "id": "xx/north/alpha-city/courts/municipal-court",
        "name": "Alpha City Municipal Court",
        "description": "TODO: what this entry covers. Not a statement of law; those go in notes with sources.",
        "jurisdiction": "xx/north/alpha-city",
        "system": "xx/north",
        "kind": "trial-limited",
        "territory": ["xx/north/alpha-city"],
        "territory_complete": True,
        "official_sources": [{"name": "Alpha City Municipal Court", "url": "https://courts.example.gov/alpha-city", "kind": "site"}],
        "authority": [{
            "supports": ["system", "kind", "territory"],
            "sources": ["https://law.example.gov/code/3.50", "xx/corpora/constitution/constitution#article-i-section-2"],
            "note": "TODO: say what each source establishes. Use one entry per statement where the sources differ.",
        }],
        "verified": date.today().isoformat(),
    }
    assert check(tmp_path) == []
    assert "Next: add divisions, appeals_to and rules" in capsys.readouterr().out
    assert coverage_report.report(lib)["unfinished_metadata"] == [{"file": "library/xx/north/alpha-city/courts/municipal-court/court.yaml"}]


def test_new_court_records_territory_the_library_does_not_hold(tmp_path):
    lib = build_tree(tmp_path)
    assert new_c(lib, "xx", "district-north", *COURT_ARGS[:2], "--system", "xx", "--kind", "trial-general", *COURT_ARGS[6:],
                 "--territory", "xx/north/alpha-county", "--territory-note", "Also Beta and Gamma counties.") == 0
    meta = read_yaml(lib / "xx/courts/district-north/court.yaml")
    assert (meta["territory"], meta["territory_complete"], meta["territory_note"]) == (
        ["xx/north/alpha-county"], False, "Also Beta and Gamma counties."
    )
    assert check(tmp_path) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"jurisdiction": "xx/north/beta-city"}, "'xx/north/beta-city' is not a jurisdiction in the library"),
        ({"slug": "Municipal_Court"}, "invalid court directory name 'Municipal_Court'"),
        ({"jurisdiction": "xx/north/alpha-county", "slug": "trial-court"}, "already exists"),
        ({"--site-url": "http://courts.example.gov/"}, "--site-url must be an https URL"),
        ({"--system": "yy"}, "--system 'yy' is not a jurisdiction in the library"),
        ({"jurisdiction": "xx/north/alpha-county", "slug": "probate-court", "--system": "xx/north/alpha-city"},
         "--system 'xx/north/alpha-city' is not 'xx/north/alpha-county' or a jurisdiction whose law applies there"),
        ({"--territory": "xx/north/beta-city"}, "--territory 'xx/north/beta-city' is not a jurisdiction in the library"),
        ({"--territory": "xx"}, "--territory 'xx' lies outside the court's system 'xx/north'"),
        ({"--authority": "xx/corpora/constitution/constitution#article-ix"}, "--authority 'xx/corpora/constitution/constitution#article-ix': no heading with anchor"),
    ],
)
def test_new_court_refuses(tmp_path, capsys, change, message):
    lib = build_tree(tmp_path)
    options = dict(zip(COURT_ARGS[::2], COURT_ARGS[1::2]))
    jurisdiction = change.pop("jurisdiction", "xx/north/alpha-city")
    slug = change.pop("slug", "municipal-court")
    options.update(change)
    before = sorted(p.as_posix() for p in lib.rglob("*"))
    assert new_c(lib, jurisdiction, slug, *[x for pair in options.items() for x in pair]) == 1
    assert message in capsys.readouterr().out
    assert sorted(p.as_posix() for p in lib.rglob("*")) == before


# ----------------------------------------------------------------------------- new_corpus

CORPUS_ARGS = ["--title", "Example Code", "--type", "code", "--authority", "Example Legislature", "--source-url", URL,
               "--license-status", "government-open", "--license-basis", "edict-of-government"]


def new_k(root, *args):
    return new_corpus.main([*args, "--library", str(root / "library"), "--pullers-root", str(root)])


def test_new_corpus_writes_a_stub_and_a_puller_scaffold(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS, "--description", "The code.", "--source-url", "https://law.example.gov/code/toc") == 0
    assert read_yaml(lib / "xx/corpora/code/corpus.yaml") == {
        "id": "xx/corpora/code",
        "title": "Example Code",
        "jurisdiction": "xx",
        "type": "code",
        "authority": "Example Legislature",
        "description": "The code.",
        "source_urls": [URL, "https://law.example.gov/code/toc"],
        "license": {"status": "government-open", "basis": "edict-of-government"},
        "puller": "pullers/xx/code.py",
        "status": "stub",
        "coverage_notes": "TODO: not pulled yet. Say what the corpus will hold and what it will leave out.",
        "documents": [],
    }
    puller = tmp_path / "pullers/xx/code.py"
    assert os.access(puller, os.X_OK)
    assert constants(puller) == {
        "URL": URL, "DOC_STEM": "code", "TITLE": "Example Code", "CITATION": "Example Code", "DOC_TYPE": "code", "LANGUAGE": "en",
    }
    assert 'CORPUS_DIR = _ROOT / "library" / "xx" / "corpora" / "code"' in puller.read_text(encoding="utf-8")
    assert "@@" not in puller.read_text(encoding="utf-8")
    assert check(tmp_path) == []
    assert "Next: replace the puller's TODOs" in capsys.readouterr().out


def constants(puller: Path) -> dict:
    """The simple constants a generated puller assigns, read without running it."""
    wanted = ("URL", "DOC_STEM", "TITLE", "CITATION", "DOC_TYPE", "LANGUAGE")
    out = {}
    for node in ast.parse(puller.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id in wanted:
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


def test_new_corpus_for_a_court(tmp_path, capsys):
    lib = build_tree(tmp_path)
    args = [a if a != "code" else "court-order" for a in CORPUS_ARGS]
    assert new_k(tmp_path, APPEALS, "general-orders", *args, "--doc-stem", "orders", "--citation", "N. App. Gen. Order", "--language", "en-XX") == 0
    meta = read_yaml(lib / APPEALS / "corpora/general-orders/corpus.yaml")
    assert (meta["jurisdiction"], meta["court"], meta["puller"]) == ("xx/north", APPEALS, "pullers/xx/north/courts/appeals/general_orders.py")
    got = constants(tmp_path / meta["puller"])
    assert (got["DOC_STEM"], got["CITATION"], got["LANGUAGE"], got["DOC_TYPE"]) == ("orders", "N. App. Gen. Order", "en-XX", "court-order")
    assert check(tmp_path) == []
    assert "list " not in capsys.readouterr().out  # orders are not a rule set

    # A rule corpus is of no use until its court names it.
    rules = [a if a != "code" else "court-rule" for a in CORPUS_ARGS]
    assert new_k(tmp_path, APPEALS, "local-rules", *rules) == 0
    assert f"Next: list {APPEALS}/corpora/local-rules in rules in library/{APPEALS}/court.yaml" in capsys.readouterr().out
    assert check(tmp_path) == [f"library/{APPEALS}/court.yaml: the court's own rule corpus '{APPEALS}/corpora/local-rules' is not listed in rules"]


def test_new_corpus_without_a_puller(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert new_k(tmp_path, "xx", "annotated-code", "--title", "Annotated Code", "--type", "code", "--authority", "Example Legislature",
                 "--source-url", "https://publisher.example.com/code", "--license-status", "restricted-pointer-only",
                 "--license-basis", "none", "--license-terms-url", "https://publisher.example.com/terms",
                 "--license-notes", "The publisher's terms bar redistribution.") == 0
    meta = read_yaml(lib / "xx/corpora/annotated-code/corpus.yaml")
    assert "puller" not in meta
    assert meta["license"] == {
        "status": "restricted-pointer-only", "basis": "none", "terms_url": "https://publisher.example.com/terms",
        "notes": "The publisher's terms bar redistribution.",
    }
    assert "never add text to it" in capsys.readouterr().out
    assert new_k(tmp_path, "xx", "session-laws", *CORPUS_ARGS, "--no-puller") == 0
    assert "puller" not in read_yaml(lib / "xx/corpora/session-laws/corpus.yaml")
    assert not (tmp_path / "pullers/xx/annotated_code.py").exists() and not (tmp_path / "pullers/xx/session_laws.py").exists()
    assert check(tmp_path) == []


def test_new_corpus_flags_an_unknown_licence_for_review(tmp_path):
    lib = build_tree(tmp_path)
    args = CORPUS_ARGS[:8] + ["--license-status", "unknown", "--license-basis", "unknown"]
    assert new_k(tmp_path, "xx", "treaties", *args) == 0
    assert read_yaml(lib / "xx/corpora/treaties/corpus.yaml")["license"] == {"status": "unknown", "basis": "unknown", "needs_review": True}


@pytest.mark.parametrize(
    ("owner", "name", "change", "message"),
    [
        ("xx/west", "code", {}, "'xx/west' is not a jurisdiction or a court in the library"),
        ("xx", "Code_2", {}, "invalid corpus name 'Code_2'"),
        ("xx", "constitution", {}, "already exists"),
        ("xx", "code", {"--source-url": "law.example.gov/code"}, "--source-url must be an http(s) URL"),
        ("xx", "code", {"--license-basis": "none"}, "license status 'government-open' needs a basis"),
        ("xx", "constitution-2", {}, None),  # control: the same arguments succeed for a free name
    ],
)
def test_new_corpus_refuses(tmp_path, capsys, owner, name, change, message):
    build_tree(tmp_path)
    options = dict(zip(CORPUS_ARGS[::2], CORPUS_ARGS[1::2]))
    options.update(change)
    code = new_k(tmp_path, owner, name, *[x for pair in options.items() for x in pair])
    assert code == (1 if message else 0)
    if message:
        assert message in capsys.readouterr().out
        assert not (tmp_path / "library" / owner / "corpora" / name / "corpus.yaml").exists() or name == "constitution"


def test_new_corpus_will_not_overwrite_a_puller(tmp_path, capsys):
    build_tree(tmp_path)
    (tmp_path / "pullers/xx/code.py").write_text("# someone's work\n", encoding="utf-8")
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS) == 1
    assert "pullers/xx/code.py already exists" in capsys.readouterr().out
    assert (tmp_path / "pullers/xx/code.py").read_text(encoding="utf-8") == "# someone's work\n"
    assert not (tmp_path / "library/xx/corpora/code").exists()


def test_a_title_cannot_break_the_generated_puller(tmp_path):
    build_tree(tmp_path)
    title = 'The "Model" Code {2026} \\ Part \'A\' """ @@SOURCE_URL@@ '
    args = [a if a != "Example Code" else title for a in CORPUS_ARGS]
    assert new_k(tmp_path, "xx", "model-code", *args) == 0
    puller = tmp_path / "pullers/xx/model_code.py"
    got = constants(puller)  # parsing proves the file is valid Python
    assert got["TITLE"] == title and got["CITATION"] == title and got["URL"] == URL


# ----------------------------------------------------------------------------- a puller for a stub


def new_p(root, *args):
    return new_puller.main([*args, "--library", str(root / "library"), "--pullers-root", str(root)])


def test_new_puller_gives_a_stub_its_skeleton(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS, "--source-url", "https://law.example.gov/code/toc", "--no-puller") == 0
    record = lib / "xx/corpora/code/corpus.yaml"
    edit_yaml(record, coverage_notes="Not pulled yet: the code is published one title to a page.")
    before = read_yaml(record)
    capsys.readouterr()

    assert new_p(tmp_path, "xx/corpora/code") == 0
    after = read_yaml(record)
    assert after == {**before, "puller": "pullers/xx/code.py"}
    assert list(after)[list(after).index("puller") + 1] == "status"  # where the scaffolder for a new corpus puts it
    puller = tmp_path / "pullers/xx/code.py"
    assert os.access(puller, os.X_OK)
    assert constants(puller) == {
        "URL": URL, "DOC_STEM": "code", "TITLE": "Example Code", "CITATION": "Example Code", "DOC_TYPE": "code", "LANGUAGE": "en",
    }
    assert 'CORPUS_DIR = _ROOT / "library" / "xx" / "corpora" / "code"' in puller.read_text(encoding="utf-8")
    assert check(tmp_path) == []
    assert "Next: replace the puller's TODOs" in capsys.readouterr().out


def test_new_puller_changes_no_line_of_the_record_but_the_one_it_adds(tmp_path, capsys):
    """A stub's note can run to well over a thousand characters. Written again by a tool, it
    used to come back broken into lines, and a worker's diff showed a note nobody had changed."""
    lib = build_tree(tmp_path)
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS, "--source-url", "https://law.example.gov/code/toc", "--no-puller") == 0
    record = lib / "xx/corpora/code/corpus.yaml"
    note = "Holds no text yet. " + "The publisher gives the code as one file of many pages. " * 30
    pull.update_corpus(record.parent, coverage_notes=note.strip())
    before = record.read_text(encoding="utf-8").splitlines()
    assert max(map(len, before)) > 1500  # the note is one line
    assert new_p(tmp_path, "xx/corpora/code") == 0
    after = record.read_text(encoding="utf-8").splitlines()
    assert [line for line in after if line not in before] == ["puller: pullers/xx/code.py"]
    assert len(after) == len(before) + 1


def test_new_puller_gives_a_stub_whose_source_is_a_pdf_the_pdf_skeleton(tmp_path, capsys):
    lib = build_tree(tmp_path)
    args = [a if a != URL else PDF_URL for a in CORPUS_ARGS]
    assert new_k(tmp_path, "xx", "rules", *args, "--no-puller") == 0
    assert new_p(tmp_path, "xx/corpora/rules", "--pdf") == 0
    assert read_yaml(lib / "xx/corpora/rules/corpus.yaml")["puller"] == "pullers/xx/rules.py"
    puller = tmp_path / "pullers/xx/rules.py"
    assert os.access(puller, os.X_OK)
    assert constants(puller) == {
        "URL": PDF_URL, "DOC_STEM": "rules", "TITLE": "Example Code", "CITATION": "Example Code", "DOC_TYPE": "code", "LANGUAGE": "en",
    }
    source = puller.read_text(encoding="utf-8")
    assert "pdf_text(source, HANDLED, furniture=FURNITURE)" in source and "between(" not in source
    assert "@@" not in source
    assert check(tmp_path) == []

    # Without the flag the same stub gets the skeleton for a page of markup.
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS, "--no-puller") == 0
    assert new_p(tmp_path, "xx/corpora/code") == 0
    assert "pdf_text(" not in (tmp_path / "pullers/xx/code.py").read_text(encoding="utf-8")


def test_new_puller_for_a_court_reads_the_address_it_is_told_to(tmp_path):
    lib = build_tree(tmp_path)
    rules = [a if a != "code" else "court-rule" for a in CORPUS_ARGS]
    toc = "https://law.example.gov/rules/toc"
    assert new_k(tmp_path, APPEALS, "local-rules", *rules, "--source-url", toc, "--no-puller") == 0
    corpus_id = f"{APPEALS}/corpora/local-rules"
    assert new_p(tmp_path, corpus_id, "--source-url", toc, "--doc-stem", "rules", "--citation", "N. App. R.", "--language", "en-XX") == 0
    meta = read_yaml(lib / corpus_id / "corpus.yaml")
    assert meta["puller"] == "pullers/xx/north/courts/appeals/local_rules.py"
    got = constants(tmp_path / meta["puller"])
    assert (got["URL"], got["DOC_STEM"], got["CITATION"], got["LANGUAGE"], got["DOC_TYPE"]) == (toc, "rules", "N. App. R.", "en-XX", "court-rule")


@pytest.mark.parametrize(
    ("corpus_id", "args", "message"),
    [
        ("xx/corpora/nothing", [], "'xx/corpora/nothing' is not a corpus in the library"),
        ("xx/north", [], "'xx/north' is not a corpus in the library"),
        ("xx/corpora/constitution", [], "xx/corpora/constitution already holds text (status: complete)"),
        ("xx/corpora/annotated-code", [], "is restricted-pointer-only"),
        ("xx/corpora/started", [], "xx/corpora/started already names a puller: pullers/xx/started.py"),
        ("xx/corpora/session-laws", ["--source-url", "https://other.example.gov/laws"], "is not one of the record's source_urls"),
        ("xx/corpora/session-laws", [], None),  # control: the stub itself is accepted
    ],
)
def test_new_puller_refuses(tmp_path, capsys, corpus_id, args, message):
    lib = build_tree(tmp_path)
    assert new_k(tmp_path, "xx", "session-laws", *CORPUS_ARGS, "--no-puller") == 0
    assert new_k(tmp_path, "xx", "started", *CORPUS_ARGS) == 0
    assert new_k(tmp_path, "xx", "annotated-code", "--title", "Annotated Code", "--type", "code", "--authority", "Example Legislature",
                 "--source-url", "https://publisher.example.com/code", "--license-status", "restricted-pointer-only",
                 "--license-basis", "none") == 0
    records = {path: path.read_text(encoding="utf-8") for path in lib.rglob("corpus.yaml")}
    pullers = sorted(p.relative_to(tmp_path).as_posix() for p in (tmp_path / "pullers").rglob("*.py"))
    capsys.readouterr()

    code = new_p(tmp_path, corpus_id, *args)
    assert code == (1 if message else 0)
    if message:
        assert message in capsys.readouterr().out
        assert {path: path.read_text(encoding="utf-8") for path in lib.rglob("corpus.yaml")} == records
        assert sorted(p.relative_to(tmp_path).as_posix() for p in (tmp_path / "pullers").rglob("*.py")) == pullers


def test_new_puller_will_not_overwrite_a_puller(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS, "--no-puller") == 0
    (tmp_path / "pullers/xx").mkdir(parents=True, exist_ok=True)
    (tmp_path / "pullers/xx/code.py").write_text("# someone's work\n", encoding="utf-8")
    assert new_p(tmp_path, "xx/corpora/code") == 1
    assert "pullers/xx/code.py already exists" in capsys.readouterr().out
    assert (tmp_path / "pullers/xx/code.py").read_text(encoding="utf-8") == "# someone's work\n"
    assert "puller" not in read_yaml(lib / "xx/corpora/code/corpus.yaml")


# ----------------------------------------------------------------------------- lookup


def look(lib, *args):
    return lookup.main([*args, "--library", str(lib)])


def test_lookup_prints_a_section_with_or_without_its_notes(tmp_path, capsys):
    lib = build_tree(tmp_path)
    ref = "xx/corpora/constitution/constitution#article-i-section-1"
    assert look(lib, ref) == 0
    assert capsys.readouterr().out == (
        f"[{ref}] Test (retrieved 2026-01-01, consolidated)\n"
        "### Article I, Section 1. Powers\n\nAll power is inherent in the people.\n\n"
        "#### Notes (not operative text)\n\nAmended 1900. Original text: All power is in the people.\n"
    )
    assert look(lib, ref, "--no-notes") == 0
    assert capsys.readouterr().out.endswith("### Article I, Section 1. Powers\n\nAll power is inherent in the people.\n")


def test_lookup_prints_a_document_outline_a_record_or_a_listing(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert look(lib, "xx/corpora/constitution/constitution") == 0
    out = capsys.readouterr().out
    assert out.startswith("id: xx/corpora/constitution/constitution\n")
    assert out.endswith(
        "Article I  [#article-i]\n  Article I, Section 1. Powers  [#article-i-section-1]\n"
        "  Article I, Section 2. Courts  [#article-i-section-2]\nArticle II  [#article-ii]\n"
        "  Article II, Section 1. Seat  [#article-ii-section-1]\n"
    )
    assert look(lib, TRIAL) == 0
    assert capsys.readouterr().out.startswith(f"id: {TRIAL}\nname: Trial Court\n")
    assert look(lib, "xx/north/courts") == 0
    assert capsys.readouterr().out == f"{APPEALS}\n"


def test_lookup_fails_on_a_reference_that_does_not_resolve(tmp_path, capsys):
    lib = build_tree(tmp_path)
    assert look(lib, "xx/corpora/constitution/constitution#article-ix") == 1
    assert "no heading with anchor 'article-ix'" in capsys.readouterr().err
    assert look(lib, "xx/corpora/statutes") == 1


def test_lookup_reads_the_real_library(capsys):
    assert lookup.main(["us/wa/corpora/constitution/constitution#article-i-section-7", "--no-notes"]) == 0
    out = capsys.readouterr().out
    assert "### Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED" in out
    assert "No person shall be disturbed in his private affairs, or his home invaded, without authority of law." in out


# ----------------------------------------------------------------------------- every tool starts


@pytest.mark.parametrize("tool", sorted(p.name for p in (REPO_ROOT / "tools").glob("*.py")))
def test_every_tool_answers_help(tool):
    done = subprocess.run([sys.executable, str(REPO_ROOT / "tools" / tool), "--help"], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.startswith("usage: " + tool), done.stderr


# ----------------------------------------------------------------------------- a scaffolded puller, end to end

FILLED = {
    'PUBLISHER = "TODO"': 'PUBLISHER = "the Example Legislature"',
    'START_MARKER = "TODO"': "START_MARKER = '<div id=\"content\">'",
    'END_MARKER = "TODO"': 'END_MARKER = "<footer>"',
    "HANDLED: dict[str, str] = {}": (
        'HANDLED: dict[str, str] = {"a": "Links are dropped; the linked words are kept.", '
        '"i": "Italic type marks the history line; kept as plain text.", '
        '"s": "Struck text is kept between ~~ marks.", "sup": "Footnote marks are kept in line.", '
        '"table": "Each table row is one paragraph, cells separated by \' | \'."}'
    ),
    "MIN_UNITS = 1": "MIN_UNITS = 3",
    "MIN_COVERAGE = 0.9": "MIN_COVERAGE = 0.7",  # in a page this short the headings are a quarter of the words
    'FIRST_WORDS = "TODO"': 'FIRST_WORDS = "Example Code"',
    'LAST_WORDS = "TODO"': 'LAST_WORDS = "certified on request."',
    'CURRENCY_NOTE = "TODO"': 'CURRENCY_NOTE = "The page states no date."',
}


@pytest.fixture
def scaffold(tmp_path, web, monkeypatch):
    """A library with a freshly scaffolded corpus, its own copy of the puller library, and a
    development cache that serves the fixture page, so the puller runs without a network."""
    build_tree(tmp_path)
    shutil.copytree(REPO_ROOT / "tools" / "lib", tmp_path / "tools" / "lib", ignore=shutil.ignore_patterns("__pycache__"))
    assert new_k(tmp_path, "xx", "code", *CORPUS_ARGS) == 0
    cache = tmp_path / "cache"
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(cache))

    def serve(page):
        shutil.rmtree(cache, ignore_errors=True)
        web[URL] = page
        pull.fetch_source(URL)

    def run_puller():
        env = {**os.environ, "LAWLIBRARY_HTTP_CACHE": str(cache)}
        return subprocess.run([sys.executable, str(tmp_path / "pullers/xx/code.py")], capture_output=True, text=True, env=env)

    def fill():
        puller = tmp_path / "pullers/xx/code.py"
        text = puller.read_text(encoding="utf-8")
        for old, new in FILLED.items():
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        puller.write_text(text, encoding="utf-8")

    serve(PAGE)
    return tmp_path, serve, run_puller, fill


def test_an_untouched_scaffold_refuses_to_run(scaffold):
    root, _serve, run_puller, _fill = scaffold
    done = run_puller()
    assert done.returncode == 1
    assert done.stderr == "REFUSING TO WRITE: this puller is still a scaffold: replace every TODO first\n"
    assert not list((root / "library/xx/corpora/code").glob("*.md"))


def test_a_filled_scaffold_pulls_a_valid_document(scaffold, capsys):
    root, _serve, run_puller, fill = scaffold
    fill()
    done = run_puller()
    assert done.returncode == 0, done.stderr
    assert "verbatim check passed" in done.stdout

    frontmatter, body = read_document(root / "library/xx/corpora/code/code.md")
    assert (frontmatter["id"], frontmatter["divisions"], frontmatter["units"]) == ("xx/corpora/code/code", 2, 3)
    assert (frontmatter["source_url"], frontmatter["text_status"], frontmatter["retrieved"]) == (URL, "consolidated", date.today().isoformat())
    assert body.startswith("\n# Example Code\n\n- Citation: Example Code\n- Source: https://law.example.gov/code\n- Units: 3\n- Retrieved: ")
    assert "> Verbatim text from the Example Legislature." in body
    assert '### Section 2. Definitions\n\nIn this code:\n\n1. "Court" means a court of record.\n\n2. "Person" includes a corporation.\n' in body
    assert "Complaint | $240\n\nAnswer & counterclaim | $50\n\nA fee of ~~$20~~ $25 applies to copies.\n" in body
    assert "Site footer" not in body and "Home" not in body

    meta = read_yaml(root / "library/xx/corpora/code/corpus.yaml")
    assert (meta["status"], meta["documents"], meta["unit_heading"]) == ("complete", ["code.md"], r"^Section \d+\. .+$")
    assert sorted(meta["markup"]) == ["a", "i", "s", "sup", "table"]
    assert check(root) == []
    assert look(root / "library", "xx/corpora/code/code#section-1") == 0
    assert "This code may be cited as the Example Code." in capsys.readouterr().out


@pytest.mark.parametrize(
    ("old", "new", "refusal"),
    [
        ("<footer>", "<div>", "REFUSING TO WRITE: end marker not found: '<footer>'"),
        ('<div id="content">', "<div>", "REFUSING TO WRITE: start marker not found"),
        ("Copies are certified on request.", "Copies are <ins>not</ins> certified on request.", "<ins> x1"),
        ("<h3>Section 3. Filing fees</h3>", "<p>Section 3. Filing fees</p>", "REFUSING TO WRITE: parsed 2 units, expected at least 3"),
        ("Copies are certified on request.</p>", "Copies are certified on request.</p><p>Subscribe to our newsletter.</p>", "does not end with"),
    ],
)
def test_a_changed_page_stops_the_puller_and_leaves_the_library_alone(scaffold, old, new, refusal):
    root, serve, run_puller, fill = scaffold
    fill()
    assert run_puller().returncode == 0
    document = root / "library/xx/corpora/code/code.md"
    before = (document.read_bytes(), (root / "library/xx/corpora/code/corpus.yaml").read_bytes())

    assert old in PAGE
    serve(PAGE.replace(old, new))
    done = run_puller()
    assert done.returncode == 1
    assert refusal in done.stderr, done.stderr
    assert (document.read_bytes(), (root / "library/xx/corpora/code/corpus.yaml").read_bytes()) == before


# ----------------------------------------------------------------------------- a scaffolded PDF puller, end to end

PDF_URL = "https://law.example.gov/rules.pdf"
PDF_PAGES = [
    [
        ("text", 72, 720, "RULE 1. SCOPE", {"face": "F2"}),
        ("text", 90, 700, "(a) Filing. A motion and its copies shall be filed with the clerk of the court"),
        ("text", 72, 686, "within ten days after service of the order."),
        ("text", 90, 672, "(b) Service. Copies are served on every party."),
        ("text", 280, 40, "Page 1 of 2"),
    ],
    [
        ("text", 72, 720, "RULE 2. TIME", {"face": "F2"}),
        ("text", 90, 700, "(a) Days. A day is a court day, and the clerk keeps the calendar of the"),
        ("text", 72, 686, "court."),
        ("text", 90, 672, "(b) An old sentence that the court took out."),
        ("rule", 90, 675.5, 320),  # the file strikes (b) through
        ("text", 90, 658, "(c) Effect. This rule takes effect on the first day of the year."),
        ("text", 280, 40, "Page 2 of 2"),
    ],
]
PDF_FILLED = {
    'PUBLISHER = "TODO"': 'PUBLISHER = "the Example Court"',
    "HANDLED: dict[str, str] = {}": 'HANDLED: dict[str, str] = {"struck": "Struck text is kept between ~~ marks."}',
    "FURNITURE: list[str] = []": r'FURNITURE: list[str] = [r"Page \d+ of \d+"]',
    "SET_IN: float | None = None": "SET_IN: float | None = 8.0",
    "BLOCK_GAP: float | None = None": "BLOCK_GAP: float | None = 8.0",
    'UNIT_HEADING = r"^Rule \\d+\\. .+$"': 'UNIT_HEADING = r"^RULE \\d+\\. .+$"',
    "MIN_UNITS = 1": "MIN_UNITS = 2",
    "MIN_COVERAGE = 0.9": "MIN_COVERAGE = 0.7",  # in a file this short the headings are a tenth of the words
    'FIRST_WORDS = "TODO"': 'FIRST_WORDS = "(a) Filing."',
    'LAST_WORDS = "TODO"': 'LAST_WORDS = "first day of the year."',
    'CURRENCY_NOTE = "TODO"': 'CURRENCY_NOTE = "The file states no date."',
}


@pytest.fixture
def pdf_scaffold(tmp_path, web, monkeypatch):
    """A library with a corpus scaffolded for a PDF source, and a cache that serves the file."""
    build_tree(tmp_path)
    shutil.copytree(REPO_ROOT / "tools" / "lib", tmp_path / "tools" / "lib", ignore=shutil.ignore_patterns("__pycache__"))
    args = [a if a != URL else PDF_URL for a in CORPUS_ARGS]
    assert new_k(tmp_path, "xx", "rules", *args, "--pdf") == 0
    cache = tmp_path / "cache"
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(cache))
    puller = tmp_path / "pullers/xx/rules.py"

    def serve(data):
        shutil.rmtree(cache, ignore_errors=True)
        web[PDF_URL] = data
        pull.fetch_source(PDF_URL)

    def run_puller():
        env = {**os.environ, "LAWLIBRARY_HTTP_CACHE": str(cache)}
        return subprocess.run([sys.executable, str(puller)], capture_output=True, text=True, env=env)

    def fill():
        text = puller.read_text(encoding="utf-8")
        for old, new in PDF_FILLED.items():
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        puller.write_text(text, encoding="utf-8")

    serve(make_pdf(*PDF_PAGES))
    return tmp_path, serve, run_puller, fill


def test_the_pdf_scaffold_is_on_the_pdf_rails_and_refuses_to_run_untouched(pdf_scaffold):
    root, _serve, run_puller, _fill = pdf_scaffold
    source = (root / "pullers/xx/rules.py").read_text(encoding="utf-8")
    for rail in ("fetch_source(", "pdf_text(", "expect_edges(", "build_document(", "write_corpus(", "fragments=[source.data]", "verify_text=text.check_text"):
        assert rail in source, rail
    assert "between(" not in source and "require_handled(" not in source
    assert read_yaml(root / "library/xx/corpora/rules/corpus.yaml")["puller"] == "pullers/xx/rules.py"
    done = run_puller()
    assert done.returncode == 1
    assert done.stderr == "REFUSING TO WRITE: this puller is still a scaffold: replace every TODO first\n"
    assert not list((root / "library/xx/corpora/rules").glob("*.md"))


def test_a_filled_pdf_scaffold_pulls_a_valid_document(pdf_scaffold, capsys):
    root, _serve, run_puller, fill = pdf_scaffold
    fill()
    done = run_puller()
    assert done.returncode == 0, done.stderr
    assert "verbatim check passed" in done.stdout
    assert "left out as page furniture: 2 line(s) matching 'Page \\\\d+ of \\\\d+': 'Page 1 of 2', 'Page 2 of 2'" in done.stdout

    frontmatter, body = read_document(root / "library/xx/corpora/rules/rules.md")
    assert (frontmatter["id"], frontmatter["divisions"], frontmatter["units"]) == ("xx/corpora/rules/rules", 0, 2)
    assert (frontmatter["source_url"], frontmatter["retrieved"]) == (PDF_URL, date.today().isoformat())
    assert "- Source: https://law.example.gov/rules.pdf\n- Pages: 2\n- Units: 2\n- Retrieved: " in body
    assert "> Verbatim text from the Example Court." in body
    # Lines became paragraphs, the running feet are gone, and struck text is marked.
    assert body.endswith(
        "### RULE 1. SCOPE\n\n"
        "(a) Filing. A motion and its copies shall be filed with the clerk of the court within ten days after service of the order.\n\n"
        "(b) Service. Copies are served on every party.\n\n"
        "### RULE 2. TIME\n\n"
        "(a) Days. A day is a court day, and the clerk keeps the calendar of the court.\n\n"
        "~~(b) An old sentence that the court took out.~~\n\n"
        "(c) Effect. This rule takes effect on the first day of the year.\n"
    )
    # The fingerprint is that of the file itself.
    assert frontmatter["source_sha256"] == hashlib.sha256(make_pdf(*PDF_PAGES)).hexdigest()

    meta = read_yaml(root / "library/xx/corpora/rules/corpus.yaml")
    assert (meta["status"], meta["documents"], meta["unit_heading"]) == ("complete", ["rules.md"], r"^RULE \d+\. .+$")
    assert meta["markup"] == {"struck": "Struck text is kept between ~~ marks."}
    assert check(root) == []
    assert look(root / "library", "xx/corpora/rules/rules#rule-2") == 0
    assert "(a) Days. A day is a court day" in capsys.readouterr().out


def _pdf_changed(change):
    pages = [list(page) for page in PDF_PAGES]
    if change == "cut short":
        return make_pdf(*pages)[:-40]
    if change == "a new mark":
        pages[0].append(("rule", 90, 667.5, 140))  # a rule under "(b) Service."
    elif change == "no page numbers":
        pages = [[mark for mark in page if not str(mark[3]).startswith("Page ")] for page in pages]
    elif change == "a rule gone":
        pages = pages[:1]
    elif change == "words after the end":
        pages[1].insert(-1, ("text", 90, 644, "Subscribe to our newsletter."))
    return make_pdf(*pages)


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        ("cut short", "does not end the way a PDF ends"),
        ("a new mark", "the file uses marks this puller does not account for: underlined x"),
        ("no page numbers", "matches no line at the top or bottom of a page"),
        ("a rule gone", "REFUSING TO WRITE: parsed 1 units, expected at least 2"),
        ("words after the end", "does not end with"),
    ],
)
def test_a_changed_file_stops_the_pdf_puller_and_leaves_the_library_alone(pdf_scaffold, change, refusal):
    root, serve, run_puller, fill = pdf_scaffold
    fill()
    assert run_puller().returncode == 0
    document = root / "library/xx/corpora/rules/rules.md"
    before = (document.read_bytes(), (root / "library/xx/corpora/rules/corpus.yaml").read_bytes())

    serve(_pdf_changed(change))
    done = run_puller()
    assert done.returncode == 1
    assert refusal in done.stderr, done.stderr
    assert (document.read_bytes(), (root / "library/xx/corpora/rules/corpus.yaml").read_bytes()) == before


# ----------------------------------------------------------------------------- the probe

ROBOTS = "https://law.example.gov/robots.txt"


def test_the_probe_reports_what_a_puller_will_get(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[ROBOTS] = "User-agent: *\nCrawl-delay: 3\nDisallow: /search\n"
    web[URL] = PAGE
    args = [URL, "--headings", "--links", "", "--find", "Section 1", "--text", "court of record", "--between", '<div id="content">', "<footer>"]
    assert probe.main(args) == 0
    out = capsys.readouterr().out
    assert "in text   1 places match 'court of record'" in out and "means a court of record." in out
    assert "rules     robots.txt allows this client (lawlibrary-puller/0.2)" in out
    assert "crawl delay: 3; content signals: none" in out and "AI readers turned away: none" in out
    assert "verdict   OPEN\n" in out and "page      html, " in out and "title | Example Code" in out
    assert "h3 | Section 2. Definitions" in out
    assert "find      1 places match 'Section 1'" in out
    assert "start marker occurs 1 time(s), end marker 1 time(s)" in out
    assert "markup a puller must account for (HANDLED): <a> x1, <i> x1, <s> x1, <sup> x1, <table> x1" in out
    assert "first | Example Code" in out and "last  | Copies are certified on request." in out
    assert web.fetched == [ROBOTS, URL]
    assert probe.main([URL]) == 0  # the second look is read from the cache
    assert "verdict   OPEN (read from the cache; --fresh fetches it again)" in capsys.readouterr().out
    assert web.fetched == [ROBOTS, URL]


def test_the_probe_resolves_links_the_way_a_browser_does(web, tmp_path, monkeypatch, capsys):
    """The page says where its relative links start. Without that, the probe would print an
    address the publisher never wrote, and a worker would go on to request it."""
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[ROBOTS] = "User-agent: *\nAllow: /\n"
    page = "https://law.example.gov/courts/rules/local"
    web[page] = PAGE.replace("<head>", '<head><base href="/" />').replace("<footer>", '<footer><a href="terms/use">Terms of use</a>')
    assert "<base" in web[page] and "terms/use" in web[page]
    assert probe.main([page, "--links", "terms"]) == 0
    out = capsys.readouterr().out
    assert "https://law.example.gov/terms/use | Terms of use" in out
    assert "courts/rules/terms" not in out


def _stamped(stamps, page=None):
    """A page whose server writes a new id into it on each request."""
    return lambda: (page or PAGE).replace("<h2>", f'<h2 id="fold-{next(stamps)}">', 1)


def test_the_probe_shows_what_a_server_writes_anew_on_each_request(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[ROBOTS] = "User-agent: *\nAllow: /\n"
    web[URL] = _stamped(iter(["0f3a9c2e", "77b01d4a"]))
    bounds = ["--between", '<div id="content">', "<footer>"]
    assert probe.main([URL, *bounds, "--twice"]) == 0
    out = capsys.readouterr().out
    assert "twice     fetched once more, apart from the cache" in out
    assert "between the markers: 1 places differ, in the markup only: the text is the same" in out
    assert "| fold-0f3a9c2e  ->  fold-77b01d4a  (x1)" in out
    assert "proposal: VOLATILE = [r'fold-[0-9a-f]{8}']" in out
    assert web.fetched == [ROBOTS, URL, URL]
    assert "fold-0f3a9c2e" in pull.fetch_source(URL).text  # the cache still holds the first copy

    web[URL] = PAGE
    assert probe.main([URL, "--fresh", "--twice"]) == 0
    assert "the page: the two copies are the same, so source_sha256 is steady" in capsys.readouterr().out

    days = iter(["Monday", "Tuesday"])
    web[URL] = lambda: PAGE.replace("Copies are certified on request.", f"Copies are certified on {next(days)}.")
    assert probe.main([URL, "--fresh", *bounds, "--twice"]) == 0
    out = capsys.readouterr().out
    assert "between the markers: 1 places differ, AND THE TEXT DIFFERS" in out and "| Monday.  ->  Tuesday.  (x1)" in out
    assert "A puller cannot give a steady text from this page as bounded." in out and "proposal" not in out


def test_the_probe_warns_about_a_page_too_short_to_be_a_source(web, tmp_path, monkeypatch, capsys):
    """A firewall can answer with status 200 and a page that only says the request was rejected."""
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[ROBOTS] = "User-agent: *\nAllow: /\n"
    web[URL] = "<html><head><title>Request Rejected</title></head><body>The requested URL was rejected.</body></html>"
    assert probe.main([URL]) == 0
    out = capsys.readouterr().out
    assert "verdict   OPEN" in out and "title | Request Rejected" in out
    assert "WARNING: the page holds only" in out and "treat the address as REFUSED" in out
    web[URL] = PAGE
    assert probe.main([URL, "--fresh"]) == 0
    assert "the page holds only" not in capsys.readouterr().out


def test_the_probe_fetches_no_page_a_puller_may_not_fetch(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[ROBOTS] = "User-agent: *\nContent-Signal: search=yes,ai-train=no\nAllow: /\n\nUser-agent: GPTBot\nDisallow: /\n"
    web[URL] = PAGE
    assert probe.main([URL]) == 1
    out = capsys.readouterr().out
    assert "content signals: ai-train=no, search=yes" in out and "AI readers turned away: GPTBot" in out
    assert "verdict   REFUSED: robots.txt on law.example.gov reserves a use of its pages" in out
    assert web.fetched == [ROBOTS]


def test_the_probe_can_read_the_rules_alone_and_names_what_it_cannot_read(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL] = PAGE
    web[URL + "/moved"] = FakeResponse("<h1>Error</h1>", "https://law.example.gov/error.html")
    assert probe.main(["--rules", URL]) == 0
    assert "no page was fetched" in capsys.readouterr().out and URL not in web.fetched
    assert probe.main([URL + "/moved", URL + "/missing"]) == 1
    out = capsys.readouterr().out
    assert "verdict   REFUSED: https://law.example.gov/code/moved redirects to https://law.example.gov/error.html" in out
    assert "verdict   REFUSED: could not fetch https://law.example.gov/code/missing: HTTP Error 404" in out


def test_the_probe_keeps_its_own_cache_only_while_it_runs(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(probe.tempfile, "gettempdir", lambda: str(tmp_path))
    web[URL] = PAGE
    assert probe.main([URL]) == 0
    assert f"cache: {tmp_path / 'lawlibrary-probe-cache'}" in capsys.readouterr().out
    assert "LAWLIBRARY_HTTP_CACHE" not in os.environ and len(list((tmp_path / "lawlibrary-probe-cache").iterdir())) == 1


# ----------------------------------------------------------------------------- the README tables


def test_the_readme_tables_are_written_from_the_index(tmp_path, capsys):
    lib, index = build_tree(tmp_path), tmp_path / "index"
    built = build_index.build(lib)
    readme = tmp_path / "README.md"
    readme.write_text(f"# Library\n\n{build_index.TABLES_START}\n\nold\n\n{build_index.TABLES_END}\n\nMore.\n", encoding="utf-8")
    build_index.write(built, index)
    assert "README.md: coverage tables out of date" not in build_index.stale(built, index)
    text = readme.read_text(encoding="utf-8")
    assert text.startswith("# Library\n\n" + build_index.TABLES_START + "\n\n| Jurisdiction | Name | Level |\n|---|---|---|\n| `int` | International | international |\n")
    assert "| `xx/north/courts/appeals` | Appeals | appellate |\n" in text
    assert "| `xx/north/corpora/court-rules` | North Court Rules | stub | 0 |\n" in text
    assert text.endswith("| Local Rules | complete | 2 |\n\n" + build_index.TABLES_END + "\n\nMore.\n")
    build_index.write(built, index)  # a second run changes nothing
    assert readme.read_text(encoding="utf-8") == text

    readme.write_text(text.replace("| stub | 0 |", "| complete | 12 |"), encoding="utf-8")
    assert build_index.stale(built, index) == ["README.md: coverage tables out of date"]
    readme.write_text("# Library\n", encoding="utf-8")
    assert build_index.stale(built, index) == ["README.md: the two coverage table markers are missing"]
    readme.unlink()  # an index kept without a README beside it has nothing to check
    assert build_index.stale(built, index) == []


# ----------------------------------------------------------------------------- the unit check


def git(root, *args):
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *args],
        capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


FINISHED = {
    "Output: TODO name the files and the heading scheme (see\n.claude/skills/add-corpus/references/heading-patterns.md).": "Output: code.md, one unit per section.",
    "Coverage: TODO say what is included and what is deliberately left out, in the same words as\ncoverage_notes in corpus.yaml.": "Coverage: the whole code as the page shows it.",
    "        # TODO: map the source's headings": "        # The source's headings map",
    (
        '    if "TODO" in (PUBLISHER, START_MARKER, END_MARKER, FIRST_WORDS, LAST_WORDS, CURRENCY_NOTE):\n'
        '        raise LayoutError("this puller is still a scaffold: replace every TODO first")\n'
    ): "",
}


@pytest.fixture
def unit(scaffold):
    """A repository whose last commit holds a stub corpus, and a working tree in which that
    corpus has been pulled: one unit of growth, not yet committed."""
    root, serve, run_puller, fill = scaffold
    (root / ".gitignore").write_text("cache/\n__pycache__/\n", encoding="utf-8")
    shutil.copy(REPO_ROOT / "tools" / "build_index.py", root / "tools" / "build_index.py")
    build_index.write(build_index.build(root / "library"), root / "index")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    fill()
    # What is left of the scaffold goes too: a finished unit says TODO nowhere.
    puller = root / "pullers/xx/code.py"
    text = puller.read_text(encoding="utf-8")
    for old, new in FINISHED.items():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    puller.write_text(text, encoding="utf-8")
    assert run_puller().returncode == 0
    edit_yaml(root / "library/xx/corpora/code/corpus.yaml", coverage_notes="The whole code as the page shows it.")
    build_index.write(build_index.build(root / "library"), root / "index")
    return root


def verdict(root, **kwargs):
    lines, result = check_unit.check("HEAD", root, run_suite=False, timeout=120, **kwargs)
    return result, "\n".join(lines)


def test_a_pulled_corpus_is_one_unit_and_its_puller_writes_it_again(unit):
    result, out = verdict(unit)
    assert result == "OK", out
    assert "unit      text of corpus xx/corpora/code" in out
    assert "PASS scope" in out and "PASS one unit" in out and "PASS no TODO" in out
    assert "PASS from source pullers/xx/code.py writes the same 2 files again, from the cache at " in out
    assert "PASS cut short   10% refused, 35% refused, 60% refused, 85% refused" in out
    assert "PASS steady      1 source page(s) fetched a second time give the same files" in out
    assert check_unit.changed_paths("HEAD", unit) == {
        "index/catalog.json": "M",
        "index/catalog/xx.json": "M",
        "library/xx/corpora/code/code.md": "A",
        "library/xx/corpora/code/corpus.yaml": "M",
        "pullers/xx/code.py": "M",
    }


def test_text_edited_by_hand_is_not_what_the_puller_writes(unit):
    document = unit / "library/xx/corpora/code/code.md"
    document.write_text(document.read_text(encoding="utf-8").replace("a court of record", "a court of law"), encoding="utf-8")
    result, out = verdict(unit)
    assert result == "NOT OK"
    assert "FAIL from source" in out and "code.md differs from what the puller writes" in out
    assert '-1. "Court" means a court of law.' in out and '+1. "Court" means a court of record.' in out


def test_text_with_no_puller_behind_it_is_refused(unit):
    typed = unit / "library/xx/north/corpora/court-rules/rules.md"
    typed.write_text("---\nid: xx/north/corpora/court-rules/rules\n---\n\n### Rule 1\n\nTyped from memory.\n", encoding="utf-8")
    result, out = verdict(unit)
    assert result == "NOT OK"
    assert "library/xx/north/corpora/court-rules: documents changed but the corpus names no puller that exists" in out
    assert "this change holds 2 units" in out


def test_a_puller_that_writes_part_of_a_page_is_caught(unit):
    """Without an end marker, a check of the last words and a real least count, a page that
    arrives cut short is written as if it were whole."""
    puller = unit / "pullers/xx/code.py"
    text = puller.read_text(encoding="utf-8")
    for old, new in {
        "fragment = between(source.text, START_MARKER, END_MARKER)": "fragment = source.text[source.text.index(START_MARKER):].split(END_MARKER)[0]",
        "expect_edges(lines, first=FIRST_WORDS, last=LAST_WORDS)": "expect_edges(lines, first=FIRST_WORDS)",
        "MIN_UNITS = 3": "MIN_UNITS = 1",
    }.items():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    puller.write_text(text, encoding="utf-8")
    result, out = verdict(unit)
    assert result == "NOT OK"
    assert "PASS from source" in out  # the whole page still gives the same text
    assert "FAIL cut short" in out and "wrote a different text instead of refusing" in out


def _pull_again(root, run_puller):
    assert run_puller().returncode == 0
    edit_yaml(root / "library/xx/corpora/code/corpus.yaml", coverage_notes="The whole code as the page shows it.")
    build_index.write(build_index.build(root / "library"), root / "index")


def test_a_fingerprint_that_changes_with_each_fetch_is_caught_and_explained(unit, scaffold, web, tmp_path_factory, monkeypatch):
    """A page can carry an id that its server builds for each request. A puller run from the
    cache always sees the same copy, so only a second copy shows that source_sha256 would
    change on every run. The check fetches one, says what to do, and passes once it is done."""
    root, serve, run_puller, _fill = scaffold
    serve(_stamped(iter(["0f3a9c2e", "77b01d4a", "c0ffee00"])))
    _pull_again(root, run_puller)
    result, out = verdict(root)
    assert result == "NOT OK", out
    assert "PASS from source" in out and "PASS cut short" in out
    assert "FAIL steady" in out and "The text is the same and only the fingerprint of the source differs" in out
    assert "--twice` and declare it in the VOLATILE list of pullers/xx/code.py" in out
    fetched = web.fetched.count(URL)

    puller = root / "pullers/xx/code.py"
    text = puller.read_text(encoding="utf-8")
    assert text.count("VOLATILE: list[str] = []") == 1
    puller.write_text(text.replace("VOLATILE: list[str] = []", 'VOLATILE: list[str] = [r"fold-[0-9a-f]{8}"]'), encoding="utf-8")
    _pull_again(root, run_puller)
    result, out = verdict(root)
    assert result == "OK", out
    assert "PASS steady      1 source page(s) fetched a second time give the same files" in out
    assert web.fetched.count(URL) == fetched  # the second copy is fetched once, however often the check runs

    # A reviewer's cache holds another copy again: the declared value no longer shows.
    other = tmp_path_factory.mktemp("reviewer") / "cache"  # outside the tree, as a cache must be
    with pull.cache_at(other):
        assert "fold-c0ffee00" in pull.fetch_source(URL).text
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(other))
    web[URL] = _stamped(iter(["deadbeef"]))
    result, out = verdict(root)
    assert result == "OK", out


def test_a_copy_from_another_fetch_explains_a_fingerprint_that_differs(unit, scaffold, web, tmp_path_factory, monkeypatch):
    root, serve, run_puller, _fill = scaffold
    serve(_stamped(iter(["0f3a9c2e", "77b01d4a"])))
    _pull_again(root, run_puller)
    other = tmp_path_factory.mktemp("reviewer") / "cache"  # outside the tree, as a cache must be
    with pull.cache_at(other):
        pull.fetch_source(URL)
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(other))
    result, out = verdict(root)
    assert result == "NOT OK"
    assert "FAIL from source" in out and "-source_sha256: " in out
    assert "The text is the same and only the fingerprint of the source differs" in out and "VOLATILE" in out


def test_a_text_that_changes_between_two_fetches_is_not_steady(unit, scaffold, web):
    root, serve, run_puller, _fill = scaffold
    fees = iter(["$240", "$250"])
    serve(lambda: PAGE.replace("$240", next(fees)))
    _pull_again(root, run_puller)
    result, out = verdict(root)
    assert result == "NOT OK"
    assert "FAIL steady" in out and "fed 1 source page(s) fetched a second time, pullers/xx/code.py writes a different text" in out
    assert "-Complaint | $240" in out and "+Complaint | $250" in out


def test_only_the_lines_that_fingerprint_the_source_count_as_the_fingerprint():
    ours = {"code.md": "---\nsource_sha256: aa\nsource_etag: x\nunits: 3\n---\nText.\n", "corpus.yaml": "status: complete\n"}
    assert check_unit._only_fingerprint(ours, dict(ours)) == set()
    theirs = {**ours, "code.md": ours["code.md"].replace("aa", "bb").replace("etag: x", "etag: y")}
    assert check_unit._only_fingerprint(ours, theirs) == {"source_sha256", "source_etag"}
    advice = check_unit._fingerprint_advice({"source_sha256", "source_etag"}, "pullers/xx/code.py")
    assert "VOLATILE list of pullers/xx/code.py" in advice and "record_validators=False" in advice
    assert check_unit._only_fingerprint(ours, {**theirs, "code.md": theirs["code.md"].replace("Text.", "Other.")}) == set()
    assert check_unit._only_fingerprint(ours, {"code.md": theirs["code.md"]}) == set()


def test_the_puller_checks_need_the_cache_or_say_what_was_not_proven(unit, monkeypatch):
    result, out = verdict(unit, pull=False)
    assert result == "NOT PROVEN" and "SKIP from source  --no-pull" in out
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(unit / "nowhere"))
    result, out = verdict(unit)
    assert result == "NOT OK" and "did not run again" in out  # no cache and, in a test, no network


def test_a_unit_keeps_to_its_own_files(unit):
    (unit / "tools" / "lib" / "pull.py").write_text((unit / "tools/lib/pull.py").read_text(encoding="utf-8") + "\n# easier\n", encoding="utf-8")
    (unit / "docs").mkdir()
    (unit / "docs" / "notes.md").write_text("Notes.\n", encoding="utf-8")
    (unit / "plugins/lawlibrary/.claude-plugin").mkdir(parents=True)
    (unit / "plugins/lawlibrary/.claude-plugin/plugin.json").write_text("{}\n", encoding="utf-8")
    edit_yaml(unit / "library/xx/jurisdiction.yaml", description="TODO")
    result, out = verdict(unit, pull=False)
    assert result == "NOT OK"
    assert "tools/lib/pull.py: a unit does not change this file" in out
    assert "docs/notes.md: a unit does not change this file" in out
    assert "plugins/lawlibrary/.claude-plugin/plugin.json: the version is bumped by whoever lands the unit" in out
    assert "library/xx/jurisdiction.yaml: still says TODO" in out


def test_one_change_holds_one_unit(unit):
    assert new_jurisdiction.main(["xx/east", "--name", "East", "--level", "state", "--library", str(unit / "library")]) == 0
    result, out = verdict(unit, pull=False)
    assert "unit      new jurisdiction xx/east" in out and "unit      text of corpus xx/corpora/code" in out
    assert "FAIL one unit" in out and "this change holds 2 units. Land them one at a time" in out


def test_the_readme_changes_only_between_its_markers(unit):
    readme = unit / "README.md"
    readme.write_text(f"# Library\n\n{build_index.TABLES_START}\n\n{build_index.TABLES_END}\n", encoding="utf-8")
    git(unit, "add", "README.md")
    git(unit, "commit", "-q", "-m", "readme")
    build_index.write(build_index.build(unit / "library"), unit / "index")
    assert "README.md" in check_unit.changed_paths("HEAD", unit)
    assert check_unit.scope_problems({"README.md": "M"}, "HEAD", unit) == []
    readme.write_text(readme.read_text(encoding="utf-8").replace("# Library", "# My library"), encoding="utf-8")
    assert check_unit.scope_problems({"README.md": "M"}, "HEAD", unit) == [
        "README.md: changed outside the coverage tables that tools/build_index.py writes"
    ]


def test_nothing_to_check_is_not_a_pass(unit):
    git(unit, "add", "-A")
    git(unit, "commit", "-q", "-m", "unit")
    result, out = verdict(unit)
    assert result == "NOT OK" and "nothing differs from HEAD" in out
    lines, result = check_unit.check("HEAD~1", unit, run_suite=False, timeout=120)
    assert result == "OK", lines


# ----------------------------------------------------------------------------- the unit check: sources

ACT = "https://law.example.gov/acts/courts"
CODE = "https://codes.example.com/north"
QUOTE = "The trial court of each county has original jurisdiction in all civil cases."
ACT_PAGE = (
    "<html><body><h1>Courts Act</h1>\n<p>Section 4. The trial court of each county has original\n"
    f'jurisdiction in all civil cases.</p><p>See <a href="{CODE}">the code at its publisher</a>.</p></body></html>'
)
SECTION = "xx/corpora/constitution/constitution#article-i-section-2"


@pytest.fixture
def stated(unit, web, tmp_path_factory):
    """The unit, a way to add a statement to a jurisdiction record, and a way to write the
    evidence file for it."""
    web[ACT] = ACT_PAGE
    record = unit / "library/xx/north/jurisdiction.yaml"

    def say(sources=(ACT,), verified=None, **more):
        data = read_yaml(record)
        note = {"topic": "courts", "text": "Each county's trial court hears every civil case.", "sources": list(sources)}
        data["notes"] = [*(data.get("notes") or []), {**note, "verified": verified or date.today().isoformat()}]
        data.update(more)
        record.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")

    def proof(*entries):
        path = tmp_path_factory.mktemp("work") / "evidence.yaml"
        path.write_text(yaml.safe_dump(list(entries), sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
        return path

    return unit, say, proof


def test_a_statement_stands_on_a_quote_from_each_source(stated):
    root, say, proof = stated
    say(sources=[ACT, SECTION])
    result, out = verdict(root)
    assert result == "NOT PROVEN" and "1 new statements were not compared with their sources" in out
    result, out = verdict(root, evidence=proof({"source": ACT, "quote": QUOTE}, {"source": SECTION, "quote": "The judicial power is vested in the courts."}))
    assert result == "OK", out
    assert "1 new addresses answer, 1 new statements stand on 2 quotes" in out
    assert "(courts)" in out and "says | Each county's trial court hears every civil case." in out
    assert f"from {ACT}" in out and f"| {QUOTE}" in out  # the reviewer reads statement and quote together


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ({"source": ACT, "quote": "The trial court of each county has jurisdiction in all civil cases."}, f"the quote is not in {ACT} word for word"),
        ({"source": ACT, "quote": "The trial court of each county ... in all civil cases."}, f"the quote is not in {ACT} word for word"),
        ({"source": ACT, "quote": "original jurisdiction"}, "the quote is too short to prove anything"),
        ({"source": ACT + "/gone", "quote": QUOTE}, f"{ACT}/gone could not be read"),
        ({"source": ACT}, "evidence entry 1: give `source` and one of `quote` and `linked_from`"),
        ({"source": "xx/north", "quote": QUOTE}, "it names no document"),
    ],
)
def test_a_quote_that_is_not_the_words_of_the_source_proves_nothing(stated, entry, message):
    root, say, proof = stated
    say()
    result, out = verdict(root, evidence=proof(entry))
    assert result == "NOT OK" and message in out
    assert f"no quote in the evidence file stands in {ACT}" in out


def test_every_new_address_answers_or_is_linked_from_a_page_that_does(stated, web):
    root, say, proof = stated
    gazette = "https://law.example.gov/gazette"
    web["https://codes.example.com/robots.txt"] = "User-agent: *\nContent-Signal: ai-train=no\nAllow: /\n"
    say(official_sources=[{"name": "Code", "url": CODE, "kind": "code"}, {"name": "Gazette", "url": gazette, "kind": "gazette"}])
    good = {"source": ACT, "quote": QUOTE}
    result, out = verdict(root, evidence=proof(good))
    assert result == "NOT OK"
    assert f"{gazette} does not answer: could not fetch" in out
    assert f"this client is not given {CODE} (robots.txt on codes.example.com reserves a use of its pages" in out
    web[gazette] = "<html><body><p>The gazette.</p></body></html>"
    result, out = verdict(root, evidence=proof(good, {"source": CODE, "linked_from": ACT}))
    assert result == "OK", out
    assert f"not read by this client; {ACT} links to it" in out
    result, out = verdict(root, evidence=proof(good, {"source": CODE, "linked_from": gazette}))
    assert result == "NOT OK" and f"{gazette} holds no link to {CODE}" in out
    assert CODE not in web.fetched  # a page the publisher reserves is never fetched, not even to check it


def test_a_link_is_read_against_the_base_address_its_page_declares():
    page = '<html><head><base href="/"></head><body><a href="north">The code</a></body></html>'
    here = "https://codes.example.com/about/publisher"
    assert check_unit.links_to(page, here, CODE)
    assert not check_unit.links_to(page.replace('<base href="/">', ""), here, CODE)


def test_a_statement_cannot_rest_on_a_page_this_client_is_not_given(stated, web):
    root, say, proof = stated
    web["https://codes.example.com/robots.txt"] = "User-agent: GPTBot\nDisallow: /\n"
    say(sources=[CODE])
    result, out = verdict(root, evidence=proof({"source": CODE, "linked_from": ACT}))
    assert result == "NOT OK" and f"{CODE} is a page this client is not given, so a statement cannot rest on it" in out


def test_verified_is_the_day_the_sources_were_read(stated):
    root, say, proof = stated
    say(verified="2025-06-01")
    result, out = verdict(root, evidence=proof({"source": ACT, "quote": QUOTE}))
    assert result == "NOT OK" and "verified says 2025-06-01, and today is " in out


RULE_PDF = [
    ("text", 100, 700, "RULE 1. JURISDICTION", {"face": "F2"}),
    ("text", 90, 680, "(a) The trial court of each county has original jurisdiction"),
    ("text", 72, 666, "in all civil cases."),
    ("text", 90, 652, "(b) An appeal lies to the district court in every case."),
    ("rule", 90, 655.5, 360),  # the source strikes (b) through
]


def test_the_probe_reads_a_pdf_the_way_a_puller_will(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(RULE_PDF)
    assert probe.main(["--lines", "--text", "original", "--twice", URL + ".pdf"]) == 0
    out = capsys.readouterr().out
    assert "page      pdf, " in out and ", 1 page(s), 4 lines of text" in out
    assert "marks a puller must account for (HANDLED): struck x" in out
    assert "Struck text is text taken out. It is written ~~like this~~ below" in out
    assert "p1 at 100.0 to 222.8 gap   top size 11.0 B- | RULE 1. JURISDICTION" in out
    assert "p1 at  72.0 to 150.8 gap   3.0 size 11.0 -- | in all civil cases." in out
    assert "in text   1 places match 'original'" in out and "has original jurisdiction in all civil cases. ~~(b) An appeal" in out
    assert "twice     the second copy is the same file, byte for byte" in out


def test_the_probe_shows_which_lines_of_a_pdf_carry_marks(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(RULE_PDF)
    assert probe.main(["--marks", URL + ".pdf"]) == 0
    out = capsys.readouterr().out
    assert "marks     1 of 4 lines hold struck, underlined, coloured, italic or raised type" in out
    assert "p1  45 glyphs s45  u0   c0   i0   r0   y0   n0   | ~~(b) An appeal lies to the district court in every case.~~" in out
    # A file without such marks says so in one line.
    web[URL + "-plain.pdf"] = make_pdf(RULE_PDF[:3])
    assert probe.main(["--marks", URL + "-plain.pdf"]) == 0
    out = capsys.readouterr().out
    assert "marks     0 of 3 lines hold struck, underlined, coloured, italic or raised type" in out and " glyphs s" not in out


def test_the_probe_counts_glyphs_with_no_character_and_words_split_differently(web, tmp_path, monkeypatch, capsys):
    """Two things a puller stops on that the count of differing pages does not show. A worker
    reads them here, before it writes a puller for the file."""
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(RULE_PDF)
    assert probe.main([URL + ".pdf"]) == 0
    out = capsys.readouterr().out
    assert "glyphs the file gives no character for: 0\n" in out and "words the two libraries split differently: 0\n" in out
    web[URL + "-split.pdf"] = make_pdf([("text", 72, 700, "the affiant is authorized so to verify the oath."), ("text", 72, 680, "A second line of plain text.")])
    import pypdf

    real = pypdf.PageObject.extract_text
    with monkeypatch.context() as patch:  # the second library ends a word where the first does not
        patch.setattr(pypdf.PageObject, "extract_text", lambda self, *a, **k: real(self, *a, **k).replace("verify", "ve rify"))
        assert probe.main([URL + "-split.pdf"]) == 0
    out = capsys.readouterr().out
    assert "pages the two libraries read differently: 0 of 1" in out
    assert "words the two libraries split differently: 1 (on pages where they read the same characters)." in out
    assert "only the page shows which is right. A puller refuses this file" in out
    assert "              page 1: one library reads 'verify', the other 've rify'" in out
    web[URL + "-drawn.pdf"] = make_pdf([("text", 72, 700, "see the form [5]"), ("text", 148.5, 700, "\x01", {"face": "F6"})])
    assert probe.main(["--marks", URL + "-drawn.pdf"]) == 0
    out = capsys.readouterr().out
    assert "glyphs the file gives no character for: 1 on 1 of 1 page(s), each written \ufffd below." in out
    assert "The file draws them and does not say what they are. A puller refuses this file" in out
    assert "marks     1 of 1 lines hold" in out and "or with no character in the file" in out
    assert "y0   n1   | see the form [5]\ufffd" in out


def test_the_probe_stops_on_a_machine_with_another_release_of_a_pdf_library(web, tmp_path, monkeypatch, capsys):
    """A count the probe prints is only as good as the two libraries behind it. With another
    release than requirements.txt names it reads nothing and says what to run."""
    from importlib import metadata

    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(RULE_PDF)
    real = metadata.version
    monkeypatch.setattr(metadata, "version", lambda name: "6.17.0" if name == "pypdf" else real(name))
    assert probe.main([URL + ".pdf"]) == 2
    said = capsys.readouterr()
    assert "STOPPED: this machine has pypdf 6.17.0, and the PDF reader is checked with pypdf 7.4.2." in said.err
    assert "run pip install -r requirements.txt" in said.err and "pages the two libraries" not in said.out


def test_the_probe_names_each_face_of_symbols_and_writes_the_file_out_for_a_look(web, tmp_path, monkeypatch, capsys):
    """Both libraries read what the file calls a glyph. Whether the page shows that character
    is seen only on the page, so the probe says which glyphs to look at and where the file is."""
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    data = make_pdf([
        ("text", 72, 700, "prescribed by 28 U.S.C."),
        ("text", 200, 700, "'", {"face": "F4"}),
        ("text", 214, 700, "636(a)."),
        ("text", 72, 686, "The next line."),
    ])
    web[URL + "-wp.pdf"] = data
    assert probe.main(["--marks", "--save", str(tmp_path / "view"), URL + "-wp.pdf"]) == 0
    out = capsys.readouterr().out
    assert "marks a puller must account for (HANDLED): symbol x1" in out
    assert "symbol: glyphs in a face of symbols." in out and "compare each with the page" in out
    assert "face of symbols WPTypographicSymbols: the file gives ' (U+0027) x1" in out
    assert "marks     1 of 2 lines hold struck, underlined, coloured, italic or raised type, or a glyph in a face of symbols" in out
    assert "y1   n0   | prescribed by 28 U.S.C. ' 636(a)." in out
    (saved,) = (tmp_path / "view").iterdir()
    assert saved.suffix == ".pdf" and saved.read_bytes() == data
    assert f"saved     {saved} (the file as fetched: open it to see a page as a person sees it)" in out
    # Nothing is written into the repository.
    with pytest.raises(SystemExit):
        probe.main(["--save", str(REPO_ROOT / "view-of-a-file"), URL + "-wp.pdf"])
    assert "name a directory outside the repository" in capsys.readouterr().err
    assert not (REPO_ROOT / "view-of-a-file").exists()


def test_the_probe_counts_what_decides_whether_a_pdf_can_be_pulled(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(RULE_PDF)
    assert probe.main([URL + ".pdf"]) == 0
    out = capsys.readouterr().out
    assert "pages the two libraries read differently: 0 of 1\n" in out
    assert "lines that end in a letter and a hyphen: 0 of 4\n" in out

    # A file typeset with words broken at the ends of its lines, and a second page that the
    # two libraries read in different orders.
    typeset = [
        ("text", 72, 700, "The clerk keeps the calen-"),
        ("text", 72, 686, "dar of the court and en-"),
        ("text", 72, 672, "ters each order in it."),
    ]
    web[URL + "-typeset.pdf"] = make_pdf(typeset, [("text", 72, 700, "First line."), ("text", 72, 686, "Second line.")])
    import pypdf

    real = pypdf.PageObject.extract_text
    monkeypatch.setattr(
        pypdf.PageObject, "extract_text",
        lambda self, *a, **k: "Second line. First line." if "First line." in real(self, *a, **k) else real(self, *a, **k),
    )
    assert probe.main([URL + "-typeset.pdf"]) == 0
    out = capsys.readouterr().out
    assert "WARNING: page 2: the two readings hold the same words in a different order (columns, or a table). A puller refuses this file" in out
    assert "pages the two libraries read differently: 1 of 2\n" in out
    assert "lines that end in a letter and a hyphen: 2 of 5 (more than one in fifty: the file breaks words at the ends of lines)\n" in out


LINKED_PDF = [
    ("text", 72, 700, "Set the hearing on the scheduling page, then file."),
    ("link", 182, 697, 267, 710, "https://www.example.gov/hearings"),  # over "scheduling page,"
    ("link", 400, 100, 440, 120, "https://www.example.gov/seal"),  # over no text
]


def test_the_probe_shows_where_a_pdf_link_lies_and_where_it_leads(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(LINKED_PDF)
    assert probe.main(["--lines", "--text", "scheduling page, then", URL + ".pdf"]) == 0
    out = capsys.readouterr().out
    assert "link on page 1: [scheduling page,] -> https://www.example.gov/hearings" in out
    assert "link on page 1: (on no text, so a puller cannot write it) -> https://www.example.gov/seal" in out
    # A line as a puller gets it carries the address. The text for quotes does not.
    assert "| Set the hearing on the [scheduling page,](https://www.example.gov/hearings) then file." in out
    assert "in text   1 places match 'scheduling page, then'" in out


def test_a_quote_can_run_over_a_link_in_a_pdf(stated, web):
    root, say, proof = stated
    web[ACT + ".pdf"] = make_pdf(LINKED_PDF)
    say(sources=[ACT + ".pdf"])
    result, out = verdict(root, evidence=proof({"source": ACT + ".pdf", "quote": "Set the hearing on the scheduling page, then file."}))
    assert result == "OK" and f"from {ACT}.pdf" in out


def test_the_probe_refuses_a_pdf_that_cannot_be_the_publishers_text(web, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LAWLIBRARY_HTTP_CACHE", str(tmp_path / "cache"))
    web[URL + ".pdf"] = make_pdf(RULE_PDF)[:500]
    web[URL + "/scan.pdf"] = make_pdf([("image", 0, 0, 612, 792)])
    assert probe.main([URL + ".pdf"]) == 1
    assert "REFUSED: https://law.example.gov/code.pdf: the file does not end the way a PDF ends" in capsys.readouterr().out
    assert probe.main([URL + "/scan.pdf"]) == 1
    assert "REFUSED: https://law.example.gov/code/scan.pdf: page 1 is a picture of a page (a scan)" in capsys.readouterr().out


def test_a_quote_can_stand_in_a_pdf_but_not_in_text_it_strikes_through(stated, web):
    root, say, proof = stated
    web[ACT + ".pdf"] = make_pdf(RULE_PDF)
    say(sources=[ACT + ".pdf"])
    result, out = verdict(root, evidence=proof({"source": ACT + ".pdf", "quote": QUOTE}))
    assert result == "OK" and f"from {ACT}.pdf" in out  # the quote runs over the end of a line of the file
    result, out = verdict(root, evidence=proof({"source": ACT + ".pdf", "quote": "An appeal lies to the district court in every case."}))
    assert result == "NOT OK" and f"the quote stands in text that {ACT}.pdf strikes through" in out
    result, out = verdict(root, evidence=proof({"source": ACT + ".pdf", "quote": "The trial court of each county has no jurisdiction."}))
    assert result == "NOT OK" and f"the quote is not in {ACT}.pdf word for word" in out


def test_a_pdf_the_check_cannot_read_is_left_to_the_reviewer(stated, web):
    root, say, proof = stated
    web[ACT + ".pdf"] = make_pdf([("image", 0, 0, 612, 792)])
    say(sources=[ACT + ".pdf"])
    result, out = verdict(root, evidence=proof({"source": ACT + ".pdf", "quote": QUOTE}))
    assert result == "NOT PROVEN" and "is a PDF the check could not read (" in out and "is a picture of a page" in out
    result, out = verdict(root, evidence=proof({"source": ACT + ".pdf", "quote": QUOTE}, {"source": CODE, "linked_from": ACT + ".pdf"}))
    assert f"{ACT}.pdf is a PDF. A link is shown by a page that holds it" in out


def test_struck_text_in_the_library_carries_no_statement_either():
    text = "The court sits in two places. ~~It sits in a third place as well.~~ It sits daily."
    assert check_unit.stands_in(text, "The court sits in two places.") == "yes"
    assert check_unit.stands_in(text, "It sits in a third place as well.") == "struck"
    assert check_unit.stands_in(text, "places. ~~It sits in a third") == "struck"
    assert check_unit.stands_in(text, "It sits weekly.") == "no"
    assert check_unit.stands_in(text + " It sits in a third place as well.", "It sits in a third place as well.") == "yes"


def test_the_cache_holds_pages_from_the_day_of_retrieval(unit):
    for page in (unit / "cache").glob("*.json"):
        os.utime(page, (page.stat().st_atime, page.stat().st_mtime - 2 * 86400))
    result, out = verdict(unit)
    assert result == "NOT OK" and "holds pages fetched on" in out and "a new, empty directory" in out

