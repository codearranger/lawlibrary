"""Tests for tools/coverage_report.py and tools/new_corpus.py."""

import py_compile
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml
from coverage_report import report
from test_validate import _corpus, _doc_fm, _jur
from validate import validate

ROOT = Path(__file__).resolve().parents[1]


def _tree(tmp_path: Path) -> Path:
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    us = _jur(
        lib, "us", "country", "int",
        children_planned=[{"id": "us/wa", "name": "Washington", "level": "state"}],
        external_corpora=[
            {"name": "FDCPA", "location": "claude-legal", "status": "migration-planned"},
            {"name": "Done", "location": "claude-legal", "status": "migrated"},
        ],
    )
    _corpus(us, "us", "old", {"a.md": _doc_fm("us", "old", "a")}, retrieved="2020-01-01")
    _corpus(us, "us", "todo", {}, status="stub", coverage_notes="TODO: fill")
    return lib


def test_coverage_report_sections(tmp_path):
    data = report(_tree(tmp_path), stale_days=180, today=date(2026, 12, 1))
    assert [p["id"] for p in data["planned_jurisdictions"]] == ["us/wa"]
    assert [e["name"] for e in data["external_corpora"]] == ["FDCPA"]
    assert [c["corpus"] for c in data["incomplete_corpora"]] == ["us/todo"]
    assert [c["corpus"] for c in data["stale_corpora"]] == ["us/old"]
    assert [e["jurisdiction"] for e in data["empty_jurisdictions"]] == ["int"]
    assert data["unfinished_metadata"] == [{"file": "library/us/corpora/todo/corpus.yaml"}]


def test_coverage_report_cli_json():
    out = subprocess.run(
        [sys.executable, str(ROOT / "tools/coverage_report.py"), "--json"],
        capture_output=True, text=True, check=True,
    ).stdout
    assert '"planned_jurisdictions"' in out


def test_new_corpus_scaffold_validates(tmp_path):
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    _jur(lib, "us", "country", "int")
    _jur(lib, "us/wa", "state", "us")
    pullers = tmp_path / "pullers"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/new_corpus.py"), "us/wa", "rcw",
         "--title", "Revised Code of Washington", "--type", "statute",
         "--authority", "Washington State Legislature",
         "--source-url", "https://app.leg.wa.gov/rcw/", "--license-status", "government-open",
         "--citation", "RCW", "--library", str(lib), "--pullers", str(pullers)],
        check=True, capture_output=True, text=True,
    )
    meta = yaml.safe_load((lib / "us/wa/corpora/rcw/corpus.yaml").read_text())
    assert meta["status"] == "stub" and meta["documents"] == []
    puller = pullers / "us/wa/rcw.py"
    py_compile.compile(str(puller), doraise=True)
    assert 'CORPUS = "rcw"' in puller.read_text()
    assert validate(lib, tmp_path) == []


def test_new_corpus_refuses_missing_jurisdiction(tmp_path):
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    r = subprocess.run(
        [sys.executable, str(ROOT / "tools/new_corpus.py"), "us/or", "ors", "--title", "x", "--type", "statute",
         "--authority", "x", "--source-url", "https://example.gov/", "--license-status", "public-domain",
         "--library", str(lib), "--pullers", str(tmp_path / "p")],
        capture_output=True, text=True,
    )
    assert r.returncode == 1 and "does not exist" in r.stdout


def test_restricted_corpus_gets_no_puller(tmp_path):
    lib = tmp_path / "library"
    _jur(lib, "int", "international", None, legal_system="international-law")
    _jur(lib, "us", "country", "int")
    pullers = tmp_path / "pullers"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/new_corpus.py"), "us", "model-ucc", "--title", "Model UCC",
         "--type", "code", "--authority", "ALI/ULC", "--source-url", "https://example.org/",
         "--license-status", "restricted-pointer-only", "--library", str(lib), "--pullers", str(pullers)],
        check=True, capture_output=True, text=True,
    )
    meta = yaml.safe_load((lib / "us/corpora/model-ucc/corpus.yaml").read_text())
    assert meta["puller"] is None
    assert not pullers.exists()
