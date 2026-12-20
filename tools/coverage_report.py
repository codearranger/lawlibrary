#!/usr/bin/env python3
"""Report what the library is missing, so an agent can pick the next thing to add.

Sections:
  incomplete corpora         corpora with no text yet (stub) or only some of it (partial)
  courts without rules       courts whose rule sets are missing or still stubs
  courts, territory open     courts that also serve places the library does not hold yet
  territory notes to update  courts whose territory note names a place the library holds by now,
                             so the place belongs in ``territory`` and out of the note
  no trial court             jurisdictions that no trial court in the library serves
                             (international and supranational levels are not expected to have one)
  planned jurisdictions      children_planned entries that do not exist yet
  empty jurisdictions        jurisdictions with no corpora at all
  license review             corpora whose licence position a person still has to confirm
  stale corpora              corpora whose ``retrieved`` date is older than --stale-days
  stale records              courts and notes whose ``verified`` date is older than --stale-days
  unfinished metadata        YAML records still containing "TODO"

Usage:
  python3 tools/coverage_report.py                 # human-readable
  python3 tools/coverage_report.py --json          # machine-readable
  python3 tools/coverage_report.py --stale-days 90
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.library import (  # noqa: E402
    CORPUS_FILE,
    COURT_FILE,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    all_courts,
    court_relations,
    load_tree,
)

TRIAL_KINDS = ("trial-general", "trial-limited")
# Levels whose courts sit above national ones, where a missing trial court is not a gap.
NO_TRIAL_COURT_EXPECTED = ("international", "supranational")

TITLES = {
    "incomplete_corpora": "Stub or partial corpora",
    "courts_without_rules": "Courts whose rules are not all in the library",
    "courts_territory_open": "Courts that also serve places the library does not hold",
    "territory_notes_to_update": "Territory notes that name a place the library holds",
    "no_trial_court": "Jurisdictions no trial court in the library serves",
    "planned_jurisdictions": "Planned jurisdictions not yet created",
    "empty_jurisdictions": "Jurisdictions with no corpora",
    "license_review": "Corpora whose licence needs review",
    "stale_corpora": "Corpora retrieved more than {days} days ago",
    "stale_records": "Courts and notes verified more than {days} days ago",
    "unfinished_metadata": "Records still containing TODO",
}


def _age(value, today: date) -> int | None:
    try:
        return (today - date.fromisoformat(str(value))).days
    except (TypeError, ValueError):
        return None


def _named(note, territory: list, tree: dict) -> list[str]:
    """The jurisdictions in the library that a territory note names and ``territory`` does not
    cover. A note names a place by its name, or, for a county, by its name without the word
    "County" ("Pierce, Skagit and Whatcom counties"). A place is covered when it, a place that
    contains it, or a place it lies within is in ``territory``. The note is prose, so this is a
    list for a reader to check, and no proof either way."""
    def covered(jid: str) -> bool:
        return any(jid == t or jid.startswith(f"{t}/") for t in territory or [])

    out = []
    for jid in sorted(tree):
        meta = tree[jid].meta
        name = str(meta.get("name") or "")
        names = [name] + ([name[: -len(" County")]] if meta.get("level") == "county" and name.endswith(" County") else [])
        if not name or covered(jid) or any(covered(str(w)) for w in meta.get("within") or []):
            continue
        if any(re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", str(note or "")) for n in names if n):
            out.append(jid)
    return out


def report(library_dir: Path = LIBRARY_DIR, stale_days: int = 180, today: date | None = None) -> dict:
    today = today or date.today()
    tree = load_tree(library_dir)
    courts = all_courts(tree)
    serving, within = court_relations(tree)
    status = {c.id: c.meta.get("status") for j in tree.values() for c in j.all_corpora()}
    out: dict[str, list] = {key: [] for key in TITLES}

    def unfinished(path: Path) -> None:
        if path.is_file() and "TODO" in path.read_text(encoding="utf-8"):
            out["unfinished_metadata"].append({"file": f"library/{path.relative_to(library_dir).as_posix()}"})

    for jid in sorted(tree):
        j = tree[jid]
        unfinished(j.path / JURISDICTION_FILE)
        if not j.all_corpora():
            out["empty_jurisdictions"].append({"jurisdiction": jid, "name": j.meta.get("name")})
        for planned in j.meta.get("children_planned") or []:
            if planned.get("id") not in tree:
                out["planned_jurisdictions"].append({"parent": jid, **planned})
        if j.meta.get("level") not in NO_TRIAL_COURT_EXPECTED:
            reach = [e["court"] for e in serving[jid]] + within[jid]
            if not any(courts[c].meta.get("kind") in TRIAL_KINDS for c in reach):
                out["no_trial_court"].append({"jurisdiction": jid, "name": j.meta.get("name")})
        for n, note in enumerate(j.meta.get("notes") or []):
            age = _age(note.get("verified"), today)
            if age is not None and age > stale_days:
                out["stale_records"].append(
                    {"record": f"library/{jid}/{JURISDICTION_FILE}", "item": f"notes[{n}]",
                     "verified": str(note.get("verified")), "age_days": age}
                )

        for court in j.courts:
            unfinished(court.path / COURT_FILE)
            meta = court.meta
            refs = [r.get("ref") for r in meta.get("rules") or []]
            missing = [r for r in refs if status.get(r) in (None, "stub")]
            if not refs or missing:
                out["courts_without_rules"].append(
                    {"court": court.id, "name": meta.get("name"), "rules": len(refs), "not_pulled": missing}
                )
            if meta.get("territory_complete") is False:
                notes = [meta.get("territory_note")] + [d.get("territory_note") for d in meta.get("divisions") or []]
                out["courts_territory_open"].append(
                    {"court": court.id, "name": meta.get("name"), "notes": [n for n in notes if n]}
                )
            parts = [(None, meta.get("territory_note"), meta.get("territory"))]
            parts += [(d.get("name"), d.get("territory_note"), d.get("territory")) for d in meta.get("divisions") or []]
            for division, note, territory in parts:
                for named in _named(note, territory, tree):
                    out["territory_notes_to_update"].append(
                        {"court": court.id, "division": division, "jurisdiction": named, "name": tree[named].meta.get("name")}
                    )
            dated = [("verified", meta.get("verified"))]
            dated += [(f"notes[{n}]", note.get("verified")) for n, note in enumerate(meta.get("notes") or [])]
            for item, verified in dated:
                age = _age(verified, today)
                if age is not None and age > stale_days:
                    out["stale_records"].append(
                        {"record": f"library/{court.id}/{COURT_FILE}", "item": item,
                         "verified": str(verified), "age_days": age}
                    )

        for c in j.all_corpora():
            unfinished(c.path / CORPUS_FILE)
            meta = c.meta
            if meta.get("status") in ("stub", "partial"):
                out["incomplete_corpora"].append(
                    {"corpus": c.id, "status": meta.get("status"), "type": meta.get("type"),
                     "puller": meta.get("puller"), "coverage_notes": meta.get("coverage_notes")}
                )
            lic = meta.get("license") or {}
            if lic.get("needs_review") or lic.get("status") == "unknown":
                out["license_review"].append(
                    {"corpus": c.id, "license": lic.get("status"), "documents": len(c.documents),
                     "notes": lic.get("notes")}
                )
            age = _age(meta.get("retrieved"), today)
            if age is not None and age > stale_days:
                out["stale_corpora"].append(
                    {"corpus": c.id, "retrieved": str(meta.get("retrieved")), "age_days": age,
                     "puller": meta.get("puller")}
                )
    return out


def render_text(data: dict, stale_days: int) -> str:
    lines = []
    for key, title in TITLES.items():
        items = data[key]
        lines.append(f"## {title.format(days=stale_days)} ({len(items)})")
        for it in items:
            if key == "incomplete_corpora":
                lines.append(f"- {it['corpus']} [{it['status']}, {it['type']}] puller={it['puller']}")
            elif key == "courts_without_rules":
                what = ", ".join(it["not_pulled"]) if it["not_pulled"] else "no rule sets listed"
                lines.append(f"- {it['court']}: {what}")
            elif key == "courts_territory_open":
                lines.append(f"- {it['court']}: {' '.join(it['notes'])}")
            elif key == "territory_notes_to_update":
                where = it["court"] + (f", {it['division']}" if it["division"] else "")
                lines.append(f"- {where}: the note names {it['name']} ({it['jurisdiction']}), which its territory does not list")
            elif key == "planned_jurisdictions":
                note = f" ({it['notes']})" if it.get("notes") else ""
                lines.append(f"- {it['id']}: {it['name']} [{it['level']}] under {it['parent']}{note}")
            elif key == "license_review":
                lines.append(f"- {it['corpus']} [{it['license']}] documents={it['documents']}")
            elif key == "stale_corpora":
                lines.append(f"- {it['corpus']} retrieved {it['retrieved']} ({it['age_days']} days) puller={it['puller']}")
            elif key == "stale_records":
                lines.append(f"- {it['record']} {it['item']} verified {it['verified']} ({it['age_days']} days)")
            elif key == "unfinished_metadata":
                lines.append(f"- {it['file']}")
            else:
                lines.append(f"- {it['jurisdiction']}: {it['name']}")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--stale-days", type=int, default=180)
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    args = ap.parse_args(argv)
    data = report(args.library, args.stale_days)
    print(json.dumps(data, indent=2, ensure_ascii=False) if args.json else render_text(data, args.stale_days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
