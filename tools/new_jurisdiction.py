#!/usr/bin/env python3
"""Scaffold a new jurisdiction directory with a schema-valid jurisdiction.yaml.

Examples:
  python3 tools/new_jurisdiction.py us/wa/seattle --name Seattle --level municipality \\
      --kind "first class charter city" --within us/wa/king-county \\
      --ocd-id ocd-division/country:us/state:wa/place:seattle
  python3 tools/new_jurisdiction.py ca --name Canada --level country --iso-code CA \\
      --legal-system mixed --languages en fr
  python3 tools/new_jurisdiction.py int/eu --name "European Union" --level supranational \\
      --legal-system international-law --languages en fr de

Where a jurisdiction goes (docs/conventions.md has the full rule):
  - a country is a top-level directory named by its ISO 3166-1 alpha-2 code;
  - a supranational body sits under int/;
  - everything else sits under the one jurisdiction that always wholly contains its type, and
    names any other jurisdiction it lies in with --within (a city's county).

The parent must already exist. The new entry is taken out of the parent's children_planned.
Fill in description and official_sources, add sourced notes, then run tools/validate.py and
tools/build_index.py.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from lib.library import JURISDICTION_FILE, LIBRARY_DIR, RESERVED_NAMES, ROOT_ID, SCHEMA_DIR, load_yaml  # noqa: E402

SEGMENT = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TOP_LEVELS = ("international", "supranational", "country")


def _schema_enum(prop: str) -> list[str]:
    schema = json.loads((SCHEMA_DIR / "jurisdiction.schema.json").read_text(encoding="utf-8"))
    return schema["properties"][prop]["enum"]


def drop_planned(parent_file: Path, child_id: str) -> bool:
    """Remove one entry from children_planned by editing the text, so the file keeps its layout.

    Returns True when the entry was there and is gone. The file is left alone if the edit
    would not parse.
    """
    text = parent_file.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    start = next(
        (n for n, line in enumerate(lines) if re.match(rf"^\s*-\s+id:\s*['\"]?{re.escape(child_id)}['\"]?\s*$", line)),
        None,
    )
    if start is None:
        return False
    indent = len(lines[start]) - len(lines[start].lstrip())
    end = start + 1
    while end < len(lines) and lines[end].strip() and len(lines[end]) - len(lines[end].lstrip()) > indent:
        end += 1
    kept = lines[:start] + lines[end:]
    try:
        data = yaml.safe_load("".join(kept)) or {}
    except yaml.YAMLError:
        return False
    if data.get("children_planned") is None and "children_planned" in data:
        # The list is now empty: drop the bare key as well.
        kept = [line for line in kept if not re.match(r"^children_planned:\s*$", line)]
        data = yaml.safe_load("".join(kept)) or {}
    if any(isinstance(c, dict) and c.get("id") == child_id for c in data.get("children_planned") or []):
        return False
    parent_file.write_text("".join(kept), encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id", help="path under library/, e.g. us/wa/seattle")
    ap.add_argument("--name", required=True, help="display name as the place calls itself")
    ap.add_argument("--level", required=True, choices=_schema_enum("level"))
    ap.add_argument("--kind", help="the jurisdiction's own term for what it is, e.g. 'home rule charter county'")
    ap.add_argument("--official-name")
    ap.add_argument("--within", nargs="+", default=[], metavar="ID",
                    help="jurisdictions this one lies inside without being their child")
    ap.add_argument("--member-of", nargs="+", default=[], metavar="ID", help="supranational bodies it belongs to")
    ap.add_argument("--iso-code")
    ap.add_argument("--ocd-id")
    ap.add_argument("--fips-code")
    ap.add_argument("--legal-system", choices=_schema_enum("legal_system"), help="defaults to the parent's")
    ap.add_argument("--languages", nargs="+", help="BCP 47 tags; defaults to the parent's")
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    args = ap.parse_args(argv)

    library = args.library
    segments = args.id.split("/")
    if not all(SEGMENT.match(s) for s in segments) or RESERVED_NAMES & set(segments):
        print(f"invalid id {args.id!r}: use lowercase a-z, 0-9 and hyphens, and not {sorted(RESERVED_NAMES)}")
        return 1
    target = library / args.id
    if target.exists():
        print(f"{target} already exists")
        return 1

    parent_id = "/".join(segments[:-1]) if len(segments) > 1 else ROOT_ID
    parent_file = library / parent_id / JURISDICTION_FILE
    if not parent_file.is_file():
        print(f"parent jurisdiction {parent_id!r} does not exist; create it first")
        return 1
    parent = load_yaml(parent_file)

    if len(segments) == 1:
        expected = "country"
    elif parent_id == ROOT_ID:
        expected = "supranational"
    else:
        expected = None
    if expected and args.level != expected:
        print(f"{args.id!r} must have level {expected!r} (a top-level directory is a country; "
              f"a child of {ROOT_ID} is a supranational body)")
        return 1
    if expected is None and args.level in TOP_LEVELS:
        print(f"level {args.level!r} cannot be used below {parent_id!r}")
        return 1
    for ref in [*args.within, *args.member_of]:
        if not (library / ref / JURISDICTION_FILE).is_file():
            print(f"{ref!r} is not a jurisdiction in the library; create it first")
            return 1
    # A country or a supranational body does not inherit these from the international layer.
    inherits = parent_id != ROOT_ID
    legal_system = args.legal_system or (parent.get("legal_system") if inherits else None)
    languages = args.languages or (parent.get("languages") if inherits else None)
    if not legal_system or not languages:
        print(f"a child of {ROOT_ID} needs --legal-system and --languages")
        return 1

    meta: dict = {"id": args.id, "name": args.name}
    if args.official_name:
        meta["official_name"] = args.official_name
    meta["description"] = (
        f"TODO: what this entry covers, where its children and courts are filed. Not a statement of law about {args.name}."
    )
    meta["level"] = args.level
    if args.kind:
        meta["kind"] = args.kind
    meta["parent"] = parent_id
    if args.within:
        meta["within"] = args.within
    if args.member_of:
        meta["member_of"] = args.member_of
    if args.iso_code:
        meta["iso_code"] = args.iso_code
    if args.ocd_id:
        meta["ocd_id"] = args.ocd_id
    if args.fips_code:
        meta["fips_code"] = args.fips_code
    meta["legal_system"] = legal_system
    meta["languages"] = languages
    meta["official_sources"] = []

    target.mkdir(parents=True)
    (target / JURISDICTION_FILE).write_text(
        yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8"
    )
    print(f"created {target / JURISDICTION_FILE}")
    if any(isinstance(c, dict) and c.get("id") == args.id for c in parent.get("children_planned") or []):
        if drop_planned(parent_file, args.id):
            print(f"removed {args.id} from children_planned in {parent_file}")
        else:
            print(f"NOTE: remove {args.id} from children_planned in {parent_file} by hand")
    print("Next: fill description and official_sources, add sourced notes, then run tools/validate.py "
          "and tools/build_index.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
