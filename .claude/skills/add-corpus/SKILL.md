---
name: add-corpus
description: >
  Use this skill to add a body of law to lawlibrary, or to turn a stub
  corpus into text: "add the Revised Code of Washington", "add the
  Federal Rules of Civil Procedure", "add the Seattle Municipal Code",
  "pull the statewide court rules", "add the Vienna Convention", "add this
  court's local rules", "add the general orders", "write a puller for
  <source>", "fill in this stub". It settles the licence before any text
  is fetched, looks at the official source with tools/probe.py, scaffolds
  corpus.yaml and a puller with tools/new_corpus.py, and writes the
  puller on the rails in tools/lib/pull.py: bounded text, a markup
  census, qualified headings, notes kept apart, a verbatim check, and
  guards that stop it when the source changes. A source that is a PDF
  has its own recipe.
  Then it reads the output against the live source and proves the unit
  with tools/check_unit.py. When the source cannot be read, or its
  publisher reserved it, it leaves an honest stub. Project-scoped
  maintainer skill; not shipped in the plugin.
version: 0.15.1
---

# Add a Corpus

> Project-scoped maintainer skill. The document format is defined in `docs/conventions.md`
> (sections 6, 7 and 9) and explained for readers in `library/README.md`. Read both before
> writing your first puller.

A corpus is one body of text from one publisher: a constitution, a code, a rule set, a treaty,
a court's general orders. Text enters the library only through a puller, a script that fetches
the text from its publisher, adds headings, and refuses to write when anything looks wrong.

If you were given a brief, read `.claude/skills/delegate-work/references/worker-contract.md`
first. It tells you where you work and how you finish.

## 1. Define the corpus

If your brief gives the owner, the name, the type and the documents, check them against this
section, and stop if one breaks a rule.

**Owner.** The jurisdiction whose law it is, or the court that issued it. A court owns its own
local rules, orders, practice guides, form index and fee schedule. Rules a higher court makes
for a whole system belong to the jurisdiction (`us/wa/corpora/court-rules`). The owner must
exist (`add-jurisdiction`, `add-court`).

**Name.** The body of law's own short name, lower case and hyphenated. The path already says
whose it is, so do not repeat that: `constitution`, `charter`, `rcw`, `court-rules`,
`local-rules`, `general-orders`, `usc-title-15`.

**Type.** One of:

| Type | Use for |
|---|---|
| `constitution` | A constitution or basic law |
| `charter` | The founding instrument of a local government |
| `treaty` | An international agreement, including the founding treaty of an organization |
| `statute` | Acts as enacted: one act, or session laws |
| `code` | A codification of enacted law arranged by subject, at any level (U.S. Code, a state code, a county or city code) |
| `regulation` | Rules made by an agency under a statute, single or codified |
| `ordinance` | Local enactments as enacted, where no code holds them |
| `executive-order` | Orders and proclamations of a chief executive |
| `court-rule` | Rules of procedure, evidence and practice |
| `court-order` | General, standing and administrative orders of a court |
| `practice-guide` | A manual or guide a court or agency publishes about its own practice |
| `form-index` | A court's or agency's list of forms, with where to get each |
| `fee-schedule` | A schedule of fees |
| `guidance` | Agency guidance and interpretive statements that are not regulations |
| `model-act` | Model or uniform text that is not law until enacted. Usually pointer-only. |
| `case-law` | Not used yet. The library points to where decisions are published and holds none. |

**Documents.** One document per instrument while it stays under the validator's cap of
1,048,576 bytes. A larger body is split at its top division, one document per title, chapter or
rule set, named by that division's own short name (`lcr`, `title-15`).

## 2. Look at the source first

