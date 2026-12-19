"""Tests for tools/validate.py against small fixture trees."""

from pathlib import Path

import yaml
from validate import validate

from lib.library import ancestors, load_tree


def _jur(lib: Path, jid: str, level: str, parent, **extra) -> Path:
    d = lib / jid
    d.mkdir(parents=True, exist_ok=True)
    meta = {
        "id": jid,
        "name": jid,
        "level": level,
        "parent": parent,
        "legal_system": "common-law",
        "languages": ["en"],
        "official_sources": [{"name": "src", "url": "https://example.gov/", "kind": "portal"}],
        **extra,
    }
    (d / "jurisdiction.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    return d


def _corpus(jdir: Path, jid: str, cid: str, docs: dict[str, dict | None], listed=None, **extra) -> Path:
    c = jdir / "corpora" / cid
    c.mkdir(parents=True)
    meta = {
        "id": cid,
        "title": cid,
        "jurisdiction": jid,
        "type": "constitution",
        "authority": "people",
        "source_urls": ["https://example.gov/"],
        "license": {"status": "public-domain"},
        "status": "complete",
        "documents": list(docs) if listed is None else listed,
        **extra,
    }
    (c / "corpus.yaml").write_text(yaml.safe_dump(meta), encoding="utf-8")
    for name, fm in docs.items():
        if fm is None:
            (c / name).write_text("# no frontmatter\n", encoding="utf-8")
            continue
        (c / name).write_text(f"---\n{yaml.safe_dump(fm)}---\n\n# Doc\n", encoding="utf-8")
    return c


def _doc_fm(jid: str, cid: str, stem: str) -> dict:
    return {
        "id": f"{jid}/{cid}/{stem}",
        "title": stem,
        "citation": stem,
        "jurisdiction": jid,
        "corpus": cid,
        "type": "constitution",
        "source_url": "https://example.gov/doc",
        "retrieved": "2026-01-01",
        "verbatim": True,
        "language": "en",
    }


def _valid_tree(tmp_path: Path) -> Path:
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    us = _jur(lib, "us", "country", "int")
    _jur(lib, "us/wa", "state", "us")
    _jur(lib, "us/wa/king", "county", "us/wa")
    _corpus(us, "us", "const", {"constitution.md": _doc_fm("us", "const", "constitution")})
    return lib


def test_valid_tree_passes(tmp_path):
    assert validate(_valid_tree(tmp_path), tmp_path) == []


def test_repo_library_is_valid():
    assert validate() == []


def test_id_must_match_path(tmp_path):
    lib = _valid_tree(tmp_path)
    f = lib / "us/wa/jurisdiction.yaml"
    meta = yaml.safe_load(f.read_text())
    meta["id"] = "us/washington"
    f.write_text(yaml.safe_dump(meta))
    errors = validate(lib, tmp_path)
    assert any("does not match path 'us/wa'" in e for e in errors)


def test_parent_must_match_location(tmp_path):
    lib = _valid_tree(tmp_path)
    _jur(lib, "us/wa/pierce", "county", "us")
    errors = validate(lib, tmp_path)
    assert any("us/wa/pierce" in e and "parent 'us' should be 'us/wa'" in e for e in errors)


def test_top_level_parent_is_int(tmp_path):
    lib = _valid_tree(tmp_path)
    _jur(lib, "ca", "country", None)
    assert any("parent None should be 'int'" in e for e in validate(lib, tmp_path))


def test_unlisted_and_missing_documents(tmp_path):
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    us = _jur(lib, "us", "country", "int")
    _corpus(us, "us", "const", {"a.md": _doc_fm("us", "const", "a")}, listed=["b.md"])
    errors = validate(lib, tmp_path)
    assert any("listed document 'b.md' not found" in e for e in errors)
    assert any("a.md: not listed" in e for e in errors)


def test_document_frontmatter_checked(tmp_path):
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    us = _jur(lib, "us", "country", "int")
    bad = _doc_fm("us", "const", "x")
    bad["jurisdiction"] = "us/wa"
    _corpus(us, "us", "const", {"x.md": bad, "y.md": None})
    errors = validate(lib, tmp_path)
    assert any("x.md: jurisdiction 'us/wa' should be 'us'" in e for e in errors)
    assert any("y.md: missing or unparseable YAML frontmatter" in e for e in errors)


def test_schema_rejects_unknown_level(tmp_path):
    lib = _valid_tree(tmp_path)
    _jur(lib, "us/wa/king/seattle", "city-state", "us/wa/king")
    assert any("seattle" in e and "city-state" in e for e in validate(lib, tmp_path))


def test_stray_file_flagged(tmp_path):
    lib = _valid_tree(tmp_path)
    (lib / "us/wa/notes.txt").write_text("x")
    assert any("stray file" in e for e in validate(lib, tmp_path))


def test_ancestors_and_children(tmp_path):
    tree = load_tree(_valid_tree(tmp_path))
    assert ancestors("us/wa/king", tree) == ["us/wa", "us", "int"]
    assert ancestors("int", tree) == []
    assert tree["int"].children == ["us"]
    assert tree["us/wa"].children == ["us/wa/king"]


def test_skills_frontmatter():
    root = Path(__file__).resolve().parents[1]
    skills = sorted((root / "skills").glob("*/SKILL.md")) + sorted((root / ".claude" / "skills").glob("*/SKILL.md"))
    assert len(skills) >= 6
    for s in skills:
        text = s.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        fm = yaml.safe_load(text.split("---\n", 2)[1])
        assert fm["name"] == s.parent.name
        assert len(fm["description"]) <= 1024
        assert fm["version"].count(".") == 2
