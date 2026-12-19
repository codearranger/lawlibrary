#!/usr/bin/env python3
"""Pull {title} into library/{jurisdiction}/corpora/{corpus_id}/.

Source: {source_url}
Output: TODO describe files and heading scheme (see .claude/skills/add-corpus/references/heading-patterns.md).

Coverage: TODO say what is included and what is deliberately left out (mirror corpus.yaml coverage_notes).
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / "tools" / "lib").is_dir())
sys.path.insert(0, str(_ROOT / "tools"))

from lib.pull import (  # noqa: E402
    fetch,
    html_to_paragraphs,
    split_by_headings,
    today,
    update_corpus,
    verbatim_notice,
    write_document,
)

URL = "{source_url}"
JURISDICTION = "{jurisdiction}"
CORPUS = "{corpus_id}"
CORPUS_DIR = _ROOT / "library" / JURISDICTION / "corpora" / CORPUS
DOC_STEM = "{doc_stem}"
TITLE = "{title}"
CITATION = "{citation}"
DOC_TYPE = "{type}"

# TODO: the structural count the parsed text must reach (articles, sections, chapters).
# Probe the source and set this to the real number, or a safe floor for codes that grow.
MIN_SECTIONS = 1


def parse(page: str) -> tuple[list[str], int]:
    """Return (markdown lines, section count). Headings are ours; text is verbatim."""
    # TODO: cut the page down to the law text only (no nav, footer, sidebars).
    start, end = 0, len(page)
    fragment = page[start:end]

    lines: list[str] = []
    sections = 0
    for tag, heading, content in split_by_headings(fragment, ("h2", "h3")):
        # TODO: map source headings to "## <top division>" and "### <Parent>, <unit>. <title>".
        if tag == "h2":
            lines.append(f"## {{heading}}")
        elif tag == "h3":
            sections += 1
            lines.append(f"### {{heading}}")
        lines.extend(html_to_paragraphs(content))
    return lines, sections


def main() -> int:
    page = fetch(URL)
    lines, sections = parse(page)
    if sections < MIN_SECTIONS:
        print(f"parsed {{sections}} sections (< {{MIN_SECTIONS}}); layout changed? refusing to write", file=sys.stderr)
        return 1

    retrieved = today()
    as_of = None  # TODO: the source's own currency statement, if it gives one
    header = "\n".join(
        [
            f"# {{TITLE}}",
            "",
            f"- Citation: {{CITATION}}",
            f"- Source: {{URL}}",
            f"- Retrieved: {{retrieved}}",
            f"- Sections: {{sections}}",
            "",
            verbatim_notice("TODO name of the publisher"),
            "",
        ]
    )
    write_document(
        CORPUS_DIR / f"{{DOC_STEM}}.md",
        {{
            "id": f"{{JURISDICTION}}/{{CORPUS}}/{{DOC_STEM}}",
            "title": TITLE,
            "citation": CITATION,
            "jurisdiction": JURISDICTION,
            "corpus": CORPUS,
            "type": DOC_TYPE,
            "source_url": URL,
            "retrieved": retrieved,
            "as_of": as_of,
            "verbatim": True,
            "language": "{language}",
            "sections": sections,
        }},
        header + "\n" + "\n\n".join(lines),
    )
    update_corpus(CORPUS_DIR, retrieved=retrieved, as_of=as_of, status="complete", documents=[f"{{DOC_STEM}}.md"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
