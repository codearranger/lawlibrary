---
name: refresh-corpus
description: >
  Use this skill to bring lawlibrary corpora up to date: "refresh the
  library", "re-pull the Washington constitution", "update stale
  corpora", "has the King County Charter changed", "rerun the
  pullers", "check for amendments". Finds stale corpora with
  tools/coverage_report.py, reruns their pullers, separates real
  amendments from parser drift in the diff, updates as_of and
  retrieved, fixes pullers broken by layout changes, and commits
  each corpus with a rebuilt index. Project-scoped maintainer skill;
  not shipped in the plugin.
version: 0.1.0
---

# Refresh a Corpus

> Project-scoped maintainer skill.

## 1. Choose what to refresh

```bash
python3 tools/coverage_report.py --stale-days 180
```

Refresh what the user named, otherwise every corpus listed as stale. Each corpus's `puller:`
field in `corpus.yaml` names its script.

## 2. Rerun

```bash
python3 pullers/<jurisdiction>/<corpus>.py
git diff --stat library/
```

If the puller exits non-zero, the source layout changed: fix the parser using the `add-corpus`
skill's steps 3-5. Do not lower the structural-count guard to make it pass unless the source's
own count really changed (a repealed section, a new article); say which in the commit message.

## 3. Read the diff

Classify every change in the document body (ignore `retrieved` lines):

- **Real amendment**: new or changed text the source shows as amended (new ordinance or
  amendment citation, changed "updated" date). Keep it, and update `as_of` to the source's
  new currency statement.
- **Parser drift**: whitespace, entity, or boundary changes from markup changes with the same
  words. Fix the puller so the output is stable, rerun, and confirm the diff is gone.
- **Lost text**: sections missing or truncated. Treat as a parser failure; do not commit.

If the only change is the `retrieved` date, still commit it: it records that the text was
checked and is current.

## 4. Validate, index, commit

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 -m pytest -q
```

Commit one corpus per commit with its `index/` changes. The message says what changed in the
law (e.g. "King County Charter: sections 230.40 and 650.30 amended by Ord. 19xxx") or that the
refresh found no changes.
