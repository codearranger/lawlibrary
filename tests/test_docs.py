"""The documents people and agents steer by: the README, CLAUDE.md, CONTRIBUTING.md, docs/,
the reading guide, every skill with its reference files, and the help text of every tool.

A document that names a file, a flag or a section that is not there sends its reader the wrong
way, and nothing else would notice. No test here touches the network."""

from __future__ import annotations

import argparse
import ast
import importlib
import json
import re
import shlex
from pathlib import Path

import pytest

from lib.library import INDEX_DIR, REPO_ROOT, resolve_ref

PLUGIN = REPO_ROOT / "plugins" / "lawlibrary"
MAINTAINER_SKILLS = REPO_ROOT / ".claude" / "skills"
SKILL_ROOTS = (MAINTAINER_SKILLS, PLUGIN / "skills")


def _documents():
    """(label, text, the directories a relative path in the text may start from)."""
    files = {
        *(REPO_ROOT / name for name in ("README.md", "CLAUDE.md", "CONTRIBUTING.md")),
        *(REPO_ROOT / "docs").glob("*.md"),
        REPO_ROOT / "library" / "README.md",
        PLUGIN / "README.md",
        *(path for root in SKILL_ROOTS for path in root.rglob("*.md")),
    }
    out = []
    for path in sorted(files):
        bases = [REPO_ROOT, path.parent]
        for root in SKILL_ROOTS:
            if root in path.parents:
                bases.append(root / path.relative_to(root).parts[0])  # the skill's own directory
        if PLUGIN in path.parents:
            bases.append(PLUGIN)  # the plugin's skill gives paths from the plugin root
        out.append((path.relative_to(REPO_ROOT).as_posix(), path.read_text(encoding="utf-8"), bases))
    for tool in sorted((REPO_ROOT / "tools").glob("*.py")):
        help_text = ast.get_docstring(ast.parse(tool.read_text(encoding="utf-8"))) or ""
        out.append((f"tools/{tool.name} (help)", help_text, [REPO_ROOT]))
    return out


DOCUMENTS = _documents()
each_document = pytest.mark.parametrize(("label", "text", "bases"), DOCUMENTS, ids=[d[0] for d in DOCUMENTS])


def test_the_documents_are_found():
    labels = {d[0] for d in DOCUMENTS}
    assert {"README.md", "CLAUDE.md", "docs/conventions.md", "library/README.md", "tools/validate.py (help)"} <= labels
    assert ".claude/skills/add-corpus/references/puller-lessons.md" in labels
    assert ".claude/skills/firecrawl/SKILL.md" in labels
    assert "plugins/lawlibrary/skills/law-library/SKILL.md" in labels


# ----------------------------------------------------------------------------- files

# A repository path: it starts at a known directory, or climbs with ../, and ends in a file
# name. A path with a placeholder (library/<id>/court.yaml) or a wildcard (tools/*.py) is not
# one, and neither is the tail of a longer path or of a URL.
_FIRST = r"tools|pullers|tests|schema|index|docs|library|plugins|skills|references|\.claude-plugin|\.claude|\.github"
_ENDING = r"py\.tmpl|py|json|md|ya?ml|html|txt"
FILE_REF = re.compile(
    r"(?<![A-Za-z0-9_./<>*-])"
    rf"((?:(?:\.\./)+|(?:{_FIRST})/)[A-Za-z0-9_./-]*?[A-Za-z0-9_-]\.(?:{_ENDING}))"
    r"(?![A-Za-z0-9_/-])"
)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Run `tools/validate.py`.", ["tools/validate.py"]),
        ("from tools/templates/puller.py.tmpl, then", ["tools/templates/puller.py.tmpl"]),
        ("[guide](library/README.md) and schema/court.schema.json", ["library/README.md", "schema/court.schema.json"]),
        ("see `../add-corpus/references/puller-lessons.md`", ["../add-corpus/references/puller-lessons.md"]),
        ("`plugins/lawlibrary/.claude-plugin/plugin.json`", ["plugins/lawlibrary/.claude-plugin/plugin.json"]),
        ("index/catalog/us/wa.json#x", ["index/catalog/us/wa.json"]),
        # Not paths in this repository:
        ("library/<id>/court.yaml and index/catalog/<jurisdiction id>.json", []),
        ("tools/*.py and pullers/**/*.py and .claude/skills/*/SKILL.md", []),
        ("https://example.gov/docs/rules.md", []),
        ("us/wa/corpora/constitution/constitution", []),
    ],
)
def test_the_file_pattern(text, found):
    assert FILE_REF.findall(text) == found


