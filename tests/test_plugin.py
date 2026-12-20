"""The plugin adapter: its version scheme, its size limits, and the files it ships."""

import json
import re
import subprocess
from datetime import date

import pytest

import plugin_version as P
from lib.library import REPO_ROOT, split_frontmatter

PLUGIN = REPO_ROOT / "plugins" / "lawlibrary"


# ----------------------------------------------------------------------------- the version scheme


@pytest.mark.parametrize(
    ("text", "parsed"),
    [
        ("2026.1219.0", (2026, 1219, 0)),
        ("2026.1219.12", (2026, 1219, 12)),
        ("2027.101.0", (2027, 101, 0)),  # 1 January: no leading zero, as semantic versioning requires
        ("2027.930.3", (2027, 930, 3)),
    ],
)
def test_parse_version(text, parsed):
    assert P.parse_version(text) == parsed


@pytest.mark.parametrize("text", ["", "0.1.0", "2026.12.19", "2026.0101.0", "2026.1340.0", "2026.230.0", "2026.1219.01", "2026.1219", "v2026.1219.0", "2026.1219.0-rc1"])
def test_parse_version_rejects(text):
    assert P.parse_version(text) is None


def test_versions_sort_in_date_order():
    stamps = ["2026.1219.0", "2026.1219.1", "2026.1220.0", "2027.101.0", "2027.131.0", "2027.201.0", "2027.1001.0"]
    parsed = [P.parse_version(s) for s in stamps]
    assert parsed == sorted(parsed) and len(set(parsed)) == len(parsed)


def test_next_version():
    today = date(2026, 12, 19)
    assert P.next_version("0.1.0", today) == "2026.1219.0"  # from the old scheme
    assert P.next_version("2026.1218.4", today) == "2026.1219.0"  # a new day starts at 0
    assert P.next_version("2026.1219.0", today) == "2026.1219.1"  # a second release the same day
    assert P.next_version("2026.1220.2", today) == "2026.1220.3"  # never backwards
    assert P.next_version("2026.1219.9", date(2027, 1, 5)) == "2027.105.0"
    assert P.parse_version(P.next_version("", today)) == (2026, 1219, 0)


# ----------------------------------------------------------------------------- a repository to check


