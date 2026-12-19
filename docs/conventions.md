# Conventions

These rules keep the library navigable as it grows from four jurisdictions to every country.
`tools/validate.py` enforces the ones marked **(enforced)**.

## 1. The jurisdiction tree

```
library/
  int/                          international layer (root of the hierarchy)
    jurisdiction.yaml
    corpora/<corpus-id>/...
    eu/                         supranational bodies live under int/
  us/                           a country (ISO 3166-1 alpha-2, lowercase)
    jurisdiction.yaml
    corpora/<corpus-id>/...
    wa/                         first-level subdivision (ISO 3166-2 suffix, lowercase)
      jurisdiction.yaml
      corpora/...
      king/                     lower levels: lowercase ASCII slug
        jurisdiction.yaml
        corpora/...
        seattle/
```

- A jurisdiction directory contains `jurisdiction.yaml`, an optional `corpora/` directory, an
  optional `README.md`, and child jurisdiction directories. Nothing else. **(enforced)**
- `corpora` is the only reserved directory name, so any child code is safe.
- The **jurisdiction ID is its path** under `library/`: `us/wa/king`. **(enforced: `id` must
  equal the path)**
- Path segments are lowercase `a-z`, `0-9`, and `-`. **(enforced by schema)**

### Choosing a directory name

| Level | Rule | Examples |
|---|---|---|
| International root | `int` | `int` |
| Supranational body | short lowercase acronym under `int/` | `int/eu`, `int/coe`, `int/au` |
| Country | ISO 3166-1 alpha-2, lowercase | `us`, `ca`, `gb`, `de`, `in` |
| First-level subdivision | ISO 3166-2 code after the hyphen, lowercase | `us/wa` (US-WA), `ca/on` (CA-ON), `de/by` (DE-BY) |
| County, district, region | lowercase name slug, drop the generic word | `us/wa/king` (King County), `gb/eng/kent` |
| Municipality | lowercase name slug | `us/wa/king/seattle` |
| Tribal nation | slug under the country it is recognized by, with `level: tribal` | `us/tulalip` |
| Special district | slug under the jurisdiction that created it | `us/wa/king/port-of-seattle` |

Where a city spans several counties, put it under the county that holds its seat of government
and list it in the other counties' `children_planned` with a note.

### Parent links (enforced)

- `int` has `parent: null` and `level: international`.
- Top-level directories other than `int` have `parent: int` and `level: country` or
  `supranational`. Countries sit beside `int` on disk to keep paths short, but logically sit
  under it.
- Every other jurisdiction's `parent` is its containing directory.

The index's `ancestors` list follows `parent`, so `us/wa/king` resolves to
`[us/wa, us, int]`.

## 2. `jurisdiction.yaml`

Schema: `schema/jurisdiction.schema.json`. Key fields:

| Field | Notes |
|---|---|
| `id`, `name`, `official_name` | `id` equals the path. |
| `level` | `international`, `supranational`, `country`, `state`, `province`, `territory`, `region`, `county`, `municipality`, `special-district`, `tribal`. |
| `parent` | See above. |
| `iso_code` | Uppercase ISO 3166-1 / 3166-2 code (`US`, `US-WA`). |
| `ocd_id` | Open Civic Data division ID (`ocd-division/country:us/state:wa/county:king`). Use it to cross-reference other civic datasets. |
| `fips_code` | U.S. only. |
| `legal_system` | `common-law`, `civil-law`, `mixed`, `religious`, `customary`, `international-law`. |
| `languages` | BCP 47 tags of the official law text. |
| `hierarchy_notes` | How this layer's law relates to its parent and children: supremacy, preemption, home rule, treaty incorporation. Agents read this to resolve conflicts between layers. |
| `official_sources` | Authoritative publishers, each with `kind` (constitution, legislation, regulations, courts, court-rules, gazette, treaties, charter, code, portal, other). |
| `case_law_sources` | Pointers only. Case law is retrieved on demand (CourtListener, Legal Data Hunter), not snapshotted. |
| `children_planned` | Jurisdictions not yet created, so agents can say "not in the library yet" instead of guessing. |
| `external_corpora` | Law for this jurisdiction that lives elsewhere today (for example in claude-legal) and its migration status. |

