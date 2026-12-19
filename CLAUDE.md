# CLAUDE.md

Guidance for Claude Code when maintaining this repository.

## What this repo is

`lawlibrary` is a reference corpus of verbatim primary law organized as a jurisdiction tree, for
agents to read. It is also a Claude Code marketplace with one plugin (`lawlibrary`, source `./`)
that ships the `law-library` skill. It complements `codearranger/claude-legal` (court-document
drafting plugins), whose embedded corpora are scheduled to migrate here (docs/roadmap.md,
Phase 2).

> **NOT LEGAL ADVICE.** Library content is a research and drafting aid; verify against the
> official source before relying on it.

## Architecture in four rules

1. **Path is identity.** `library/us/wa/king/` is jurisdiction `us/wa/king`. Countries are
   ISO 3166-1 alpha-2, first-level subdivisions the ISO 3166-2 suffix, lower levels slugs.
   Top-level countries have `parent: int`; `int` is the root.
2. **Metadata at every level.** `jurisdiction.yaml` per jurisdiction, `corpus.yaml` per corpus,
   YAML frontmatter per document, each with a JSON Schema in `schema/`.
3. **Text is verbatim; headings are ours.** Pullers fetch from official sources, add
   grep-friendly headings qualified with their parent (`### Article I, Section 7. ...`), and never
   alter the text. Never hand-type law text; leave a `status: stub` corpus instead.
4. **The index is generated and committed.** `index/jurisdictions.json` and `index/catalog.json`
   come from `tools/build_index.py`; CI fails if they are stale.

Full rules: docs/conventions.md.

## Commands

```bash
pip install -r requirements.txt
python3 tools/validate.py                 # must pass
python3 tools/build_index.py              # regenerate index/ after any library change
python3 tools/build_index.py --check      # what CI runs
python3 -m pytest -q
python3 tools/coverage_report.py          # what is missing: stubs, planned jurisdictions, unmigrated, stale, TODOs
python3 tools/new_jurisdiction.py <id> --name <Name> --level <level> [--iso-code X] [--ocd-id ...]
python3 tools/new_corpus.py <jurisdiction> <corpus-id> --title ... --type ... --authority ... --source-url ... --license-status ...
python3 pullers/int/un_charter.py
python3 pullers/us/us_constitution.py
python3 pullers/us/wa/wa_constitution.py
python3 pullers/us/wa/king/king_county_charter.py
```

## Maintainer skills

Project-scoped skills in `.claude/skills/` drive library growth. They are tooling for agents
working on this repo and do not ship in the plugin (the plugin's skills live in `skills/`).

| Skill | Use it to |
|---|---|
| `expand-library` | Start here: read the coverage report, pick the next target, route to the others |
| `add-jurisdiction` | Add a country, state, county, city, tribal nation, or supranational body |
| `add-corpus` | Add a body of law with a puller (scaffold, probe, parse, guard, verify) |
| `refresh-corpus` | Re-pull stale corpora and separate real amendments from parser drift |
| `migrate-claude-legal-corpus` | Port a claude-legal corpus and its puller here (roadmap Phase 2) |

## When changing things

- After running a puller or editing anything under `library/`: run `tools/validate.py`, then
  `tools/build_index.py`, and commit `index/` with the change.
- New jurisdiction: use `tools/new_jurisdiction.py`, fill `official_sources` and
  `hierarchy_notes`, remove it from the parent's `children_planned`.
- New corpus: follow CONTRIBUTING.md; record license and `coverage_notes` honestly.
- Maintainer skill changes (`.claude/skills/*/SKILL.md`): same frontmatter rules; bump the
  skill's `version:`; no plugin version bump.
- Skill changes: `skills/law-library/SKILL.md` frontmatter `name` must equal the directory;
  description at most 1024 characters; bump its `version:`. Bump `.claude-plugin/plugin.json`
  `version` when corpora or skills are added.
- Keep `README.md`'s "What is in it" table in step with `index/catalog.json`.
- Pullers use only the standard library plus PyYAML (`tools/lib/pull.py`), identify with the
  lawlibrary User-Agent, and refuse to write when a structural count looks wrong.
