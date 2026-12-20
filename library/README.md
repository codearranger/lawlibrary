# Reading the library

This directory is a law library for software agents and the people who work with them. It holds
verbatim primary law, filed by jurisdiction, with a machine-readable record at every level. This
file is the format contract: what is here, how it is named, and how to read it safely. It assumes
nothing about the agent or the tool that reads it; plain file access is enough.

> **NOT LEGAL ADVICE.** The library holds snapshots of primary-source text. A snapshot can be
> out of date or incomplete. Check the official source named in each document before relying
> on it.

## The short version

1. Find the place in `index/jurisdictions.json`. Its `applicable` list names every layer of law
   that can apply there, nearest first, and `courts_serving` names the courts.
2. For each layer, find its corpora in `index/catalog.json` (filter on `jurisdiction`), then
   open `index/catalog/<layer id>.json` for the documents.
3. In a document, search for the heading of the unit you need (`### Article I, Section 7.`) and
   read from that heading to the next heading of the same or a higher level.
4. Quote exactly. Cite with the document's `citation`, `source_url` and `retrieved` date.
5. Say what the library does not hold: a `stub` corpus, a jurisdiction that is only in
   `children_planned`, a snapshot that is old, a licence that still needs review.

Paths in this file and in the index are relative to the directory that holds `library/` and
`index/`.

## Layout and IDs

Every ID is a path under `library/`. Nothing else names a thing.

| Thing | ID (example) | On disk |
|---|---|---|
| Jurisdiction | `us/wa/king-county` | `library/us/wa/king-county/jurisdiction.yaml` |
| Court | `us/wa/king-county/courts/superior-court` | `library/<id>/court.yaml` |
| Corpus owned by a jurisdiction | `us/wa/corpora/constitution` | `library/<id>/corpus.yaml` |
| Corpus owned by a court | `us/courts/wawd/corpora/local-rules` | `library/<id>/corpus.yaml` |
| Document | `us/wa/corpora/constitution/constitution` | `library/<id>.md` |
| Section of a document | `us/wa/corpora/constitution/constitution#article-i-section-7` | a heading in that file |

`corpora` and `courts` are the two reserved directory names. Every other directory is a
jurisdiction.

Naming:

- `int` is the root: international law that is not the law of any one state. Supranational
  bodies with their own law sit under it (`int/eu`).
- A country is a top-level directory named by its ISO 3166-1 alpha-2 code, lower case (`us`).
  A few territories that run their own legal order are filed the same way, under their own
  ISO 3166-1 code. So `level: country` says where an entry is filed, not that the place is a
  sovereign state; its `kind` and its `placement` note say what it is.
- A first-level subdivision uses the suffix of its ISO 3166-2 code (`us/wa`).
- Anything below that uses the place's own name with its type word, hyphenated
  (`king-county`, `orleans-parish`). The display name is `name` in its record.

## Which law applies in a place

A jurisdiction's `parent` is the directory above it (a country's parent is `int`). The parent
chain is not the whole story, so two relations sit beside it:

- `within`: jurisdictions this one lies inside without being their child. A city sits under
  its state and names its county or counties in `within`, because a city can span counties.
- `member_of`: supranational bodies the jurisdiction belongs to.

The index combines them. Each entry in `index/jurisdictions.json` has an `applicable` list,
nearest first, whose items are `{"id", "relation"}` with relation `self`, `within`, `ancestor`
or `member`. Read every layer in that list.

The list says which layers to read. It does not say which layer wins when they conflict, and a
country's place under `int` does not mean any particular treaty binds it. For that, read each
layer's `notes` with topic `hierarchy`, and the law they cite.

## The index

All four are generated from the tree and carry `"format_version": 2`.

| File | Holds |
|---|---|
| `index/jurisdictions.json` | Every jurisdiction: `id`, `name`, `level`, `kind`, `parent`, `within`, `member_of`, `applicable`, `children`, `children_planned`, codes, `corpora`, `courts`, `courts_serving`, `courts_within`, and `catalog` (the path of its catalog file, or null when it holds no corpus). |
| `index/courts.json` | Every court: `system`, `kind`, `territory`, `territory_complete`, `divisions`, `appeals_to`, and `rules` with the `status` of each rule set. |
| `index/catalog.json` | Every corpus, without its documents: `title`, `type`, `authority`, `status`, `text_status`, `license`, `source_updated`, `retrieved`, `source_urls`, and counts. |
| `index/catalog/<jurisdiction id>.json` | The documents of one jurisdiction's corpora, including corpora owned by its courts: `id`, `title`, `citation`, `path`, `text_status`, `source_url`, `source_updated`, `retrieved`, `divisions`, `units`, `bytes`. |

The index holds identity, relations and pointers. Explanations (routes of appeal, notes,
official sources, coverage notes) stay in the YAML record that each entry's `record` field
points to.

