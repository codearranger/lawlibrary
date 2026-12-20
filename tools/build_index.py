#!/usr/bin/env python3
"""Build the index files an agent reads before it opens the library tree.

Writes, under index/:

  jurisdictions.json            the registry: every jurisdiction with its relations, the ordered
                                list of jurisdictions whose law can apply there (``applicable``),
                                the courts that serve it, and where its catalog is.
  courts.json                   every court: system, kind, territory, divisions, where appeals
                                go, and its rule sets with the status of each.
  catalog.json                  every corpus, without its documents.
  catalog/<jurisdiction>.json   the documents of one jurisdiction's corpora, including the
                                corpora owned by its courts.

The index holds identity, relations and pointers. Text that explains them (routes of appeal,
notes, official sources) stays in the YAML record each entry points to.

Every file is deterministic (sorted, no timestamps), so ``--check`` can fail CI when the
committed index is stale. Paths are relative to the directory that holds ``library/`` and
``index/``.

It also writes the three coverage tables in the README.md beside ``index/``, between two
marker comments, so the tables are never edited by hand and cannot drift from the index.

Usage:
  python3 tools/build_index.py            # write index/ and the README tables
  python3 tools/build_index.py --check    # exit 1 if either differs from a fresh build
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.library import (  # noqa: E402
    CORPUS_FILE,
    COURT_FILE,
    INDEX_DIR,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    Corpus,
    applicable,
    court_relations,
    load_tree,
)

FORMAT_VERSION = 2
WARN_BYTES = 2_000_000
README = "README.md"
TABLES_START = "<!-- coverage tables: written by tools/build_index.py -->"
TABLES_END = "<!-- end of coverage tables -->"


def _catalog_path(jid: str) -> str:
    return f"index/catalog/{jid}.json"


def _documents(corpus: Corpus) -> list[dict]:
    listed = [d for d in corpus.meta.get("documents") or [] if d in corpus.documents]
    order = listed + sorted(set(corpus.documents) - set(listed))
    out = []
    for rel in order:
        fm = corpus.documents.get(rel) or {}
        path = corpus.path / rel
        out.append(
            {
                "id": f"{corpus.id}/{rel[:-3]}",
                "title": fm.get("title"),
                "citation": fm.get("citation"),
                "path": f"library/{corpus.id}/{rel}",
                "text_status": fm.get("text_status"),
                "language": fm.get("language"),
                "source_url": fm.get("source_url"),
                "source_updated": fm.get("source_updated"),
                "retrieved": fm.get("retrieved"),
                "divisions": fm.get("divisions"),
                "units": fm.get("units"),
                "bytes": path.stat().st_size if path.is_file() else None,
            }
        )
    return out


def _corpus_entry(corpus: Corpus, jid: str, documents: list[dict]) -> dict:
    meta = corpus.meta
    lic = meta.get("license") or {}
    return {
        "id": corpus.id,
        "jurisdiction": jid,
        "court": corpus.court,
        "title": meta.get("title"),
        "type": meta.get("type"),
        "authority": meta.get("authority"),
        "status": meta.get("status"),
        "text_status": meta.get("text_status"),
        "license": {"status": lic.get("status"), "needs_review": bool(lic.get("needs_review"))},
        "source_updated": meta.get("source_updated"),
        "retrieved": meta.get("retrieved"),
        "source_urls": meta.get("source_urls") or [],
        "documents": len(documents),
        "units": sum(d["units"] or 0 for d in documents),
        "bytes": sum(d["bytes"] or 0 for d in documents),
        "path": f"library/{corpus.id}",
        "record": f"library/{corpus.id}/{CORPUS_FILE}",
        "catalog": _catalog_path(jid),
    }


def build(library_dir: Path = LIBRARY_DIR) -> dict[str, dict]:
    """Return every index file as ``{path under index/: object}``."""
    tree = load_tree(library_dir)
    serving, within = court_relations(tree)
    corpus_status = {c.id: c.meta.get("status") for j in tree.values() for c in j.all_corpora()}

    jurisdictions, courts, corpora = [], [], []
    files: dict[str, dict] = {}
    for jid in sorted(tree):
        j = tree[jid]
        m = j.meta
        held = j.all_corpora()
        jurisdictions.append(
            {
                "id": jid,
                "name": m.get("name"),
                "official_name": m.get("official_name"),
                "level": m.get("level"),
                "kind": m.get("kind"),
                "parent": m.get("parent"),
                "within": list(m.get("within") or []),
                "member_of": list(m.get("member_of") or []),
                "applicable": applicable(jid, tree),
                "children": j.children,
                "children_planned": [c.get("id") for c in m.get("children_planned") or []],
                "iso_code": m.get("iso_code"),
                "ocd_id": m.get("ocd_id"),
                "fips_code": m.get("fips_code"),
                "legal_system": m.get("legal_system"),
                "languages": m.get("languages"),
                "corpora": [c.id for c in j.corpora],
                "courts": [c.id for c in j.courts],
                "courts_serving": serving[jid],
                "courts_within": within[jid],
                "path": f"library/{jid}",
                "record": f"library/{jid}/{JURISDICTION_FILE}",
                "catalog": _catalog_path(jid) if held else None,
            }
        )
        for court in j.courts:
            cm = court.meta
            courts.append(
                {
                    "id": court.id,
                    "name": cm.get("name"),
                    "official_name": cm.get("official_name"),
                    "jurisdiction": jid,
                    "system": cm.get("system"),
                    "kind": cm.get("kind"),
                    "territory": list(cm.get("territory") or []),
                    "territory_complete": cm.get("territory_complete"),
                    "divisions": [
                        {"name": d.get("name"), "territory": list(d.get("territory") or [])}
                        for d in cm.get("divisions") or []
                    ],
                    "appeals_to": [a.get("court") for a in cm.get("appeals_to") or []],
                    "rules": [
                        {"ref": r.get("ref"), "status": corpus_status.get(r.get("ref"))}
                        for r in cm.get("rules") or []
                    ],
                    "corpora": [c.id for c in court.corpora],
                    "verified": cm.get("verified"),
                    "path": f"library/{court.id}",
                    "record": f"library/{court.id}/{COURT_FILE}",
                }
            )
        detailed = []
        for corpus in held:
            documents = _documents(corpus)
            entry = _corpus_entry(corpus, jid, documents)
            corpora.append(entry)
            detail = {k: v for k, v in entry.items() if k not in ("documents", "units", "bytes", "catalog")}
            detail["documents"] = documents
            detailed.append(detail)
        if held:
            files[f"catalog/{jid}.json"] = {
                "format_version": FORMAT_VERSION,
                "jurisdiction": jid,
                "name": m.get("name"),
                "corpora": detailed,
            }

    files["jurisdictions.json"] = {"format_version": FORMAT_VERSION, "jurisdictions": jurisdictions}
    files["courts.json"] = {"format_version": FORMAT_VERSION, "courts": courts}
    files["catalog.json"] = {"format_version": FORMAT_VERSION, "corpora": corpora}
    return dict(sorted(files.items()))


def render(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def readme_tables(built: dict[str, dict]) -> str:
    """The README's coverage tables: every jurisdiction, court and corpus in the index."""

    def table(header: list[str], rows: list[list[str]]) -> list[str]:
        return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header), *("| " + " | ".join(row) + " |" for row in rows), ""]

    lines = table(["Jurisdiction", "Name", "Level"], [[f"`{j['id']}`", j["name"], j["level"]] for j in built["jurisdictions.json"]["jurisdictions"]])
    lines += table(["Court", "Name", "Kind"], [[f"`{c['id']}`", c["name"], c["kind"]] for c in built["courts.json"]["courts"]])
    lines += table(
        ["Corpus", "Title", "Status", "Units"],
        [[f"`{c['id']}`", c["title"], c["status"], str(c["units"])] for c in built["catalog.json"]["corpora"]],
    )
    return "\n".join(lines)


