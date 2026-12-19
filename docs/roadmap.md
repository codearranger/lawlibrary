# Roadmap

## Phase 1 (this release): skeleton and pipeline

- Jurisdiction tree, schemas, validator, index builder, scaffolder, pullers, CI.
- Four jurisdictions, one corpus each, pulled verbatim:
  - `int`: Charter of the United Nations
  - `us`: U.S. Constitution and Amendments I-XXVII
  - `us/wa`: Washington State Constitution
  - `us/wa/king`: King County Charter
- Installable as a Claude Code plugin with the `law-library` skill.

## Phase 2: migrate claude-legal corpora

`codearranger/claude-legal` keeps about 70 MB of verbatim law inside its plugins. Move it here so
there is one canonical copy, then have claude-legal consume lawlibrary. The
`migrate-claude-legal-corpus` maintainer skill does this one corpus at a time; its detailed map
(including the per-state table) is
[.claude/skills/migrate-claude-legal-corpus/references/migration-map.md](../.claude/skills/migrate-claude-legal-corpus/references/migration-map.md).

| claude-legal path | lawlibrary destination |
|---|---|
| `plugins/claude-legal-federal-laws/references/federal-debt-laws/` | `library/us/corpora/` split by instrument: `usc-title-15-consumer-credit/` (FDCPA, FCRA, TILA, ECOA, EFTA), `cfr-12-cfpb/` (Reg B-Z), `respa/`, `scra/`, `fha/`, `tsr/` |
| `plugins/claude-legal-federal-laws/references/federal-bankruptcy/` | `library/us/corpora/usc-title-11/` |
| `plugins/claude-legal-federal-laws/references/ada-laws/` | `library/us/corpora/ada/` (statute + 28 CFR 35/36 + 29 CFR 1630) |
| `plugins/claude-legal-federal-laws/references/ucc-model/` | `library/us/corpora/model-ucc/` (type `code`, noted as model text; each state's enacted UCC goes under the state) |
| `plugins/claude-legal-immigration-laws/references/*` | `library/us/corpora/ina/`, `cfr-8/`, `cfr-22-visas/`, `foreign-affairs-manual/`, `eoir-rules/` |
| `plugins/wa-court-docs/.../references/court-rules/` | `library/us/wa/corpora/court-rules/` (statewide) and `library/us/wa/king/corpora/` (King County local rules) |
| `plugins/wa-court-docs/.../references/wa-rcw-debt/` | `library/us/wa/corpora/rcw/` (one file per chapter, as today) |
| Other states' `<state>-law-references/references/` | `library/us/<state>/corpora/` |

Steps:

1. Port each `scripts/pull_*.py` from claude-legal into `pullers/<path>/`, switching output to
   lawlibrary frontmatter and `corpus.yaml`. The text format (verbatim, one heading per section)
   already matches.
2. Pull into lawlibrary and validate.
3. In claude-legal, replace the copied corpora with either a git submodule of lawlibrary or a
   fetch step in each `<state>-law-references` skill that reads from the lawlibrary plugin (or
   its raw GitHub URLs). Keep the existing `federal-law-references` fallback pattern.
4. Mark each `external_corpora` entry in the jurisdiction files as `migrated`, then drop it.

## Phase 3: breadth

Order by user demand, with these defaults:

1. **United States, federal**: full U.S. Code (USLM XML by title), eCFR by title, Federal Rules
   (FRCP, FRE, FRAP, FRCrP, FRBP).
2. **Washington**: full RCW, WAC, statewide court rules; King County Code and local court rules;
   Seattle (`us/wa/king/seattle`) Municipal Code and City Charter.
3. **Other U.S. states** already covered by claude-legal (OR, CA, CO, IN, NY, OH, TN, MI, AZ, ID,
   TX, GA), then the remaining states, DC, territories, and tribal nations.
4. **International**: `int/eu` (TEU, TFEU, Charter of Fundamental Rights via EUR-Lex), `int/coe`
   (European Convention on Human Rights), core UN human-rights treaties, Hague conventions
   (service, evidence, child abduction, apostille), Vienna Convention on the Law of Treaties.
5. **Other countries**: start with English-language common-law systems (`ca`, `gb`, `au`, `nz`,
   `ie`, `in`), then civil-law systems with official translations, recording `languages` and
   keeping the authentic-language text alongside any translation (`<doc>.<lang>.md`).

## Phase 4: scale

- **Packaging**: once the tree is too large for one plugin install, split the marketplace into
  per-region plugins (`lawlibrary-int`, `lawlibrary-us`, `lawlibrary-us-wa`, ...) that share the
  same tree and index format, plus a small `lawlibrary` navigator plugin that reads the index and
  fetches documents from raw GitHub URLs on demand.
- **Change tracking**: scheduled refresh workflow that re-runs pullers, records `as_of` and
  diffs, and opens a PR (the claude-legal quarterly refresh pattern).
- **Point-in-time**: keep superseded versions under `corpora/<id>/history/<as_of>/` when a source
  publishes them, so agents can answer "what did the law say on date X".
- **Cross-references**: resolve citations between corpora (`Wash. Const. art. XI, sec. 4` cited in
  the King County Charter) into links in the index.
