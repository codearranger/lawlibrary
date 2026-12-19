#!/usr/bin/env python3
"""Scaffold a new jurisdiction directory with a schema-valid stub jurisdiction.yaml.

Examples:
  python3 tools/new_jurisdiction.py us/wa/king/seattle --name Seattle --level municipality \\
      --ocd-id ocd-division/country:us/state:wa/place:seattle
  python3 tools/new_jurisdiction.py ca --name Canada --level country --iso-code CA \\
      --legal-system mixed --languages en fr

The parent jurisdiction must already exist (except for top-level dirs, whose parent is int).
Fill in official_sources and hierarchy_notes before committing; then run tools/validate.py
and tools/build_index.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from lib.library import CORPORA_DIR, JURISDICTION_FILE, LIBRARY_DIR  # noqa: E402

SEGMENT = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id", help="jurisdiction path under library/, e.g. us/wa/king/seattle")
    ap.add_argument("--name", required=True)
    ap.add_argument("--level", required=True)
    ap.add_argument("--iso-code")
    ap.add_argument("--ocd-id")
    ap.add_argument("--legal-system", default=None, help="defaults to the parent's legal_system")
    ap.add_argument("--languages", nargs="+", default=None, help="defaults to the parent's languages")
    ap.add_argument("--library", default=str(LIBRARY_DIR))
    args = ap.parse_args()

    library = Path(args.library)
    segments = args.id.split("/")
    if not all(SEGMENT.match(s) for s in segments) or CORPORA_DIR in segments:
        print(f"invalid id {args.id!r}: use lowercase a-z0-9- segments, and not '{CORPORA_DIR}'")
        return 1
    target = library / args.id
    if target.exists():
        print(f"{target} already exists")
        return 1

    parent_id = "/".join(segments[:-1]) if len(segments) > 1 else "int"
    parent_file = library / parent_id / JURISDICTION_FILE
    if not parent_file.exists():
        print(f"parent jurisdiction {parent_id!r} does not exist; create it first")
        return 1
    parent = yaml.safe_load(parent_file.read_text(encoding="utf-8")) or {}

    meta: dict = {"id": args.id, "name": args.name, "level": args.level, "parent": parent_id}
    if args.iso_code:
        meta["iso_code"] = args.iso_code
    if args.ocd_id:
        meta["ocd_id"] = args.ocd_id
    meta["legal_system"] = args.legal_system or parent.get("legal_system", "common-law")
    meta["languages"] = args.languages or parent.get("languages", ["en"])
    meta["summary"] = "TODO: one-paragraph description of this jurisdiction's lawmaking bodies."
    meta["hierarchy_notes"] = f"TODO: how {args.name} law relates to {parent.get('name', parent_id)} law."
    meta["official_sources"] = []

    target.mkdir(parents=True)
    (target / JURISDICTION_FILE).write_text(
        yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8"
    )
    print(f"created {target / JURISDICTION_FILE}")
    print("Next: add official_sources, then run tools/validate.py and tools/build_index.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
