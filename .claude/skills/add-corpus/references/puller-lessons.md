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
| "a paragraph is not the source's text at this point" | A character differs. The parser changed punctuation, a capital or a symbol (a quotation mark "tidied", a section sign stripped), or joined two pieces. The message shows where document and source part. Fix the parser; never normalize characters. |
| "the source has text that the document leaves out" | The message gives the reason. A word "is not in the headings there": a paragraph was dropped, or the source's heading has a word that yours lacks. "It has no words": a line of asterisks or rules was dropped; keep it as text. "It begins with" or "it ends with" a mark: the paragraph next to the heading lost its last or first character, or your heading dropped a mark the source's heading has at that edge. Name text in `left_out` only when leaving it out is the decision, as with a heading the source prints twice. |
| "left_out names ... but the document does not pass over that text" | The entry is stale or misspelled, or the document's title or a heading carries those words in order, so that the check counts the line as kept. Remove it. |
| "an ordered list is numbered in a way the extractor does not reproduce" | The list sets `start`, `type`, `reversed` or an item `value`, so the numbers a reader of the page sees differ from the ones the extractor would write. This needs support in `tools/lib/pull.py`; do not number by hand. |

The check reads the source through a different code path from the one that builds the
document, so a bug in the extractor shows up as a disagreement. Do not pass it `verify_text`
that you built from the document.

Three things the check cannot see, so look at them yourself: white space next to punctuation,
the capitals and punctuation of headings (they are ours), and list numbers, which the
extractor counts from the source's list. Compare a few numbered lists with the page.

## Currency

- `source_updated` is the publisher's own statement, or `None`. A page that states no date
  gets `None`, not today's date and not the HTTP header.
- Signals disagree. The King County Charter's header says January 10, 2023, the county's code
  index says January 2024, and so does the HTTP Last-Modified. Record all of them in
  `currency_note`.
- Some servers stamp every response with the current time. Recording that ETag or
  Last-Modified would change the file on every run: pass `record_validators=False`.
- Some pages are not the same twice. The King County pages build an id for each folding
  section on every request (`accordion-` and 32 hex digits), about 380 of them on the district
  court's rules page. The words are the same, and `source_sha256` is not. Nothing shows it
  while you work, because the cache holds one copy: the `steady` check fetches a second one.
  `python3 tools/probe.py <url> --between <start> <end> --twice` lists the values and proposes
  the `VOLATILE` pattern. Declare the value. Do not cut it out of the page yourself: a puller
  that edits the page before `require_handled()` and `build_document()` see it has stepped
  off the rails.
- A run from the cache still stamps `retrieved` with today's date. So the cache must hold
  today's pages: start every corpus, and every refresh, with `LAWLIBRARY_HTTP_CACHE` set to a
  new, empty directory. The unit check fails a corpus whose cache holds pages from another
  day than its `retrieved` date.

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
  Every process on the machine takes its turn at a site, so two pullers on one site only wait
  for each other.
- robots.txt stops a fetch in three ways: the path is disallowed, a `Content-Signal` line says
  no to a use other than training (`ai-train=no` alone stops nothing), or the page is closed
  to an AI reader by name. On 2026-12-21 four publishers of municipal codes closed their pages
  to AI readers by name: library.municode.com, codelibrary.amlegal.com, ecode360.com and
  bellevue.municipal.codes.
  Run the probe on a codifier's page before planning a puller for it. None of the three is
  worked around: the corpus stays a stub and a person decides.
- The client name is `lawlibrary-puller/0.2`. Only a person sets `LAWLIBRARY_USER_AGENT`, to
  identify themselves to a publisher. An agent never sets it, and never changes the client
  name to get past a refusal.
- Some sites answer a client they do not know with a redirect to an error page that returns
  status 200. courts.wa.gov did this on 2026-12-19. `fetch_source()` stops on a redirect to a
  different page, so the error page is never read as the source. Record what happened in
  `coverage_notes` and leave the stub.
- No keys in code. If an official API needs a key, read it from an environment variable, and
  stop with a clear message when it is absent.

