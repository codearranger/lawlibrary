#!/usr/bin/env python3
"""Validate the library tree.

Checks:
  1. Every jurisdiction dir has a jurisdiction.yaml that matches schema/jurisdiction.schema.json.
  2. jurisdiction ``id`` equals its path under library/.
  3. ``parent`` equals the containing jurisdiction (top-level dirs: ``int``; ``int`` itself: null).
  4. ``level`` agrees with depth for the fixed upper levels (int = international, top-level = country
     or supranational).
  5. Every corpus dir has a corpus.yaml matching schema/corpus.schema.json, whose ``id`` equals the
     dir name and whose ``jurisdiction`` equals the containing jurisdiction.
  6. Every file in ``documents`` exists, and every .md file in the corpus is listed.
  7. Every document has frontmatter matching schema/document.schema.json, with ``jurisdiction`` and
     ``corpus`` agreeing with its location and ``id`` == <jurisdiction>/<corpus>/<stem>.
  8. ``puller`` paths exist.
  9. Only jurisdiction dirs and ``corpora`` appear inside a jurisdiction dir (no stray files
     other than jurisdiction.yaml and README.md).

Usage: python3 tools/validate.py [library_dir]
Exit 0 when clean, 1 on errors.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jsonschema import Draft202012Validator  # noqa: E402

from lib.library import (  # noqa: E402
    CORPORA_DIR,
    CORPUS_FILE,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    REPO_ROOT,
    SCHEMA_DIR,
    load_tree,
)

ROOT_ID = "int"
ALLOWED_FILES = {JURISDICTION_FILE, "README.md"}


def _validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8")))


def _schema_errors(validator: Draft202012Validator, data: dict, where: str) -> list[str]:
    out = []
    for err in sorted(validator.iter_errors(data), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in err.path) or "(root)"
        out.append(f"{where}: {loc}: {err.message}")
    return out


def validate(library_dir: Path = LIBRARY_DIR, repo_root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []
    jv = _validator("jurisdiction.schema.json")
    cv = _validator("corpus.schema.json")
    dv = _validator("document.schema.json")

    if not library_dir.is_dir():
        return [f"{library_dir}: library directory missing"]

    tree = load_tree(library_dir)
    if ROOT_ID not in tree:
        errors.append(f"library/{ROOT_ID}: root international jurisdiction missing")

    for jid, j in tree.items():
        where = f"library/{jid}/{JURISDICTION_FILE}"
        if not (j.path / JURISDICTION_FILE).exists():
            errors.append(f"{where}: missing")
            continue
        errors += _schema_errors(jv, j.meta, where)

        if j.meta.get("id") != jid:
            errors.append(f"{where}: id {j.meta.get('id')!r} does not match path {jid!r}")

        depth = jid.count("/")
        if jid == ROOT_ID:
            expected_parent = None
        elif depth == 0:
            expected_parent = ROOT_ID
        else:
            expected_parent = jid.rsplit("/", 1)[0]
        if j.meta.get("parent") != expected_parent:
            errors.append(f"{where}: parent {j.meta.get('parent')!r} should be {expected_parent!r}")

        level = j.meta.get("level")
        if jid == ROOT_ID and level != "international":
            errors.append(f"{where}: level must be 'international' for {ROOT_ID}")
        elif depth == 0 and jid != ROOT_ID and level not in ("country", "supranational"):
            errors.append(f"{where}: top-level jurisdiction must be 'country' or 'supranational', got {level!r}")

        for item in j.path.iterdir():
            if item.is_file() and item.name not in ALLOWED_FILES:
                errors.append(f"library/{jid}/{item.name}: stray file in jurisdiction dir")

        cdir = j.path / CORPORA_DIR
        if cdir.is_dir():
            for item in cdir.iterdir():
                if item.is_file():
                    errors.append(f"library/{jid}/{CORPORA_DIR}/{item.name}: stray file (corpora/ holds only corpus dirs)")

        for corpus in j.corpora:
            cname = corpus.path.name
            cwhere = f"library/{jid}/{CORPORA_DIR}/{cname}/{CORPUS_FILE}"
            if not (corpus.path / CORPUS_FILE).exists():
                errors.append(f"{cwhere}: missing")
                continue
            errors += _schema_errors(cv, corpus.meta, cwhere)
            if corpus.meta.get("id") != cname:
                errors.append(f"{cwhere}: id {corpus.meta.get('id')!r} does not match dir {cname!r}")
            if corpus.meta.get("jurisdiction") != jid:
                errors.append(f"{cwhere}: jurisdiction {corpus.meta.get('jurisdiction')!r} should be {jid!r}")
            puller = corpus.meta.get("puller")
            if puller and not (repo_root / puller).exists():
                errors.append(f"{cwhere}: puller {puller!r} does not exist")

            listed = list(corpus.meta.get("documents") or [])
            if len(set(listed)) != len(listed):
                errors.append(f"{cwhere}: duplicate entries in documents")
            on_disk = set(corpus.documents)
            for doc in sorted(set(listed) - on_disk):
                errors.append(f"{cwhere}: listed document {doc!r} not found")
            for doc in sorted(on_disk - set(listed)):
                errors.append(f"library/{jid}/{CORPORA_DIR}/{cname}/{doc}: not listed in {CORPUS_FILE}")
            if corpus.meta.get("status") in ("complete", "partial") and not listed:
                errors.append(f"{cwhere}: status {corpus.meta.get('status')!r} but no documents")

            for doc, fm in sorted(corpus.documents.items()):
                dwhere = f"library/{jid}/{CORPORA_DIR}/{cname}/{doc}"
                if fm is None:
                    errors.append(f"{dwhere}: missing or unparseable YAML frontmatter")
                    continue
                errors += _schema_errors(dv, fm, dwhere)
                if fm.get("jurisdiction") != jid:
                    errors.append(f"{dwhere}: jurisdiction {fm.get('jurisdiction')!r} should be {jid!r}")
                if fm.get("corpus") != cname:
                    errors.append(f"{dwhere}: corpus {fm.get('corpus')!r} should be {cname!r}")
                expected_id = f"{jid}/{cname}/{doc[:-3]}"
                if fm.get("id") != expected_id:
                    errors.append(f"{dwhere}: id {fm.get('id')!r} should be {expected_id!r}")

    return errors


def main(argv: list[str]) -> int:
    library_dir = Path(argv[1]).resolve() if len(argv) > 1 else LIBRARY_DIR
    errors = validate(library_dir)
    tree_size = len(load_tree(library_dir)) if library_dir.is_dir() else 0
    if errors:
        for e in errors:
            print(f"ERROR {e}")
        print(f"\n{len(errors)} error(s) across {tree_size} jurisdiction(s).")
        return 1
    print(f"OK: {tree_size} jurisdiction(s) valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
