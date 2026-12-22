#!/usr/bin/env python3
"""Check one unit of growth before it is reported, reviewed or landed.

A unit is one jurisdiction, one court or one corpus, with the index change that goes with it.
The unit checked is the difference between the working tree and --base. The default base is
HEAD, which is the work not yet committed.

Checks:
  scope        every changed file is one a unit may change: library/, pullers/, index/ and the
               generated tables in README.md. Tools, tests, schemas, docs, skills, CI and the
               version manifests are changed by whoever lands the unit, never inside one.
  one unit     at most one of: a new jurisdiction, a new court, a corpus whose text changed
  no TODO      no changed record or puller still says TODO
  sources      every web address a changed record newly gives answers when it is read, and
               every statement the change adds or rewrites (an entry of notes or authority in
               a jurisdiction or court record) has, for each source it cites, a quote in the
               evidence file that stands in that source word for word. A date the change
               writes in "verified" is a recent one. Needs --evidence when there are
               statements.
  from source  every changed document belongs to a corpus with a puller, and that puller, run
               again in a scratch copy, writes the same files (the retrieval date aside). Text
               that was typed, pasted or edited by hand fails here. The pages in the cache
               were fetched on the day the corpus says it was retrieved.
  cut short    the puller, fed its source pages cut short, refuses or writes nothing different.
               It never writes part of a text. Needs LAWLIBRARY_HTTP_CACHE.
  steady       the puller, fed a second copy of its first source pages, fetched now, writes
               the same files. A page that carries a value its server writes anew on each
               request fails here, because source_sha256 would change on every run. The check
               says how to see the value and where the puller declares it. The second copies
               are kept in second-look/ inside the cache. Needs LAWLIBRARY_HTTP_CACHE.
  validate     python3 tools/validate.py
  index        python3 tools/build_index.py --check
  tests        python3 -m pytest -q

The evidence file is a YAML list kept outside the repository. An entry is one of two things:

  - source: the source as the record cites it, an address or a library reference
    quote: one unbroken passage copied from it, 30 characters or more
  - source: an address this client is not given (robots.txt, a 401, 403 or 429, a redirect)
    linked_from: an official page that can be read and that links to it

Copy a quote from what tools/probe.py prints for a page with its --text option, or from what
tools/lookup.py prints for a library reference. The check prints each statement with its
quotes, so that a reviewer reads them side by side.

With LAWLIBRARY_HTTP_CACHE set to the cache the unit was made with, the checks read pages from
it and fetch nothing that is already there. Start that cache as a new, empty directory: a
cache that holds pages from another day than the corpus's "retrieved" date fails. Without the
variable every page is fetched again.

The last line is UNIT OK, UNIT NOT OK or UNIT NOT PROVEN, and the exit status is 0 only for
UNIT OK.

Usage:
  python3 tools/check_unit.py                    # the uncommitted work against HEAD
  python3 tools/check_unit.py --base 10aaca2     # everything since that commit
  python3 tools/check_unit.py --evidence /somewhere/outside/evidence.yaml
  python3 tools/check_unit.py --no-pull          # skip the three checks that run the puller
"""

from __future__ import annotations

import argparse
import contextlib
import difflib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import yaml  # noqa: E402

from build_index import README, TABLES_END, TABLES_START  # noqa: E402
from lib import pull  # noqa: E402
from lib.library import (  # noqa: E402
    CORPORA_DIR,
    CORPUS_FILE,
    COURT_FILE,
    JURISDICTION_FILE,
    REPO_ROOT,
    load_yaml,
    parse_yaml,
    read_document,
    resolve_ref,
    section_lines,
)

UNIT_DIRS = ("library/", "pullers/", "index/")
CUTS = (0.1, 0.35, 0.6, 0.85)
QUOTE_MIN = 30  # characters, spaces aside, that a quote needs: enough to stand in one place only
VERIFIED_DAYS = 14  # how old a "verified" date written by the change may be
_ADDRESS = re.compile(r"https?://\S+")
_DATED = re.compile(r"(?m)^(retrieved: |- Retrieved: ).*$")
_IGNORE = shutil.ignore_patterns("__pycache__", ".pytest_cache")


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout


