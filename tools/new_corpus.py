#!/usr/bin/env python3
"""Scaffold a new corpus: a stub corpus.yaml plus a puller skeleton.

Example:
  python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type statute \\
      --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ \\
      --license-status government-open --citation RCW

Writes:
  library/<jurisdiction>/corpora/<corpus-id>/corpus.yaml   status: stub, documents: []
  pullers/<jurisdiction>/<corpus_id>.py                    from tools/templates/puller_template.py

The stub validates as-is. Fill in the puller's TODOs, run it, then run tools/validate.py and
tools/build_index.py. See .claude/skills/add-corpus/SKILL.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from lib.library import CORPORA_DIR, CORPUS_FILE, JURISDICTION_FILE, LIBRARY_DIR, REPO_ROOT, SCHEMA_DIR  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent / "templates" / "puller_template.py"
CORPUS_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _enum(prop: str, *path: str) -> list[str]:
    schema = json.loads((SCHEMA_DIR / "corpus.schema.json").read_text(encoding="utf-8"))
    node = schema["properties"][prop]
    for p in path:
        node = node["properties"][p]
    return node["enum"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jurisdiction", help="existing jurisdiction id, e.g. us/wa")
    ap.add_argument("corpus_id", help="lowercase slug, e.g. rcw, usc-title-15")
    ap.add_argument("--title", required=True)
    ap.add_argument("--type", required=True, choices=_enum("type"))
    ap.add_argument("--authority", required=True, help="body that enacted or issued the text")
    ap.add_argument("--source-url", required=True, action="append", help="repeatable; first is the puller URL")
    ap.add_argument("--license-status", required=True, choices=_enum("license", "status"))
    ap.add_argument("--license-notes")
    ap.add_argument("--citation", help="conventional citation form, defaults to the title")
    ap.add_argument("--doc-stem", help="first document's file stem, defaults to the corpus id")
    ap.add_argument("--language", help="defaults to the jurisdiction's first language")
    ap.add_argument("--library", default=str(LIBRARY_DIR))
    ap.add_argument("--pullers", default=str(REPO_ROOT / "pullers"))
    args = ap.parse_args()

    library = Path(args.library)
    jfile = library / args.jurisdiction / JURISDICTION_FILE
    if not jfile.exists():
        print(f"jurisdiction {args.jurisdiction!r} does not exist; create it with tools/new_jurisdiction.py first")
        return 1
    if not CORPUS_ID.match(args.corpus_id):
        print(f"invalid corpus id {args.corpus_id!r}: use a lowercase a-z0-9- slug")
        return 1
    cdir = library / args.jurisdiction / CORPORA_DIR / args.corpus_id
    if cdir.exists():
        print(f"{cdir} already exists")
        return 1
    if any(not u.startswith(("http://", "https://")) for u in args.source_url):
        print("--source-url must be http(s)")
        return 1
    if args.license_status == "restricted-pointer-only":
        print("note: restricted-pointer-only corpora keep metadata and links only; never add text to them")

    jmeta = yaml.safe_load(jfile.read_text(encoding="utf-8")) or {}
    module = args.corpus_id.replace("-", "_")
    puller = Path(args.pullers) / args.jurisdiction / f"{module}.py"
    if puller.exists():
        print(f"{puller} already exists")
        return 1
    try:
        puller_rel = puller.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        puller_rel = puller.as_posix()

    license_block = {"status": args.license_status}
    if args.license_notes:
        license_block["notes"] = args.license_notes
    meta = {
        "id": args.corpus_id,
        "title": args.title,
        "jurisdiction": args.jurisdiction,
        "type": args.type,
        "authority": args.authority,
        "source_urls": args.source_url,
        "license": license_block,
        "as_of": None,
        "retrieved": None,
        "puller": None if args.license_status == "restricted-pointer-only" else puller_rel,
        "status": "stub",
        "coverage_notes": "TODO: what is included and what is deliberately left out.",
        "documents": [],
    }
    cdir.mkdir(parents=True)
    (cdir / CORPUS_FILE).write_text(yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    print(f"created {cdir / CORPUS_FILE}")

    if args.license_status != "restricted-pointer-only":
        text = TEMPLATE.read_text(encoding="utf-8").format(
            title=args.title,
            jurisdiction=args.jurisdiction,
            corpus_id=args.corpus_id,
            source_url=args.source_url[0],
            doc_stem=args.doc_stem or args.corpus_id,
            citation=args.citation or args.title,
            type=args.type,
            language=args.language or (jmeta.get("languages") or ["en"])[0],
        )
        puller.parent.mkdir(parents=True, exist_ok=True)
        puller.write_text(text, encoding="utf-8")
        puller.chmod(0o755)
        print(f"created {puller}")
    print("Next: fill the puller TODOs, run it, then tools/validate.py and tools/build_index.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
