# Porting an existing puller

Sometimes another project already has a script that fetches the text you want: a scraper for a
legislature's site, or a `pull_*.py` in a drafting project such as
[claude-legal](https://github.com/codearranger/claude-legal). It can save you the probing. It
cannot be dropped in, because a puller here has to pass rails the other project does not have.

## Take

- **Its catalog of targets**: the list of titles, chapters or rule sets and their addresses.
  Probe every address again. Sites move.
- **What it knows about the source**: the view that holds the whole text, the encoding, the
  gaps in the numbering, where the history lines sit.
- **Its document split**, when it is one document per title, chapter or rule set and each
  stays under the size cap.

## Replace

| Its | With |
|---|---|
| HTTP code, client names, retries | `fetch_source()`, which asks robots.txt, keeps the crawl delay and stops on a redirect to another page |
| Parallel workers | One page after another, with `delay=` |
| Browser impersonation, proxies, challenge solvers | Nothing. If the source only answers those, the corpus is a stub here. |
| File writing and its own frontmatter | `build_document()` and `write_corpus()` |
| Headings | The patterns in `heading-patterns.md`, qualified with the parent and shaped for the anchor rule |
| "The section count matches" as its only guard | `between()`, `require_handled()`, `expect_edges()`, the verbatim check, and a structural count |
| A pointer file when the source is gated | A `status: stub` corpus with `coverage_notes` |

## Do not bring

- **The other project's copy of the text.** Never copy law text from another repository into
  `library/`. Pull it from the publisher. The other copy is a cross-check and nothing more.
- **Hand-written files**: summaries, key cases, practice notes, curated excerpts. They are not
  verbatim law.
- **A mirror, because the other project used one.** Try the official source first. If only a
  mirror can be read, run the licence checklist on the mirror's own terms, list the mirror in
  `source_urls`, and say in `coverage_notes` that the text came from it and why. Often the
  honest result is a stub.
- **A grab-bag.** A directory such as "debt laws" becomes one corpus per instrument: each act
  is its own corpus, and a regulation is a separate corpus from its statute.

## Licence

The other project's licence covers its code. It says nothing about the law text or the
publisher's terms, so do `license-checklist.md` from the start. If you reuse code, keep
whatever notice its licence requires, in the puller's docstring.

## Cross-check against the other copy

After your puller has run and passed its own checks:

1. Count the units in each of your documents and in the matching file of the other copy. Count
   the unit headings themselves, because the two projects use different heading levels.
2. Explain every difference: an amendment since the other copy was made (check the live
   source), or a difference in coverage. Write coverage differences into `coverage_notes`.
3. Read three units side by side in each document. Where the two copies differ, the live
   source decides, and a difference that is not an amendment is a bug in one of the pullers.
