# Puller lessons

Adapted from claude-legal's `.claude/skills/scaffold-state-plugin/references/puller-design-lessons.md`
and from writing the four seed pullers here.

## Probe first, then write

- Download the page once into the scratchpad and work from the file while developing; fetch live
  only for the final run.
- Never trust URL patterns, section numbering, or JSON shapes from memory or secondary sources.
  Print the headings you will split on and count them before writing the parser.
- Look for a "show all", "print", "full text", or bulk-download view. leg.wa.gov's constitution
  needs `?showall=true`; uscode.house.gov and ecfr.gov offer XML that is far easier than HTML.
- Numbering skips. Codes have reserved and repealed sections and chapters (RCW 4.04 then 4.08;
  I.R.C.P. Rule 6 is reserved). Derive the list from the source's own index, never by counting.

## Boundaries

- Cut to the law text with two markers (start and end) and fail if either is missing. The UN
  page's first draft leaked the site footer because the end marker was wrong; checking the last
  lines of the output caught it.
- Exclude navigation, tables of contents, subject indexes, and disposition tables, and say so in
  `coverage_notes`.
- Keep what the source publishes as part of the text: amendment histories, ordinance citations
  in parentheses, notes that say which clause was superseded.

## Encodings and markup

- Read the charset; Word-exported HTML is often windows-1252 (King County). `fetch(url,
  encoding="cp1252")` when the header lies.
- `html_to_paragraphs` turns block tags into paragraphs, collapses whitespace, converts
  `&nbsp;`, and numbers `<ol>` items (lettered for lower-alpha lists). Check that enumerations
  kept their numbers.
- When heading and body share one paragraph in the source, split once at the first sentence end
  and keep the rest as body (see `king_county_charter.py`).
- PDFs: use `pdftotext -layout` only when no HTML/XML exists, and check hyphenation and page
  headers did not leak into the text.

## Fail loudly

- Every puller checks a structural count (exact for fixed instruments like constitutions and
  treaties, a floor for codes that grow) and exits non-zero without writing on a mismatch.
- Never write partial output over a complete corpus. Write documents only after the whole parse
  succeeded.

## Be polite and lawful

- Identify with `lawlibrary/0.1 (+https://github.com/codearranger/lawlibrary)` (the `fetch`
  default). Fetch sequentially or with at most a few workers, with a short sleep between
  requests for multi-page sources.
- Respect robots.txt and terms of use. If a site is behind bot protection (Cloudflare challenge,
  Akamai, JavaScript-only rendering), do not impersonate browsers or route around it: leave a
  stub and note the block. A documented official mirror or bulk API is fine.
- No API keys in code. If an official API needs a key, read it from an environment variable and
  write a stub when it is absent (claude-legal's NY and Indiana pullers do this).

## Large codes

- One document per title or chapter, named by its citation (`chapter-19.16.md`, `title-15.md`),
  in subdirectories when there are hundreds.
- Put a manifest of what was pulled in `corpus.yaml` `documents`; the validator checks it
  against the files on disk.
- Start `partial` with the most-used chapters and list them in `coverage_notes`.
