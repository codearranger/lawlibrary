"""Read the library tree: jurisdictions, courts, corpora, documents.

The tree lives under ``library/``. Every ID is a path under ``library/``:

  jurisdiction  us/wa/king-county
  court         us/wa/king-county/courts/superior-court
  corpus        us/wa/corpora/constitution            (owned by a jurisdiction)
                us/courts/wawd/corpora/local-rules    (owned by a court)
  document      us/wa/corpora/constitution/constitution   (the .md file, without the suffix)
  section       us/wa/corpora/constitution/constitution#article-i-section-7

A jurisdiction directory holds ``jurisdiction.yaml``, an optional ``corpora/`` directory, an
optional ``courts/`` directory, and child jurisdiction directories. ``corpora`` and ``courts``
are the two reserved directory names.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
LIBRARY_DIR = REPO_ROOT / "library"
SCHEMA_DIR = REPO_ROOT / "schema"
INDEX_DIR = REPO_ROOT / "index"

JURISDICTION_FILE = "jurisdiction.yaml"
CORPORA_DIR = "corpora"
CORPUS_FILE = "corpus.yaml"
COURTS_DIR = "courts"
COURT_FILE = "court.yaml"
RESERVED_NAMES = frozenset({CORPORA_DIR, COURTS_DIR})
ROOT_ID = "int"

# The two level-4 headings a document may use. Everything from a notes heading to the next
# heading of any level is non-operative: annotations, amendment history, superseded versions.
# A text heading marks the return to operative text when no ## or ### heading does.
NOTES_HEADING = "Notes (not operative text)"
TEXT_HEADING = "Text"
MINOR_HEADINGS = (NOTES_HEADING, TEXT_HEADING)

# Sort order used when listing the courts that serve a place: trial courts first.
COURT_KIND_ORDER = ("trial-limited", "trial-general", "specialized", "tribunal", "appellate", "last-resort")


def _plain(value):
    """YAML reads an unquoted 2026-12-19 as a date object. Metadata dates are ISO strings."""
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def parse_yaml(text: str) -> dict:
    """A record from its YAML text. Anything that is not a mapping reads as an empty record."""
    data = yaml.safe_load(text)
    return _plain(data) if isinstance(data, dict) else {}


def load_yaml(path: Path) -> dict:
    return parse_yaml(path.read_text(encoding="utf-8"))


def split_frontmatter(text: str) -> tuple[dict | None, str]:
    """Return (frontmatter dict or None, body) for a Markdown document."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return None, text
    try:
        data = yaml.safe_load(text[4:end])
    except yaml.YAMLError:
        return None, text[end + 5 :]
    return (_plain(data) if isinstance(data, dict) else None), text[end + 5 :]


# --------------------------------------------------------------------------------------
# Headings and anchors
# --------------------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(#{1,6}) +(.+?)\s*$")
_IDENT_SPLIT = re.compile(r"\. |: | - ")


def slugify(text: str) -> str:
    return re.sub(r"[\W_]+", "-", text.lower(), flags=re.UNICODE).strip("-")


def anchor(heading_text: str) -> str:
    """Stable anchor for a heading: the slug of its identifier.

    The identifier is the heading up to the first ``". "``, ``": "`` or ``" - "``, so the
    anchor survives a change of catchline:

      Article I, Section 7. INVASION OF PRIVATE AFFAIRS  ->  article-i-section-7
      Section 230.40. Referendum                         ->  section-230-40
      Chapter VII: Action with Respect to Threats        ->  chapter-vii
      Article 2 - THE LEGISLATIVE BRANCH                 ->  article-2
    """
    return slugify(_IDENT_SPLIT.split(heading_text.strip(), maxsplit=1)[0])


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    line: int  # 1-based line number within the body

    @property
    def anchor(self) -> str:
        return anchor(self.text)