def git(root, *args):
    done = subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *args],
        capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    """A repository shaped like this one, with a ``main`` branch and a working branch."""
    root = tmp_path / "repo"
    (root / "library/xx").mkdir(parents=True)
    (root / "library/xx/jurisdiction.yaml").write_text("id: xx\n", encoding="utf-8")
    (root / "index").mkdir()
    (root / "index/catalog.json").write_text("{}\n", encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs/notes.md").write_text("Notes.\n", encoding="utf-8")
    write_json(root / P.PLUGIN_MANIFEST, {"name": "lawlibrary", "version": "2026.1201.0"})
    write_json(root / P.MARKETPLACE_MANIFEST, {"name": "lawlibrary", "metadata": {"version": "2026.1201.0"}, "plugins": []})
    (root / P.PLUGIN_DIR / "library").symlink_to("../../library")
    (root / P.PLUGIN_DIR / "index").symlink_to("../../index")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    git(root, "checkout", "-q", "-b", "work")
    return root


def commit(root, message="change"):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


def test_a_library_change_needs_a_version_bump(repo):
    assert P.check("main", repo) == []
    (repo / "docs/notes.md").write_text("More notes.\n", encoding="utf-8")
    commit(repo)
    assert P.check("main", repo) == []  # nothing an installed plugin would carry has changed

    (repo / "library/xx/jurisdiction.yaml").write_text("id: xx\nname: Exland\n", encoding="utf-8")
    commit(repo)
    assert P.check("main", repo) == [
        "1 file(s) under library, index, plugins/lawlibrary changed since main but the plugin version is still "
        "2026.1201.0. Run: python3 tools/plugin_version.py --bump"
    ]
    P.write_version(P.next_version("2026.1201.0", date(2026, 12, 19)), repo)
    commit(repo)
    assert P.read_versions(repo) == ("2026.1219.0", "2026.1219.0")
    assert P.check("main", repo) == []
    assert P.check(None, repo) == []


def test_the_version_must_go_up_and_the_two_manifests_must_agree(repo):
    (repo / "index/catalog.json").write_text('{"corpora": []}\n', encoding="utf-8")
    P.write_version("2026.1130.0", repo)
    commit(repo)
    assert P.check("main", repo) == ["plugin version 2026.1130.0 is not higher than 2026.1201.0 on main"]

    write_json(repo / P.PLUGIN_MANIFEST, {"name": "lawlibrary", "version": "2026.1219.0"})
    assert P.check(None, repo) == [".claude-plugin/marketplace.json: metadata.version '2026.1130.0' differs from the plugin version '2026.1219.0'"]
    P.write_version("1.2.0", repo)
    assert P.check(None, repo) == ["plugins/lawlibrary/.claude-plugin/plugin.json: version '1.2.0' is not YYYY.MMDD.N (for example 2026.1219.0)"]


def test_the_base_may_still_have_the_manifest_at_its_old_path(tmp_path):
    root = tmp_path / "repo"
    (root / "library").mkdir(parents=True)
    (root / "library/README.md").write_text("Guide.\n", encoding="utf-8")
    write_json(root / ".claude-plugin/plugin.json", {"name": "lawlibrary", "version": "0.1.0"})
    write_json(root / P.MARKETPLACE_MANIFEST, {"name": "lawlibrary", "metadata": {"version": "0.1.0"}})
    git(root, "init", "-q", "-b", "main")
    commit(root, "base")
    git(root, "checkout", "-q", "-b", "work")
    assert P.base_version("main", root) == "0.1.0"

    (root / P.PLUGIN_DIR / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin/plugin.json").rename(root / P.PLUGIN_MANIFEST)
    (root / "library/README.md").write_text("A longer guide.\n", encoding="utf-8")
    commit(root)
    assert P.check("main", root) == ["plugins/lawlibrary/.claude-plugin/plugin.json: version '0.1.0' is not YYYY.MMDD.N (for example 2026.1219.0)"]
    P.write_version("2026.1219.0", root)
    commit(root)
    assert P.check("main", root) == []  # any dated version is higher than one from the old scheme


def test_payload_follows_the_links_and_is_held_to_the_limits(repo, monkeypatch):
    files, size = P.payload(repo)
    assert files == 3  # the manifest, and one file behind each link
    assert size == sum(p.stat().st_size for p in (repo / P.PLUGIN_MANIFEST, repo / "library/xx/jurisdiction.yaml", repo / "index/catalog.json"))
    monkeypatch.setattr(P, "MAX_FILES", 2)
    problem, = P.check(None, repo)
    assert problem.startswith("plugin payload is 3 files and ") and "the limits are 2 files" in problem


def test_an_unknown_base_is_an_error_not_a_pass(repo):
    with pytest.raises(RuntimeError, match="git diff against 'origin/nowhere' failed"):
        P.check("origin/nowhere", repo)


# ----------------------------------------------------------------------------- this repository's plugin


def test_this_repository_passes_its_own_check():
    assert P.check(None) == []
    plugin, market = P.read_versions()
    assert plugin == market and P.parse_version(plugin) is not None


def test_the_plugin_is_within_the_install_limits():
    files, size = P.payload()
    assert 0 < files <= P.MAX_FILES and size <= P.MAX_BYTES


def test_the_plugin_ships_the_library_the_index_and_a_skill_and_nothing_else():
    assert sorted(p.name for p in PLUGIN.iterdir()) == [".claude-plugin", "README.md", "index", "library", "skills"]
    for link, target in (("library", REPO_ROOT / "library"), ("index", REPO_ROOT / "index")):
        assert (PLUGIN / link).is_symlink() and (PLUGIN / link).resolve() == target
        # A relative link, so it still resolves wherever the repository is checked out.
        assert not (PLUGIN / link).readlink().is_absolute()
    assert (PLUGIN / "library" / "README.md").is_file()  # the reading guide travels with the text
    assert (PLUGIN / "index" / "jurisdictions.json").is_file()


def test_the_manifests_point_at_the_plugin():
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    entry, = market["plugins"]
    assert manifest["name"] == entry["name"] == "lawlibrary"
    assert entry["source"] == "./plugins/lawlibrary" and (REPO_ROOT / entry["source"]).is_dir()
    assert not (REPO_ROOT / ".claude-plugin" / "plugin.json").exists()  # the repository root is not the plugin


SKILLS = sorted(
    [*(REPO_ROOT / ".claude" / "skills").glob("*/SKILL.md"), *(PLUGIN / "skills").glob("*/SKILL.md")],
    key=lambda p: p.as_posix(),
)


def test_there_are_skills():
    assert (PLUGIN / "skills" / "law-library" / "SKILL.md") in SKILLS
    assert len(SKILLS) >= 5


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.parent.name)
def test_skill_frontmatter(skill):
    frontmatter, body = split_frontmatter(skill.read_text(encoding="utf-8"))
    assert frontmatter is not None, "missing or unparseable frontmatter"
    assert frontmatter["name"] == skill.parent.name  # a skill loads by its directory name
    assert 0 < len(frontmatter["description"]) <= 1024
    assert str(frontmatter["version"]).count(".") == 2
    assert body.strip()


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.parent.name)
def test_skill_file_references_exist(skill):
    """A reference file a skill names must be there: its own, or another skill's by path."""
    text = skill.read_text(encoding="utf-8")
    for ref in sorted(set(re.findall(r"[A-Za-z0-9_./-]*references/[A-Za-z0-9_./-]+\.md\b", text))):
        places = [skill.parent / ref, REPO_ROOT / ref]
        assert any(p.is_file() for p in places), ref


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.parent.name)
def test_skill_commands_name_tools_that_exist(skill):
    """Every tools/*.py and pullers/**/*.py path in a skill is a file in this repository."""
    text = skill.read_text(encoding="utf-8")
    for ref in sorted(set(re.findall(r"\b(?:tools|pullers)/[A-Za-z0-9_./-]+\.py(?:\.tmpl)?\b", text))):
        assert (REPO_ROOT / ref).is_file(), ref