## PDFs

The procedure is in `pdf-sources.md`. These are the things that happened with the first
files, the emergency changes to three King County Superior Court rules.

- **Underlining meant three things in one file.** In a redline it marked the text a change
  puts in. It also lay under two web addresses and under the line of underscores that
  closes a file, and the third file underlined nothing at all. A first sentence that said
  only "underlining marks added text" was wrong for those lines. Write each `HANDLED`
  sentence from the full list that `--marks` gives, never from the first lines you see.
- **A mark can begin inside a word.** One file strikes the last letter of a word and the
  words after it. The first reading parts the word at the mark and the second reading has it
  whole. The verbatim check takes the word either way. It does not see a space lost at the
  place where a mark begins or ends, so read each struck run against the file.
- **A line with no words is still a line.** A row of underscores closed two of the three
  files. It is taken out as furniture by a pattern of its own, and the run prints it.
- **The file's order is kept.** One file prints the new paragraphs (A), (B) and (C) first and
  the struck ones after them. The document follows the file. A puller never puts a redline
  into the order it thinks was meant.
- **Say what was measured, in the words of the measurement.** The record first said that the
  rule's page gave the rule without the changes. What had been measured was less: the struck
  passages of 12 letters or more were looked for in the page letter for letter, and one of
  them was not there because the page and the file differ by one letter. The record now
  says that, and the run prints each passage that is not found.
- **Added text carries no mark.** The reader marks struck text and nothing else. A document
  pulled from a redline says so in its notice and in `markup`, so that no reader takes the
  unmarked text for the rule as it stood before.

And these happened with the first whole rule set, the Local Supplemental Admiralty Rules of
the W.D. Wash.:

- **A quote was put together again from numbers.** The page printed "Effective of
  3/17/2014." The puller parsed month, day and year and wrote a note that quoted a date it
  had formatted itself. A quote is the words the pattern matched, kept whole.
- **A sentence repeated the probe's label.** The probe counted two glyphs from Courier New
  under "face of symbols", because the file takes hardly a letter from that face. The
  `HANDLED` sentence called Courier New a face of symbols. It holds letters. The sentence
  now says what the file does: it takes two glyphs from another face.
- **A sentence was true of part of the file.** The notice said that the captions inside a
  rule stand in bold type. They do from LAR 120 on. In the three rules with captions before
  it, the file sets them in plain type. A sentence about the whole document is checked
  against the whole document.
- **The only sign at one page break was the room left on a line.** A caption in plain type
  stood at the top of a page, at the margin, under no gap that the file gives. It is a
  paragraph of its own only because the line before it ended 35 points short. Leave
  `pdf_room_left()` in `starts()` unless the file gives a reason to take it out.

Habit: look at every line that carries a mark, and compare paragraphs with the file by eye.
No check sees either.

## Formats the helpers cannot read yet

- **A PDF that is a scan, is encrypted or is set in columns.** `pdf_text()` reads a PDF
  that holds its text in one column (`docs/conventions.md`, section 9). It refuses a scan and
  an encrypted file, and it stops when its two readings disagree, as they do on columns.
  Leave a stub that says so, in the tool's own words.
- **Text built by script.** If the HTML the server sends does not contain the text, look for
  the data source the page itself loads (an official JSON or XML endpoint the publisher
  documents): it is what the publisher intends machines to read. If there is none, probe the
  page with `--via firecrawl`, and when the text is there, fetch it with
  `fetch_source(url, via="firecrawl")` (`SKILL.md`, "Pages a browser builds"). If neither
  holds the text, leave a stub.
- **Bulk formats.** Where a publisher offers XML or a documented API (many legislatures do),
  prefer it over the HTML pages: it is what the publisher intends machines to read.

## Large bodies of law

- One document per title, chapter or rule set, each under the size cap.
- Start `partial` and say exactly which parts are held in `coverage_notes`. A reader who finds
  no match in a partial corpus must be able to tell that it proves nothing.
- `write_corpus()` removes documents the puller no longer produces, so a renamed division does
  not leave an orphan file behind.
