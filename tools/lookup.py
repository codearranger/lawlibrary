#!/usr/bin/env python3
"""Print what a library reference points to.

  python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-i-section-7
      the text of that section (add --no-notes to leave out annotations and superseded text)
  python3 tools/lookup.py us/wa/corpora/constitution/constitution
      the document's metadata and its headings with their anchors
  python3 tools/lookup.py us/wa/king-county
      the YAML record of a jurisdiction, court or corpus
  python3 tools/lookup.py us/wa/courts
      the IDs filed in a corpora/ or courts/ directory

Exit 1 when the reference does not resolve.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from lib.library import (  # noqa: E402
    CORPUS_FILE,
    COURT_FILE,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    parse_headings,
    read_document,
    resolve_ref,
    section_lines,
)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref")
    ap.add_argument("--no-notes", action="store_true", help="leave out non-operative blocks")
    ap.add_argument("--library", type=Path, default=LIBRARY_DIR)
    args = ap.parse_args(argv)

    problem = resolve_ref(args.ref, args.library)
    if problem:
        print(f"{args.ref}: {problem}", file=sys.stderr)
        return 1
    target, _, frag = args.ref.partition("#")
    doc = (args.library / target).with_name(Path(target).name + ".md")
    if frag:
        frontmatter, body = read_document(doc)
        print(f"[{args.ref}] {frontmatter.get('citation', '')} "
              f"(retrieved {frontmatter.get('retrieved')}, {frontmatter.get('text_status')})")
        print("\n".join(section_lines(body, frag, notes=not args.no_notes) or []))
    elif doc.is_file():
        frontmatter, body = read_document(doc)
        print(yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True, width=1000).rstrip())
        print()
        for h in parse_headings(body):
            if h.level in (2, 3):
                print(f"{'  ' * (h.level - 2)}{h.text}  [#{h.anchor}]")
    else:
        for name in (JURISDICTION_FILE, COURT_FILE, CORPUS_FILE):
            if (args.library / target / name).is_file():
                print((args.library / target / name).read_text(encoding="utf-8").rstrip())
                break
        else:  # corpora/ or courts/: say what is filed there
            for child in sorted(p for p in (args.library / target).iterdir() if p.is_dir()):
                print(f"{target.rstrip('/')}/{child.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
