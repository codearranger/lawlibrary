#!/usr/bin/env python3
"""Build the agent-facing index files from the library tree.

Writes:
  index/jurisdictions.json  every jurisdiction with name, level, parent, ancestor chain,
                            children, planned children, codes, and its corpora ids.
  index/catalog.json        every corpus with metadata and its documents (path, citation,
                            title, source_url, retrieved, size).

Both files are deterministic (sorted, no timestamps) so ``--check`` can fail CI when the
committed index is stale.

Usage:
  python3 tools/build_index.py            # write index/
  python3 tools/build_index.py --check    # exit 1 if index/ differs from a fresh build
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.library import INDEX_DIR, LIBRARY_DIR, REPO_ROOT, ancestors, load_tree  # noqa: E402

INDEX_VERSION = 1


def build(library_dir: Path = LIBRARY_DIR, repo_root: Path = REPO_ROOT) -> dict[str, dict]:
    tree = load_tree(library_dir)
    jurisdictions = []
    corpora = []
    for jid in sorted(tree):
        j = tree[jid]
        m = j.meta
        jurisdictions.append(
            {
                "id": jid,
                "name": m.get("name"),
                "level": m.get("level"),
                "parent": m.get("parent"),
                "ancestors": ancestors(jid, tree),
                "children": j.children,
                "children_planned": [c.get("id") for c in m.get("children_planned") or []],
                "iso_code": m.get("iso_code"),
                "ocd_id": m.get("ocd_id"),
                "legal_system": m.get("legal_system"),
                "languages": m.get("languages"),
                "path": j.path.relative_to(repo_root).as_posix(),
                "corpora": [f"{jid}/{c.path.name}" for c in j.corpora],
            }
        )
        for c in j.corpora:
            cm = c.meta
            docs = []
            for rel in cm.get("documents") or []:
                fm = c.documents.get(rel) or {}
                p = c.path / rel
                docs.append(
                    {
                        "id": fm.get("id"),
                        "title": fm.get("title"),
                        "citation": fm.get("citation"),
                        "path": p.relative_to(repo_root).as_posix(),
                        "source_url": fm.get("source_url"),
                        "as_of": fm.get("as_of"),
                        "retrieved": fm.get("retrieved"),
                        "sections": fm.get("sections"),
                        "bytes": p.stat().st_size if p.exists() else None,
                    }
                )
            corpora.append(
                {
                    "id": f"{jid}/{c.path.name}",
                    "jurisdiction": jid,
                    "title": cm.get("title"),
                    "type": cm.get("type"),
                    "authority": cm.get("authority"),
                    "status": cm.get("status"),
                    "license": (cm.get("license") or {}).get("status"),
                    "as_of": cm.get("as_of"),
                    "retrieved": cm.get("retrieved"),
                    "source_urls": cm.get("source_urls"),
                    "path": c.path.relative_to(repo_root).as_posix(),
                    "documents": docs,
                }
            )
    return {
        "jurisdictions.json": {"index_version": INDEX_VERSION, "jurisdictions": jurisdictions},
        "catalog.json": {"index_version": INDEX_VERSION, "corpora": corpora},
    }


def render(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="fail if the committed index is stale")
    args = ap.parse_args()

    built = build()
    stale = []
    for name, obj in built.items():
        target = INDEX_DIR / name
        text = render(obj)
        if args.check:
            if not target.exists() or target.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            INDEX_DIR.mkdir(exist_ok=True)
            target.write_text(text, encoding="utf-8")
            print(f"wrote {target.relative_to(REPO_ROOT)}")
    if stale:
        print(f"Index is stale: {', '.join(stale)}. Run: python3 tools/build_index.py")
        return 1
    if args.check:
        print("Index is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
