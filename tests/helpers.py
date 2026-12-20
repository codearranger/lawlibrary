"""Builders for a small, valid library tree that tests then break one rule at a time.

    int/                                   international
      eu/                                  supranational
    xx/                                    country, member of int/eu
      corpora/constitution/                one document, with a notes block
      courts/supreme-court/                last resort, serves xx
      north/                               state
        corpora/court-rules/               stub
        courts/appeals/                    appellate, two divisions
        alpha-county/                      county
          courts/trial-court/              trial court of the state, with its own local rules
        alpha-city/                        municipality within alpha-county
"""

from __future__ import annotations

from pathlib import Path

import yaml

from lib.library import parse_headings, puller_path

LAW = "https://law.example.gov/code"

CONSTITUTION = """\
## Article I

### Article I, Section 1. Powers

All power is inherent in the people.

#### Notes (not operative text)

Amended 1900. Original text: All power is in the people.

### Article I, Section 2. Courts

The judicial power is vested in the courts.

## Article II

### Article II, Section 1. Seat

The seat of government is Alpha City.
"""

LOCAL_RULES = """\
### LR 1. Scope

These rules govern the trial court.

### LR 2(a). Filing

Papers are filed with the clerk.
"""


def write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")


def read_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def edit_yaml(path: Path, **changes) -> None:
    """Set top-level keys; a value of ``...`` deletes the key."""
    data = read_yaml(path)
    for key, value in changes.items():
        if value is ...:
            data.pop(key, None)
        else:
            data[key] = value
    write_yaml(path, data)


def edit_frontmatter(path: Path, **changes) -> None:
    """Set frontmatter keys of a document; a value of ``...`` deletes the key."""
    _, raw, body = path.read_text(encoding="utf-8").split("---\n", 2)
    fm = yaml.safe_load(raw)
    for key, value in changes.items():
        if value is ...:
            fm.pop(key, None)
        else:
            fm[key] = value
    path.write_text(f"---\n{yaml.safe_dump(fm, sort_keys=False)}---\n{body}", encoding="utf-8")