def body_lines(text: str) -> list[str]:
    """Lines as an editor and ``grep -n`` count them: split at line feeds only.

    ``str.splitlines`` also breaks at form feeds, U+2028 and other separators, which would hide
    those characters from the checks and shift every later line number.
    """
    lines = text.split("\n")
    if lines and not lines[-1]:
        lines.pop()
    return lines


def parse_headings(body: str) -> list[Heading]:
    out = []
    for n, line in enumerate(body_lines(body), 1):
        m = _HEADING_RE.match(line)
        if m:
            out.append(Heading(len(m.group(1)), m.group(2), n))
    return out


def read_document(path: Path) -> tuple[dict | None, str]:
    return split_frontmatter(path.read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------
# Tree model
# --------------------------------------------------------------------------------------


@dataclass
class Corpus:
    id: str
    path: Path
    meta: dict
    documents: dict[str, dict | None] = field(default_factory=dict)  # file -> frontmatter
    court: str | None = None  # owning court id, when the corpus sits under a court


@dataclass
class Court:
    id: str
    path: Path
    meta: dict
    corpora: list[Corpus] = field(default_factory=list)


@dataclass
class Jurisdiction:
    id: str
    path: Path
    meta: dict
    corpora: list[Corpus] = field(default_factory=list)
    courts: list[Court] = field(default_factory=list)
    children: list[str] = field(default_factory=list)

    def all_corpora(self) -> list[Corpus]:
        """Corpora owned by the jurisdiction, then those owned by its courts."""
        return self.corpora + [c for court in self.courts for c in court.corpora]


def jurisdiction_id(path: Path, library_dir: Path = LIBRARY_DIR) -> str:
    return path.relative_to(library_dir).as_posix()


def iter_jurisdiction_dirs(library_dir: Path = LIBRARY_DIR):
    """Yield every directory under library/ that is a jurisdiction (not corpora/ or courts/)."""
    stack = [p for p in sorted(library_dir.iterdir()) if p.is_dir() and not p.name.startswith(".")]
    while stack:
        d = stack.pop(0)
        if d.name in RESERVED_NAMES:
            continue
        yield d
        stack[0:0] = [
            p for p in sorted(d.iterdir())
            if p.is_dir() and p.name not in RESERVED_NAMES and not p.name.startswith(".")
        ]


def _load_corpora(owner_dir: Path, library_dir: Path, court: str | None = None) -> list[Corpus]:
    cdir = owner_dir / CORPORA_DIR
    out: list[Corpus] = []
    if not cdir.is_dir():
        return out
    for c in sorted(p for p in cdir.iterdir() if p.is_dir()):
        cfile = c / CORPUS_FILE
        corpus = Corpus(
            id=c.relative_to(library_dir).as_posix(),
            path=c,
            meta=load_yaml(cfile) if cfile.exists() else {},
            court=court,
        )
        for doc in sorted(f for f in c.rglob("*.md") if f.name != "README.md"):
            fm, _ = read_document(doc)
            corpus.documents[doc.relative_to(c).as_posix()] = fm
        out.append(corpus)
    return out


def load_tree(library_dir: Path = LIBRARY_DIR) -> dict[str, Jurisdiction]:
    tree: dict[str, Jurisdiction] = {}
    for d in iter_jurisdiction_dirs(library_dir):
        jid = jurisdiction_id(d, library_dir)
        jfile = d / JURISDICTION_FILE
        j = Jurisdiction(id=jid, path=d, meta=load_yaml(jfile) if jfile.exists() else {})
        j.corpora = _load_corpora(d, library_dir)
        courts_dir = d / COURTS_DIR
        if courts_dir.is_dir():
            for c in sorted(p for p in courts_dir.iterdir() if p.is_dir()):
                cid = c.relative_to(library_dir).as_posix()
                cfile = c / COURT_FILE
                court = Court(id=cid, path=c, meta=load_yaml(cfile) if cfile.exists() else {})
                court.corpora = _load_corpora(c, library_dir, court=cid)
                j.courts.append(court)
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


def applicable(jid: str, tree: dict[str, Jurisdiction]) -> list[dict]:
    """Ordered list of jurisdictions whose law can apply in ``jid``, nearest first.

    Each entry is ``{"id", "relation"}`` where relation is ``self``, ``within`` (a jurisdiction
    this one lies inside without being its child, such as a city's county), ``ancestor``, or
    ``member`` (a supranational body one of them belongs to). The list says which layers to
    read; each layer's notes say how far its law reaches.
    """
    out: list[dict] = []
    seen: set[str] = set()

    def add(i: str, relation: str) -> None:
        if i in tree and i not in seen:
            seen.add(i)
            out.append({"id": i, "relation": relation})

    if jid not in tree:
        return out
    add(jid, "self")
    within = list(tree[jid].meta.get("within") or [])
    for w in within:
        add(w, "within")
    for a in ancestors(jid, tree):
        add(a, "ancestor")
    for w in within:
        for a in ancestors(w, tree):
            add(a, "ancestor")
    for entry in list(out):
        for m in tree[entry["id"]].meta.get("member_of") or []:
            add(m, "member")
    return out


def all_courts(tree: dict[str, Jurisdiction]) -> dict[str, Court]:
    return {c.id: c for j in tree.values() for c in j.courts}


def court_territory(court: Court) -> list[str]:
    """Every jurisdiction a court serves: its own territory plus its divisions' territories."""
    out = list(court.meta.get("territory") or [])
    for d in court.meta.get("divisions") or []:
        out.extend(d.get("territory") or [])
    return out


def court_relations(tree: dict[str, Jurisdiction]) -> tuple[dict[str, list[dict]], dict[str, list[str]]]:
    """For every jurisdiction: the courts that serve it, and the courts that serve part of it.

    Returns ``(serving, within)``.

    ``serving[jid]`` lists the courts whose territory covers ``jid`` (the place itself, or a
    jurisdiction whose law applies there). Each entry is ``{"court", "via"}``: ``via`` is the
    nearest territory entry that matched. A court that has divisions also carries
    ``"divisions"``: the names of the divisions whose territory matched. An empty list means
    the court serves the place and the library cannot say through which division.

    ``within[jid]`` lists the courts of the systems that apply in ``jid`` whose territory is
    only a part of it (a county's trial courts, seen from the state).

    Both are ordered one court system at a time, nearest system first, and from the lowest
    court to the highest within a system. Among the courts of one kind that serve a place, the
    court of the nearest territory comes first: a city's own court before the county's.
    """
    chains = {jid: [e["id"] for e in applicable(jid, tree)] for jid in tree}
    courts = all_courts(tree)
    by_territory: dict[str, list[tuple[str, str | None]]] = {}
    for cid, court in courts.items():
        for t in court.meta.get("territory") or []:
            by_territory.setdefault(t, []).append((cid, None))
        for d in court.meta.get("divisions") or []:
            for t in d.get("territory") or []:
                by_territory.setdefault(t, []).append((cid, d.get("name")))

    def rank(cid: str, layers: list[str], via: str | None = None) -> tuple[int, int, int, str]:
        meta = courts[cid].meta
        system, kind = meta.get("system"), meta.get("kind")
        return (
            layers.index(system) if system in layers else len(layers),
            COURT_KIND_ORDER.index(kind) if kind in COURT_KIND_ORDER else len(COURT_KIND_ORDER),
            layers.index(via) if via in layers else len(layers),
            cid,
        )

    serving: dict[str, list[dict]] = {}
    for jid, layers in chains.items():
        found: dict[str, dict] = {}
        for layer in layers:
            for cid, division in by_territory.get(layer, []):
                entry = found.setdefault(cid, {"court": cid, "via": layer})
                if division is not None and division not in entry.setdefault("divisions", []):
                    entry["divisions"].append(division)
        for cid, entry in found.items():
            if courts[cid].meta.get("divisions"):
                entry.setdefault("divisions", [])
        serving[jid] = [found[cid] for cid in sorted(found, key=lambda c: rank(c, layers, found[c]["via"]))]

    part: dict[str, set[str]] = {jid: set() for jid in tree}
    for cid, court in courts.items():
        system = court.meta.get("system")
        for t in set(court_territory(court)):
            for outer in chains.get(t, [])[1:]:
                if system in chains[outer]:
                    part[outer].add(cid)
    within: dict[str, list[str]] = {}
    for jid, layers in chains.items():
        whole = {e["court"] for e in serving[jid]}
        within[jid] = sorted(part[jid] - whole, key=lambda c: rank(c, layers))
    return serving, within


def courts_serving(jid: str, tree: dict[str, Jurisdiction]) -> list[dict]:
    """The courts that serve one jurisdiction. See ``court_relations``."""
    return court_relations(tree)[0].get(jid, [])


def puller_path(corpus_id: str) -> str:
    """Repo-relative path of the puller for a corpus.

    The corpus ID without ``corpora/``, with the hyphens of its last part turned into
    underscores so the file can be imported:

      us/wa/king-county/corpora/charter           ->  pullers/us/wa/king-county/charter.py
      int/corpora/un-charter                      ->  pullers/int/un_charter.py
      us/courts/wawd/corpora/local-rules          ->  pullers/us/courts/wawd/local_rules.py
    """
    head, _, name = corpus_id.rpartition(f"/{CORPORA_DIR}/")
    return f"pullers/{head}/{name.replace('-', '_')}.py"


def owner_of(path_id: str) -> tuple[str, str | None]:
    """Split a corpus or document ID into (jurisdiction id, court id or None)."""
    head = path_id.split(f"/{CORPORA_DIR}/", 1)[0]
    if f"/{COURTS_DIR}/" in head:
        return head.split(f"/{COURTS_DIR}/", 1)[0], head
    return head, None


def resolve_ref(ref: str, library_dir: Path = LIBRARY_DIR) -> str | None:
    """Check a library reference. Return None when it resolves, else the reason it does not.

    Forms: a jurisdiction, court or corpus ID (a directory), a document ID (a ``.md`` file
    without the suffix), or ``<document id>#<anchor>`` (a ``##`` or ``###`` heading in it).
    """
    target, _, frag = ref.partition("#")
    if not target or target.startswith("/") or ".." in target.split("/"):
        return "not a library path"
    path = library_dir / target
    doc = path.with_name(path.name + ".md")
    if frag:
        if not doc.is_file():
            return f"document {target!r} does not exist"
        _, body = read_document(doc)
        anchors = {h.anchor for h in parse_headings(body) if h.level in (2, 3)}
        return None if frag in anchors else f"no heading with anchor {frag!r} in {target!r}"
    if path.is_dir() or doc.is_file():
        return None
    return f"{target!r} does not exist"


def section_lines(body: str, anchor_id: str, *, notes: bool = True) -> list[str] | None:
    """Lines of the ## or ### unit with this anchor, through the line before the next heading
    of the same or a higher level. With ``notes=False`` the non-operative blocks are left out.
    Returns None when no heading has the anchor.
    """
    lines = body_lines(body)
    headings = [h for h in parse_headings(body) if h.level in (2, 3, 4)]
    for n, h in enumerate(headings):
        if h.level in (2, 3) and h.anchor == anchor_id:
            end = next((x.line for x in headings[n + 1 :] if x.level <= h.level), len(lines) + 1)
            out, skipping = [], False
            for i in range(h.line - 1, end - 1):
                m = _HEADING_RE.match(lines[i])
                if m:
                    skipping = not notes and len(m.group(1)) == 4 and m.group(2) == NOTES_HEADING
                    if skipping or (not notes and len(m.group(1)) == 4):
                        continue
                if not skipping:
                    out.append(lines[i])
            while out and not out[-1].strip():
                out.pop()
            if not notes:  # taking blocks out leaves runs of blank lines behind
                out = [line for n, line in enumerate(out) if line.strip() or (n and out[n - 1].strip())]
            return out
    return None
