---
name: migrate-claude-legal-corpus
description: >
  Use this skill to move a reference corpus from the claude-legal
  marketplace into lawlibrary (roadmap Phase 2): "migrate the RCW",
  "move the federal debt laws into the library", "port
  pull_wa_rcw.py", "migrate claude-legal corpora", "bring the WA
  court rules over", "migrate <state> statutes". Ports one
  claude-legal scripts/pull_*.py into pullers/<jurisdiction>/ using
  tools/lib/pull.py, keeps the verbatim section text, adds lawlibrary
  frontmatter and corpus.yaml, verifies the output against the
  claude-legal copy, and marks the jurisdiction's external_corpora
  entry migrated. Does not change claude-legal. Project-scoped
  maintainer skill; not shipped in the plugin.
version: 0.1.0
---

# Migrate a claude-legal Corpus

> Project-scoped maintainer skill. claude-legal (`codearranger/claude-legal`) is read-only for this
> skill: repointing its plugins at lawlibrary is a separate task in that repo.

## 1. Get claude-legal

Use a local checkout if one exists (for example `../claude-legal`); otherwise clone it
read-only into the scratchpad. Find the source puller and output directory from
`references/migration-map.md` and claude-legal's `CLAUDE.md` ("Common commands" and
"Reference corpora at a glance").

## 2. Choose the destination

Use `references/migration-map.md` for the destination jurisdiction and corpus ID. Split
claude-legal's grab-bag directories into one corpus per instrument (FDCPA and FCRA are
different corpora under `us`; Reg F is a regulation corpus). If the destination jurisdiction
does not exist (e.g. `us/or`), run the `add-jurisdiction` skill first.

## 3. Scaffold and port

```bash
python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type statute \
  --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ \
  --license-status government-open --citation RCW
```

Then rewrite the generated puller using the claude-legal script's fetch and parse logic:

- Keep its target catalog (chapters, titles, rule sets) and source URLs, and re-probe them: they
  may have moved since claude-legal last ran.
- Replace its own HTTP and writing code with `fetch`, `write_document`, and `update_corpus`
  from `tools/lib/pull.py`; switch its User-Agent to the lawlibrary default.
- Keep its document split (claude-legal writes one file per chapter or rule set; keep that) and
  its section text exactly. Change only headings to the qualified patterns in
  `../add-corpus/references/heading-patterns.md`, and add frontmatter.
- Keep its stub fallback for key-gated or bot-gated sources (env var API keys, never committed),
  writing lawlibrary stubs instead of claude-legal pointer files.
- Hand-authored or curated files in claude-legal (for example the CA statutes it guards with
  `--overwrite-curated`, or `key-cases.md` summaries) are not verbatim law: do not migrate them.

## 4. Verify against claude-legal

Run the new puller, then compare section counts file by file with claude-legal's copy. Heading
levels differ (claude-legal often puts sections at `##`, e.g. `## RCW 19.16.250` followed by the section
title, plus a `## Contents` heading), so count the section headings, not a heading level:

```bash
grep -c '^### RCW ' library/us/wa/corpora/rcw/chapter-19.16.md
grep -c '^## RCW ' ../claude-legal/plugins/wa-court-docs/skills/wa-law-references/references/wa-rcw-debt/RCW-19_16.md
```

Section counts should match (or differ only where the source changed since claude-legal's pull
date; check those sections on the live source). Spot-read three sections in each file.

## 5. Record the migration

- In the jurisdiction's `jurisdiction.yaml`, set the matching `external_corpora` entry's
  `status: migrated` and point `notes` at the new corpus ID. Remove the entry once claude-legal
  has been repointed.
- Fill `coverage_notes` with what was migrated and anything left behind.
- `python3 tools/validate.py`, `python3 tools/build_index.py`, `python3 -m pytest -q`.
- Commit one corpus per commit. Tell the user which claude-legal paths can now be repointed.
