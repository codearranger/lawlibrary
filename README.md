# lawlibrary

A law library for AI agents. It holds verbatim primary law, filed by jurisdiction, with a
machine-readable record at every level and a generated index that tells an agent which layers
of law apply in a place and which courts serve it.

It is built for agents doing legal work for people, and it is not tied to any one agent or
product. Plain file access is enough to use it. [library/README.md](library/README.md) is the
format contract: what is here, how it is named, and how to read it safely.

> **NOT LEGAL ADVICE.** The library holds snapshots of primary-source text. A snapshot can be
> out of date or incomplete. Check the official source named in each document before relying
> on it.

## What a reader can rely on

- **The text is the source's.** Pullers fetch it from the official publisher, and a check
  refuses to write a document unless every paragraph matches the source character for
  character: letters, digits, punctuation, symbols and capitals. Nothing in the source may be
  passed over except what became a heading. Nothing is typed in, paraphrased or filled from
  memory. The check does not compare white space, and headings and list numbers are the
  library's own (`docs/conventions.md`, section 7).
- **The library says what it does not hold.** A gap is a `stub` record that points to the
  official source, a `partial` corpus says what it leaves out, and every document carries its
  source, retrieval date and what the publisher says about currency.
- **Superseded and editorial material is marked.** Amendment history, annotations and old
  versions sit under a notes heading, apart from the text in force.
- **The library's own statements cite law.** Notes on how layers of law relate, and every
  field of a court record, carry sources that the validator resolves.

## What is in it

The seed is one complete chain, from international law down to a county and its courts.

<!-- coverage tables: written by tools/build_index.py -->

| Jurisdiction | Name | Level |
|---|---|---|
| `int` | International | international |
| `us` | United States | country |
| `us/wa` | Washington | state |
| `us/wa/auburn` | Auburn | municipality |
| `us/wa/king-county` | King County | county |
| `us/wa/pierce-county` | Pierce County | county |
| `us/wa/seattle` | Seattle | municipality |
| `us/wa/snohomish-county` | Snohomish County | county |
| `us/wa/spokane-county` | Spokane County | county |
| `us/wa/walla-walla-county` | Walla Walla County | county |
| `us/wa/whitman-county` | Whitman County | county |
| `us/wa/yakima-county` | Yakima County | county |

| Court | Name | Kind |
|---|---|---|
| `us/courts/ca9` | United States Court of Appeals for the Ninth Circuit | appellate |
| `us/courts/scotus` | Supreme Court of the United States | last-resort |
| `us/courts/wawd` | United States District Court for the Western District of Washington | trial-general |
| `us/wa/courts/court-of-appeals` | Washington Court of Appeals | appellate |
| `us/wa/courts/supreme-court` | Washington Supreme Court | last-resort |
| `us/wa/king-county/courts/district-court` | King County District Court | trial-limited |
| `us/wa/king-county/courts/superior-court` | King County Superior Court | trial-general |
| `us/wa/seattle/courts/municipal-court` | Seattle Municipal Court | trial-limited |

| Corpus | Title | Status | Units |
|---|---|---|---|
| `int/corpora/un-charter` | Charter of the United Nations | complete | 111 |
| `us/corpora/ada-standards-2010` | 2010 ADA Standards for Accessible Design | complete | 126 |
| `us/corpora/cfr-title-28` | Code of Federal Regulations, Title 28: Judicial Administration | partial | 124 |
| `us/corpora/cfr-title-29` | Code of Federal Regulations, Title 29: Labor | partial | 83 |
| `us/corpora/cfr-title-36` | Code of Federal Regulations, Title 36: Parks, Forests, and Public Property | partial | 309 |
| `us/corpora/cfr-title-47` | Code of Federal Regulations, Title 47: Telecommunication | partial | 26 |
| `us/corpora/cfr-title-49` | Code of Federal Regulations, Title 49: Transportation | partial | 202 |
| `us/corpora/constitution` | Constitution of the United States | complete | 54 |
| `us/corpora/frap` | Federal Rules of Appellate Procedure | partial | 64 |
| `us/corpora/frcp` | Federal Rules of Civil Procedure | complete | 114 |
| `us/corpora/frcrp` | Federal Rules of Criminal Procedure | complete | 77 |
| `us/corpora/fre` | Federal Rules of Evidence | complete | 69 |
| `us/corpora/usc-title-28` | United States Code, Title 28: Judiciary and Judicial Procedure | complete | 806 |
| `us/corpora/usc-title-42` | United States Code, Title 42: The Public Health and Welfare | partial | 52 |
| `us/corpora/usc-title-47` | United States Code, Title 47: Telecommunications | partial | 2 |
| `us/courts/ca9/corpora/circuit-rules` | Ninth Circuit Rules | stub | 0 |
| `us/courts/scotus/corpora/rules` | Rules of the Supreme Court of the United States | stub | 0 |
| `us/courts/wawd/corpora/local-rules` | Local Rules of the United States District Court for the Western District of Washington | partial | 26 |
| `us/wa/corpora/constitution` | Constitution of the State of Washington | complete | 277 |
| `us/wa/corpora/court-rules` | Washington State Court Rules | stub | 0 |
| `us/wa/corpora/rcw` | Revised Code of Washington | partial | 1336 |
| `us/wa/king-county/corpora/charter` | King County Charter | complete | 118 |
| `us/wa/king-county/courts/district-court/corpora/local-rules` | King County District Court Local Rules | complete | 63 |
| `us/wa/king-county/courts/superior-court/corpora/local-rules` | King County Superior Court Local Rules | complete | 173 |
| `us/wa/seattle/corpora/charter` | Seattle City Charter | stub | 0 |
| `us/wa/seattle/corpora/municipal-code` | Seattle Municipal Code | stub | 0 |
| `us/wa/seattle/courts/municipal-court/corpora/local-rules` | Seattle Municipal Court Local Rules | complete | 34 |

