---
name: law-library
description: >
  Use this skill to look up verbatim primary law and court information by
  place in the lawlibrary corpus: treaties, constitutions, charters, court
  rules, and (as the library grows) statutes, regulations and ordinances.
  It resolves a place ("King County", "Seattle", "Washington", "the U.S.")
  to its jurisdiction, lists every layer of law that can apply there and
  the courts that serve it, and quotes the governing text with its
  citation, source URL and retrieval date. Triggers include "what does the
  King County Charter say", "Wash. Const. art. I", "U.S. Constitution
  article", "which amendment", "UN Charter article", "local rule", "LCR 7",
  "which court hears this", "where does an appeal go", "what rules govern
  this court", "laws that apply in <place>", "home rule", "does state law
  preempt the county", "law library", "primary source text". The library
  holds no case law; it points to where decisions are published.
version: 0.2.0
---

# Law Library

> **NOT LEGAL ADVICE.** The library holds snapshots of primary-source text. A snapshot can be
> out of date or incomplete. Check the official source named in each document before relying
> on it or filing anything.

## Where the library is

Paths are relative to the plugin root, `${CLAUDE_PLUGIN_ROOT}` (two directories above this
skill's base directory). If a path is missing locally, read the same path from
`https://raw.githubusercontent.com/codearranger/lawlibrary/main/<path>`.

**Read `library/README.md` first.** It is the reading guide: how IDs work, what each index
field and record field means, how a document is laid out, and which parts of a document are
not operative text. This skill is the short route through it.

| File | Use |
|---|---|
| `index/jurisdictions.json` | Every jurisdiction, with `applicable` (the layers of law for that place) and `courts_serving`. Read first. |
| `index/courts.json` | Every court: system, kind, territory, divisions, where appeals go, rule sets and whether the library holds them. |
| `index/catalog.json` | Every corpus: type, status, licence, currency. |
| `index/catalog/<jurisdiction id>.json` | The documents of one jurisdiction, with paths. |
| `library/<id>/jurisdiction.yaml`, `court.yaml`, `corpus.yaml` | The full record behind an index entry: sourced notes, official sources, coverage notes. |
| `library/<corpus id>/<document>.md` | The verbatim text. |

Every ID is a path under `library/`: `us/wa/king-county` (jurisdiction),
`us/wa/king-county/courts/superior-court` (court), `us/wa/corpora/constitution` (corpus),
`us/wa/corpora/constitution/constitution#article-i-section-7` (a section of a document).

## Workflow

1. **Resolve the place.** Match it to an entry in `index/jurisdictions.json` by `name` or
   `id`. A place the library does not hold may be listed in a `children_planned`; say so and
   use the nearest jurisdiction that exists.
2. **List the layers.** The entry's `applicable` list is every jurisdiction whose law can
   apply there, nearest first (`us/wa/king-county`, `us/wa`, `us`, `int`). The list does not
   say which layer wins. For that, read each layer's `notes` with topic `hierarchy` in its
   `jurisdiction.yaml`, and the law those notes cite.
3. **Find the courts, when the question is about procedure.** `courts_serving` lists them one
   system at a time, lowest court first. For each court, `index/courts.json` gives where
   appeals go and its `rules`; a rule set with status `stub` is not in the library, so use the
   court's `official_sources` in `court.yaml`.
4. **Find the corpus.** Filter `index/catalog.json` by `jurisdiction` and `type`. Check
   `status` (`complete`, `partial`, `stub`) and read `coverage_notes` in `corpus.yaml` before
   saying something is or is not in the text.
5. **Find the unit. Do not read whole files.** Every citable unit is a `###` heading
   qualified with its parent, so a search finds it:
   - `### Article I, Section 8` and `### Amendment XIV, Section 1` (U.S. Constitution)
   - `### Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED` (Washington)
   - `### Section 230.40. Referendum` (King County Charter)
   - `### Article 51` (UN Charter)
   - `### LCR 7. Civil Motions` (King County Superior Court local rules)

   Search for the heading, then read from it to the next heading of the same or a higher
   level. The corpus's `unit_heading` gives the exact pattern.
6. **Keep operative text and notes apart.** Everything from a
   `#### Notes (not operative text)` heading to the next heading is annotation, amendment
   history or superseded text. Leave it out when you quote the law in force. In the U.S.
   Constitution a linked passage is one a later amendment changed; read the amendment.
7. **Quote and cite.** Quote exactly. Give the document's `citation` with the unit, the
   `source_url`, and the `retrieved` date. `retrieved` is when the library fetched the text,
   not the date the law was current to: read `text_status`, `source_updated` and
   `currency_note`, and say so when the snapshot is old.
8. **Say what is missing.** When the library does not hold what you need, point to the layer's
   `official_sources`, and to `case_law_sources` for decisions. Label anything you did not
   read in a primary source as unverified.

## Rules

- Never paraphrase and present it as a quotation. Never fill a missing section from memory.
- A `notes` or `authority` entry in a record is the library's own statement with sources.
  Quote the source, not the note.
- A country's place under `int` does not mean a treaty binds it. Check the treaty's parties
  and the country's own law.
- `territory_complete: false` on a court means it also serves places the library does not
  hold. A missing place is not evidence that the court does not serve it.
- A corpus whose licence has `needs_review: true` is there to read. Do not redistribute its
  text as cleared content.
- Report the library's limits plainly: which layer is missing, which corpus is a stub or
  partial, how old the snapshot is.
