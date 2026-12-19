---
name: add-corpus
description: >
  Use this skill to add a body of law to an existing lawlibrary
  jurisdiction: a constitution, charter, treaty, statute or code,
  regulations, court rules, or ordinances. Triggers include "add the
  RCW", "pull the Oregon constitution", "add the Seattle charter",
  "add the ECHR", "add court rules for <court>", "write a puller for
  <source>", "add <law> to the library". Scaffolds corpus.yaml and a
  puller with tools/new_corpus.py, probes the official source, writes
  the parser on tools/lib/pull.py with grep-friendly qualified
  headings and a structural-count guard, checks the license, runs the
  puller, spot-checks the text against the source, validates, and
  rebuilds the index. Leaves a stub (never hand-typed text) when the
  source cannot be pulled. Project-scoped maintainer skill; not
  shipped in the plugin.
version: 0.1.0
---

# Add a Corpus

> Project-scoped maintainer skill. Rules: `docs/conventions.md` sections 3-5. Working examples:
> `pullers/int/un_charter.py` (one HTML page, h2/h3), `pullers/us/us_constitution.py` (three
> pages merged into two documents), `pullers/us/wa/wa_constitution.py` (large page, qualified
> section headings, amendment history), `pullers/us/wa/king/king_county_charter.py`
> (Word-exported HTML, windows-1252, paragraph-pattern parsing).

## 1. Decide scope and license

- Pick the corpus ID (lowercase slug, readable on its own: `rcw`, `usc-title-15`,
  `seattle-charter`, `echr`) and its `type` (see `schema/corpus.schema.json`).
- Decide the license with `references/license-checklist.md`. If it is
  `restricted-pointer-only`, scaffold the stub (step 2), fill `coverage_notes`, and stop: no
  puller and no text.
- Large codes: plan one document per title or chapter (see "Splitting" in
  `docs/conventions.md`); a `partial` corpus that covers the most-used chapters is fine if
  `coverage_notes` lists them.

## 2. Scaffold

```bash
python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type statute \
  --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ \
  --license-status government-open --citation RCW
```

This writes `library/<jurisdiction>/corpora/<id>/corpus.yaml` (`status: stub`) and
`pullers/<jurisdiction>/<id>.py` from `tools/templates/puller_template.py`.

## 3. Probe the source before writing the parser

Follow `references/puller-lessons.md`. Save the page in the scratchpad, then find:

- where the law text starts and ends (exclude nav, sidebars, footers, indexes);
- which tags or text patterns mark the top division and the citable unit;
- the true count of units (articles, sections, rules), to use as the guard;
- the encoding, pagination, and any "show all" view;
- the source's own currency statement ("updated", release point) for `as_of`.

## 4. Write the parser

- Use `fetch`, `html_to_paragraphs`, `split_by_headings`, `strip_tags`, `write_document`,
  `update_corpus`, `verbatim_notice` from `tools/lib/pull.py`. Standard library plus PyYAML
  only. Add a helper to `tools/lib/pull.py` only if two pullers need it.
- Headings follow `references/heading-patterns.md`: `##` for the top division, `###` for each
  citable unit qualified with its parent.
- Text under headings is verbatim. Do not fix typos, normalize spelling, drop history notes, or
  summarize. Keep enumerations' numbers and letters.
- Set `MIN_SECTIONS` (or an exact count) from step 3 so a layout change makes the puller exit 1
  without writing.
- Replace every TODO in the puller docstring, and set `coverage_notes` in `corpus.yaml` to say
  what is left out.

## 5. Run and check

```bash
python3 pullers/<jurisdiction>/<id>.py
```

- Read the first and last 50 lines and three random sections; compare each with the source
  page word for word. Check the end boundary (no footer, share buttons, or site index leaked in).
- Confirm the heading count matches the source's count.
- `grep -c '^### '` on the output and grep two known citations to make sure they land.

## 6. Validate, index, commit

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 -m pytest -q
python3 tools/coverage_report.py   # the corpus must not appear under TODO or stub
```

Commit the corpus directory, the puller, and `index/` together. Add the corpus to the README
"What is in it" table. Bump `.claude-plugin/plugin.json` `version` (minor).

## If the source cannot be pulled

Bot-gated, JavaScript-only, login-walled, or PDF-only with no usable text layer: keep the stub,
set `coverage_notes` to say what blocked it and what was tried, keep `puller:` pointing at the
script if it can work from another network, and move on. Never type or paste the text in by hand.
