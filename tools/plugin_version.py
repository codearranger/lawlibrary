#!/usr/bin/env python3
"""Keep the plugin version in step with the library, and the plugin inside its size limits.

A plugin install is cached by version, so text that changes without a version bump never
reaches the people who installed it. The version is a date and a counter, ``YYYY.MMDD.N``
(2026.1219.0; a second release the same day is 2026.1219.1). It is valid semantic
versioning and sorts in date order.

  python3 tools/plugin_version.py                    # print the version and the payload size
  python3 tools/plugin_version.py --bump             # set today's version in both manifests
  python3 tools/plugin_version.py --check --base origin/main
        exit 1 when library/, index/ or the plugin's own files differ from the base and the
        version is not higher than the base's, when the two manifests disagree, or when the
        plugin payload is over the limits claude.ai and Cowork set (5,000 files, 200 MB).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = "plugins/lawlibrary"
PLUGIN_MANIFEST = f"{PLUGIN_DIR}/.claude-plugin/plugin.json"
MARKETPLACE_MANIFEST = ".claude-plugin/marketplace.json"
OLD_PLUGIN_MANIFESTS = (".claude-plugin/plugin.json",)  # where the manifest lived in earlier layouts
WATCHED = ("library", "index", PLUGIN_DIR)
VERSION = re.compile(r"^(\d{4})\.(\d{3,4})\.(\d+)$")
MAX_FILES = 5000
MAX_BYTES = 200 * 1024 * 1024


def parse_version(text: str) -> tuple[int, int, int] | None:
    """(year, month*100+day, counter), or None when the text is not a YYYY.MMDD.N version."""
    m = VERSION.match(text or "")
    if not m:
        return None
    year, mmdd, n = (int(g) for g in m.groups())
    if m.group(2).startswith("0") or (m.group(3) != "0" and m.group(3).startswith("0")):
        return None  # semantic versioning allows no leading zeros
    try:
        date(year, mmdd // 100, mmdd % 100)
    except ValueError:
        return None
    return year, mmdd, n


def next_version(current: str, today: date | None = None) -> str:
    today = today or date.today()
    stamp = (today.year, today.month * 100 + today.day)
    parsed = parse_version(current)
    n = parsed[2] + 1 if parsed and parsed[:2] == stamp else 0
    if parsed and parsed[:2] > stamp:  # never go backwards
        stamp, n = parsed[:2], parsed[2] + 1
    return f"{stamp[0]}.{stamp[1]}.{n}"


def read_versions(root: Path = REPO_ROOT) -> tuple[str | None, str | None]:
    plugin = json.loads((root / PLUGIN_MANIFEST).read_text(encoding="utf-8")).get("version")
    market = json.loads((root / MARKETPLACE_MANIFEST).read_text(encoding="utf-8")).get("metadata", {}).get("version")
    return plugin, market


def write_version(version: str, root: Path = REPO_ROOT) -> None:
    for rel, path in ((PLUGIN_MANIFEST, ("version",)), (MARKETPLACE_MANIFEST, ("metadata", "version"))):
        file = root / rel
        data = json.loads(file.read_text(encoding="utf-8"))
        node = data
        for key in path[:-1]:
            node = node.setdefault(key, {})
        node[path[-1]] = version
        file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def payload(root: Path = REPO_ROOT) -> tuple[int, int]:
    """(files, bytes) of the plugin as installed: its directory with symlinks followed."""
    files = size = 0
    for base, _dirs, names in os.walk(root / PLUGIN_DIR, followlinks=True):
        for name in names:
            files += 1
            size += (Path(base) / name).stat().st_size
    return files, size


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def base_version(base: str, root: Path = REPO_ROOT) -> str | None:
    for rel in (PLUGIN_MANIFEST, *OLD_PLUGIN_MANIFESTS):
        shown = _git(root, "show", f"{base}:{rel}")
        if shown.returncode == 0:
            try:
                return json.loads(shown.stdout).get("version")
            except json.JSONDecodeError:
                return None
    return None


def changed_since(base: str, root: Path = REPO_ROOT) -> list[str]:
    diff = _git(root, "diff", "--name-only", f"{base}...HEAD", "--", *WATCHED)
    if diff.returncode != 0:
        raise RuntimeError(f"git diff against {base!r} failed: {diff.stderr.strip()}")
    return [line for line in diff.stdout.splitlines() if line]


def check(base: str | None, root: Path = REPO_ROOT) -> list[str]:
    problems = []
    plugin, market = read_versions(root)
    current = parse_version(plugin or "")
    if current is None:
        problems.append(f"{PLUGIN_MANIFEST}: version {plugin!r} is not YYYY.MMDD.N (for example 2026.1219.0)")
    if plugin != market:
        problems.append(f"{MARKETPLACE_MANIFEST}: metadata.version {market!r} differs from the plugin version {plugin!r}")
    files, size = payload(root)
    if files > MAX_FILES or size > MAX_BYTES:
        problems.append(
            f"plugin payload is {files:,} files and {size:,} bytes; the limits are {MAX_FILES:,} files and "
            f"{MAX_BYTES:,} bytes (see docs/roadmap.md on splitting the library into volumes)"
        )
    if base and current is not None:
        changed = changed_since(base, root)
        before = base_version(base, root)  # None when the base has no plugin manifest yet
        if changed and before is not None:
            earlier = parse_version(before)  # None for a version from before the date scheme
            if before == plugin:
                problems.append(
                    f"{len(changed)} file(s) under {', '.join(WATCHED)} changed since {base} but the plugin "
                    f"version is still {plugin}. Run: python3 tools/plugin_version.py --bump"
                )
            elif earlier is not None and current <= earlier:
                problems.append(f"plugin version {plugin} is not higher than {before} on {base}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--base", help="git ref to compare with, e.g. origin/main")
    ap.add_argument("--bump", action="store_true", help="write today's version into both manifests")
    args = ap.parse_args(argv)

    if args.bump:
        plugin, _ = read_versions()
        version = next_version(plugin or "")
        write_version(version)
        print(f"plugin version {plugin} -> {version}")
        return 0
    plugin, market = read_versions()
    files, size = payload()
    print(f"plugin version {plugin} (marketplace {market}); payload {files:,} files, {size:,} bytes")
    if args.check:
        problems = check(args.base)
        for p in problems:
            print(f"ERROR {p}")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
