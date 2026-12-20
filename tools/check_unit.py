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
  from source  every changed document belongs to a corpus with a puller, and that puller, run
               again in a scratch copy, writes the same files (the retrieval date aside). Text
               that was typed, pasted or edited by hand fails here.
  cut short    the puller, fed its source pages cut short, refuses or writes nothing different.
               It never writes part of a text. Needs LAWLIBRARY_HTTP_CACHE.
  validate     python3 tools/validate.py
  index        python3 tools/build_index.py --check
  tests        python3 -m pytest -q

With LAWLIBRARY_HTTP_CACHE set to the cache the unit was developed with, "from source" reads
the pages from it and fetches nothing. Without it the puller fetches every page again.

The last line is UNIT OK, UNIT NOT OK or UNIT NOT PROVEN, and the exit status is 0 only for
UNIT OK.

Usage:
  python3 tools/check_unit.py                    # the uncommitted work against HEAD
  python3 tools/check_unit.py --base 10aaca2     # everything since that commit
  python3 tools/check_unit.py --no-pull          # skip the two checks that run the puller
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_index import README, TABLES_END, TABLES_START  # noqa: E402
from lib.library import CORPORA_DIR, CORPUS_FILE, COURT_FILE, JURISDICTION_FILE, REPO_ROOT, load_yaml  # noqa: E402

UNIT_DIRS = ("library/", "pullers/", "index/")
CUTS = (0.1, 0.35, 0.6, 0.85)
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
    difference = _first_difference(_files(root / corpus), theirs)
    if difference:
        return f"{corpus}: {difference}", how
    return None, f"{puller} writes the same {len(theirs)} files again, {how}"


def cut_short(root: Path, corpus: str, puller: str, cache: str, timeout: int) -> tuple[str | None, str]:
    """Feed the puller its pages cut short. It must refuse, or write exactly what it wrote before."""
    ours = _files(root / corpus)
    seen = []
    for fraction in CUTS:
        with tempfile.TemporaryDirectory(prefix="lawlibrary-cut-") as tmp:
            pages = 0
            for entry in sorted(Path(cache).glob("*.json")):
                data = json.loads(entry.read_text(encoding="utf-8"))
                if not str(data.get("url", "")).endswith("/robots.txt"):
                    data["text"] = data["text"][: int(len(data["text"]) * fraction)]
                    pages += 1
                (Path(tmp) / entry.name).write_text(json.dumps(data), encoding="utf-8")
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


def check(base: str = "HEAD", root: Path = REPO_ROOT, *, pull: bool = True, run_suite: bool = True, timeout: int = 3600) -> tuple[list[str], str]:
    """Run every check. Returns the lines to print and the verdict: OK, NOT OK or NOT PROVEN."""
    changed = changed_paths(base, root)
    lines = [f"unit check: the working tree against {base}"]
    if not changed:
        return lines + [f"  nothing differs from {base}. If the unit is already committed, pass --base with the commit before it."], "NOT OK"
    counts = {area: sum(1 for p in changed if p.startswith(area)) for area in UNIT_DIRS}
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
            else:
                unproven = True
                lines.append("  SKIP cut short    set LAWLIBRARY_HTTP_CACHE to the cache the unit was developed with")

    if run_suite:
        for name, passed, last in suite(root):
            report(name, [] if passed else [last], last)
    verdict = "NOT OK" if failed else "NOT PROVEN" if unproven else "OK"
    return lines, verdict


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="HEAD", help="the commit the unit starts from (default HEAD: the uncommitted work)")
    ap.add_argument("--no-pull", action="store_true", help="skip the checks that run the puller; the verdict is then NOT PROVEN when text changed")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds to allow one run of a puller (default 3600)")
    args = ap.parse_args(argv)
    try:
        lines, verdict = check(args.base, pull=not args.no_pull, timeout=args.timeout)
    except RuntimeError as exc:
        print(f"unit check could not run: {exc}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    print(f"UNIT {verdict}")
    return {"OK": 0, "NOT OK": 1, "NOT PROVEN": 3}[verdict]


if __name__ == "__main__":
    sys.exit(main())
