---
name: law-library
description: >
  Use this skill to look up verbatim primary law by jurisdiction in the
  lawlibrary corpus: treaties and international instruments, national
  constitutions, state constitutions, county and city charters, and (as
  the library grows) statutes, regulations, and court rules. Resolves a
  place ("King County", "Seattle", "Washington", "the U.S.") to its
  jurisdiction ID, walks the chain county > state > country >
  international, and quotes the governing text with its source URL and
  retrieval date. Triggers include "what does the King County Charter
  say", "Wash. Const. art. I", "Washington constitution section",
  "U.S. Constitution article", "which amendment", "UN Charter article",
  "treaty text", "laws that apply in <place>", "home rule", "does state
  law preempt the county", "law library", "primary source text".
  Defer to claude-legal state plugins for court-document drafting and
  to CourtListener / Legal Data Hunter for case law.
version: 0.1.0
---

# Law Library

> **NOT LEGAL ADVICE.** The library holds snapshots of primary-source text for research and
> drafting. Text can be out of date or incomplete. Verify against the official source named in
> each document before relying on or filing anything.

## Where the library is

All paths are relative to the plugin root, `${CLAUDE_PLUGIN_ROOT}` (two directories above this
skill's base directory). If a path is missing locally (for example the plugin was installed
without the `library/` tree), read the same path from GitHub:
`https://raw.githubusercontent.com/codearranger/lawlibrary/main/<path>`.

| File | Use |
|---|---|
| `index/jurisdictions.json` | Every jurisdiction: `id`, `name`, `level`, `parent`, `ancestors`, `children`, `children_planned`, `corpora`. Read first. |
| `index/catalog.json` | Every corpus and document: title, type, citation, `path`, `source_url`, `as_of`, `retrieved`, `status`, `license`. |
| `library/<id>/jurisdiction.yaml` | Official sources, `hierarchy_notes` (supremacy, preemption, home rule), case-law sources, `external_corpora`. |
| `library/<id>/corpora/<corpus>/corpus.yaml` | Coverage notes and what is not included. |
| `library/<id>/corpora/<corpus>/*.md` | The verbatim text, one heading per article / section. |

Jurisdiction IDs are paths: `int` (international), `us`, `us/wa`, `us/wa/king`. Countries use
ISO 3166-1 alpha-2 codes, states and provinces use the ISO 3166-2 suffix, lower levels use slugs.

## Workflow

1. **Resolve the place.** Match the user's place to a jurisdiction in `index/jurisdictions.json`
   by `name` or `id`. A city that is not in the library yet may appear in its county's
   `children_planned`; say so, then use the nearest ancestor that exists.
2. **Build the chain.** The applicable law is the jurisdiction plus its `ancestors`, for example
   `us/wa/king` -> `us/wa` -> `us` -> `int`. Read each layer's `hierarchy_notes` to explain
   which layer controls when they conflict (federal supremacy, state preemption of county
   ordinances, home rule limits, treaty self-execution).
3. **Find the corpus.** Filter `index/catalog.json` by `jurisdiction` and `type`. Check `status`
   (`complete`, `partial`, `stub`) and the corpus `coverage_notes` before saying something is
   or is not in the text.
4. **Find the section, do not read whole files.** Documents use grep-friendly headings:
   - U.S. Constitution: `## Article I`, `### Article I, Section 8`; `## Amendment XIV`,
     `### Amendment XIV, Section 1` (in `amendments.md`).
   - Washington Constitution: `### Article I, Section 7. INVASION OF PRIVATE AFFAIRS ...`.
     Each section shows current text first, then `NOTES:` with superseded versions; quote the
     current text unless the user asks about history.
   - King County Charter: `### Section 230.40. Referendum`.
   - UN Charter: `## Chapter VII: ...`, `### Article 51`.
   Grep for the heading, then read only that span.
5. **Quote and cite.** Quote the text verbatim, give the conventional citation (from the
   document frontmatter `citation`, e.g. `Wash. Const. art. I, sec. 7`), the `source_url`, and
   the `retrieved` / `as_of` date. Flag when `retrieved` is old relative to today.
6. **Fill gaps from outside, and say so.** If the needed law is not in the library:
   - Check the jurisdiction's `external_corpora` (for example claude-legal's `wa-rcw-debt/` and
     `court-rules/` for Washington statutes and court rules) and use those if installed.
   - Point to the jurisdiction's `official_sources` URLs.
   - For case law use CourtListener (U.S.) or Legal Data Hunter (international and foreign), never
     memory. Label anything not read from a primary source as unverified.

## Rules

- Never paraphrase and present it as a quote; never fill a missing section from memory.
- Do not treat a treaty as binding domestic law without checking the country layer's
  `hierarchy_notes`.
- Do not assume local law exists for a jurisdiction that is only in `children_planned`.
- Report the library's limits plainly: what layer is missing, what corpus is a stub, how old
  the snapshot is.
