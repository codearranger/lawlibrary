"""Index v2: what each file holds, that a build is repeatable, and that staleness is caught."""

import json

from helpers import build_tree, corpus, edit_yaml

import build_index as B
from lib.library import INDEX_DIR, LIBRARY_DIR, REPO_ROOT

TRIAL = "xx/north/alpha-county/courts/trial-court"
APPEALS = "xx/north/courts/appeals"
SUPREME = "xx/courts/supreme-court"


def by_id(entries):
    return {e["id"]: e for e in entries}


# ----------------------------------------------------------------------------- the fixture tree


def test_build_produces_one_file_per_view(tmp_path):
    files = B.build(build_tree(tmp_path))
    assert list(files) == [
        "catalog.json",
        "catalog/xx.json",
        "catalog/xx/north.json",
        "catalog/xx/north/alpha-county.json",
        "courts.json",
        "jurisdictions.json",
    ]
    assert all(obj["format_version"] == 2 for obj in files.values())


def test_jurisdiction_entries(tmp_path):
    entries = by_id(B.build(build_tree(tmp_path))["jurisdictions.json"]["jurisdictions"])
    assert list(entries) == ["int", "int/eu", "xx", "xx/north", "xx/north/alpha-city", "xx/north/alpha-county"]

    county = entries["xx/north/alpha-county"]
    assert county == {
        "id": "xx/north/alpha-county",
        "name": "Alpha County",
        "official_name": None,
        "level": "county",
        "kind": "charter county",
        "parent": "xx/north",
        "within": [],
        "member_of": [],
        "applicable": [
            {"id": "xx/north/alpha-county", "relation": "self"},
            {"id": "xx/north", "relation": "ancestor"},
            {"id": "xx", "relation": "ancestor"},
            {"id": "int", "relation": "ancestor"},
            {"id": "int/eu", "relation": "member"},
        ],
        "children": [],
        "children_planned": [],
        "iso_code": None,
        "ocd_id": None,
        "fips_code": None,
        "legal_system": "common-law",
        "languages": ["en"],
        "corpora": [],
        "courts": [TRIAL],
        "courts_serving": [
            {"court": TRIAL, "via": "xx/north/alpha-county"},
            {"court": APPEALS, "via": "xx/north/alpha-county", "divisions": ["First Division"]},
            {"court": SUPREME, "via": "xx"},
        ],
        "courts_within": [],
        "path": "library/xx/north/alpha-county",
        "record": "library/xx/north/alpha-county/jurisdiction.yaml",
        "catalog": "index/catalog/xx/north/alpha-county.json",  # its court owns a corpus
    }

    city = entries["xx/north/alpha-city"]
    assert city["within"] == ["xx/north/alpha-county"]
    assert [e["id"] for e in city["applicable"]] == ["xx/north/alpha-city", "xx/north/alpha-county", "xx/north", "xx", "int", "int/eu"]
    assert city["applicable"][1]["relation"] == "within"
    assert [e["court"] for e in city["courts_serving"]] == [TRIAL, APPEALS, SUPREME]
    assert city["catalog"] is None

    country = entries["xx"]
    assert (country["parent"], country["member_of"], country["iso_code"]) == ("int", ["int/eu"], "XX")
    assert (country["children"], country["children_planned"]) == (["xx/north"], ["xx/south"])
    assert (country["corpora"], country["courts"]) == (["xx/corpora/constitution"], [SUPREME])

    state = entries["xx/north"]
    assert state["children"] == ["xx/north/alpha-city", "xx/north/alpha-county"]
    # The appeals court serves the whole state through no division the library can name;
    # the county's trial court sits inside the state without serving all of it.
    assert state["courts_serving"] == [{"court": APPEALS, "via": "xx/north", "divisions": []}, {"court": SUPREME, "via": "xx"}]
    assert state["courts_within"] == [TRIAL]

    assert entries["int"]["children"] == ["int/eu", "xx"]
    assert entries["int"]["parent"] is None


def test_court_entries(tmp_path):
    entries = by_id(B.build(build_tree(tmp_path))["courts.json"]["courts"])
    assert list(entries) == [SUPREME, APPEALS, TRIAL]
    assert entries[TRIAL] == {
        "id": TRIAL,
        "name": "Trial Court",
        "official_name": None,
        "jurisdiction": "xx/north/alpha-county",
        "system": "xx/north",
        "kind": "trial-general",
        "territory": ["xx/north/alpha-county"],
        "territory_complete": True,
        "divisions": [],
        "appeals_to": [APPEALS],
        "rules": [
            {"ref": f"{TRIAL}/corpora/local-rules", "status": "complete"},
            {"ref": "xx/north/corpora/court-rules", "status": "stub"},
        ],
        "corpora": [f"{TRIAL}/corpora/local-rules"],
        "verified": "2026-01-01",
        "path": f"library/{TRIAL}",
        "record": f"library/{TRIAL}/court.yaml",
    }
    appeals = entries[APPEALS]
    assert appeals["territory_complete"] is False
    assert appeals["divisions"] == [
        {"name": "First Division", "territory": ["xx/north/alpha-county"]},
        {"name": "Second Division", "territory": []},
    ]
    assert (entries[SUPREME]["appeals_to"], entries[SUPREME]["rules"]) == ([], [])