def changed_paths(base: str, root: Path = REPO_ROOT) -> dict[str, str]:
    """Paths that differ between ``base`` and the working tree: ``{path: "A" | "M" | "D"}``."""
    out: dict[str, str] = {}
    for line in _git(root, "diff", "--name-status", "--no-renames", base, "--").splitlines():
        status, _, path = line.partition("\t")
        out[path] = status[:1]
    for path in _git(root, "ls-files", "--others", "--exclude-standard").splitlines():
        out[path] = "A"
    return dict(sorted(out.items()))


def without_tables(text: str) -> str:
    """README.md without the tables that tools/build_index.py writes."""
    a, b = text.find(TABLES_START), text.find(TABLES_END)
    return text if a < 0 or b < a else text[:a] + text[b:]


def is_document(path: str) -> bool:
    """A law text file: Markdown inside a corpus directory, other than a README."""
    parts = path.split("/")
    return parts[0] == "library" and CORPORA_DIR in parts[:-2] and path.endswith(".md") and parts[-1] != "README.md"


def corpus_of(path: str) -> str:
    """The corpus directory (relative to the repository) that holds a document."""
    parts = path.split("/")
    return "/".join(parts[: parts.index(CORPORA_DIR) + 2])


def scope_problems(changed: dict[str, str], base: str, root: Path = REPO_ROOT) -> list[str]:
    out = []
    for path in changed:
        if path == README:
            before = _git(root, "show", f"{base}:{README}")
            if without_tables(before) != without_tables((root / README).read_text(encoding="utf-8")):
                out.append(f"{README}: changed outside the coverage tables that tools/build_index.py writes")
        elif path == "library/README.md":
            out.append(f"{path}: the reader's guide is not part of a unit")
        elif "/.claude-plugin/" in f"/{path}":
            out.append(f"{path}: the version is bumped by whoever lands the unit, never inside one")
        elif not path.startswith(UNIT_DIRS):
            out.append(f"{path}: a unit does not change this file. Leave it as it was and put what you need in your report")
    return out


def units(changed: dict[str, str]) -> list[str]:
    """What the change adds or rewrites, one line per unit of growth."""
    out = []
    texts = sorted({corpus_of(p) for p in changed if is_document(p)})
    for path, status in changed.items():
        name = path.rsplit("/", 1)[-1]
        if status == "A" and name == JURISDICTION_FILE:
            out.append("new jurisdiction " + path[len("library/") : -len(name) - 1])
        elif status == "A" and name == COURT_FILE:
            out.append("new court " + path[len("library/") : -len(name) - 1])
    return out + ["text of corpus " + c[len("library/") :] for c in texts]


def todo_problems(changed: dict[str, str], root: Path = REPO_ROOT) -> list[str]:
    out = []
    for path, status in changed.items():
        if status != "D" and path.startswith(("library/", "pullers/")) and path.endswith((".yaml", ".py")):
            if "TODO" in (root / path).read_text(encoding="utf-8"):
                out.append(f"{path}: still says TODO")
    return out


# --------------------------------------------------------------------------------------
# Sources: addresses that answer, and statements that stand on a quote
# --------------------------------------------------------------------------------------


def _squash(text) -> str:
    return " ".join(str(text).split())


def _clip(text: str, limit: int = 300) -> str:
    text = _squash(text)
    return text if len(text) <= limit else text[:limit] + "..."


def _records(changed: dict[str, str], base: str, root: Path):
    """(path, the record now, the record at ``base``) for each record the change adds or edits."""
    for path, status in changed.items():
        if status != "D" and path.startswith("library/") and path.rsplit("/", 1)[-1] in (JURISDICTION_FILE, COURT_FILE, CORPUS_FILE):
            before = parse_yaml(_git(root, "show", f"{base}:{path}")) if status == "M" else {}
            yield path, load_yaml(root / path), before


def new_statements(changed: dict[str, str], base: str, root: Path = REPO_ROOT) -> list[dict]:
    """The entries of ``notes`` and ``authority`` that the change adds or rewrites. Each is a
    statement of law in the library's own words, and each has to stand on its sources."""
    out = []
    for path, now, before in _records(changed, base, root):
        if path.endswith(CORPUS_FILE):
            continue
        for key in ("notes", "authority"):
            old = before.get(key) or []
            for n, entry in enumerate(now.get(key) or []):
                if isinstance(entry, dict) and entry not in old:
                    label = entry.get("topic") or ", ".join(entry.get("supports") or [])
                    out.append(
                        {
                            "where": f"{path} {key}[{n}]" + (f" ({label})" if label else ""),
                            "text": str(entry.get("text") or entry.get("note") or ""),
                            "sources": [str(source) for source in entry.get("sources") or []],
                            "verified": entry.get("verified"),
                        }
                    )
        if now.get("verified") and now.get("verified") != before.get("verified"):
            out.append({"where": path, "text": "", "sources": [], "verified": now["verified"]})
    return out


