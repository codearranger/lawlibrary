#!/usr/bin/env python3
"""Report what the library is missing, so an agent can pick the next thing to add.

Sections:
  stub/partial corpora       corpora with no text yet, or only some of it
  planned jurisdictions      children_planned entries that do not exist yet
  external corpora           law that still lives outside lawlibrary (e.g. claude-legal), not migrated
  stale corpora              corpora whose ``retrieved`` date is older than --stale-days
  empty jurisdictions        jurisdictions with no corpora at all
  unfinished metadata        jurisdiction.yaml / corpus.yaml files still containing "TODO"

Usage:
  python3 tools/coverage_report.py                 # human-readable
  python3 tools/coverage_report.py --json          # machine-readable
  python3 tools/coverage_report.py --stale-days 90
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.library import LIBRARY_DIR, load_tree  # noqa: E402


def report(library_dir: Path = LIBRARY_DIR, stale_days: int = 180, today: date | None = None) -> dict:
    today = today or date.today()
    tree = load_tree(library_dir)
    out: dict[str, list] = {
        "incomplete_corpora": [],
        "planned_jurisdictions": [],
        "external_corpora": [],
        "stale_corpora": [],
        "empty_jurisdictions": [],
        "unfinished_metadata": [],
    }
    for jid in sorted(tree):
        j = tree[jid]
        jfile = j.path / "jurisdiction.yaml"
        if jfile.exists() and "TODO" in jfile.read_text(encoding="utf-8"):
            out["unfinished_metadata"].append({"file": jfile.relative_to(library_dir.parent).as_posix()})
        for c in j.corpora:
            cfile = c.path / "corpus.yaml"
            if cfile.exists() and "TODO" in cfile.read_text(encoding="utf-8"):
                out["unfinished_metadata"].append({"file": cfile.relative_to(library_dir.parent).as_posix()})
        if not j.corpora:
            out["empty_jurisdictions"].append({"jurisdiction": jid, "name": j.meta.get("name")})
        for planned in j.meta.get("children_planned") or []:
            if planned.get("id") not in tree:
                out["planned_jurisdictions"].append({"parent": jid, **planned})
        for ext in j.meta.get("external_corpora") or []:
            if ext.get("status") != "migrated":
                out["external_corpora"].append({"jurisdiction": jid, **ext})
        for c in j.corpora:
            cid = f"{jid}/{c.path.name}"
            status = c.meta.get("status")
            if status in ("stub", "partial"):
                out["incomplete_corpora"].append(
                    {"corpus": cid, "status": status, "puller": c.meta.get("puller"),
                     "coverage_notes": c.meta.get("coverage_notes")}
                )
            retrieved = c.meta.get("retrieved")
            if retrieved:
                age = (today - date.fromisoformat(str(retrieved))).days
                if age > stale_days:
                    out["stale_corpora"].append(
                        {"corpus": cid, "retrieved": str(retrieved), "age_days": age, "puller": c.meta.get("puller")}
                    )
    return out


def render_text(data: dict, stale_days: int) -> str:
    titles = {
        "incomplete_corpora": "Stub or partial corpora",
        "planned_jurisdictions": "Planned jurisdictions not yet created",
        "external_corpora": "External corpora not yet migrated",
        "stale_corpora": f"Corpora retrieved more than {stale_days} days ago",
        "empty_jurisdictions": "Jurisdictions with no corpora",
        "unfinished_metadata": "Metadata files still containing TODO",
    }
    lines = []
    for key, title in titles.items():
        items = data[key]
        lines.append(f"## {title} ({len(items)})")
        for it in items:
            if key == "incomplete_corpora":
                lines.append(f"- {it['corpus']} [{it['status']}] puller={it['puller']}")
            elif key == "planned_jurisdictions":
                note = f" ({it['notes']})" if it.get("notes") else ""
                lines.append(f"- {it['id']}: {it['name']} [{it['level']}] under {it['parent']}{note}")
            elif key == "external_corpora":
                lines.append(f"- {it['jurisdiction']}: {it['name']} [{it.get('status', 'external')}] at {it['location']}")
            elif key == "stale_corpora":
                lines.append(f"- {it['corpus']} retrieved {it['retrieved']} ({it['age_days']} days) puller={it['puller']}")
            elif key == "unfinished_metadata":
                lines.append(f"- {it['file']}")
            else:
                lines.append(f"- {it['jurisdiction']}: {it['name']}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--stale-days", type=int, default=180)
    ap.add_argument("--library", default=str(LIBRARY_DIR))
    args = ap.parse_args()
    data = report(Path(args.library), args.stale_days)
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else render_text(data, args.stale_days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
