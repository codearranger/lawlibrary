#!/usr/bin/env python3
"""Give a stub corpus its puller skeleton.

A corpus often enters the library as a stub: a record that points to the official source and
holds no text yet. When the time comes to pull the text, this tool writes the puller skeleton
for that record and names it in corpus.yaml. For a corpus that is not in the library yet, use
tools/new_corpus.py, which writes the record and the skeleton together.

  python3 tools/new_puller.py us/wa/corpora/court-rules
  python3 tools/new_puller.py us/courts/wawd/corpora/local-rules --doc-stem civil-rules
  python3 tools/new_puller.py us/wa/corpora/court-rules --pdf       # the source is a PDF

The title, the type and the address come from the record. The puller reads the first of the
record's source_urls unless --source-url names another one of them.

Writes:
  pullers/<owner>/<name with underscores>.py   from tools/templates/puller.py.tmpl, or with
                                               --pdf from tools/templates/pdf_puller.py.tmpl
  library/<corpus id>/corpus.yaml              gains the ``puller`` line; nothing else changes

Refuses a corpus that already holds text, one that already names a puller, and a
restricted-pointer-only corpus, which never gets a puller.

Next: replace the puller's TODOs, run it, then run tools/build_index.py and tools/check_unit.py.
A skeleton that does not produce its corpus is deleted again, with the ``puller`` line. See
.claude/skills/add-corpus/SKILL.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.library import (  # noqa: E402
    CORPORA_DIR,
    CORPUS_FILE,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    REPO_ROOT,
    load_yaml,
    owner_of,
    puller_path,
)
from lib.pull import update_corpus  # noqa: E402
from new_corpus import render_puller  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus", help="ID of a stub corpus, e.g. us/wa/corpora/court-rules")
    ap.add_argument("--source-url", help="which of the record's source_urls the puller reads; defaults to the first")
    ap.add_argument("--citation", help="conventional citation form; defaults to the title")
    ap.add_argument("--doc-stem", help="file stem of the first document; defaults to the corpus name")
    ap.add_argument("--language", help="defaults to the jurisdiction's first language")
    ap.add_argument("--pdf", action="store_true", help="the source is a PDF: write the skeleton that reads it with pdf_text()")
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    ap.add_argument("--pullers-root", type=Path, default=REPO_ROOT, help="directory that holds pullers/")
    args = ap.parse_args(argv)

    corpus_id = args.corpus.strip("/")
    cdir = args.library / corpus_id
    if f"/{CORPORA_DIR}/" not in f"/{corpus_id}" or not (cdir / CORPUS_FILE).is_file():
        print(f"{corpus_id!r} is not a corpus in the library; a new corpus is scaffolded with tools/new_corpus.py")
        return 1
    meta = load_yaml(cdir / CORPUS_FILE)
    license_status = (meta.get("license") or {}).get("status")
    if license_status == "restricted-pointer-only":
        print(f"{corpus_id} is restricted-pointer-only: it keeps metadata and links only, and never gets a puller")
        return 1
    if meta.get("status") != "stub" or meta.get("documents"):
        print(f"{corpus_id} already holds text (status: {meta.get('status')}); only a stub gets a new skeleton. "
              f"Its puller is {meta.get('puller') or 'not named in the record'}")
        return 1
    puller_rel = puller_path(corpus_id)
    puller = args.pullers_root / puller_rel
    if meta.get("puller"):
        print(f"{corpus_id} already names a puller: {meta['puller']}")
        return 1
    if puller.exists():
        print(f"{puller} already exists")
        return 1
    sources = meta.get("source_urls") or []
    source = args.source_url or (sources[0] if sources else None)
    if source not in sources:
        print(f"{source!r} is not one of the record's source_urls. A record lists every source its text comes from: "
              f"add the address to {cdir / CORPUS_FILE} first, once you have seen that it answers")
        return 1

    jurisdiction, _court = owner_of(corpus_id)
    jmeta = load_yaml(args.library / jurisdiction / JURISDICTION_FILE)
    name = corpus_id.rsplit("/", 1)[-1]
    text = render_puller(
        {
            "title": meta["title"],
            "corpus_id": corpus_id,
            "source_url": source,
            "doc_stem": args.doc_stem or name,
            "citation": args.citation or meta["title"],
            "type": meta["type"],
            "language": args.language or (jmeta.get("languages") or ["en"])[0],
        },
        pdf=args.pdf,
    )
    compile(text, str(puller), "exec")  # a template slip should fail here, not in the agent's hands
    puller.parent.mkdir(parents=True, exist_ok=True)
    puller.write_text(text, encoding="utf-8")
    puller.chmod(0o755)
    print(f"created {puller}")
    update_corpus(cdir, puller=puller_rel)
    print("Next: replace the puller's TODOs, run it, then tools/build_index.py and tools/check_unit.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
