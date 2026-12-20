#!/usr/bin/env python3
"""Scaffold a court record: library/<jurisdiction>/courts/<slug>/court.yaml.

Research first. A court record states law: whose judicial power the court exercises, what
kind of court it is, and which places it serves. Find the provisions that say so before you
run this, and pass them with --authority. A source is a library reference that resolves
(``us/wa/corpora/constitution/constitution#article-iv-section-5``) or the https URL of the
official text.

Example (the command that began the King County Superior Court record):
  python3 tools/new_court.py us/wa/king-county superior-court \\
      --name "King County Superior Court" --system us/wa --kind trial-general \\
      --site-url https://kingcounty.gov/en/court/superior-court \\
      --authority us/wa/corpora/constitution/constitution#article-iv-section-5 \\
      --authority "https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010"

Where a court goes: under the place or government it is named for. A county's superior court
sits under the county even though it is a state court; ``--system`` records whose court it is.

``--territory`` lists the jurisdictions the court serves, and only ones the library holds
(default: the jurisdiction it sits under). When the court also serves places the library does
not hold yet, name them with ``--territory-note`` and the record gets territory_complete: false.

The scaffold holds the required fields only. Then add divisions, appeals_to and rules, each
with an authority entry, add the official sources (rules, e-filing, forms, fees, calendars),
and run tools/validate.py and tools/build_index.py. See .claude/skills/add-court/SKILL.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from lib.library import (  # noqa: E402
    COURT_FILE,
    COURTS_DIR,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    SCHEMA_DIR,
    applicable,
    load_tree,
    resolve_ref,
)

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _kinds() -> list[str]:
    schema = json.loads((SCHEMA_DIR / "court.schema.json").read_text(encoding="utf-8"))
    return schema["properties"]["kind"]["enum"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jurisdiction", help="ID of the jurisdiction the court is filed under, e.g. us/wa/king-county")
    ap.add_argument("slug", help="directory name of the court: a lowercase slug, e.g. superior-court, wawd")
    ap.add_argument("--name", required=True, help="the court's usual name")
    ap.add_argument("--official-name")
    ap.add_argument("--system", required=True, help="ID of the jurisdiction whose judicial power the court exercises")
    ap.add_argument("--kind", required=True, choices=_kinds())
    ap.add_argument("--territory", nargs="+", metavar="ID", help="jurisdictions served; default: the jurisdiction")
    ap.add_argument("--territory-note", help="places the court also serves that the library does not hold yet")
    ap.add_argument("--site-url", required=True, help="the court's own website (https)")
    ap.add_argument("--authority", required=True, action="append", metavar="SOURCE",
                    help="repeatable; the law that establishes the court, its kind and its territory")
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    args = ap.parse_args(argv)

    library = args.library
    if not (library / args.jurisdiction / JURISDICTION_FILE).is_file():
        print(f"{args.jurisdiction!r} is not a jurisdiction in the library; create it first")
        return 1
    if not SLUG.match(args.slug):
        print(f"invalid court directory name {args.slug!r}: use lowercase a-z, 0-9 and hyphens")
        return 1
    court_id = f"{args.jurisdiction}/{COURTS_DIR}/{args.slug}"
    target = library / court_id
    if target.exists():
        print(f"{target} already exists")
        return 1
    if not args.site_url.startswith("https://"):
        print("--site-url must be an https URL")
        return 1

    tree = load_tree(library)
    territory = args.territory or [args.jurisdiction]
    if args.system not in tree:
        print(f"--system {args.system!r} is not a jurisdiction in the library")
        return 1
    if args.system not in [e["id"] for e in applicable(args.jurisdiction, tree)]:
        print(f"--system {args.system!r} is not {args.jurisdiction!r} or a jurisdiction whose law applies there")
        return 1
    for t in territory:
        if t not in tree:
            print(f"--territory {t!r} is not a jurisdiction in the library; list only places the library holds "
                  "and name the others with --territory-note")
            return 1
        if args.system not in [e["id"] for e in applicable(t, tree)]:
            print(f"--territory {t!r} lies outside the court's system {args.system!r}")
            return 1
    for source in args.authority:
        problem = None if source.startswith("https://") else resolve_ref(source, library)
        if problem:
            print(f"--authority {source!r}: {problem} (use a library reference that resolves, or an https URL)")
            return 1

    meta: dict = {"id": court_id, "name": args.name}
    if args.official_name:
        meta["official_name"] = args.official_name
    meta["description"] = "TODO: what this entry covers. Not a statement of law; those go in notes with sources."
    meta["jurisdiction"] = args.jurisdiction
    meta["system"] = args.system
    meta["kind"] = args.kind
    meta["territory"] = territory
    meta["territory_complete"] = not args.territory_note
    if args.territory_note:
        meta["territory_note"] = args.territory_note
    meta["official_sources"] = [{"name": args.name, "url": args.site_url, "kind": "site"}]
    meta["authority"] = [
        {
            "supports": ["system", "kind", "territory"],
            "sources": args.authority,
            "note": "TODO: say what each source establishes. Use one entry per statement where the sources differ.",
        }
    ]
    meta["verified"] = date.today().isoformat()

    target.mkdir(parents=True)
    (target / COURT_FILE).write_text(
        yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8"
    )
    print(f"created {target / COURT_FILE}")
    print("Next: add divisions, appeals_to and rules (each with an authority entry) and the official sources, "
          "then run tools/validate.py and tools/build_index.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