## 3. Corpora

A corpus is a coherent body of text from one source: a constitution, a code, a rule set, a
treaty. Directory: `library/<jurisdiction>/corpora/<corpus-id>/`.

- `corpus-id` is a lowercase slug that is unique within the jurisdiction and readable on its own:
  `us-constitution`, `wa-constitution`, `king-county-charter`, later `rcw`, `wac`, `usc-title-15`.
- `corpus.yaml` (schema: `schema/corpus.schema.json`) records `type`, `authority`,
  `source_urls`, `license`, `as_of`, `retrieved`, `puller`, `status`, `coverage_notes`, and
  `documents`. **(enforced: `id` equals the directory, `jurisdiction` equals the containing
  jurisdiction, every listed document exists and every `.md` file is listed, `puller` exists)**
- `status`: `complete` (whole instrument), `partial` (some titles or chapters), `stub` (metadata
  and pointers only, no text yet).
- `license.status`: `public-domain`, `government-open`, `permitted-with-attribution`,
  `restricted-pointer-only` (keep only metadata and links; never commit the text), `unknown`.
- `coverage_notes` says what is deliberately left out, so an agent can tell "not in the law"
  from "not in our copy".

### Splitting large instruments

Keep one file per instrument while it stays under about 1 MB. Above that, split one file per
title, chapter, or part (`title-15.md`, `chapter-19.16.md`), using subdirectories if needed.
Agents grep headings, so file size matters less than heading quality.

## 4. Documents

Each document is Markdown with YAML frontmatter (schema: `schema/document.schema.json`):

```yaml
---
id: us/wa/wa-constitution/constitution     # <jurisdiction>/<corpus>/<file stem>  (enforced)
title: Constitution of the State of Washington
citation: Wash. Const.
jurisdiction: us/wa                         # (enforced)
corpus: wa-constitution                     # (enforced)
type: constitution
source_url: https://leg.wa.gov/...
retrieved: '2026-12-19'
as_of: As published by the Legislature on 2026-12-19
verbatim: true
language: en
sections: 277
---
```

Body layout:

1. `# Title`, then a short bullet list (citation, source, retrieved, counts).
2. A blockquote saying the text is verbatim and is not legal advice.
3. `##` for the top division (Article, Chapter, Title, Part).
4. `###` for each citable unit, **qualified with its parent** so a grep lands on it without
   context: `### Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED`,
   `### Amendment XIV, Section 1`, `### Section 230.40. Referendum`, `### § 1692g. Validation of debts`.
5. The text under each heading exactly as published. Headings are ours; text is theirs. Do not
   fix typos, modernize spelling, or summarize.

## 5. Pullers

- One script per corpus under `pullers/`, mirroring the jurisdiction path:
  `pullers/us/wa/wa_constitution.py`.
- Use `tools/lib/pull.py` (`fetch`, `html_to_paragraphs`, `split_by_headings`, `write_document`,
  `update_corpus`). Standard library plus PyYAML only.
- Identify as `lawlibrary/0.1 (+https://github.com/codearranger/lawlibrary)`; fetch
  sequentially or with low concurrency; respect robots and terms of use.
- **Fail loudly instead of writing bad text**: each puller checks a structural count (articles,
  sections) and exits non-zero without writing if the page layout changed.
- If a source blocks automated access, commit a `status: stub` corpus with `source_urls`, and
  never hand-type law text into the library.

## 6. Index

`tools/build_index.py` writes `index/jurisdictions.json` and `index/catalog.json`. They are
deterministic and committed; CI runs `--check` so a stale index fails the build. Agents read the
index first and the tree second.
