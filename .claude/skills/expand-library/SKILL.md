---
name: expand-library
description: >
  Use this skill when asked to grow the lawlibrary repo: "expand the
  library", "what should we add next", "add <place>'s law", "add
  Seattle", "add Oregon", "add the EU treaties", "fill in the gaps",
  "work the roadmap", "keep building the library". It is the entry
  point for maintainer agents. It reads the coverage report, picks the
  next target (the user's request first, then docs/roadmap.md order),
  and routes the work to add-jurisdiction, add-corpus, refresh-corpus,
  or migrate-claude-legal-corpus, one jurisdiction or one corpus per
  commit, with validation and a rebuilt index before every commit.
  Project-scoped maintainer skill; not shipped in the plugin.
version: 0.1.0
---

# Expand the Library

> Project-scoped skill for agents maintaining `codearranger/lawlibrary`. It changes the repo; it
> is not the end-user `law-library` skill in `skills/`.

Read `CLAUDE.md` and `docs/conventions.md` once per session before changing anything.

## 1. See what is missing

```bash
python3 tools/coverage_report.py            # or --json
```

It lists stub/partial corpora, planned jurisdictions not yet created, claude-legal corpora not
yet migrated, stale corpora, jurisdictions with no corpora, and metadata still containing TODO.

## 2. Pick the target

1. What the user asked for, if anything. Map a place to its jurisdiction ID with
   `index/jurisdictions.json`; if it is not there, its parent chain tells you what to create first
   (Seattle needs `us/wa/king`, which exists; Portland needs `us/or` and `us/or/multnomah`).
2. Otherwise, finish what is started before starting new work: **unfinished metadata** first,
   then **stub/partial corpora**, then **stale corpora**.
3. Then follow `docs/roadmap.md` phase order: migrate claude-legal corpora (Phase 2), then
   breadth (Phase 3).

State the target and why in one line before starting.

## 3. Route

| Target | Skill |
|---|---|
| Jurisdiction that does not exist (in `children_planned` or requested) | `add-jurisdiction`, then `add-corpus` for its founding document (constitution, charter) |
| Body of law for an existing jurisdiction | `add-corpus` |
| `external_corpora` entry pointing at claude-legal | `migrate-claude-legal-corpus` |
| Stale corpus or a source that changed | `refresh-corpus` |
| Stub corpus whose source was unreachable before | `add-corpus` step 2 onward (probe again) |

Create parents before children. A jurisdiction is not done until it has at least one corpus or a
stub corpus that records where its law is published.

## 4. Commit discipline

For every unit of work (one jurisdiction, or one corpus):

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 -m pytest -q
```

All three must pass. Commit the library change, its puller, and `index/` together. Update the
README "What is in it" table when a corpus reaches `complete` or `partial`. Bump
`.claude-plugin/plugin.json` `version` (minor) when corpora are added, as CLAUDE.md says.

Work on the session's development branch and open or update a pull request; never push to
`main`.

## Hard rules

- Never hand-type, paraphrase, or "fill in from memory" law text. If a source cannot be pulled,
  leave a `status: stub` corpus with its `source_urls` and say why in `coverage_notes`.
- Never commit text whose license is `restricted-pointer-only`.
- Never bypass bot protection, logins, paywalls, or terms of use to fetch text.
- Stop and report to the user when the next step needs a judgment you cannot verify (a
  license you cannot determine, two sources that disagree on the text).