@each_document
def test_every_file_a_document_names_exists(label, text, bases):
    missing = [ref for ref in sorted(set(FILE_REF.findall(text))) if not any((base / ref).is_file() for base in bases)]
    assert not missing, f"{label} names files that do not exist: {missing}"


# ----------------------------------------------------------------------------- commands

COMMAND = re.compile(r"python3 ((?:tools|pullers)/[A-Za-z0-9_./-]+\.py)\b([^\n`]*)")
PLACEHOLDER = re.compile(r"[<\[]|\.\.\.")


def commands(text: str):
    """(script, arguments) for each ``python3 tools/...`` or ``python3 pullers/...`` command.

    A command continued over several lines is joined. The arguments stop at a comment, a pipe,
    the end of an inline code span, or the end of the line.
    """
    joined = re.sub(r"[ \t]*\\\n[ \t]*", " ", text)
    for m in COMMAND.finditer(joined):
        yield m.group(1), re.split(r" # | \| | && |; ", m.group(2) + " ", maxsplit=1)[0].strip()


def test_commands_are_read_from_a_document():
    text = (
        "```bash\npython3 tools/new_corpus.py us/wa rcw --title \"Revised Code\" \\\n    --type code   # scaffold\n```\n"
        "Then `python3 tools/build_index.py --check` and python3 pullers/int/un_charter.py | tail"
    )
    assert list(commands(text)) == [
        ("tools/new_corpus.py", 'us/wa rcw --title "Revised Code" --type code'),
        ("tools/build_index.py", "--check"),
        ("pullers/int/un_charter.py", ""),
    ]


def accepted_flags(script: str) -> set[str]:
    source = (REPO_ROOT / script).read_text(encoding="utf-8")
    return set(re.findall(r"""["'](--[a-z][a-z0-9-]*)["']""", source)) | {"--help"}


class _Parsed(Exception):
    """Raised in place of running a tool, once its command line has parsed."""


@pytest.fixture
def parse_only(monkeypatch):
    """Call a tool's main() so that it stops as soon as its arguments have parsed."""
    real = argparse.ArgumentParser.parse_args

    def parse_then_stop(self, args=None, namespace=None):
        real(self, args, namespace)  # exits, as the tool would, on a command line it rejects
        raise _Parsed

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parse_then_stop)

    def problem(script: str, arguments: str) -> str | None:
        try:
            argv = shlex.split(arguments)
        except ValueError as exc:
            return f"cannot be split into arguments: {exc}"
        try:
            importlib.import_module(Path(script).stem).main(argv)
        except _Parsed:
            return None
        except SystemExit as exc:  # argparse exits 0 after printing --help
            return None if exc.code in (0, None) else f"the tool rejects it (exit {exc.code})"
        return "the tool ran instead of stopping after its arguments"

    return problem


def test_parse_only_tells_a_good_command_line_from_a_bad_one(parse_only, capsys):
    assert parse_only("tools/build_index.py", "--check") is None
    assert parse_only("tools/validate.py", "--help") is None
    assert parse_only("tools/build_index.py", "--no-such-flag") == "the tool rejects it (exit 2)"
    assert parse_only("tools/new_jurisdiction.py", "xx --name X --level planet") == "the tool rejects it (exit 2)"
    assert parse_only("tools/new_court.py", "xx court --name X") == "the tool rejects it (exit 2)"  # required flags missing
    capsys.readouterr()