def _addresses(value) -> set[str]:
    """Every value in a record that is a web address and nothing else."""
    if isinstance(value, str):
        return {value} if _ADDRESS.fullmatch(value) else set()
    if isinstance(value, dict):
        value = list(value.values())
    return set().union(*(_addresses(item) for item in value)) if isinstance(value, list) else set()


def new_addresses(changed: dict[str, str], base: str, root: Path = REPO_ROOT) -> dict[str, str]:
    """Web addresses a changed record gives that it did not give before: ``{address: record}``."""
    out: dict[str, str] = {}
    for path, now, before in _records(changed, base, root):
        for address in sorted(_addresses(now) - _addresses(before)):
            out.setdefault(address, path)
    return out


def load_evidence(path: Path) -> tuple[list[dict], list[str]]:
    """The entries of an evidence file, and what is wrong with its form."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        return [], [f"the evidence file {path} could not be read: {_clip(str(exc), 200)}"]
    if not isinstance(data, list):
        return [], [f"the evidence file {path} is not a YAML list of entries"]
    entries, problems = [], []
    for n, item in enumerate(data, 1):
        good = isinstance(item, dict) and isinstance(item.get("source"), str)
        if good and isinstance(item.get("quote"), str) and "linked_from" not in item:
            entries.append({"n": n, "source": item["source"].strip(), "quote": item["quote"]})
        elif good and isinstance(item.get("linked_from"), str) and "quote" not in item:
            entries.append({"n": n, "source": item["source"].strip(), "linked_from": item["linked_from"].strip()})
        else:
            problems.append(f"evidence entry {n}: give `source` and one of `quote` and `linked_from`, each as text")
    return entries, problems


@contextlib.contextmanager
def _pages():
    """Read each address once: from LAWLIBRARY_HTTP_CACHE when it is set, and otherwise from
    the publisher, kept only while the check runs."""
    if os.environ.get("LAWLIBRARY_HTTP_CACHE"):
        yield
        return
    with tempfile.TemporaryDirectory(prefix="lawlibrary-sources-") as tmp:
        os.environ["LAWLIBRARY_HTTP_CACHE"] = tmp
        try:
            yield
        finally:
            del os.environ["LAWLIBRARY_HTTP_CACHE"]


# How ``read_address`` hands on a PDF: its text after the first mark, or why it could not be
# read after the second. A page of HTML is handed on as it is.
_PDF = "\x00pdf\x00"
_PDF_UNREAD = "\x00pdf unread\x00"


def _page_text(source) -> str:
    if source.data is None:
        return source.text
    try:
        read = pull.read_pdf(source)
    except pull.LayoutError as exc:
        return _PDF_UNREAD + str(exc)
    if read.disagreements:
        return _PDF_UNREAD + "two libraries read the file differently. " + read.disagreements[0]
    return _PDF + read.text


def stands_in(text: str, quote: str) -> str:
    """``yes`` when the quote stands in the text, ``struck`` when it stands only in text that
    is struck through (written ``~~like this~~``), and ``no`` when it is not there."""
    if "~~" in quote:
        return "struck"
    found = "no"
    at = text.find(quote)
    while at != -1:
        if text.count("~~", 0, at) % 2 == 0 and "~~" not in text[at : at + len(quote)]:
            return "yes"
        found = "struck"
        at = text.find(quote, at + 1)
    return found


def read_address(address: str, seen: dict[str, tuple[str, str]]) -> tuple[str, str]:
    """How an address answers this client, through the rail:

    ``("open", the page)``; ``("refused", why)`` when robots.txt keeps the rail from reading it;
    ``("blocked", why)`` when the site turns this client away or sends it elsewhere (401, 403,
    429, a redirect); ``("dead", why)`` for anything else.
    """
    if address not in seen:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                why = pull.refusal(address)
                seen[address] = ("refused", why) if why else ("open", _page_text(pull.fetch_source(address, quiet=True)))
        except pull.LayoutError as exc:
            seen[address] = ("blocked", str(exc))
        except pull.FetchError as exc:
            seen[address] = ("blocked" if exc.status in (401, 403, 429) else "dead", str(exc))
    return seen[address]


def source_text(source: str, root: Path, seen: dict) -> tuple[str | None, str]:
    """The text a quote has to stand in, or None and why there is none to compare with."""
    if _ADDRESS.fullmatch(source):
        kind, body = read_address(source, seen)
        if kind != "open":
            return None, body
        if body.startswith(_PDF_UNREAD):
            return None, "pdf: " + body[len(_PDF_UNREAD) :]
        if body.startswith(_PDF):
            return body[len(_PDF) :], ""
        return pull.plain_text(body), ""
    problem = resolve_ref(source, root / "library")
    if problem:
        return None, problem
    target, _, frag = source.partition("#")
    document = (root / "library" / target).with_name(Path(target).name + ".md")
    if not document.is_file():
        return None, "it names no document. Cite the provision, down to its heading"
    _, body = read_document(document)
    return ("\n".join(section_lines(body, frag) or []) if frag else body), ""


def links_to(page: str, address: str, target: str) -> bool:
    """True when the page at ``address`` holds a link to ``target``."""
    return any(pull.same_page(href, target) for href, _ in pull.page_links(page, address))


def sources_check(changed: dict[str, str], base: str, root: Path, evidence: Path | None, today: date | None = None) -> tuple[list[str], list[str], list[str], str]:
    """Compare what the change says with its sources.

    Returns the problems, what could not be proven, the lines that show each statement beside
    its quotes, and a one-line summary.
    """
    today = today or date.today()
    statements = new_statements(changed, base, root)
    addresses = new_addresses(changed, base, root)
    entries, problems = load_evidence(evidence) if evidence else ([], [])
    unproven: list[str] = []
    detail: list[str] = []
    seen: dict[str, tuple[str, str]] = {}
    stands: dict[str, list[str]] = {}  # source -> the quotes that stand in it
    linked: dict[str, str] = {}  # an address the rail does not read -> the official page that links to it
    pdfs: dict[str, str] = {}  # a PDF the check could not read -> why

    with _pages():
        for entry in entries:
            source, name = entry["source"], f"evidence entry {entry['n']}"
            if "linked_from" in entry:
                kind, page = read_address(entry["linked_from"], seen)
                if kind == "open" and page.startswith((_PDF, _PDF_UNREAD)):
                    problems.append(f"{name}: {entry['linked_from']} is a PDF. A link is shown by a page that holds it")
                elif kind != "open":
                    problems.append(f"{name}: {entry['linked_from']} could not be read, so it shows nothing: {_clip(page, 160)}")
                elif not links_to(page, entry["linked_from"], source):
                    problems.append(f"{name}: {entry['linked_from']} holds no link to {source}")
                else:
                    linked[source] = entry["linked_from"]
                continue
            quote = _squash(entry["quote"])
            text, why = source_text(source, root, seen)
            if why.startswith("pdf: "):
                pdfs[source] = why[5:]
            elif text is None:
                problems.append(f"{name}: {source} could not be read: {_clip(why, 200)}")
            elif len(quote.replace(" ", "")) < QUOTE_MIN:
                problems.append(f"{name}: the quote is too short to prove anything. Copy {QUOTE_MIN} characters or more")
            elif stands_in(_squash(text), quote) == "struck":
                problems.append(
                    f"{name}: the quote stands in text that {source} strikes through (~~like this~~). Struck text is "
                    f"text taken out, and a statement cannot rest on it: | {_clip(quote, 160)}"
                )
            elif stands_in(_squash(text), quote) == "no":
                problems.append(
                    f"{name}: the quote is not in {source} word for word. Copy one unbroken passage, "
                    f"and give two passages as two entries: | {_clip(quote, 160)}"
                )
            else:
                stands.setdefault(source, []).append(quote)

        for statement in statements:
            where = statement["where"]
            if statement["sources"]:
                detail += [where, f"  says | {_clip(statement['text'], 500)}"]
            for source in statement["sources"]:
                if _ADDRESS.fullmatch(source) and read_address(source, seen)[0] in ("refused", "blocked"):
                    problems.append(f"{where}: {source} is a page this client is not given, so a statement cannot rest on it")
                elif source in stands:
                    detail += [f"  from {source}"] + [f"       | {_clip(quote, 500)}" for quote in stands[source]]
                elif source in pdfs:
                    unproven.append(
                        f"{where}: {source} is a PDF the check could not read ({_clip(pdfs[source], 160)}). "
                        "A reviewer compares the quote by eye"
                    )
                elif evidence:
                    problems.append(f"{where}: no quote in the evidence file stands in {source}")
            stamp = str(statement["verified"] or "")
            if stamp:
                try:
                    age = (today - date.fromisoformat(stamp)).days
                except ValueError:
                    age = None
                if age is None or not 0 <= age <= VERIFIED_DAYS:
                    problems.append(f"{where}: verified says {stamp}, and today is {today.isoformat()}. It is the day the sources were read")

        for address, where in addresses.items():
            kind, why = read_address(address, seen)
            if kind == "dead":
                problems.append(f"{where}: {address} does not answer: {_clip(why, 200)}")
            elif kind != "open" and address not in linked:
                problems.append(
                    f"{where}: this client is not given {address} ({_clip(why, 160)}). If the page moved, record where it is now. "
                    "If the site keeps automated readers out, record the address only when an official page that can be read "
                    "links to it, and name that page in the evidence file with `linked_from`"
                )
            elif kind != "open":
                detail += [address, f"  not read by this client; {linked[address]} links to it"]

    cited = [s for s in statements if s["sources"]]
    if cited and not evidence:
        unproven.append(f"{len(cited)} new statements were not compared with their sources. Write the evidence file and pass --evidence")
    summary = f"{len(addresses)} new addresses answer, {len(cited)} new statements stand on {sum(map(len, stands.values()))} quotes"
    return problems, unproven, detail, summary


def pulled_corpora(changed: dict[str, str], root: Path = REPO_ROOT) -> tuple[dict[str, str], list[str]]:
    """Corpora whose text or puller changed, as ``{corpus directory: puller path}``, and the
    problems that keep one from being checked against its source."""
    named = {}  # puller path -> corpus directory, for every corpus that names a puller
    for record in sorted((root / "library").rglob(CORPUS_FILE)):
        puller = load_yaml(record).get("puller")
        if puller:
            named[puller] = record.parent.relative_to(root).as_posix()
    targets: dict[str, str] = {}
    problems = []
    for corpus in sorted({corpus_of(p) for p in changed if is_document(p)}):
        record = root / corpus / CORPUS_FILE
        puller = load_yaml(record).get("puller") if record.is_file() else None
        if not record.is_file():
            if (root / corpus).exists():
                problems.append(f"{corpus}: documents changed but there is no {CORPUS_FILE}")
        elif not puller or not (root / puller).is_file():
            problems.append(f"{corpus}: documents changed but the corpus names no puller that exists. Text enters the library only through a puller")
        else:
            targets[corpus] = puller
    for path, status in changed.items():
        if path.startswith("pullers/") and path.endswith(".py") and status != "D":
            if path in named:
                targets[named[path]] = path
            else:
                problems.append(f"{path}: no corpus names this puller. A puller stays only once it has produced its corpus")
    return targets, problems


def _undated(path: Path) -> str:
    return _DATED.sub(r"\1", path.read_text(encoding="utf-8"))


def _files(directory: Path) -> dict[str, str]:
    return {p.relative_to(directory).as_posix(): _undated(p) for p in sorted(directory.rglob("*")) if p.is_file()}


def _scratch(root: Path, corpus: str, into: Path) -> None:
    """A copy of what a puller needs: the tools, the pullers, every record, and this corpus."""
    shutil.copytree(root / "tools", into / "tools", ignore=_IGNORE)
    shutil.copytree(root / "pullers", into / "pullers", ignore=_IGNORE)
    for record in (root / "library").rglob("*.yaml"):
        target = into / record.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(record, target)
    shutil.copytree(root / corpus, into / corpus, dirs_exist_ok=True)


def _run_puller(root: Path, corpus: str, puller: str, cache: str | None, timeout: int) -> tuple[int, str, dict[str, str]]:
    """Run a puller in a scratch copy. Returns its exit status, its last line, and the corpus it left."""
    with tempfile.TemporaryDirectory(prefix="lawlibrary-unit-") as tmp:
        scratch = Path(tmp)
        _scratch(root, corpus, scratch)
        env = {k: v for k, v in os.environ.items() if k != "LAWLIBRARY_HTTP_CACHE"}
        if cache:
            env["LAWLIBRARY_HTTP_CACHE"] = cache
        try:
            done = subprocess.run([sys.executable, str(scratch / puller)], capture_output=True, text=True, env=env, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 124, f"no answer after {timeout} seconds", {}
        lines = (done.stderr.strip() or done.stdout.strip()).splitlines()
        return done.returncode, lines[-1] if lines else "", _files(scratch / corpus)


def _first_difference(ours: dict[str, str], theirs: dict[str, str]) -> str:
    for name in sorted(set(ours) | set(theirs)):
        if name not in theirs:
            return f"{name} is in the library but the puller does not write it"
        if name not in ours:
            return f"the puller writes {name}, which is not in the library"
        if ours[name] != theirs[name]:
            diff = difflib.unified_diff(ours[name].splitlines(), theirs[name].splitlines(), "library", "puller", lineterm="", n=0)
            shown = [line[:160] for line in list(diff)[2:8]]
            return f"{name} differs from what the puller writes:\n      " + "\n      ".join(shown)
    return ""


def from_source(root: Path, corpus: str, puller: str, cache: str | None, timeout: int) -> tuple[str | None, str]:
    """Run the puller again and compare. Returns (problem or None, what was done)."""
    how = f"from the cache at {cache}" if cache else "fetching every page again"
    status, last, theirs = _run_puller(root, corpus, puller, cache, timeout)
    if status != 0:
        return f"{corpus}: {puller} did not run again ({how}): {last}", how
    ours = _files(root / corpus)
    difference = _first_difference(ours, theirs)
    if difference:
        keys = _only_fingerprint(ours, theirs)
        return f"{corpus}: {difference}" + (f"\n       {_fingerprint_advice(keys, puller)}" if keys else ""), how
    retrieved = str(load_yaml(root / corpus / CORPUS_FILE).get("retrieved") or "")
    days = sorted({date.fromtimestamp(page.stat().st_mtime).isoformat() for page in Path(cache).glob("*.json")}) if cache else []
    if days and days != [retrieved]:
        return (
            f"{corpus}: the record says retrieved {retrieved}, and the cache at {cache} holds pages fetched on {', '.join(days)}. "
            "Run the puller once more with LAWLIBRARY_HTTP_CACHE set to a new, empty directory, so that the text is what the publisher serves on that date"
        ), how
    return None, f"{puller} writes the same {len(theirs)} files again, {how}"


_FINGERPRINT = re.compile(r"(?m)^[-+](source_sha256|source_etag|source_last_modified): ")
SECOND_LOOKS = 3  # the most pages of one corpus that are fetched a second time
SECOND_LOOK = "second-look"  # where the cache keeps those second copies


def _only_fingerprint(ours: dict[str, str], theirs: dict[str, str]) -> set[str]:
    """The frontmatter keys that differ, when the two sets of files differ in nothing but the
    lines that fingerprint the source. An empty set when they differ in anything else."""
    if set(ours) != set(theirs):
        return set()
    keys: set[str] = set()
    for name in ours:
        diff = difflib.unified_diff(ours[name].splitlines(), theirs[name].splitlines(), lineterm="", n=0)
        for line in list(diff)[2:]:
            if line.startswith("@@"):
                continue
            m = _FINGERPRINT.match(line)
            if not m:
                return set()
            keys.add(m.group(1))
    return keys


def _fingerprint_advice(keys: set[str], puller: str) -> str:
    advice = []
    if "source_sha256" in keys:
        advice.append(
            "the page carries a value that its server writes anew on each request. See it with "
            "`python3 tools/probe.py <URL> --between <START> <END> --twice` and declare it in the VOLATILE list of "
            f"{puller}, which goes to build_document(volatile=...)"
        )
    if keys & {"source_etag", "source_last_modified"}:
        advice.append("the server's ETag or Last-Modified changes with each request: pass record_validators=False to build_document()")
    return "The text is the same and only the fingerprint of the source differs: " + "; and ".join(advice)


def steady(root: Path, corpus: str, puller: str, cache: str, timeout: int) -> tuple[str | None, str]:
    """Fetch the first source pages of the corpus a second time and run the puller on them.

    The cache holds one copy of each page, so a puller run from it always writes the same
    files. A page that carries a value generated for each request gives another
    ``source_sha256`` on every fetch all the same, and the next refresh could not tell whether
    the source changed. The second copy is kept under ``second-look/`` in the cache, so it is
    fetched once however often the check runs.
    """
    urls: list[str] = []
    for document in sorted((root / corpus).glob("*.md")):
        frontmatter, _ = read_document(document)
        for url in [frontmatter.get("source_url"), *(frontmatter.get("source_urls") or [])]:
            if url and url not in urls:
                urls.append(url)
    urls = urls[:SECOND_LOOKS]
    if not urls:
        return None, "no document names a source page"
    ours = _files(root / corpus)
    with tempfile.TemporaryDirectory(prefix="lawlibrary-steady-") as tmp:
        for entry in Path(cache).glob("*.json"):
            shutil.copy2(entry, Path(tmp) / entry.name)
        for url in urls:
            if not (Path(cache) / pull.cache_name(url)).is_file():
                return f"{corpus}: the cache at {cache} does not hold {url}, the source page its document names", ""
            first = pull.read_cached(Path(cache) / pull.cache_name(url))
            try:
                pull.second_copy(url, Path(cache) / SECOND_LOOK, via=first.via or "direct")
            except (pull.FetchError, pull.LayoutError) as exc:
                return f"{corpus}: {url} could not be fetched a second time: {_clip(str(exc), 200)}", ""
            shutil.copy2(Path(cache) / SECOND_LOOK / pull.cache_name(url), Path(tmp) / pull.cache_name(url))
        status, last, theirs = _run_puller(root, corpus, puller, tmp, timeout)
    pages = f"{len(urls)} source page(s) fetched a second time"
    if status != 0:
        return f"{corpus}: fed {pages}, {puller} refused: {last}. A page that differs from one request to the next cannot be pulled as it is bounded now", ""
    keys = _only_fingerprint(ours, theirs)
    if keys:
        return f"{corpus}: {_fingerprint_advice(keys, puller)}", ""
    difference = _first_difference(ours, theirs)
    if difference:
        return (
            f"{corpus}: fed {pages}, {puller} writes a different text. Either the publisher changed the text in the "
            f"meantime or the page prints something generated inside the markers: {difference}"
        ), ""
    return None, f"{pages} give the same files"


def cut_short(root: Path, corpus: str, puller: str, cache: str, timeout: int) -> tuple[str | None, str]:
    """Feed the puller its pages cut short. It must refuse, or write exactly what it wrote before."""
    ours = _files(root / corpus)
    seen = []
    for fraction in CUTS:
        with tempfile.TemporaryDirectory(prefix="lawlibrary-cut-") as tmp:
            pages = 0
            for entry in sorted(Path(cache).glob("*.json")):
                page = pull.read_cached(entry)
                if not page.url.endswith("/robots.txt"):
                    if page.data is not None:
                        page.data = page.data[: int(len(page.data) * fraction)]
                    else:
                        page.text = page.text[: int(len(page.text) * fraction)]
                    pages += 1
                pull.write_cached(Path(tmp) / entry.name, page)
            if not pages:
                return f"{corpus}: the cache at {cache} holds no pages, so the puller's guards were not tried", ""
            status, last, theirs = _run_puller(root, corpus, puller, tmp, timeout)
        if status == 0 and _first_difference(ours, theirs):
            return (
                f"{corpus}: fed its pages cut to {fraction:.0%}, {puller} wrote a different text instead of refusing. "
                "Bound the text on both sides and check how it begins and ends"
            ), ""
        if status != 0 and _first_difference(ours, theirs):
            return f"{corpus}: fed its pages cut to {fraction:.0%}, {puller} refused but had already changed files", ""
        seen.append(f"{fraction:.0%} {'refused' if status else 'same text'}")
    if not any(entry.endswith("refused") for entry in seen):
        return f"{corpus}: {puller} wrote the same text from pages cut to a tenth, so no cut reached the text and its guards were not tried", ""
    return None, ", ".join(seen)


def suite(root: Path) -> list[tuple[str, bool, str]]:
    """The repository's own checks: name, passed, last line."""
    out = []
    for name, command in (
        ("validate", [sys.executable, "tools/validate.py"]),
        ("index", [sys.executable, "tools/build_index.py", "--check"]),
        ("tests", [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]),
    ):
        done = subprocess.run(command, cwd=root, capture_output=True, text=True)
        lines = (done.stdout.strip() or done.stderr.strip()).splitlines()
        out.append((name, done.returncode == 0, lines[-1] if lines else ""))
    return out