def test_catalog_lists_corpora_without_documents(tmp_path):
    lib = build_tree(tmp_path)
    files = B.build(lib)
    entries = by_id(files["catalog.json"]["corpora"])
    assert list(entries) == ["xx/corpora/constitution", "xx/north/corpora/court-rules", f"{TRIAL}/corpora/local-rules"]

    size = (lib / "xx/corpora/constitution/constitution.md").stat().st_size
    assert entries["xx/corpora/constitution"] == {
        "id": "xx/corpora/constitution",
        "jurisdiction": "xx",
        "court": None,
        "title": "Constitution of Exland",
        "type": "constitution",
        "authority": "The People",
        "status": "complete",
        "text_status": "consolidated",
        "license": {"status": "public-domain", "needs_review": False},
        "source_updated": None,
        "retrieved": "2026-01-01",
        "source_urls": ["https://law.example.gov/text"],
        "documents": 1,
        "units": 3,
        "bytes": size,
        "path": "library/xx/corpora/constitution",
        "record": "library/xx/corpora/constitution/corpus.yaml",
        "catalog": "index/catalog/xx.json",
    }
    stub = entries["xx/north/corpora/court-rules"]
    assert (stub["status"], stub["documents"], stub["units"], stub["bytes"], stub["text_status"]) == ("stub", 0, 0, 0, None)
    rules = entries[f"{TRIAL}/corpora/local-rules"]
    assert (rules["jurisdiction"], rules["court"]) == ("xx/north/alpha-county", TRIAL)
    assert rules["catalog"] == "index/catalog/xx/north/alpha-county.json"


def test_per_jurisdiction_catalog_lists_documents(tmp_path):
    lib = build_tree(tmp_path)
    files = B.build(lib)
    country = files["catalog/xx.json"]
    assert (country["jurisdiction"], country["name"]) == ("xx", "Exland")
    constitution, = country["corpora"]
    assert "units" not in constitution and "catalog" not in constitution
    assert constitution["documents"] == [
        {
            "id": "xx/corpora/constitution/constitution",
            "title": "Test Document",
            "citation": "Test",
            "path": "library/xx/corpora/constitution/constitution.md",
            "text_status": "consolidated",
            "language": "en",
            "source_url": "https://law.example.gov/text",
            "source_updated": None,
            "retrieved": "2026-01-01",
            "divisions": 2,
            "units": 3,
            "bytes": (lib / "xx/corpora/constitution/constitution.md").stat().st_size,
        }
    ]
    # A court's corpora are listed with the jurisdiction the court sits in.
    county = files["catalog/xx/north/alpha-county.json"]
    assert [(c["id"], c["court"]) for c in county["corpora"]] == [(f"{TRIAL}/corpora/local-rules", TRIAL)]
    assert [d["id"] for d in county["corpora"][0]["documents"]] == [f"{TRIAL}/corpora/local-rules/rules"]
    assert files["catalog/xx/north.json"]["corpora"][0]["documents"] == []


def test_documents_follow_the_order_the_corpus_lists(tmp_path):
    lib = build_tree(tmp_path)
    corpus(tmp_path, "xx/corpora/code", {"part-2": "### LR 2. B\n\nText.\n", "part-1": "### LR 1. A\n\nText.\n"}, type="code")
    docs = B.build(lib)["catalog/xx.json"]["corpora"][0]["documents"]
    assert [d["id"].rsplit("/", 1)[1] for d in docs] == ["part-2", "part-1"]


def test_licence_review_flag_reaches_the_catalog(tmp_path):
    lib = build_tree(tmp_path)
    edit_yaml(lib / "xx/corpora/constitution/corpus.yaml", license={"status": "unknown", "basis": "unknown", "needs_review": True})
    entry = by_id(B.build(lib)["catalog.json"]["corpora"])["xx/corpora/constitution"]
    assert entry["license"] == {"status": "unknown", "needs_review": True}


def test_a_build_is_repeatable_and_carries_no_clock(tmp_path):
    lib = build_tree(tmp_path)
    first = {name: B.render(obj) for name, obj in B.build(lib).items()}
    again = {name: B.render(obj) for name, obj in B.build(lib).items()}
    assert first == again
    assert all(text.endswith("}\n") for text in first.values())
    assert "generated" not in "".join(first.values())


