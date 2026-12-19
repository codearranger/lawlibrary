# lawlibrary

A law library for AI agents: verbatim primary law organized as a jurisdiction tree
(international > country > state > county > city), with machine-readable metadata at every level
and a generated index that tells an agent which law applies where.

It complements [claude-legal](https://github.com/codearranger/claude-legal), which drafts court
documents; lawlibrary is the reference shelf those skills (and any other agent) read from.

> **NOT LEGAL ADVICE.** These are snapshots of primary-source text for research and drafting.
> Verify against the official source named in each document before relying on it.

## What is in it

| Jurisdiction | ID | Corpus | Text |
|---|---|---|---|
| International | `int` | `un-charter` | Charter of the United Nations (Articles 1-111) |
| United States | `us` | `us-constitution` | Constitution (Preamble, Articles I-VII) and Amendments I-XXVII |
| Washington | `us/wa` | `wa-constitution` | Washington State Constitution (Articles I-XXXII, 277 sections, with amendment history) |
| King County, WA | `us/wa/king` | `king-county-charter` | King County Charter (Articles 1-9) |

Each jurisdiction also records its official sources, how its law relates to the layers above
and below it, where case law lives, which child jurisdictions are planned, and which corpora
still live in claude-legal pending migration.

## Layout

```
library/                       the jurisdiction tree (path = jurisdiction ID)
  int/jurisdiction.yaml
  int/corpora/un-charter/{corpus.yaml, charter.md}
  us/jurisdiction.yaml
  us/corpora/us-constitution/{corpus.yaml, constitution.md, amendments.md}
  us/wa/...
  us/wa/king/...
index/
  jurisdictions.json           every jurisdiction with ancestors, children, corpora (generated)
  catalog.json                 every corpus and document with paths and sources (generated)
schema/                        JSON Schemas for jurisdiction.yaml, corpus.yaml, document frontmatter
pullers/                       one script per corpus, mirroring the tree
tools/                         validate.py, build_index.py, coverage_report.py, new_jurisdiction.py,
                               new_corpus.py, templates/, shared lib/
skills/law-library/SKILL.md    the agent skill (plugin)
.claude/skills/                maintainer skills for agents that expand the library
docs/                          conventions.md, roadmap.md
```

See [docs/conventions.md](docs/conventions.md) for naming rules and file formats, and
[docs/roadmap.md](docs/roadmap.md) for the expansion plan.

## Using it from an agent

1. Read `index/jurisdictions.json`, find the place (`us/wa/king`), and take its `ancestors`
   (`us/wa`, `us`, `int`).
2. Read each layer's `hierarchy_notes` in `library/<id>/jurisdiction.yaml` to know which layer
   wins in a conflict.
3. Find the corpus in `index/catalog.json`, then grep the document for the section heading
   (`### Article I, Section 7`, `### Section 230.40`) and read only that span.
4. Cite with the document's `citation`, `source_url`, and `retrieved` date.

Without a local checkout, fetch any path from
`https://raw.githubusercontent.com/codearranger/lawlibrary/main/<path>`.

### As a Claude Code plugin

```bash
/plugin marketplace add codearranger/lawlibrary
```

```bash
/plugin install lawlibrary@lawlibrary
```

The `law-library` skill then triggers on requests like "what does the King County Charter say
about initiatives" or "quote Wash. Const. art. I, sec. 7".

## Maintaining it

```bash
pip install -r requirements.txt
```

```bash
python3 tools/validate.py            # schema + structure checks
```

```bash
python3 tools/build_index.py         # regenerate index/ (CI runs --check)
```

```bash
python3 -m pytest -q
```

See what is missing:

```bash
python3 tools/coverage_report.py
```

Refresh a corpus by running its puller, for example:

```bash
python3 pullers/us/wa/wa_constitution.py
```

Add a jurisdiction:

```bash
python3 tools/new_jurisdiction.py us/wa/king/seattle --name Seattle --level municipality --ocd-id ocd-division/country:us/state:wa/place:seattle
```

Add a corpus (stub `corpus.yaml` plus a puller skeleton):

```bash
python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type statute --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ --license-status government-open --citation RCW
```

### Maintainer skills

Agents working in this repo (Claude Code picks these up from `.claude/skills/`) can grow the
library with:

| Skill | What it does |
|---|---|
| `expand-library` | Entry point: reads the coverage report, picks the next target, routes to the others |
| `add-jurisdiction` | Researches and scaffolds a new jurisdiction at any level, with verified sources |
| `add-corpus` | Scaffolds, writes, and verifies a puller for a body of law |
| `refresh-corpus` | Re-pulls stale corpora and reviews the diff for real amendments |
| `migrate-claude-legal-corpus` | Ports a claude-legal corpus and its puller here |

Try: "expand the library", "add Seattle", "add the Revised Code of Washington", "refresh stale
corpora". See [CONTRIBUTING.md](CONTRIBUTING.md) for the full checklist.

## License

Tooling, schemas, docs, and index: MIT. Law text: see each corpus's `license` field; enacted law
and government text is generally not subject to copyright.