The probe reads a page through the same rail as a puller, so what it reports is what a puller
will get. It keeps each page in `LAWLIBRARY_HTTP_CACHE`. Point that at a new, empty directory
outside the repository when you start a corpus (a worker's `PREFIX` line already does), and
keep it for the whole unit: the puller and the unit check read the same pages from it.

```bash
python3 tools/probe.py https://www.un.org/en/about-us/un-charter/full-text
```

Read the `verdict` and `page` lines before anything else:

| The probe says | Meaning | Do |
|---|---|---|
| `verdict   OPEN` and `page      html` | A puller can read the page | Go on |
| `verdict   REFUSED: robots.txt ...` | The site disallows the page, reserves a use other than training (`Content-Signal`), or closes it to AI readers | "When the source cannot be read", below. Fetch nothing from that site. |
| `verdict   REFUSED: ... redirects to ...` | The page moved, or the site answers this client with an error page | Find the page's present address on the publisher's site. If it leads to an error page, the site is refusing: "When the source cannot be read". |
| `verdict   REFUSED: could not fetch ...` | 403, 404 or no answer | A wrong address is corrected. A 403 is a refusal: "When the source cannot be read". |
| `page      pdf, ... page(s), ... lines of text` | The text is a PDF, which a puller reads with `pdf_text()` | Go on with `references/pdf-sources.md`. For a PDF it takes the place of what steps 2, 5 and 6 here say about markers, tags and reading the output. |
| `page      pdf, ...` with `REFUSED: ...` under it | The file is a scan, is encrypted or was cut short, so its text cannot be read | "When the source cannot be read" |
| `REFUSED: ... the file cannot be read as a PDF: ...` with the name of an error | The reader itself failed: a fault in the tools, which says nothing about the file | Change nothing in the record. Stop, and give the line under `INSTRUCTIONS` in your report. |
| `WARNING: ... The text may be built by script` | The HTML the server sends may not hold the text | Search for a sentence of the law with `--text`. If it is not there, probe again with `--via firecrawl`, which reads the page as a browser builds it ("Pages a browser builds", below). If that does not hold it either, "When the source cannot be read". |
| `WARNING: the page holds only ... characters of text` | The site may have answered with a rejection or an error page and status 200 | Read the `text` line. A rejection is a refusal: "When the source cannot be read". A wrong address is corrected. |

Then find out, with these:

```bash
python3 tools/probe.py --headings https://www.un.org/en/about-us/un-charter/full-text
python3 tools/probe.py --links 'chapter' https://www.un.org/en/about-us/un-charter/full-text
python3 tools/probe.py --find 'heading-underlined-blue' https://www.un.org/en/about-us/un-charter/full-text
python3 tools/probe.py --between '<h2 class="heading-underlined-blue">Preamble' '<div id="sharing_widget"' https://www.un.org/en/about-us/un-charter/full-text
```

1. **One page or many?** For many, find the index page that lists them and count them
   (`--links`). Fetch a few of them, not all: the puller fetches the rest.
2. **What bounds the law text?** Two literal strings: one where the text starts and one right
   after it ends. `--between` says how often each occurs. Both must occur exactly once.
3. **Which tags hold the structure?** `--headings` lists them in order. Which are divisions
   and which are units? Count the units.
4. **What markup carries meaning?** `--between` lists every tag inside the bounded text. For
   each one, look at a place where it occurs (`--find`) and learn what it marks in this
   source: links, struck text, insertions, italics, footnote marks, tables. Publishers use
   them for amended, repealed and superseded text.
5. **What does the page say about currency?** An "updated" line, a "current through" line, an
   effective date. Note the Last-Modified the probe prints, and whether the signals agree.
6. **How does the text begin and end?** `--between` shows the first and last paragraphs.

Never trust a URL pattern, a numbering scheme or a page layout from memory. Print it.

## 3. Settle the licence before fetching the whole text

Work through `references/license-checklist.md`. It ends in four values for the scaffold:
`--license-status`, `--license-basis`, and where they apply `--license-terms-url` and
`--needs-review`.

If the answer is `restricted-pointer-only`, scaffold the stub with `--no-puller` (step 4),
write `coverage_notes` saying where the text is published and why it is not held, and go to
step 8. That corpus never gets text.

## 4. Scaffold

```bash
python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type code \
    --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ \
    --license-status government-open --license-basis edict-of-government --citation RCW
```

For a court's own corpus, the owner is the court ID:

```bash
python3 tools/new_corpus.py us/courts/wawd general-orders --type court-order \
    --title "General Orders of the Western District of Washington" \
    --authority "United States District Court for the Western District of Washington" \
    --source-url https://www.wawd.uscourts.gov/general-orders-current \
    --license-status public-domain --license-basis us-federal-work
```

This writes `library/<owner>/corpora/<name>/corpus.yaml` with `status: stub`, and a puller
skeleton from `tools/templates/puller.py.tmpl` at the path the naming rule fixes: `pullers/`,
then the owner's path, then the corpus name with hyphens turned into underscores and `.py`.
`--no-puller` writes the stub only. A `restricted-pointer-only` corpus never gets a puller.
`--pdf` writes the skeleton for a source that is a PDF, from
`tools/templates/pdf_puller.py.tmpl`.
Pass `--description` (the tool writes none by itself) and `--license-notes` with what the
terms page says. The tool leaves a TODO in `coverage_notes`: step 7 replaces it.

When the corpus already exists as a stub, do not scaffold it again and do not delete it. Give
the stub its skeleton with the corpus ID:

```bash
python3 tools/new_puller.py us/wa/corpora/court-rules
```

This writes the same skeleton at the same path and adds the `puller` line to `corpus.yaml`.
Add `--pdf` when the source is a PDF.
The title, the type and the address come from the record. The puller reads the first of the
record's `source_urls`; `--source-url` picks another one of them. When the page you need is
not among them, add it to `source_urls` in `corpus.yaml` first, after the probe says it is
OPEN.

## 5. Write the puller

Replace every TODO in the skeleton. Model it on the existing puller closest to your source,
and read that puller in full first:

| Source shape | Model |
|---|---|
| One page, sections under headings | `pullers/us/wa/king-county/charter.py` |
| One page with history and superseded text beside the current text | `pullers/us/wa/constitution.py` |
| A few pages, with links that carry meaning | `pullers/us/constitution.py` |
| Many pages reached from an index, one document per set | `pullers/us/wa/king-county/courts/superior-court/local_rules.py` |
| A PDF, or pages that link to PDFs | The same puller: its `PDF_HANDLED` table, `change_paragraphs()` and the `Change` class. Follow `references/pdf-sources.md`. |
| A part of the Code of Federal Regulations, from GPO's XML on govinfo.gov | `pullers/us/cfr_title_28.py`, which reads the file with `tools/lib/cfr.py` |
| A whole title of the United States Code, or a set of rules in its appendix, from the archives at uscode.house.gov | `pullers/us/usc_title_28.py` (one document per chapter), `pullers/us/frcp.py` (one per title of the rules) or `pullers/us/fre.py` (one document), which read the file with `tools/lib/usc.py` |
| A chapter of the United States Code, from govinfo.gov | `pullers/us/usc_title_42.py` (subchapters and parts) |

The constants at the top of the skeleton are the puller's contract. A skeleton made with
`--pdf` has no markers and no `VOLATILE` list: `references/pdf-sources.md` gives its
constants.

| Constant | What it fixes |
|---|---|
| `START_MARKER`, `END_MARKER` | The bounds of the law text. `between()` requires both, so a page that loses its end marker stops the puller instead of pulling in the footer. Choose structure (an `id`, a class, a tag), not wording. |
| `HANDLED` | One sentence per meaningful tag the source uses, saying what the tag marks here and what the puller does with it. `require_handled()` stops the puller on a tag that is not listed. The sentences are written to `markup` in `corpus.yaml`, where readers see them, so each must be true. |
| `VOLATILE` | Values inside the markup that the server writes anew on each request, as regular expressions. Leave the list empty unless the `steady` check of step 8 asks for an entry. Each value is left out of `source_sha256` and of nothing else. A pattern matches one generated value (`accordion-[0-9a-f]{32}`), never a word of the text and never a whole attribute. |
| `UNIT_HEADING` | The regular expression every `###` heading must match. The validator holds the documents to it. |
| `MIN_UNITS` | The structural count the parse must reach. Use the number you counted in step 2, or a floor for a code that grows. Never 1. |
| `FIRST_WORDS`, `LAST_WORDS` | How the text must begin and end |
| `MIN_COVERAGE` | The share of the source's words the document must hold (0.9). Lower it only for a short text whose headings are a large part of it, never to get a failing run through. |
| `CURRENCY_NOTE` | What the source says about how current the text is, and any signals that disagree |

In `parse()`:

- Turn the source's headings into ours: `## ` for a division, `### ` for a citable unit,
  qualified with its parent. `references/heading-patterns.md` has the patterns and the anchor
  rule that shapes them.
- Put everything that is not operative text under `notes_heading()`: amendment history,
  superseded versions, annotations, official comments, editorial notes. Use `text_heading()`
  when operative text resumes inside the same unit.
- Use `annotated_paragraphs()` when italic or bold type decides what a paragraph is. Pass
  `link=` to `html_to_paragraphs()` to keep a link the source made.
- Raise `LayoutError` on anything you did not expect: a heading of an unknown shape, a section
  number that goes backwards, text before the first heading. A puller that stops is doing its
  job.
- Never change the words. No corrections, no modernized spelling, no joined or reordered
  paragraphs. No law text or heading text is typed into the script.

In `main()`:

- `text_status` is `consolidated` (current text with amendments worked in), `as-enacted`
  (original text, later changes held separately) or `historical` (no longer in force).
- `source_updated` is the date the publisher states, parsed from the page, or `None` when it
  states none. It is never today's date.
- `build_document()` runs the verbatim check: every paragraph must match the source character
  for character (white space aside) in the source's order, and source text the document
  passes over must have become a heading. When the puller leaves something else out on
  purpose, such as a heading the source prints twice, it names it in `left_out`. It also
  counts the headings and fingerprints the source. Nothing is written until `write_corpus()`,
  which is called once, after every document has been built.
- `status` is `complete`, or `partial` with `coverage_notes` saying exactly what is left out.

For a source of many pages, fetch them one after another with `fetch_source(url, delay=...)`,
never in parallel, and guard the totals: the number of pages, the number of units, the share
of units that end the way they should.

### Pages a browser builds

When the probe finds the text only with `--via firecrawl`, the puller fetches those pages with
`fetch_source(url, via="firecrawl")` and bounds, checks and writes them like any other page.
Probe the markers on the FireCrawl copy (`--via firecrawl --between START END`): it is the
HTML a browser ended up with, and its tags may differ from what the server sent. Use it only
for the pages that need it, say in the puller's docstring which pages and why, and give the
same reason in your report. It needs `FIRECRAWL_API_URL` and `FIRECRAWL_API_KEY`, which a
person sets; when they are missing the fetch fails, and nothing is fetched another way.
FireCrawl is never used on a page the probe refuses without it.

When the puller is finished, the word TODO appears nowhere in it. Delete the two lines at the
top of `main()` that stop a scaffold from running, and the comments that say TODO. The unit
check fails a puller or a record that still says it.

`references/puller-lessons.md` collects what has gone wrong before. Read it before your first
puller, and again when a run refuses. If you are adapting a scraper from another project,
read `references/porting-an-existing-puller.md`.

## 6. Run it, and read the output against the page

Run the puller:

```bash
python3 pullers/us/wa/king-county/charter.py
```

On success it prints the measured coverage and the longest gap. On any problem it prints
`REFUSING TO WRITE:` with the reason, exits 1, and leaves the corpus untouched. Fix the
parser. Do not loosen the check. `references/puller-lessons.md` lists what each message
usually means.

Then, in this order:

1. `python3 tools/validate.py` must print `OK`.
2. **Read three units against the page**: one near the start, one in the middle, the last.
   Compare the words and punctuation, and check that each unit ends where the source's does.

   ```bash
   python3 tools/lookup.py us/wa/king-county/corpora/charter/charter#section-110
   python3 tools/probe.py --text 'Section 110' --context 1500 https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm
   ```

3. **Read a unit that has a notes block.** Nothing operative may sit under the notes heading,
   and nothing superseded above it.
4. **Search the document for page furniture**: navigation labels, "Back to top", a footer.
5. **Compare two numbered lists with the page.** The extractor writes list numbers by
   counting, and the verbatim check does not see them.

For a document pulled from a PDF, step 5 of `references/pdf-sources.md` takes the place of
items 2 to 5: where a paragraph begins is the puller's own reading of the file, and only a
comparison by eye can prove it.

## 7. Finish the record

- In `corpus.yaml`, write `description` and `coverage_notes`. The puller's docstring and
  `coverage_notes` should say the same thing about what is included and what is left out.
- A rule corpus owned by a court must be listed in that court's `rules`, with a `scope` and an
  `authority` entry that supports `rules` (`add-court`, step 5). Validation fails otherwise.
- Where a jurisdiction's or a court's notes cite a URL for a provision the library now holds,
  name them in your report. Changing those sources to library references is a small unit of
  its own, with its own evidence.
- `tests/test_pullers.py` checks every puller in the repository against its corpus record,
  with no change from you. If your puller has a parsing helper of its own with real logic,
  say so in your report: it needs a test that does not touch the network, and a worker with a
  brief does not edit `tests/`.

## 8. Check the unit

```bash
python3 tools/build_index.py
python3 tools/check_unit.py
```

Run both with `LAWLIBRARY_HTTP_CACHE` still set to the cache you used. The last line must be
`UNIT OK`.

| Check | What it proves | When it fails |
|---|---|---|
| `from source` | The puller, run again in a scratch copy, writes exactly the files in the library | The text was touched after the pull, or the puller's output is not stable. Run the puller again and change nothing by hand. If the HTTP validators change on every run, pass `record_validators=False` to `build_document()`. When only `source_sha256` differs, the check says so: see `steady` below. |
| `from source`, "holds pages fetched on" another day | The text is what the publisher served on its `retrieved` date | Run the puller once more with `LAWLIBRARY_HTTP_CACHE` set to a new, empty directory, and use that directory from then on |
| `cut short` | Fed its pages cut off at four points, the puller refuses every time | The puller wrote part of a text. Bound the text with both markers, check `FIRST_WORDS` and `LAST_WORDS`, and set `MIN_UNITS` to the real count. |
| `steady` | A second copy of the first source pages, fetched now, gives the same files | The page holds a value its server writes anew on each request, so `source_sha256` would change on every run. Run `python3 tools/probe.py <url> --between <start> <end> --twice`, read the values it shows, put the pattern it proposes in `VOLATILE`, and run the puller again. When the check says the text differs, the changing part is inside your markers: bound the text more closely. Never take such a value out of the page before the rails see it. |
| `no TODO` | The scaffold is finished | Replace or delete what the line names |

Then finish as `expand-library` section 5 says: a worker with a brief writes its report and
does not commit; someone working alone commits the unit.

## When the source cannot be read

A refusal by robots.txt (a disallowed path, a `Content-Signal` that says no to a use
other than training, a page closed to AI readers), a 403, a challenge page, a login, a redirect to an error page, text built by
script, or a PDF the probe refuses (a scan, an encrypted file):

1. Do not work around it: no other tool, no other client name, no mirror, no copy from a
   search result. Do not type or paste the text. FireCrawl is not a way around a refusal: it
   is only for text built by script on a page the probe otherwise reads ("Pages a browser
   builds"). When `--via firecrawl` does not find the text either, the source cannot be read.
2. Delete the puller skeleton and the `puller` line in `corpus.yaml`. A puller stays in the
   repository only once it has produced its corpus.
3. Leave the corpus as a stub. In `coverage_notes` say what the corpus will hold, what blocked
   it, in the probe's own words, and the date you tried. Begin with "Holds no text yet.", which
   stays true until the text lands, and give the record a `description` of what the body of
   law is. The licence fields are filled from the publisher's terms page all the same: a stub
   is not a reason to copy them from a neighbouring record.
4. When robots.txt is the reason, record it in the licence fields as
   `references/license-checklist.md` says (step 4 there): the publisher reserved something,
   and a person decides what follows.
5. Check the unit (step 8) and report. A person may be able to get permission, or a bulk
   download the publisher offers.

### How a stub's note is written

`coverage_notes` is read by an agent or a person who has never seen the probe, a puller or
your brief. It is what the next look at the stub starts from.

1. Whole sentences, in this order: what the publisher publishes and at which address, the day
   you looked, and what stood in the way, with the counts.
2. Say what happened, never what a tool calls it. "The probe's own words" are the facts it
   printed: the status, the address a redirect led to, a count, a page number. Its labels
   and its advice stay out of the record: not `OPEN`, `REFUSED`, `verdict` or `HANDLED`, and
   not a sentence such as "A puller refuses this file".
3. Quote the publisher's own words for a title or a date, in quotation marks, as the page or
   the file prints them.
4. Only what you saw today. Nothing about the work: not what you did not do, not what a later
   worker should do, not who or what wrote the note. The one plain fact that may stand is "No
   puller has been written for it yet."
5. Do not count the reasons ("for three reasons"). A later look may find another.
6. Only what a reader needs to find the source and to see what stands in the way. The size
   of a file in bytes, what robots.txt says (the licence fields hold that) and a percentage
   beside the count it was worked out from stay out.
7. A fault of the tools is no fact about the source. When a tool stops with an error of its
   own, the note stays as it was and your report says what the tool printed.
8. Read what the page that links a file says about the edition, and quote it. A page can
   link last year's print and say beside the link that the text has been amended since:
   find it with `--text 'amended|effective|updated'` on that page. A note that gives only
   the date on the file's cover lets a reader take an old text for the current one.

The note of the Rules of the Supreme Court is a pattern (the corpus
`us/courts/scotus/corpora/rules`):

```text
Holds no text yet. The Court publishes its rules as one PDF, which its Rules and Guidance page
links as "Rules of the Supreme Court":
https://www.supremecourt.gov/filingandrules/2026RulesoftheCourt_WEB.pdf. As read on 2026-12-20
the file has 86 pages, and its cover says "ADOPTED FEBRUARY 17, 2026" and "EFFECTIVE MARCH 16,
2026". The library's PDF reader cannot take this file as it stands. The reader reads a file
with two libraries and takes it only when both give the same text: here they differ on 4 of
the 86 pages (43, 49, 73 and 77). ...
```

## A stub that is looked at again

A stub's `coverage_notes` say why the library holds no text, and the reason can stop being
true: the helpers learn a format, a publisher opens or moves its pages, a new edition comes
out. To look at a stub again is one unit. The record exists, so step 1 is settled, and
steps 3 and 4 are too unless the look shows otherwise.

1. Do step 2 in full, with a new, empty cache, starting from the record's `source_urls`.
   What the old note says was read on another day: an address or a number from it is opened
   again before it is repeated.
2. If a puller can read the text today, the stub can get its text: that is this skill from
   step 4 on, with `tools/new_puller.py`. A brief may end the unit at the look, because the
   puller needs a stronger model. Then leave the stub as a stub, and say in `coverage_notes`
   what the look showed, as "How a stub's note is written" says. Say in your report, not in
   the record, that nothing the probe showed stops a puller: for a PDF that is settled only
   by a look at its pages, which the reviewer repeats.
3. If a puller cannot, write `coverage_notes` anew with today's date, as "How a stub's note
   is written" says, and for a PDF as "A file that cannot be pulled yet" in
   `references/pdf-sources.md` says. Keep a sentence of the old note only when today's look
   showed the same thing. What it did not show is left out, or kept with the day it was
   seen and the words that it was not seen again today.
4. Leave the rest of the record as it is: the ID, the title, the type, the licence fields.
   Change `source_urls` only when an address moved and the probe read the new one. When the
   publisher's terms or its robots.txt changed, the licence is step 3 again.
5. Check the unit (step 8). A corpus record holds no `notes` and no `authority` entries, so
   there is no evidence file.
