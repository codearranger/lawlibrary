"""Read the library tree: jurisdictions, corpora, documents.

The tree lives under ``library/``. A jurisdiction directory holds a
``jurisdiction.yaml``, an optional ``corpora/`` directory, and child
jurisdiction directories. The jurisdiction ID is its path under
``library/`` (for example ``us/wa/king``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
LIBRARY_DIR = REPO_ROOT / "library"
SCHEMA_DIR = REPO_ROOT / "schema"
INDEX_DIR = REPO_ROOT / "index"

JURISDICTION_FILE = "jurisdiction.yaml"
CORPORA_DIR = "corpora"
CORPUS_FILE = "corpus.yaml"


def load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def split_frontmatter(text: str) -> tuple[dict | None, str]:
    """Return (frontmatter dict or None, body) for a Markdown document."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return None, text
    data = yaml.safe_load(text[4:end])
    return (data if isinstance(data, dict) else None), text[end + 5 :]


@dataclass
class Corpus:
    path: Path
    meta: dict
    documents: dict[str, dict | None] = field(default_factory=dict)  # file -> frontmatter


@dataclass
class Jurisdiction:
    id: str
    path: Path
    meta: dict
    corpora: list[Corpus] = field(default_factory=list)
    children: list[str] = field(default_factory=list)


def jurisdiction_id(path: Path, library_dir: Path = LIBRARY_DIR) -> str:
    return path.relative_to(library_dir).as_posix()


def iter_jurisdiction_dirs(library_dir: Path = LIBRARY_DIR):
    """Yield every directory under library/ that is a jurisdiction (not a corpus dir)."""
    stack = [p for p in sorted(library_dir.iterdir()) if p.is_dir()]
    while stack:
        d = stack.pop(0)
        yield d
        stack[0:0] = [
            p for p in sorted(d.iterdir()) if p.is_dir() and p.name != CORPORA_DIR and not p.name.startswith(".")
        ]


def load_tree(library_dir: Path = LIBRARY_DIR) -> dict[str, Jurisdiction]:
    tree: dict[str, Jurisdiction] = {}
    for d in iter_jurisdiction_dirs(library_dir):
        jid = jurisdiction_id(d, library_dir)
        jfile = d / JURISDICTION_FILE
        meta = load_yaml(jfile) if jfile.exists() else {}
        j = Jurisdiction(id=jid, path=d, meta=meta)
        cdir = d / CORPORA_DIR
        if cdir.is_dir():
            for c in sorted(p for p in cdir.iterdir() if p.is_dir()):
                cfile = c / CORPUS_FILE
                corpus = Corpus(path=c, meta=load_yaml(cfile) if cfile.exists() else {})
                for doc in sorted(f for f in c.rglob("*.md") if f.name != "README.md"):
                    rel = doc.relative_to(c).as_posix()
                    fm, _ = split_frontmatter(doc.read_text(encoding="utf-8"))
                    corpus.documents[rel] = fm
                j.corpora.append(corpus)
        tree[jid] = j
    # Children follow the logical ``parent`` field, so countries (top-level dirs) are children of int.
    for jid, j in tree.items():
        parent = j.meta.get("parent")
        if parent in tree:
            tree[parent].children.append(jid)
    for j in tree.values():
        j.children.sort()
    return tree


def ancestors(jid: str, tree: dict[str, Jurisdiction]) -> list[str]:
    """Return the chain from jid's parent up to the root, following ``parent`` fields."""
    chain: list[str] = []
    seen = {jid}
    cur = tree.get(jid)
    while cur is not None:
        parent = cur.meta.get("parent")
        if not parent or parent in seen:
            break
        chain.append(parent)
        seen.add(parent)
        cur = tree.get(parent)
    return chain