# ----------------------------------------------------------------------------- staleness


def test_stale_reports_missing_changed_and_leftover_files(tmp_path, capsys):
    lib, index = build_tree(tmp_path), tmp_path / "index"
    assert B.stale(B.build(lib), index) == [f"{name}: missing" for name in B.build(lib)]
    B.write(B.build(lib), index)
    assert B.stale(B.build(lib), index) == []
    assert "wrote index/catalog/xx/north/alpha-county.json" in capsys.readouterr().out

    edit_yaml(lib / "xx/north/jurisdiction.yaml", name="Northland")
    (index / "courts.json").unlink()
    (index / "catalog/yy").mkdir()
    (index / "catalog/yy/old.json").write_text("{}\n", encoding="utf-8")
    assert B.stale(B.build(lib), index) == [
        "catalog/xx/north.json: out of date",  # the catalog file carries the jurisdiction's name
        "courts.json: missing",
        "jurisdictions.json: out of date",
        "catalog/yy/old.json: no longer produced",
    ]

    B.write(B.build(lib), index)
    assert "removed index/catalog/yy/old.json (no longer produced)" in capsys.readouterr().out
    assert not (index / "catalog/yy").exists()  # the directory it left empty goes too
    assert B.stale(B.build(lib), index) == []


def test_check_fails_until_the_index_is_rebuilt(tmp_path, capsys):
    lib, index = build_tree(tmp_path), tmp_path / "index"
    args = ["--library", str(lib), "--index", str(index)]
    assert B.main([*args, "--check"]) == 1
    assert "STALE jurisdictions.json: missing" in capsys.readouterr().out
    assert B.main(args) == 0
    assert B.main([*args, "--check"]) == 0
    assert "Index is up to date (6 files)." in capsys.readouterr().out


def test_a_large_index_file_draws_a_warning(tmp_path, capsys, monkeypatch):
    lib = build_tree(tmp_path)
    monkeypatch.setattr(B, "WARN_BYTES", 2_000)
    B.write(B.build(lib), tmp_path / "index")
    out = capsys.readouterr().out
    assert "WARNING: index/jurisdictions.json is over 2,000 bytes; see docs/roadmap.md" in out


# ----------------------------------------------------------------------------- the committed index


def committed(name):
    return json.loads((INDEX_DIR / name).read_text(encoding="utf-8"))


def test_the_committed_index_is_current():
    assert B.stale(B.build(LIBRARY_DIR), INDEX_DIR) == []


def test_every_pointer_in_the_committed_index_exists():
    """``path``, ``record`` and ``catalog`` are relative to the directory holding library/ and
    index/: the repository root, and equally the plugin directory that links to both."""
    pointers = []
    for entry in committed("jurisdictions.json")["jurisdictions"] + committed("courts.json")["courts"] + committed("catalog.json")["corpora"]:
        pointers += [entry[k] for k in ("path", "record", "catalog") if entry.get(k)]
    for catalog in sorted((INDEX_DIR / "catalog").rglob("*.json")):
        for c in json.loads(catalog.read_text(encoding="utf-8"))["corpora"]:
            pointers += [c["path"], c["record"], *(d["path"] for d in c["documents"])]
    assert len(pointers) > 50
    for base in (REPO_ROOT, REPO_ROOT / "plugins" / "lawlibrary"):
        missing = [p for p in pointers if not (base / p).exists()]
        assert missing == [], (base, missing)


def test_the_seed_chain_of_courts_is_in_order():
    """King County, Washington: local courts first, then the state's, then the federal ones."""
    county = by_id(committed("jurisdictions.json")["jurisdictions"])["us/wa/king-county"]
    chain = [
        "us/wa/king-county/courts/district-court",
        "us/wa/king-county/courts/superior-court",
        "us/wa/courts/court-of-appeals",
        "us/wa/courts/supreme-court",
        "us/courts/wawd",
        "us/courts/ca9",
        "us/courts/scotus",
    ]
    serving = [e["court"] for e in county["courts_serving"]]
    assert [c for c in serving if c in chain] == chain
    assert [e["id"] for e in county["applicable"]] == ["us/wa/king-county", "us/wa", "us", "int"]
    appeals = next(e for e in county["courts_serving"] if e["court"] == "us/wa/courts/court-of-appeals")
    assert appeals["divisions"] == ["Division One"]


def test_every_rule_set_a_court_names_is_in_the_catalog():
    known = {c["id"]: c["status"] for c in committed("catalog.json")["corpora"]}
    for c in committed("courts.json")["courts"]:
        assert c["rules"], c["id"]
        for rule in c["rules"]:
            assert rule["status"] == known[rule["ref"]], (c["id"], rule)