def replace_in(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def jur(lib: Path, jid: str, level: str, **extra) -> Path:
    parent = None if jid == "int" else "int" if "/" not in jid else jid.rsplit("/", 1)[0]
    meta = {
        "id": jid,
        "name": extra.pop("name", jid.rsplit("/", 1)[-1].replace("-", " ").title()),
        "level": level,
        "parent": parent,
        "legal_system": "international-law" if jid.startswith("int") else "common-law",
        "languages": ["en"],
        "official_sources": [{"name": "Official portal", "url": "https://example.gov/", "kind": "portal"}],
        **extra,
    }
    write_yaml(lib / jid / "jurisdiction.yaml", meta)
    return lib / jid


def document_text(corpus_id: str, stem: str, body: str, *, title: str = "Test Document", court: str | None = None,
                  doc_type: str = "constitution", **extra) -> str:
    full = f"# {title}\n\n- Citation: Test\n\n> Notice.\n\n{body}"
    heads = parse_headings(full)
    owner = corpus_id.split("/corpora/")[0]
    fm = {
        "id": f"{corpus_id}/{stem}",
        "title": title,
        "citation": "Test",
        "jurisdiction": owner.split("/courts/")[0],
        "corpus": corpus_id,
        "type": doc_type,
        "text_status": "consolidated",
        "language": "en",
        "source_url": "https://law.example.gov/text",
        "retrieved": "2026-01-01",
        "source_updated": None,
        "source_sha256": "0" * 64,
        "verbatim": True,
        "divisions": sum(1 for h in heads if h.level == 2),
        "units": sum(1 for h in heads if h.level == 3),
        **extra,
    }
    if court:
        fm["court"] = court
    return f"---\n{yaml.safe_dump(fm, sort_keys=False)}---\n\n{full}"


def corpus(root: Path, corpus_id: str, docs: dict[str, str] | None = None, **extra) -> Path:
    """Write a corpus. ``docs`` maps a file stem to a body; without it the corpus is a stub."""
    lib = root / "library"
    owner = corpus_id.split("/corpora/")[0]
    court = owner if "/courts/" in owner else None
    doc_type = extra.get("type", "constitution")
    meta = {"id": corpus_id, "title": extra.pop("title", "Test Corpus"), "jurisdiction": owner.split("/courts/")[0]}
    if court:
        meta["court"] = court
    meta.update(
        {
            "type": doc_type,
            "authority": "The People",
            "source_urls": ["https://law.example.gov/text"],
            "license": {"status": "public-domain", "basis": "expired"},
        }
    )
    if docs:
        puller = puller_path(corpus_id)
        (root / puller).parent.mkdir(parents=True, exist_ok=True)
        (root / puller).write_text("# test puller\n", encoding="utf-8")
        meta.update(
            {
                "text_status": "consolidated",
                "source_updated": None,
                "retrieved": "2026-01-01",
                "puller": puller,
                "status": "complete",
                "unit_heading": r"^(Article [IVX]+, Section \d+|LR \d+(\([a-z]\))?)\. .+$",
            }
        )
    else:
        meta["status"] = "stub"
    meta["documents"] = [f"{stem}.md" for stem in docs or {}]
    meta.update({k: v for k, v in extra.items() if k != "type"})
    write_yaml(lib / corpus_id / "corpus.yaml", meta)
    for stem, body in (docs or {}).items():
        (lib / corpus_id / f"{stem}.md").write_text(
            document_text(corpus_id, stem, body, court=court, doc_type=doc_type), encoding="utf-8"
        )
    return lib / corpus_id


def court(lib: Path, court_id: str, system: str, kind: str, territory: list[str], **extra) -> Path:
    meta = {
        "id": court_id,
        "name": extra.pop("name", court_id.rsplit("/", 1)[-1].replace("-", " ").title()),
        "jurisdiction": court_id.split("/courts/")[0],
        "system": system,
        "kind": kind,
        "territory": territory,
        "territory_complete": True,
        **extra,
    }
    supports = ["system", "kind", "territory"] + [k for k in ("divisions", "appeals_to", "rules") if meta.get(k)]
    meta.setdefault("official_sources", [{"name": "Court site", "url": "https://courts.example.gov/", "kind": "site"}])
    meta.setdefault("authority", [{"supports": supports, "sources": [LAW]}])
    meta.setdefault("verified", "2026-01-01")
    write_yaml(lib / court_id / "court.yaml", meta)
    return lib / court_id


def build_tree(root: Path) -> Path:
    """Write the fixture tree under ``root`` (library/ and pullers/). Returns library/."""
    lib = root / "library"
    jur(lib, "int", "international", name="International")
    jur(lib, "int/eu", "supranational", name="Union")
    jur(
        lib, "xx", "country", name="Exland", member_of=["int/eu"], iso_code="XX",
        children_planned=[{"id": "xx/south", "name": "South", "level": "state"}],
        notes=[{
            "topic": "hierarchy",
            "text": "All power is inherent in the people.",
            "sources": ["xx/corpora/constitution/constitution#article-i-section-1"],
            "verified": "2026-01-01",
        }],
    )
    jur(lib, "xx/north", "state", name="North")
    jur(lib, "xx/north/alpha-county", "county", name="Alpha County", kind="charter county")
    jur(lib, "xx/north/alpha-city", "municipality", name="Alpha City", within=["xx/north/alpha-county"])

    corpus(root, "xx/corpora/constitution", {"constitution": CONSTITUTION}, title="Constitution of Exland")
    corpus(root, "xx/north/corpora/court-rules", type="court-rule", title="North Court Rules")
    trial = "xx/north/alpha-county/courts/trial-court"
    corpus(root, f"{trial}/corpora/local-rules", {"rules": LOCAL_RULES}, type="court-rule", title="Local Rules")

    court(lib, "xx/courts/supreme-court", "xx", "last-resort", ["xx"])
    court(
        lib, "xx/north/courts/appeals", "xx/north", "appellate", ["xx/north"],
        divisions=[
            {"name": "First Division", "territory": ["xx/north/alpha-county"]},
            {"name": "Second Division", "territory": [], "territory_note": "Beta County."},
        ],
        territory_complete=False,
        appeals_to=[{"court": "xx/courts/supreme-court", "route": "By leave."}],
        rules=[{"ref": "xx/north/corpora/court-rules", "scope": "Appellate rules."}],
    )
    court(
        lib, trial, "xx/north", "trial-general", ["xx/north/alpha-county"],
        appeals_to=[{"court": "xx/north/courts/appeals", "route": "Appeal as of right."}],
        rules=[
            {"ref": f"{trial}/corpora/local-rules", "scope": "The court's own rules."},
            {"ref": "xx/north/corpora/court-rules", "scope": "Statewide rules."},
        ],
        notes=[{
            "topic": "filing",
            "text": "Papers are filed with the clerk.",
            "sources": [f"{trial}/corpora/local-rules/rules#lr-2-a"],
            "verified": "2026-01-01",
        }],
    )
    return lib