def with_tables(readme: str, tables: str) -> str | None:
    """``readme`` with the text between the two markers replaced, or None when a marker is missing."""
    a, b = readme.find(TABLES_START), readme.find(TABLES_END)
    if a < 0 or b < a:
        return None
    return readme[: a + len(TABLES_START)] + "\n\n" + tables + "\n" + readme[b:]


def stale(built: dict[str, dict], index_dir: Path = INDEX_DIR) -> list[str]:
    """Differences between ``index_dir`` and a fresh build: files missing, changed, or left over.
    The README beside it counts as one more file."""
    out = []
    readme = index_dir.parent / README
    if readme.is_file():
        text = readme.read_text(encoding="utf-8")
        fresh = with_tables(text, readme_tables(built))
        if fresh is None:
            out.append(f"{README}: the two coverage table markers are missing")
        elif fresh != text:
            out.append(f"{README}: coverage tables out of date")
    for name, obj in built.items():
        target = index_dir / name
        if not target.is_file():
            out.append(f"{name}: missing")
        elif target.read_text(encoding="utf-8") != render(obj):
            out.append(f"{name}: out of date")
    if index_dir.is_dir():
        for path in sorted(index_dir.rglob("*")):
            if path.is_file() and path.relative_to(index_dir).as_posix() not in built:
                out.append(f"{path.relative_to(index_dir).as_posix()}: no longer produced")
    return out


def write(built: dict[str, dict], index_dir: Path = INDEX_DIR) -> None:
    readme = index_dir.parent / README
    if readme.is_file():
        text = readme.read_text(encoding="utf-8")
        fresh = with_tables(text, readme_tables(built))
        if fresh is None:
            print(f"WARNING: {README} has no coverage table markers; its tables were not written")
        elif fresh != text:
            readme.write_text(fresh, encoding="utf-8")
            print(f"wrote the coverage tables in {README}")
    for name, obj in built.items():
        target = index_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        text = render(obj)
        target.write_text(text, encoding="utf-8")
        size = len(text.encode("utf-8"))
        print(f"wrote index/{name} ({size:,} bytes)")
        if size > WARN_BYTES:
            print(f"  WARNING: index/{name} is over {WARN_BYTES:,} bytes; see docs/roadmap.md on splitting the index")
    if index_dir.is_dir():
        for path in sorted(index_dir.rglob("*"), reverse=True):
            if path.is_file() and path.relative_to(index_dir).as_posix() not in built:
                path.unlink()
                print(f"removed index/{path.relative_to(index_dir).as_posix()} (no longer produced)")
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the committed index is stale")
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    ap.add_argument("--index", type=Path, default=INDEX_DIR)
    args = ap.parse_args(argv)

    built = build(args.library)
    if args.check:
        problems = stale(built, args.index)
        if problems:
            for p in problems:
                print(f"STALE {p}")
            print("Index is stale. Run: python3 tools/build_index.py")
            return 1
        tables = " and the README tables" if (args.index.parent / README).is_file() else ""
        print(f"Index is up to date ({len(built)} files{tables}).")
        return 0
    write(built, args.index)
    return 0


if __name__ == "__main__":
    sys.exit(main())
