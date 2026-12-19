# Contributing

Agents: use the maintainer skills in `.claude/skills/` (`expand-library` is the entry point;
`add-jurisdiction`, `add-corpus`, `refresh-corpus`, `migrate-claude-legal-corpus`). They expand
the checklists below. `python3 tools/coverage_report.py` lists what is missing.

Read [docs/conventions.md](docs/conventions.md) first. The short version: path is identity,
text is verbatim, headings are grep-friendly, and every file is described by metadata the
validator checks.

## Add a jurisdiction

1. Make sure the parent exists (`library/us/wa/king/` before `library/us/wa/king/seattle/`).
2. Scaffold it:
   ```bash
   python3 tools/new_jurisdiction.py us/wa/king/seattle --name Seattle --level municipality --ocd-id ocd-division/country:us/state:wa/place:seattle
   ```
3. Fill in `official_sources`, `summary`, and `hierarchy_notes` (how this layer's law yields to or
   overrides its parent and children). Replace the TODO text.
4. Remove the entry from the parent's `children_planned`.
5. Run `python3 tools/validate.py` and `python3 tools/build_index.py`.

## Add a corpus

1. Scaffold the stub `corpus.yaml` and a puller skeleton:
   ```bash
   python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type statute --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ --license-status government-open --citation RCW
   ```
   Confirm the license allows storing the text; if not, use `restricted-pointer-only` (no puller
   is generated) and stop here.
2. Fill in the TODOs in `pullers/<jurisdiction>/<corpus_id>.py`, modeled on an existing puller.
   It must:
   - fetch only from the official source (or a documented mirror when the official site blocks
     automated access);
   - check a structural count and exit non-zero without writing if the layout changed;
   - write documents with frontmatter via `write_document`, and update `corpus.yaml` via
     `update_corpus` (`retrieved`, `as_of`, `status`, `documents`).
3. Run it and read a sample of the output against the source.
4. Run `python3 tools/validate.py`, `python3 tools/build_index.py`, and `python3 -m pytest -q`.

## Refresh a corpus

Run its puller, review the diff (text changes should match real amendments), rebuild the index,
and commit the corpus and `index/` together.

## Rules

- Never hand-type or paraphrase law text into `library/`. If it cannot be pulled, leave a stub.
- Never commit text whose license is `restricted-pointer-only`.
- Keep each commit to one jurisdiction or one corpus where practical.
- Bump `version` in `.claude-plugin/plugin.json` (and `metadata.version` in
  `.claude-plugin/marketplace.json` for listing changes) when skills or corpora are added, and the
  skill's `version:` when `skills/law-library/SKILL.md` changes.
