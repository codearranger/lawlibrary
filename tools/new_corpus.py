#!/usr/bin/env python3
"""Scaffold a new corpus: a stub corpus.yaml plus a puller skeleton.

The owner is a jurisdiction or a court:

  python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type code \\
      --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ \\
      --license-status government-open --license-basis edict-of-government --citation RCW

  python3 tools/new_corpus.py us/courts/wawd general-orders --type court-order \\
      --title "General Orders of the Western District of Washington" \\
      --authority "United States District Court for the Western District of Washington" \\
      --source-url https://www.wawd.uscourts.gov/general-orders-current \\
      --license-status public-domain --license-basis us-federal-work

Writes:
  library/<owner>/corpora/<name>/corpus.yaml   status: stub, documents: []
  pullers/<owner>/<name with underscores>.py   from tools/templates/puller.py.tmpl, or with
                                               --pdf from tools/templates/pdf_puller.py.tmpl

Pass --pdf when the source is a PDF: the skeleton then reads the file with pdf_text() and
leaves the reading of paragraphs and headings to be filled in. Pass --no-puller for a
pointer-only stub (a source the pull helpers cannot read yet). A restricted-pointer-only
corpus never gets a puller.

Next: replace the puller's TODOs, run it, then run tools/validate.py and tools/build_index.py.
A court's own rule corpus must also be listed in that court's ``rules``. See
.claude/skills/add-corpus/SKILL.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from lib.library import (  # noqa: E402
    CORPORA_DIR,
    CORPUS_FILE,
    COURT_FILE,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    REPO_ROOT,
    SCHEMA_DIR,
    load_yaml,
    owner_of,
    puller_path,
)
from lib.pull import NO_WRAP  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent / "templates" / "puller.py.tmpl"
PDF_TEMPLATE = Path(__file__).resolve().parent / "templates" / "pdf_puller.py.tmpl"
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
HOLDS_TEXT = ("public-domain", "government-open", "permitted-with-attribution")


def _enum(prop: str, *path: str) -> list[str]:
    schema = json.loads((SCHEMA_DIR / "corpus.schema.json").read_text(encoding="utf-8"))
    node = schema["properties"][prop]
    for p in path:
        node = node["properties"][p]
    return node["enum"]


def render_puller(values: dict[str, str], pdf: bool = False) -> str:
    """Fill the puller template, or with ``pdf`` the template for a source that is a PDF. Every
    value arrives as text; code gets it as a Python literal, so a title with quotes, braces
    or backslashes cannot break the script."""
    text = (PDF_TEMPLATE if pdf else TEMPLATE).read_text(encoding="utf-8")

    def prose(value: str) -> str:
        return value.replace("\\", "/").replace('"""', "'''")

    filled = {
        "@@TITLE_TEXT@@": prose(values["title"]),
        "@@SOURCE_TEXT@@": prose(values["source_url"]),
        "@@CORPUS_ID@@": values["corpus_id"],
        "@@CORPUS_PARTS@@": " / ".join(json.dumps(part) for part in values["corpus_id"].split("/")),
        "@@SOURCE_URL@@": repr(values["source_url"]),
        "@@DOC_STEM@@": repr(values["doc_stem"]),
        "@@TITLE@@": repr(values["title"]),
        "@@CITATION@@": repr(values["citation"]),
        "@@TYPE@@": repr(values["type"]),
        "@@LANGUAGE@@": repr(values["language"]),
    }
    # One pass, so a value that happens to contain a placeholder is not expanded again.
    return re.sub("|".join(re.escape(k) for k in filled), lambda m: filled[m.group(0)], text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("owner", help="ID of the jurisdiction or court that owns the corpus, e.g. us/wa or us/courts/wawd")
    ap.add_argument("name", help="directory name of the corpus: a lowercase slug, e.g. rcw, local-rules")
    ap.add_argument("--title", required=True)
    ap.add_argument("--type", required=True, choices=_enum("type"))
    ap.add_argument("--authority", required=True, help="body that enacted or issued the text")
    ap.add_argument("--description")
    ap.add_argument("--source-url", required=True, action="append", help="repeatable; the first is the puller URL")
    ap.add_argument("--license-status", required=True, choices=_enum("license", "status"))
    ap.add_argument("--license-basis", required=True, choices=_enum("license", "basis"))
    ap.add_argument("--license-terms-url")
    ap.add_argument("--license-notes")
    ap.add_argument("--needs-review", action="store_true", help="a person must confirm the licence position")
    ap.add_argument("--citation", help="conventional citation form; defaults to the title")
    ap.add_argument("--doc-stem", help="file stem of the first document; defaults to the corpus name")
    ap.add_argument("--language", help="defaults to the jurisdiction's first language")
    ap.add_argument("--no-puller", action="store_true", help="write the stub only")
    ap.add_argument("--pdf", action="store_true", help="the source is a PDF: write the skeleton that reads it with pdf_text()")
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    ap.add_argument("--pullers-root", type=Path, default=REPO_ROOT, help="directory that holds pullers/")
    args = ap.parse_args(argv)

    library = args.library
    owner_dir = library / args.owner
    is_court = (owner_dir / COURT_FILE).is_file()
    if not is_court and not (owner_dir / JURISDICTION_FILE).is_file():
        print(f"{args.owner!r} is not a jurisdiction or a court in the library; create it first "
              "(tools/new_jurisdiction.py, tools/new_court.py)")
        return 1
    if not NAME.match(args.name):
        print(f"invalid corpus name {args.name!r}: use lowercase a-z, 0-9 and hyphens")
        return 1
    corpus_id = f"{args.owner}/{CORPORA_DIR}/{args.name}"
    cdir = library / corpus_id
    if cdir.exists():
        print(f"{cdir} already exists")
        return 1
    if any(not u.startswith("https://") and not u.startswith("http://") for u in args.source_url):
        print("--source-url must be an http(s) URL")
        return 1
    if args.license_status in HOLDS_TEXT and args.license_basis in ("none", "unknown"):
        print(f"license status {args.license_status!r} needs a basis that says why the text may be held; "
              "use --license-status unknown with --needs-review if you cannot name one")
        return 1
    pointer_only = args.license_status == "restricted-pointer-only"
    with_puller = not (args.no_puller or pointer_only)

    jurisdiction, court = owner_of(corpus_id)
    jmeta = load_yaml(library / jurisdiction / JURISDICTION_FILE)
    puller_rel = puller_path(corpus_id)
    puller = args.pullers_root / puller_rel
    if with_puller and puller.exists():
        print(f"{puller} already exists")
        return 1

    license_block: dict = {"status": args.license_status, "basis": args.license_basis}
    if args.license_terms_url:
        license_block["terms_url"] = args.license_terms_url
    if args.needs_review or args.license_status == "unknown":
        license_block["needs_review"] = True
    if args.license_notes:
        license_block["notes"] = args.license_notes

    meta: dict = {"id": corpus_id, "title": args.title, "jurisdiction": jurisdiction}
    if court:
        meta["court"] = court
    meta["type"] = args.type
    meta["authority"] = args.authority
    if args.description:
        meta["description"] = args.description
    meta["source_urls"] = args.source_url
    meta["license"] = license_block
    if with_puller:
        meta["puller"] = puller_rel
    meta["status"] = "stub"
    meta["coverage_notes"] = "TODO: not pulled yet. Say what the corpus will hold and what it will leave out."
    meta["documents"] = []

    cdir.mkdir(parents=True)
    (cdir / CORPUS_FILE).write_text(
        yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=NO_WRAP), encoding="utf-8"
    )
    print(f"created {cdir / CORPUS_FILE}")

    if with_puller:
        text = render_puller(
            {
                "title": args.title,
                "corpus_id": corpus_id,
                "source_url": args.source_url[0],
                "doc_stem": args.doc_stem or args.name,
                "citation": args.citation or args.title,
                "type": args.type,
                "language": args.language or (jmeta.get("languages") or ["en"])[0],
            },
            pdf=args.pdf,
        )
        compile(text, str(puller), "exec")  # a template slip should fail here, not in the agent's hands
        puller.parent.mkdir(parents=True, exist_ok=True)
        puller.write_text(text, encoding="utf-8")
        puller.chmod(0o755)
        print(f"created {puller}")
    elif pointer_only:
        print("restricted-pointer-only: the corpus keeps metadata and links only; never add text to it")

    if court and args.type == "court-rule":
        print(f"Next: list {corpus_id} in rules in library/{court}/{COURT_FILE}, "
              "with an authority entry that supports rules")
    if with_puller:
        print("Next: replace the puller's TODOs, run it, then tools/validate.py and tools/build_index.py")
    else:
        print("Next: fill coverage_notes, then tools/validate.py and tools/build_index.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