def check(
    base: str = "HEAD",
    root: Path = REPO_ROOT,
    *,
    pull: bool = True,
    run_suite: bool = True,
    timeout: int = 3600,
    evidence: Path | None = None,
) -> tuple[list[str], str]:
    """Run every check. Returns the lines to print and the verdict: OK, NOT OK or NOT PROVEN."""
    changed = changed_paths(base, root)
    lines = [f"unit check: the working tree against {base}"]
    if not changed:
        return lines + [f"  nothing differs from {base}. If the unit is already committed, pass --base with the commit before it."], "NOT OK"
    counts = {area: sum(1 for p in changed if p.startswith(area)) for area in UNIT_DIRS}
    counts["README.md (its generated tables)"] = sum(1 for p in changed if p == "README.md")
    counts["elsewhere "] = len(changed) - sum(counts.values())
    lines.append(f"  changed   {len(changed)} files: " + ", ".join(f"{area} {n}".replace("/ ", "/ ").replace("  ", " ") for area, n in counts.items() if n))
    failed = 0
    unproven = False

    def report(name: str, problems: list[str], passed: str = "") -> None:
        nonlocal failed
        failed += bool(problems)
        lines.append(f"  {'FAIL' if problems else 'PASS'} {name:<12}{'' if problems else passed}")
        lines.extend(f"       {problem}" for problem in problems)

    report("scope", scope_problems(changed, base, root))
    found = units(changed)
    lines.extend(f"  unit      {unit}" for unit in found)
    report("one unit", [f"this change holds {len(found)} units. Land them one at a time"] if len(found) > 1 else [])
    report("no TODO", todo_problems(changed, root))

    problems, doubts, detail, summary = sources_check(changed, base, root, evidence)
    report("sources", problems, summary)
    lines.extend(f"       {line}" for line in detail)
    for doubt in doubts:
        unproven = True
        lines.append(f"  SKIP sources      {doubt}")

    targets, problems = pulled_corpora(changed, root)
    cache = os.environ.get("LAWLIBRARY_HTTP_CACHE")
    if not targets or problems:
        report("from source", problems, "no text changed" if not targets else "")
    if targets and not pull:
        unproven = True
        lines.append("  SKIP from source  --no-pull: the text was not compared with what its puller writes")
    elif targets and not problems:
        for corpus, puller in targets.items():
            problem, how = from_source(root, corpus, puller, cache, timeout)
            report("from source", [problem] if problem else [], how)
            if problem:
                continue
            if cache and Path(cache).is_dir():
                problem, how = cut_short(root, corpus, puller, cache, timeout)
                report("cut short", [problem] if problem else [], how)
                problem, how = steady(root, corpus, puller, cache, timeout)
                report("steady", [problem] if problem else [], how)
            else:
                unproven = True
                lines.append("  SKIP cut short    set LAWLIBRARY_HTTP_CACHE to the cache the unit was developed with")
                lines.append("  SKIP steady       the same: with no cache there is no first copy to compare a second with")

    if run_suite:
        for name, passed, last in suite(root):
            report(name, [] if passed else [last], last)
    verdict = "NOT OK" if failed else "NOT PROVEN" if unproven else "OK"
    return lines, verdict


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="HEAD", help="the commit the unit starts from (default HEAD: the uncommitted work)")
    ap.add_argument("--evidence", type=Path, metavar="FILE", help="the YAML file of quotes that the new statements stand on")
    ap.add_argument("--no-pull", action="store_true", help="skip the checks that run the puller; the verdict is then NOT PROVEN when text changed")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to allow one run of a puller (default 3600)")
    args = ap.parse_args(argv)
    try:
        lines, verdict = check(args.base, pull=not args.no_pull, timeout=args.timeout, evidence=args.evidence)
    except RuntimeError as exc:
        print(f"unit check could not run: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    print(f"UNIT {verdict}")
    return {"OK": 0, "NOT OK": 1, "NOT PROVEN": 3}[verdict]


if __name__ == "__main__":
    sys.exit(main())