@each_document
def test_every_documented_command_would_run(label, text, bases, parse_only, capsys):
    problems = []
    for script, arguments in commands(text):
        shown = f"python3 {script} {arguments}".strip()
        if not (REPO_ROOT / script).is_file():
            problems.append(f"{shown}: no such script")
        elif script.startswith("pullers/"):
            if arguments:
                problems.append(f"{shown}: a puller takes no arguments")
        else:
            unknown = set(re.findall(r"(?<![\w-])--[a-z][a-z0-9-]*", arguments)) - accepted_flags(script)
            if unknown:
                problems.append(f"{shown}: the tool has no {sorted(unknown)}")
            elif not PLACEHOLDER.search(arguments):  # a synopsis with <placeholders> is not run
                problem = parse_only(script, arguments)
                if problem:
                    problems.append(f"{shown}: {problem}")
    capsys.readouterr()  # argparse writes its usage message when it rejects a command line
    assert not problems, f"{label}: " + "; ".join(problems)


# ----------------------------------------------------------------------------- references into the library

SECTION_REF = re.compile(
    r"(?<![A-Za-z0-9_/<>.-])([a-z0-9][a-z0-9-]*(?:/[a-z0-9][a-z0-9-]*)*/corpora/[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*#[a-z0-9][a-z0-9-]*)"
)


@each_document
def test_every_section_a_document_cites_is_in_the_library(label, text, bases):
    """A document shows lookups with real references, so a re-pull that moves an anchor shows up here."""
    problems = {ref: resolve_ref(ref) for ref in sorted(set(SECTION_REF.findall(text)))}
    problems = {ref: why for ref, why in problems.items() if why}
    assert not problems, f"{label}: {problems}"


def test_the_documents_do_cite_sections():
    cited = {ref for _, text, _ in DOCUMENTS for ref in SECTION_REF.findall(text)}
    assert "us/wa/corpora/constitution/constitution#article-i-section-7" in cited


# ----------------------------------------------------------------------------- the README's tables


def _cells(line: str) -> list[str] | None:
    return [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None


def table(text: str, header: list[str]) -> list[list[str]]:
    """The rows of the Markdown table that has this header row."""
    lines = text.splitlines()
    for n, line in enumerate(lines):
        if _cells(line) == header:
            rows = []
            for row in lines[n + 2 :]:
                if _cells(row) is None:
                    break
                rows.append(_cells(row))
            return rows
    raise AssertionError(f"no table with the header {header}")


def _index(name: str, key: str) -> list[dict]:
    return json.loads((INDEX_DIR / name).read_text(encoding="utf-8"))[key]


def test_the_readme_tables_say_what_the_index_says():
    """README.md lists every jurisdiction, court and corpus. tools/build_index.py writes the
    three tables between two markers, and its --check fails when they are out of date.

    When the lists outgrow a README, replace them with a summary per jurisdiction and change
    this test and the tool with them."""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert table(readme, ["Jurisdiction", "Name", "Level"]) == [
        [f"`{j['id']}`", j["name"], j["level"]] for j in _index("jurisdictions.json", "jurisdictions")
    ]
    assert table(readme, ["Court", "Name", "Kind"]) == [
        [f"`{c['id']}`", c["name"], c["kind"]] for c in _index("courts.json", "courts")
    ]
    assert table(readme, ["Corpus", "Title", "Status", "Units"]) == [
        [f"`{c['id']}`", c["title"], c["status"], str(c["units"])] for c in _index("catalog.json", "corpora")
    ]


# ----------------------------------------------------------------------------- the skills, by name


def test_every_maintainer_skill_is_named_where_an_agent_looks_for_it():
    skills = sorted(p.parent.name for p in MAINTAINER_SKILLS.glob("*/SKILL.md"))
    assert "expand-library" in skills and len(skills) >= 5
    router = (MAINTAINER_SKILLS / "expand-library" / "SKILL.md").read_text(encoding="utf-8")
    for doc in ("README.md", "CLAUDE.md", "CONTRIBUTING.md"):
        text = (REPO_ROOT / doc).read_text(encoding="utf-8")
        assert [s for s in skills if f"`{s}`" not in text] == [], doc
    assert [s for s in skills if s != "expand-library" and f"`{s}`" not in router] == [], "expand-library"


def test_no_document_names_a_skill_that_is_gone():
    """Every `.claude/skills/<name>` path in a document is a skill that exists."""
    named = {
        (label, name)
        for label, text, _ in DOCUMENTS
        for name in re.findall(r"\.claude/skills/([a-z0-9][a-z0-9-]*)", text)
    }
    assert sorted((label, name) for label, name in named if not (MAINTAINER_SKILLS / name / "SKILL.md").is_file()) == []
