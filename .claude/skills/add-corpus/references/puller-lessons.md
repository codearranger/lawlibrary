# Puller lessons

What has gone wrong while writing the pullers in this repository, and the habit that prevents
each. Every item is something that happened, not a guess.

## A count can pass while the text is wrong

- **The footer leak.** A first draft of the UN Charter puller read to the end of the page when
  its end marker was wrong. The article count was still 111. Now `between()` requires both
  markers, and `expect_edges()` checks how the text begins and ends.
- **Superseded text read as current.** In the Washington Constitution about two fifths of the
  page is history: every superseded version of a section, set in italics after a "NOTES:"
  line. A parser that only split at headings put a 1904 text beside the current one. The
  count of sections was right the whole time.
- **Links that carry law.** The National Archives marks the passages of the U.S. Constitution
  that later amendments changed by making them links. A text extractor that drops links drops
  that signal. The markup census exists for this: you cannot run a puller until you have said
  what each kind of tag marks in this source.

Habit: a structural count is necessary and never enough. Read the output against the page.

## Probe before you write

- Never trust a URL pattern, a numbering scheme or a page layout from memory. Print the
  headings you will split on and count them.
- Look for the view that holds everything. The Washington Constitution page serves the whole
  text only when the address carries `?showall=true`.
- Numbering skips. Codes and rule sets have reserved, repealed and rescinded units. Take the
  list of units from the source's own index, never from counting.
- The index and the page can disagree. King County's rule set index titles some rules
  differently from the rule's own page. The headings follow the rule's page, and the document's
  `notes` list the differences.

## Boundaries

- Choose markers that are structure, not wording: an element `id`, a class, a heading tag.
- Leave out navigation, tables of contents, subject indexes and disposition tables by keeping
  them outside the markers, and say so in `coverage_notes`.
- Keep what the publisher prints as part of the provision: amendment history lines, ordinance
  citations in parentheses, notes on what superseded what. Put them under a notes heading when
  they are not operative.

## When the verbatim check fails

| Message | Usual cause |
|---|---|
| "document word ... is not in the source at this point" | The parser reordered text, invented a word (a label, a number it generated) or put heading text into a paragraph. The check needs the source's order: mark blocks with the notes and text headings where they stand, and do not move them. |
| "N consecutive source words are missing" | A block was dropped (a table, a nested list, a second column), or the markers take in page furniture. Fix the parser or tighten the markers. |
| "document holds X% of the source words" | Many small omissions, or a short text whose headings are a large part of it. Only the second is a reason to lower `MIN_COVERAGE`. |

The check reads the source through a different code path from the one that builds the
document, so a bug in the extractor shows up as a disagreement. Do not pass it `verify_text`
that you built from the document.

## Currency

- `source_updated` is the publisher's own statement, or `None`. A page that states no date
  gets `None`, not today's date and not the HTTP header.
- Signals disagree. The King County Charter's header says January 10, 2023, the county's code
  index says January 2024, and so does the HTTP Last-Modified. Record all of them in
  `currency_note`.
- Some servers stamp every response with the current time. Recording that ETag or
  Last-Modified would change the file on every run: pass `record_validators=False`.
- A run from the development cache still stamps `retrieved` with today's date. The run you
  commit must be live.

## Encodings and characters

- Check the charset. The King County Charter page is windows-1252, and its puller passes
  `encoding="cp1252"`. A wrong decoding leaves U+FFFD characters, which the validator rejects.
- The extractor removes soft hyphens, zero width spaces and byte order marks, and turns
  no-break spaces into spaces. The validator rejects any that remain, along with tabs, control
  characters and leftover HTML tags or entities.
- Only tags make paragraph breaks, as in a browser. A blank line inside running text is white
  space.

## Fetching as a guest

- `fetch_source()` asks robots.txt and waits out the site's crawl delay. un.org and
  archives.gov ask for 10 seconds between requests, so a three-page puller takes half a
  minute. That is the right speed.
- For many pages pass `delay=` and fetch one page after another. Never fetch in parallel.
- The default client name is `lawlibrary-puller/0.2`. Set `LAWLIBRARY_USER_AGENT` only to
  identify yourself to a publisher that asks automated clients to. Never use it to pose as a
  browser.
- Some sites answer a client they do not know with a redirect to an error page that returns
  status 200. courts.wa.gov did this on 2026-12-19. `fetch_source()` stops on a redirect to a
  different page, so the error page is never read as the source. Record what happened in
  `coverage_notes` and leave the stub.
- No keys in code. If an official API needs a key, read it from an environment variable, and
  stop with a clear message when it is absent.

## Formats the helpers cannot read yet

- **PDF.** Most court rules are published as PDF. There is no PDF adapter yet
  (`docs/roadmap.md`). Leave a stub that says so.
- **Text built by script.** If the HTML the server sends does not contain the text, look for
  the data source the page itself loads (an official JSON or XML endpoint the publisher
  documents). If there is none, leave a stub.
- **Bulk formats.** Where a publisher offers XML or a documented API (many legislatures do),
  prefer it over the HTML pages: it is what the publisher intends machines to read.

## Large bodies of law

- One document per title, chapter or rule set, each under the size cap.
- Start `partial` and say exactly which parts are held in `coverage_notes`. A reader who finds
  no match in a partial corpus must be able to tell that it proves nothing.
- `write_corpus()` removes documents the puller no longer produces, so a renamed division does
  not leave an orphan file behind.
