#!/usr/bin/env python3
"""Validate the library tree.

Every ID is its path under library/, so most checks compare a record with where it sits.

Tree
  - library/ holds jurisdiction directories and README.md, nothing else.
  - A jurisdiction directory holds jurisdiction.yaml, corpora/, courts/, child jurisdictions.
  - A court directory holds court.yaml and corpora/. A corpus directory holds corpus.yaml and
    its documents.

Jurisdictions (schema/jurisdiction.schema.json)
  - id equals the path; parent is the containing directory (int for a top-level directory).
  - level fits the place in the tree: int is international, a top-level directory is a
    country, a child of int is a supranational body, and nothing deeper uses those three.
  - within, member_of and children_planned point where they may.
  - Every note cites sources that resolve.

Courts (schema/court.schema.json)
  - id equals the path; jurisdiction is the containing jurisdiction.
  - system, territory, division territories, appeals_to and rules all resolve.
  - authority covers system, kind and territory, and divisions, appeals_to and rules when the
    record has them. Every authority and note source resolves.

Corpora (schema/corpus.schema.json)
  - id equals the path; jurisdiction and court are the owner.
  - documents lists exactly the documents on disk; a stub has none, other statuses have some.
  - The license allows the text to be held (see LICENSE RULE below).
  - puller follows the naming rule and exists; a corpus with text has one.

Documents (schema/document.schema.json)
  - id, corpus, jurisdiction, court and type agree with the location.
  - Body: one title; unique anchors; every ### matches the corpus's unit_heading; divisions and
    units equal the heading counts; only the two allowed #### headings; no leftover HTML,
    entities or stray characters; under the size cap.

LICENSE RULE. Text under license.status "unknown" is an error unless license.needs_review is
true. A "restricted-pointer-only" corpus never holds text. A status that says the text may be
held needs a basis that says why.

Usage: python3 tools/validate.py [library_dir]
Pullers are looked for in pullers/ beside the library directory.
Exit 0 when clean, 1 on errors.
"""

from __future__ import annotations

import argparse
import html.entities
import json
import re
import sys
import unicodedata
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jsonschema import Draft202012Validator  # noqa: E402

from lib.library import (  # noqa: E402
    CORPORA_DIR,
    CORPUS_FILE,
    COURT_FILE,
    COURTS_DIR,
    JURISDICTION_FILE,
    LIBRARY_DIR,
    MINOR_HEADINGS,
    NOTES_HEADING,
    REPO_ROOT,
    RESERVED_NAMES,
    ROOT_ID,
    SCHEMA_DIR,
    TEXT_HEADING,
    all_courts,
    ancestors,
    applicable,
    body_lines,
    load_tree,
    parse_headings,
    puller_path,
    resolve_ref,
    split_frontmatter,
)

SEGMENT = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAX_DOCUMENT_BYTES = 1_048_576
HOLDS_TEXT = ("public-domain", "government-open", "permitted-with-attribution")
AUTHORITY_ALWAYS = ("system", "kind", "territory")
AUTHORITY_WHEN_PRESENT = ("divisions", "appeals_to", "rules")