<!-- end of coverage tables -->

A unit is one citable piece: a section, an article, a rule. A `stub` holds no text yet and
points to where the official text is published. The three tables are written by
`tools/build_index.py` from `index/`, so they cannot drift.

Each jurisdiction record also names its official sources, where its case law is published, and
the jurisdictions planned beneath it. The library holds no case law.

## Layout

```
library/                       the law, filed by jurisdiction; a path is an ID
  README.md                    the reading guide, for any agent
  int/                         international law; supranational bodies go beneath it
    jurisdiction.yaml
    corpora/un-charter/        corpus.yaml and the documents
  us/
    corpora/constitution/
    courts/wawd/               court.yaml, and corpora/ for the court's own rules
    wa/
      corpora/constitution/
      courts/supreme-court/
      king-county/
        corpora/charter/
        courts/superior-court/corpora/local-rules/
index/                         generated: jurisdictions, courts, catalog, one catalog per jurisdiction
schema/                        JSON Schemas for the four kinds of record
pullers/                       one script per corpus, mirroring the tree
tools/                         validate, build the index, report coverage, look up, scaffold
plugins/lawlibrary/            the Claude Code plugin: a skill and links to library/ and index/
.claude/skills/                maintainer skills for agents that grow the library
docs/                          conventions and roadmap
tests/
```

Every ID is a path under `library/`:

| Thing | ID |
|---|---|
| Jurisdiction | `us/wa/king-county` |
| Court | `us/wa/king-county/courts/superior-court` |
| Corpus | `us/wa/corpora/constitution` |
| Document | `us/wa/corpora/constitution/constitution` |
| Section | `us/wa/corpora/constitution/constitution#article-i-section-7` |

[docs/conventions.md](docs/conventions.md) has the full rules, and
[docs/roadmap.md](docs/roadmap.md) says where the library goes next.

## Using it from an agent

1. Find the place in `index/jurisdictions.json`. Its `applicable` list names every layer of law
   that can apply there, nearest first, and `courts_serving` names the courts.
2. For each layer, find its corpora in `index/catalog.json`, then open that layer's file under
   `index/catalog/` for the documents.
3. In a document, search for the heading of the unit you need (`### Article I, Section 7.`) and
   read from there to the next heading of the same or a higher level.
4. Quote exactly. Cite with the document's `citation`, `source_url` and `retrieved` date.
5. Say what the library does not hold.

[library/README.md](library/README.md) explains each step, each field and each mark in the
text. Read it before relying on anything here.

Without a checkout, read any path from
`https://raw.githubusercontent.com/codearranger/lawlibrary/main/<path>`.

With a checkout, a lookup tool does the heading search:

```bash
python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-i-section-7
```

```bash
python3 tools/lookup.py us/wa/king-county
```

### As a Claude Code plugin

```text
/plugin marketplace add codearranger/lawlibrary
```

```text
/plugin install lawlibrary@lawlibrary
```

The plugin is a thin adapter: the `law-library` skill plus the same `library/` and `index/`.
The skill triggers on requests like "what does the King County Charter say about initiatives",
"quote Wash. Const. art. I, sec. 7" or "which courts serve King County and what rules govern
them".

## Maintaining it

```bash
pip install -r requirements.txt
```

```bash
python3 tools/validate.py
```

```bash
python3 tools/build_index.py
```

```bash
python3 -m pytest -q
```

See what is missing:

```bash
python3 tools/coverage_report.py
```

Look at a source the way a puller will, and prove a finished unit of growth:

```bash
python3 tools/probe.py https://www.un.org/en/about-us/un-charter/full-text
```

```bash
python3 tools/check_unit.py
```

Refresh a corpus by running its puller, for example:

```bash
python3 pullers/us/wa/constitution.py
```

After any change under `library/`, `index/` or `plugins/lawlibrary/`, set today's plugin
version:

```bash
python3 tools/plugin_version.py --bump
```

[CONTRIBUTING.md](CONTRIBUTING.md) has the checklists for adding a jurisdiction, a court or a
corpus.

### Maintainer skills

Agents working in this repository pick these up from `.claude/skills/`:

| Skill | What it does |
|---|---|
| `expand-library` | The entry point. Reads the coverage report, picks the next target and routes to the others. |
| `add-jurisdiction` | Places, researches and scaffolds a jurisdiction at any level, with verified sources |
| `add-court` | Adds a court with the law behind each field: system, kind, territory, appeals, rules |
| `add-corpus` | Adds a body of law: settles the licence, probes the source, writes and verifies a puller |
| `refresh-corpus` | Pulls a corpus again and separates real amendments from parser drift |
| `delegate-work` | Splits growth into units that several agents, also cheaper models, make at the same time, each in its own worktree |
| `review-unit` | Reviews one unit before it lands: reruns the unit check and judges what no check can |
| `firecrawl` | Reads publisher pages through Firecrawl's guarded probe and puller |

Try "expand the library", "add Seattle", "add the Seattle Municipal Court", "add the Revised
Code of Washington" or "refresh stale corpora".

## Related projects

- [claude-legal](https://github.com/codearranger/claude-legal): court-document drafting plugins
  for Claude Code. It is one possible reader of this library. The library does not depend on
  it.

## License

Tooling, schemas, docs and index: MIT (see [LICENSE](LICENSE)). The copyright position of law
text differs by country and by publisher, so it is recorded for each corpus in the `license`
field of its `corpus.yaml`: status, basis, the publisher's terms, and whether a person still
has to review it. Read it before reusing the text.