`level` is a normalized ladder for comparing across countries (`country`, `state`, `county`,
`municipality` and so on). `kind` is the jurisdiction's own term (`home rule charter county`).

## Records

**`jurisdiction.yaml`**

- `description`: what the entry covers in the library. It is not a statement of law.
- `notes`: the library's own statements about the jurisdiction's law. Each has a `topic`
  (`overview`, `lawmaking`, `hierarchy`, `courts`, `placement`, `other`), `text`, `sources` and a
  `verified` date. A source is a library reference that resolves, or the https URL of official
  text. Treat a note as a pointer to its sources, never as authority.
- `official_sources`: where the official text is published, by `kind`. Use these when the
  library does not hold what you need.
- `case_law_sources`: where decisions are published. The library holds no case law.
- `children_planned`: jurisdictions that belong beneath this one and are not in the library.
  Do not assume the library holds any law for them.

**`corpus.yaml`**

- `status`: `complete`, `partial` (some of the source is left out; `coverage_notes` says what)
  or `stub` (no text; the record points to the official source).
- `coverage_notes`: what is included and what is deliberately left out. Read it before saying
  that something is or is not in the text.
- `text_status`, `source_updated`, `currency_note`, `retrieved`: see Currency below.
- `license`: see Licence below.
- `unit_heading`: a regular expression every `###` heading in the corpus matches.
- `markup`: how the puller treated each kind of meaningful markup the source uses (links,
  struck text, italics, tables). Read it when a document contains links or notes blocks.

**`court.yaml`**: see Courts below.

## Documents

A document is one Markdown file with YAML frontmatter.

Frontmatter:

| Field | Meaning |
|---|---|
| `id`, `corpus`, `jurisdiction`, `court` | Where the document sits. `court` appears only for a court's own corpus. |
| `title`, `citation` | The title, and the conventional citation form for the document (`Wash. Const.`). |
| `type`, `language` | The corpus type, and the BCP 47 language tag of the text. |
| `text_status` | `consolidated`, `as-enacted` or `historical`. |
| `source_url` | The page the text came from. `source_urls` lists a few pages; `source_pages` counts many pages reached from `source_url`. |
| `retrieved` | The date the library fetched the text. |
| `source_updated` | The date the publisher states the text was last updated, or null when it states none. Never the retrieval date. |
| `currency_note` | What the source says about how current the text is, and any signals that disagree. |
| `source_sha256` | Fingerprint of the bounded source the text came from. |
| `verbatim` | Always true. |
| `divisions`, `units` | The number of `##` and `###` headings. |
| `notes` | Anything else a reader should know about this document. |

Body:

- One `# ` title, then a short list (citation, source, retrieval date) and a notice in a block
  quote. Read the notice: it says what the document is and how to read its marks.
- `## ` headings are divisions (articles, chapters, parts).
- `### ` headings are the citable units (sections, articles, rules). Each is qualified with its
  parent so a search finds it without context: `### Article I, Section 7. INVASION OF PRIVATE
  AFFAIRS OR HOME PROHIBITED`, `### LCR 7. Civil Motions`.
- Text under a heading is the source's text. Headings are the library's.

**Anchors.** The anchor of a heading is the slug of its text up to the first `. `, `: ` or
` - `: lower case, with each run of characters that are not letters or digits turned into one
hyphen. So the anchor survives a change of catchline.

| Heading | Anchor |
|---|---|
| `Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED` | `article-i-section-7` |
| `Section 230.40. Referendum` | `section-230-40` |
| `Chapter VII: Action with Respect to Threats to the Peace` | `chapter-vii` |
| `LGR 2(d). Judicial Day` | `lgr-2-d` |

Anchors are unique within a document across `##` and `###` headings.

**Operative text and notes.** A document uses two `####` headings and no others:

- `#### Notes (not operative text)`. Everything from this heading to the next heading of any
  level is not operative: annotations, amendment history, superseded versions, editorial
  notes, official comments. Do not quote it as the law in force.
- `#### Text`. Marks the return to operative text when no `##` or `###` heading does.

A unit can hold more than one notes block. When you quote current law, leave the notes blocks
out. When you are asked about history, say that the passage comes from the notes.

**Marks inside the text.**

- A Markdown link is a link the source itself made. What it means differs by corpus and is
  recorded in the corpus's `markup`. In the U.S. Constitution a linked passage is one that a
  later amendment changed or superseded, and the link goes to that amendment.
- `~~text~~` is text the source shows struck through.
- A numbered or lettered list item begins with the marker the source's list gives it (`1. `,
  `a. `), and a bulleted item with `- `.
- A table row is one paragraph with its cells separated by ` | `.

**What verbatim means here.** The words, spelling and punctuation are the source's. White space
is normalized to single spaces and paragraph breaks, and invisible formatting characters are
removed. Nothing is paraphrased, summarized, translated or corrected. Before a document is
written, every paragraph is compared with the source character for character, white space
aside. Headings, list markers and cell separators are the library's own and are not part of
that comparison.