_TAG = re.compile(
    r"</?(?:a|abbr|b|blockquote|body|br|center|code|dd|del|div|dl|dt|em|font|h[1-6]|head|hr|html|i|img|ins|li|"
    r"ol|p|pre|s|script|small|span|strike|strong|style|sub|sup|table|tbody|td|tfoot|th|thead|tr|u|ul)"
    r"\b[^<>]*>",
    re.IGNORECASE,
)
_ENTITY = re.compile(r"&(#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
# Characters that never belong in a document: they are invisible, break searching, or show
# that decoding or the extractor went wrong.
_BAD_CHARS = {
    "\ufffd": "replacement character (the source was decoded with the wrong encoding)",
    "\u00a0": "no-break space",
    "\u00ad": "soft hyphen",
    "\u200b": "zero width space",
    "\ufeff": "byte order mark",
    "\u2028": "line separator",
    "\u2029": "paragraph separator",
}


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _schema_errors(validator: Draft202012Validator, data: dict, where: str) -> list[str]:
    out = []
    for err in sorted(validator.iter_errors(data), key=lambda e: [str(p) for p in e.path]):
        loc = "/".join(str(p) for p in err.path) or "(root)"
        out.append(f"{where}: {loc}: {err.message}")
    return out


def source_problem(source: str, library_dir: Path = LIBRARY_DIR) -> str | None:
    """A source is an https URL or a library reference that resolves. Return the problem, if any."""
    if not isinstance(source, str) or not source.strip():
        return "empty source"
    if source.startswith("https://"):
        return None
    if source.startswith("http://"):
        return "use an https URL"
    return resolve_ref(source, library_dir)


def _source_errors(entries, where: str, library_dir: Path) -> list[str]:
    out = []
    for n, entry in enumerate(entries or []):
        if not isinstance(entry, dict):
            continue
        for source in entry.get("sources") or []:
            problem = source_problem(source, library_dir)
            if problem:
                out.append(f"{where}[{n}]: source {source!r}: {problem}")
    return out


def body_problems(body: str, frontmatter: dict, unit_heading: str | None, *, first_line: int = 1) -> list[str]:
    """Problems in a document body, given its frontmatter and the corpus's unit_heading.

    ``first_line`` is the line of the file the body starts on, so that the line numbers in the
    messages are the file's. A unit_heading that is not a valid regular expression is the
    corpus's problem and is reported there; here it only means the ### headings cannot be
    checked.
    """
    out: list[str] = []
    headings = [replace(h, line=h.line + first_line - 1) for h in parse_headings(body)]

    titles = [h for h in headings if h.level == 1]
    if len(titles) != 1:
        out.append(f"expected exactly one '# ' title, found {len(titles)}")
    elif headings[0].level != 1:
        out.append("the '# ' title must be the first heading")
    elif titles[0].text != frontmatter.get("title"):
        out.append(f"title heading {titles[0].text!r} differs from frontmatter title {frontmatter.get('title')!r}")

    unit_re = None
    if unit_heading:
        try:
            unit_re = re.compile(unit_heading)
        except re.error:
            pass  # reported once for the corpus, not again for each of its documents

    seen: dict[str, int] = {}
    last_minor: str | None = None
    divisions = units = 0
    for h in headings:
        if h.level in (2, 3):
            last_minor = None
            divisions += h.level == 2
            units += h.level == 3
            if not h.anchor:
                out.append(f"line {h.line}: heading {h.text!r} has no anchor")
            elif h.anchor in seen:
                out.append(f"line {h.line}: anchor {h.anchor!r} repeats the heading on line {seen[h.anchor]}")
            else:
                seen[h.anchor] = h.line
            if h.level == 3:
                if not unit_heading:
                    out.append(f"line {h.line}: the document has ### headings but the corpus has no unit_heading")
                    unit_heading = "(reported)"  # say it once
                elif unit_re is not None and not unit_re.fullmatch(h.text):
                    out.append(f"line {h.line}: heading {h.text!r} does not match unit_heading")
        elif h.level == 4:
            if h.text not in MINOR_HEADINGS:
                out.append(
                    f"line {h.line}: '#### {h.text}' is not allowed; the only #### headings are "
                    f"'{NOTES_HEADING}' and '{TEXT_HEADING}'"
                )
            elif h.text == TEXT_HEADING and last_minor != NOTES_HEADING:
                out.append(f"line {h.line}: '#### {TEXT_HEADING}' must follow a notes heading in the same unit")
            last_minor = h.text
        elif h.level > 4:
            out.append(f"line {h.line}: heading level {h.level} is not used in library documents")

    if frontmatter.get("divisions") != divisions:
        out.append(f"divisions is {frontmatter.get('divisions')!r} but the document has {divisions} ## headings")
    if frontmatter.get("units") != units:
        out.append(f"units is {frontmatter.get('units')!r} but the document has {units} ### headings")

    if "\r" in body:
        out.append("carriage returns in the text; documents end their lines with a line feed only")
    for n, line in enumerate(body_lines(body.replace("\r", "")), first_line):
        m = _TAG.search(line)
        if m:
            out.append(f"line {n}: leftover HTML tag {m.group(0)!r}")
        for m in _ENTITY.finditer(line):
            name = m.group(1)
            if name.startswith("#") or name + ";" in html.entities.html5:
                out.append(f"line {n}: leftover HTML entity {m.group(0)!r}")
        for ch in set(line):
            if ch in _BAD_CHARS:
                out.append(f"line {n}: {_BAD_CHARS[ch]} (U+{ord(ch):04X})")
            elif unicodedata.category(ch) in ("Cc", "Co"):
                out.append(f"line {n}: control or private-use character U+{ord(ch):04X}")
    return out


def _license_errors(meta: dict, has_documents: bool) -> list[str]:
    lic = meta.get("license")
    if not isinstance(lic, dict):
        return []
    status, basis = lic.get("status"), lic.get("basis")
    out = []
    if status in HOLDS_TEXT and basis in ("none", "unknown"):
        out.append(f"license status {status!r} needs a basis that says why the text may be held, not {basis!r}")
    if status == "restricted-pointer-only":
        if has_documents:
            out.append("a restricted-pointer-only corpus must not hold documents")
        if meta.get("status") != "stub":
            out.append("a restricted-pointer-only corpus is always status 'stub'")
    if status == "unknown" and has_documents and lic.get("needs_review") is not True:
        out.append("documents under license status 'unknown' need license.needs_review: true")
    return out


def validate(library_dir: Path = LIBRARY_DIR, repo_root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []
    if not library_dir.is_dir():
        return [f"{library_dir}: library directory missing"]

    jv = _validator("jurisdiction.schema.json")
    cv = _validator("corpus.schema.json")
    dv = _validator("document.schema.json")
    tv = _validator("court.schema.json")

    tree = load_tree(library_dir)
    courts = all_courts(tree)
    corpus_ids = {c.id for j in tree.values() for c in j.all_corpora() if (c.path / CORPUS_FILE).is_file()}
    chains = {jid: [e["id"] for e in applicable(jid, tree)] for jid in tree}
    pullers_claimed: set[str] = set()

    if ROOT_ID not in tree:
        errors.append(f"library/{ROOT_ID}: root international jurisdiction missing")
    for item in sorted(library_dir.iterdir()):
        if item.is_file() and item.name != "README.md":
            errors.append(f"library/{item.name}: stray file (library/ holds jurisdiction directories and README.md)")
        elif item.is_dir() and item.name in RESERVED_NAMES:
            errors.append(f"library/{item.name}: '{item.name}' is a reserved name and cannot be a jurisdiction")

    def check_corpus(corpus, jid: str) -> None:
        cid = corpus.id
        cwhere = f"library/{cid}/{CORPUS_FILE}"
        meta = corpus.meta
        if not SEGMENT.match(corpus.path.name):
            errors.append(f"library/{cid}: directory name must be lowercase a-z, 0-9 and hyphens")
        if not (corpus.path / CORPUS_FILE).is_file():
            errors.append(f"{cwhere}: missing")
            return
        errors.extend(_schema_errors(cv, meta, cwhere))
        if meta.get("id") != cid:
            errors.append(f"{cwhere}: id {meta.get('id')!r} does not match path {cid!r}")
        if meta.get("jurisdiction") != jid:
            errors.append(f"{cwhere}: jurisdiction {meta.get('jurisdiction')!r} should be {jid!r}")
        if meta.get("court") != corpus.court:
            errors.append(f"{cwhere}: court {meta.get('court')!r} should be {corpus.court!r}")

        for item in sorted(corpus.path.rglob("*")):
            rel = item.relative_to(corpus.path).as_posix()
            if item.is_file() and rel != CORPUS_FILE and (item.suffix != ".md" or item.name == "README.md"):
                errors.append(f"library/{cid}/{rel}: stray file (a corpus holds {CORPUS_FILE} and its documents)")

        listed = list(meta.get("documents") or [])
        on_disk = set(corpus.documents)
        if len(set(listed)) != len(listed):
            errors.append(f"{cwhere}: duplicate entries in documents")
        for doc in sorted(set(listed) - on_disk):
            errors.append(f"{cwhere}: listed document {doc!r} not found")
        for doc in sorted(on_disk - set(listed)):
            errors.append(f"library/{cid}/{doc}: not listed in {CORPUS_FILE}")
        status = meta.get("status")
        if status in ("complete", "partial") and not on_disk:
            errors.append(f"{cwhere}: status {status!r} but no documents")
        if status == "stub" and on_disk:
            errors.append(f"{cwhere}: status 'stub' but the corpus holds documents")
        errors.extend(f"{cwhere}: {e}" for e in _license_errors(meta, bool(on_disk)))

        puller = meta.get("puller")
        if puller:
            expected = puller_path(cid)
            pullers_claimed.add(puller)
            if puller != expected:
                errors.append(f"{cwhere}: puller {puller!r} should be {expected!r}")
            elif not (repo_root / puller).is_file():
                errors.append(f"{cwhere}: puller {puller!r} does not exist")
        if on_disk:
            for key in ("puller", "retrieved", "text_status"):
                if not meta.get(key):
                    errors.append(f"{cwhere}: a corpus that holds documents needs {key}")

        unit_heading = meta.get("unit_heading")
        if unit_heading:
            try:
                re.compile(unit_heading)
            except re.error as exc:
                errors.append(f"{cwhere}: unit_heading is not a valid regular expression: {exc}")

        for doc, fm in sorted(corpus.documents.items()):
            dwhere = f"library/{cid}/{doc}"
            if fm is None:
                errors.append(f"{dwhere}: missing or unparseable YAML frontmatter")
                continue
            errors.extend(_schema_errors(dv, fm, dwhere))
            expected_id = f"{cid}/{doc[:-3]}"
            if fm.get("id") != expected_id:
                errors.append(f"{dwhere}: id {fm.get('id')!r} should be {expected_id!r}")
            if fm.get("corpus") != cid:
                errors.append(f"{dwhere}: corpus {fm.get('corpus')!r} should be {cid!r}")
            if fm.get("jurisdiction") != jid:
                errors.append(f"{dwhere}: jurisdiction {fm.get('jurisdiction')!r} should be {jid!r}")
            if fm.get("court") != corpus.court:
                errors.append(f"{dwhere}: court {fm.get('court')!r} should be {corpus.court!r}")
            if fm.get("type") != meta.get("type"):
                errors.append(f"{dwhere}: type {fm.get('type')!r} should be the corpus type {meta.get('type')!r}")
            if fm.get("verbatim") is not True:
                errors.append(f"{dwhere}: verbatim must be true; the library holds no paraphrased text")
            path = corpus.path / doc
            size = path.stat().st_size
            if size > MAX_DOCUMENT_BYTES:
                errors.append(f"{dwhere}: {size:,} bytes is over the {MAX_DOCUMENT_BYTES:,} byte cap; split the document")
            text = path.read_text(encoding="utf-8")
            _, body = split_frontmatter(text)
            first_line = text[: len(text) - len(body)].count("\n") + 1
            errors.extend(f"{dwhere}: {e}" for e in body_problems(body, fm, unit_heading, first_line=first_line))

    for jid, j in tree.items():
        where = f"library/{jid}/{JURISDICTION_FILE}"
        meta = j.meta
        if not SEGMENT.match(j.path.name):
            errors.append(f"library/{jid}: directory name must be lowercase a-z, 0-9 and hyphens")
        for item in sorted(j.path.iterdir()):
            if item.is_file() and item.name != JURISDICTION_FILE:
                errors.append(f"library/{jid}/{item.name}: stray file in a jurisdiction directory")
        for reserved in sorted(RESERVED_NAMES):
            rdir = j.path / reserved
            if rdir.is_dir():
                for item in sorted(rdir.iterdir()):
                    if item.is_file():
                        errors.append(f"library/{jid}/{reserved}/{item.name}: stray file ({reserved}/ holds only directories)")

        if not (j.path / JURISDICTION_FILE).is_file():
            errors.append(f"{where}: missing")
        else:
            errors.extend(_schema_errors(jv, meta, where))
            if meta.get("id") != jid:
                errors.append(f"{where}: id {meta.get('id')!r} does not match path {jid!r}")
            depth = jid.count("/")
            expected_parent = None if jid == ROOT_ID else ROOT_ID if depth == 0 else jid.rsplit("/", 1)[0]
            if meta.get("parent") != expected_parent:
                errors.append(f"{where}: parent {meta.get('parent')!r} should be {expected_parent!r}")
            level = meta.get("level")
            if jid == ROOT_ID:
                if level != "international":
                    errors.append(f"{where}: level must be 'international' for {ROOT_ID}")
            elif depth == 0:
                if level != "country":
                    errors.append(f"{where}: a top-level directory is a country (level 'country'), got {level!r}")
            elif jid.rsplit("/", 1)[0] == ROOT_ID:
                if level != "supranational":
                    errors.append(f"{where}: a child of {ROOT_ID} is a supranational body (level 'supranational'), got {level!r}")
            elif level in ("international", "supranational", "country"):
                errors.append(f"{where}: level {level!r} cannot be used at this depth")

            above = set(ancestors(jid, tree))
            for w in meta.get("within") or []:
                if w not in tree:
                    errors.append(f"{where}: within {w!r} is not a jurisdiction in the library")
                elif w == jid or w in above:
                    errors.append(f"{where}: within {w!r} is this jurisdiction or one of its ancestors; list only others")
                elif jid in ancestors(w, tree) or jid in (tree[w].meta.get("within") or []):
                    errors.append(f"{where}: within {w!r} lies inside this jurisdiction")
            for m in meta.get("member_of") or []:
                if m not in tree:
                    errors.append(f"{where}: member_of {m!r} is not a jurisdiction in the library")
                elif m == jid or m in above:
                    errors.append(f"{where}: member_of {m!r} is this jurisdiction or one of its ancestors")
                elif tree[m].meta.get("level") != "supranational":
                    errors.append(f"{where}: member_of {m!r} is not a supranational body")
            planned_seen: set[str] = set()
            for planned in meta.get("children_planned") or []:
                pid = planned.get("id") if isinstance(planned, dict) else None
                if not isinstance(pid, str):
                    continue
                # Children of int are the countries (top-level directories) and the bodies under int/.
                if jid == ROOT_ID and "/" not in pid:
                    tail = "" if pid == ROOT_ID else pid
                else:
                    tail = pid[len(jid) + 1 :] if pid.startswith(jid + "/") else ""
                if not tail or "/" in tail:
                    errors.append(f"{where}: children_planned {pid!r} is not a direct child of {jid!r}")
                elif tail in RESERVED_NAMES:
                    errors.append(f"{where}: children_planned {pid!r} uses a reserved name")
                elif pid in tree:
                    errors.append(f"{where}: children_planned {pid!r} already exists; remove it from the list")
                if pid in planned_seen:
                    errors.append(f"{where}: children_planned lists {pid!r} twice")
                planned_seen.add(pid)
            errors.extend(_source_errors(meta.get("notes"), f"{where}: notes", library_dir))

        for corpus in j.corpora:
            check_corpus(corpus, jid)

        courts_dir = j.path / COURTS_DIR
        for court in j.courts:
            cid = court.id
            cwhere = f"library/{cid}/{COURT_FILE}"
            cmeta = court.meta
            if not SEGMENT.match(court.path.name):
                errors.append(f"library/{cid}: directory name must be lowercase a-z, 0-9 and hyphens")
            for item in sorted(court.path.iterdir()):
                if item.is_file() and item.name != COURT_FILE:
                    errors.append(f"library/{cid}/{item.name}: stray file in a court directory")
                elif item.is_dir() and item.name != CORPORA_DIR:
                    errors.append(f"library/{cid}/{item.name}: a court directory holds only {COURT_FILE} and {CORPORA_DIR}/")
            own = court.path / CORPORA_DIR
            if own.is_dir():
                for item in sorted(own.iterdir()):
                    if item.is_file():
                        errors.append(f"library/{cid}/{CORPORA_DIR}/{item.name}: stray file ({CORPORA_DIR}/ holds only directories)")
            for corpus in court.corpora:
                check_corpus(corpus, jid)

            if not (court.path / COURT_FILE).is_file():
                errors.append(f"{cwhere}: missing")
                continue
            errors.extend(_schema_errors(tv, cmeta, cwhere))
            if cmeta.get("id") != cid:
                errors.append(f"{cwhere}: id {cmeta.get('id')!r} does not match path {cid!r}")
            if cmeta.get("jurisdiction") != jid:
                errors.append(f"{cwhere}: jurisdiction {cmeta.get('jurisdiction')!r} should be {jid!r}")

            system = cmeta.get("system")
            if system not in tree:
                errors.append(f"{cwhere}: system {system!r} is not a jurisdiction in the library")
            elif system not in chains[jid]:
                errors.append(f"{cwhere}: system {system!r} is not {jid!r} or a jurisdiction whose law applies there")

            def check_territory(entries, label: str) -> None:
                for t in entries or []:
                    if t not in tree:
                        errors.append(f"{cwhere}: {label} {t!r} is not a jurisdiction in the library")
                    elif system in tree and system not in chains[t]:
                        errors.append(f"{cwhere}: {label} {t!r} lies outside the court's system {system!r}")

            check_territory(cmeta.get("territory"), "territory")
            names_seen: set[str] = set()
            divisions = [d for d in cmeta.get("divisions") or [] if isinstance(d, dict)]
            for d in divisions:
                name = d.get("name")
                if name in names_seen:
                    errors.append(f"{cwhere}: division {name!r} is listed twice")
                names_seen.add(name)
                check_territory(d.get("territory"), f"division {name!r} territory")
            if cmeta.get("territory_complete") is False and not (
                cmeta.get("territory_note") or any(d.get("territory_note") for d in divisions)
            ):
                errors.append(f"{cwhere}: territory_complete is false, so territory_note must name the places not held")

            for n, a in enumerate(cmeta.get("appeals_to") or []):
                target = a.get("court") if isinstance(a, dict) else None
                if target == cid:
                    errors.append(f"{cwhere}: appeals_to[{n}] is the court itself")
                elif target not in courts:
                    errors.append(f"{cwhere}: appeals_to[{n}] court {target!r} is not a court in the library")
            rule_refs = []
            for n, r in enumerate(cmeta.get("rules") or []):
                ref = r.get("ref") if isinstance(r, dict) else None
                rule_refs.append(ref)
                if ref not in corpus_ids:
                    errors.append(f"{cwhere}: rules[{n}] ref {ref!r} is not a corpus in the library")
            if len(set(rule_refs)) != len(rule_refs):
                errors.append(f"{cwhere}: rules lists a corpus twice")
            for corpus in court.corpora:
                if corpus.meta.get("type") == "court-rule" and corpus.id not in rule_refs:
                    errors.append(f"{cwhere}: the court's own rule corpus {corpus.id!r} is not listed in rules")

            covered = {s for a in cmeta.get("authority") or [] if isinstance(a, dict) for s in a.get("supports") or []}
            needed = list(AUTHORITY_ALWAYS) + [k for k in AUTHORITY_WHEN_PRESENT if cmeta.get(k)]
            for key in needed:
                if key not in covered:
                    errors.append(f"{cwhere}: no authority entry supports {key!r}")
            errors.extend(_source_errors(cmeta.get("authority"), f"{cwhere}: authority", library_dir))
            errors.extend(_source_errors(cmeta.get("notes"), f"{cwhere}: notes", library_dir))

        if courts_dir.is_dir() and not j.courts:
            errors.append(f"library/{jid}/{COURTS_DIR}: empty directory")

    pullers_dir = repo_root / "pullers"
    if pullers_dir.is_dir():
        for script in sorted(pullers_dir.rglob("*.py")):
            rel = script.relative_to(repo_root).as_posix()
            if script.name != "__init__.py" and rel not in pullers_claimed:
                errors.append(f"{rel}: no corpus names this puller (see the naming rule in docs/conventions.md)")

    return errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("library_dir", nargs="?", type=Path, default=LIBRARY_DIR, help="default: library/ in this repository")
    library_dir = ap.parse_args(argv).library_dir.resolve()
    # Pullers sit beside the library they fill, so another library is checked against its own.
    errors = validate(library_dir, repo_root=library_dir.parent)
    tree = load_tree(library_dir) if library_dir.is_dir() else {}
    corpora = [c for j in tree.values() for c in j.all_corpora()]
    counts = (
        f"{len(tree)} jurisdiction(s), {len(all_courts(tree))} court(s), {len(corpora)} corpora, "
        f"{sum(len(c.documents) for c in corpora)} document(s)"
    )
    if errors:
        for e in errors:
            print(f"ERROR {e}")
        print(f"\n{len(errors)} error(s) in {counts}.")
        return 1
    print(f"OK: {counts} valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