A document pulled from a PDF says so in its corpus's `markup`. A PDF holds lines of type, not
paragraphs, so the paragraph breaks of such a document are the puller's reading of the page
layout, and a word the file breaks with a hyphen at the end of a line keeps the hyphen. The
characters are those that two separate PDF readers both found in the file.

## Currency

Four fields answer "how current is this text", and they mean different things.

- `text_status: consolidated` is the current text with amendments worked in. `as-enacted` is
  the original text; later changes are held separately, so read both. `historical` is text no
  longer in force.
- `source_updated` is the publisher's own statement. When it is null the publisher states no
  date.
- `currency_note` records what the source says, including signals that disagree. Where they
  disagree, treat the text as current only to the earliest of them.
- `retrieved` is when the library fetched the text. It is not the date the law was current to.

State the retrieval date when you quote, and say so when it is old.

## Licence

`license.status` in `corpus.yaml` says whether the library may hold and pass on the text:
`public-domain`, `government-open`, `permitted-with-attribution`, `restricted-pointer-only`
(the corpus holds no text, only links) or `unknown`. `license.basis` says why.

`license.needs_review: true` means a person has not yet confirmed the position. The text is
there to read, but do not redistribute it as cleared content, and say so if asked.

## Courts

A court sits under the place or government it is named for: `us/courts/wawd`,
`us/wa/courts/supreme-court`, `us/wa/king-county/courts/superior-court`.

To find the courts for a place, read `courts_serving` in its entry in
`index/jurisdictions.json`. The list goes one court system at a time, nearest system first,
and from the lowest court to the highest. Of two courts of one kind, the court of the nearest
territory comes first: a city's own court before the county's. Each item is
`{"court", "via"}`, where `via` is the part of the court's territory that covers the place. A court that sits in divisions also has
`divisions`: the divisions that serve the place. An empty `divisions` list means the court
serves the place and the library cannot say through which division, so read the court record.
`courts_within` lists courts that serve only a part of the jurisdiction (a county's trial
courts, seen from the state).

`court.yaml` fields:

- `system`: the jurisdiction whose judicial power the court exercises. A county's superior
  court in Washington is a state court: `us/wa`.
- `kind`: `last-resort`, `appellate`, `trial-general`, `trial-limited`, `specialized`,
  `tribunal`.
- `territory`: the jurisdictions the court serves, limited to those the library holds.
  `territory_complete: false` means the court also serves places the library does not hold;
  `territory_note` names them. A missing place is not evidence that the court does not serve
  it.
- `divisions`: each with its own `territory` and `territory_note`.
- `appeals_to`: where review is sought, most usual first, with the `route` and its limits.
- `rules`: the rule sets that govern practice in the court, most specific first, with the
  `scope` of each. A court's own rules are a corpus under the court. Check each rule set's
  `status` in `index/courts.json`: a `stub` means the library points to the rules and does
  not hold them.
- `official_sources`: the court's site, rules, orders, e-filing, forms, fees, calendar,
  directory, opinions.
- `authority`: the law that supports `system`, `kind`, `territory`, `divisions`, `appeals_to`
  and `rules`. Every statement of law in a court record is backed by an entry here.
- `notes`: sourced, dated statements, like a jurisdiction's.
- `verified`: the date the record was last checked against its sources.

A court's own procedures are corpora owned by the court: local rules, general and standing
orders, practice guides, form indexes, fee schedules.

## What the library says in its own voice

Three kinds of statement are not law text, and each is marked:

- `description` fields say what an entry covers. They state no law.
- `notes` and `authority` entries state law in the library's words. Each cites sources and a
  date. Quote the source, not the note.
- Headings, the title block and the notice at the top of a document are the library's.

Everything else in a document is the source's text.

## Rules for using the text

- Quote; do not paraphrase and present it as a quotation. Do not fill a gap from memory.
- Cite the unit with the document's `citation`, and give `source_url` and `retrieved`.
- Leave notes blocks out of a quotation of current law.
- Before saying the law is silent, check the corpus `status` and `coverage_notes`. A missing
  section in a `partial` corpus proves nothing.
- A jurisdiction that appears only in `children_planned` has no law in the library. Use the
  nearest layer that exists and say what is missing.
- When the library does not hold what you need, go to the layer's `official_sources`, and to
  `case_law_sources` for decisions. Label anything you did not read in a primary source as
  unverified.

## With a checkout of the repository

The repository has a lookup tool that does the heading search for you:

```bash
python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-i-section-7
```

```bash
python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-i-section-7 --no-notes
```

```bash
python3 tools/lookup.py us/wa/corpora/constitution/constitution
```

The first prints the unit, the second leaves out its notes blocks, and the third prints the
document's frontmatter and its headings with their anchors. Given a jurisdiction, court or
corpus ID it prints that record.
