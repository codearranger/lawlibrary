---
name: add-corpus
description: >
  Use this skill to add a body of law to lawlibrary, or to turn a stub
  corpus into text: "add the Revised Code of Washington", "add the
  Federal Rules of Civil Procedure", "add the Seattle Municipal Code",
  "pull the statewide court rules", "add the Vienna Convention", "add this
  court's local rules", "add the general orders", "write a puller for
  <source>", "fill in this stub". It settles the licence before any text
  is fetched, probes the official source, scaffolds corpus.yaml and a
  puller with tools/new_corpus.py, and writes the puller on the rails in
  tools/lib/pull.py: bounded text, a markup census, qualified headings,
  notes kept apart from operative text, a verbatim check, and guards that
  stop the puller when the page changes. Then it verifies the output
  against the live source. When the source cannot be read, it leaves an
  honest stub. Project-scoped maintainer skill; not shipped in the plugin.
version: 0.3.0
---

# Add a Corpus

> Project-scoped maintainer skill. The document format is defined in `docs/conventions.md` and
> explained for readers in `library/README.md`. Read both before writing your first puller.

A corpus is one body of text from one publisher: a constitution, a code, a rule set, a treaty,
a court's general orders. Text enters the library only through a puller, a script that fetches
the text from its publisher, adds headings, and refuses to write when anything looks wrong.

## 1. Define the corpus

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

## 2. Settle the licence before fetching the text

Work through `references/license-checklist.md`. It ends in four values for the scaffold:
`--license-status`, `--license-basis`, and where they apply `--license-terms-url` and
`--needs-review`.

If the answer is `restricted-pointer-only`, scaffold the stub (step 4), write `coverage_notes`
saying where the text is published and why it is not held, and stop. That corpus never gets
text.

## 3. Probe the source

Set a development cache outside the repository, so that each page is fetched once while you
work on the parser:

```bash
export LAWLIBRARY_HTTP_CACHE=/path/outside/the/repository/httpcache
```

Then look at the page the way a puller will. This is the UN Charter's page with the two
markers its puller uses:

```bash
python3 - <<'EOF'
import sys
sys.path.insert(0, "tools")
from lib.pull import between, fetch_source, markup_census

page = fetch_source("https://www.un.org/en/about-us/un-charter/full-text").text
fragment = between(page, '<h2 class="heading-underlined-blue">Preamble', '<div id="sharing_widget"')
print(len(page), len(fragment), markup_census(fragment))
EOF
```

`fetch_source` asks the site's robots.txt, keeps to its crawl delay, and stops on a redirect to
a different page. If it refuses, do not work around it: go to "When the source cannot be read"
below.

Read the page source and find out:

1. **Is the text in the HTML the server sends?** The helpers read HTML. Text that a script
   builds in the browser, or that exists only as PDF, cannot be pulled yet.
2. **One page or many?** For many, find the index page that lists them and count them.
3. **What bounds the law text?** Two literal strings: one where the text starts and one right
   after it ends. Both must be in the page exactly once at those places.
4. **Which tags hold the structure?** Which heading tags are divisions and which are units.
5. **What markup carries meaning?** For every tag `markup_census` reports inside the bounded
   text, look at what it marks in this source: links, struck text, insertions, italics,
   footnote marks, tables. Publishers use them for amended, repealed and superseded text.
6. **What does the page say about currency?** An "updated" line, a "current through" line, an
   effective date. Note the HTTP Last-Modified too, and whether the signals agree.
7. **How does the text begin and end, and how many units does it hold?**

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

## 5. Write the puller

Replace every TODO in the skeleton. It will not run until you do. Model it on the existing
puller closest to your source:

| Source shape | Model |
|---|---|
| One page, sections under headings | `pullers/us/wa/king-county/charter.py` |
| One page with history and superseded text beside the current text | `pullers/us/wa/constitution.py` |
| A few pages, with links that carry meaning | `pullers/us/constitution.py` |
| Many pages reached from an index, one document per set | `pullers/us/wa/king-county/courts/superior-court/local_rules.py` |

The constants at the top of the skeleton are the puller's contract:

| Constant | What it fixes |
|---|---|
| `START_MARKER`, `END_MARKER` | The bounds of the law text. `between()` requires both, so a page that loses its end marker stops the puller instead of pulling in the footer. |
| `HANDLED` | One sentence per meaningful tag the source uses, saying what the tag marks here and what the puller does with it. `require_handled()` stops the puller on a tag that is not listed. The sentences are written to `markup` in `corpus.yaml`, where readers see them. |
| `UNIT_HEADING` | The regular expression every `###` heading must match. The validator holds the documents to it. |
| `MIN_UNITS` | The structural count the parse must reach. Use the real number, or a floor for a code that grows. |
| `FIRST_WORDS`, `LAST_WORDS` | How the text must begin and end. |
| `MIN_COVERAGE` | The share of the source's words the document must hold (0.9). Lower it only for a short text whose headings are a large part of it, never to get a failing run through. |
| `CURRENCY_NOTE` | What the source says about how current the text is, and any signals that disagree. |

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
  paragraphs.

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

`references/puller-lessons.md` collects what has gone wrong before. If you are adapting a
scraper from another project, read `references/porting-an-existing-puller.md`.

## 6. Run it and verify the output

Run the puller. On success it prints the measured coverage and the longest gap. On any problem
it prints `REFUSING TO WRITE:` with the reason, exits 1, and leaves the corpus untouched. Fix
the parser. Do not loosen the check.

Then, in this order:

1. `python3 tools/validate.py` must print `OK`.
2. **Read three units against the live page**: one near the start, one in the middle, the
   last. Compare the words and punctuation, and check that each unit ends where the source's
   does.
3. **Read a unit that has a notes block.** Nothing operative may sit under the notes heading,
   and nothing superseded above it.
4. **Search the document for page furniture**: navigation labels, "Back to top", a footer.
5. **Prove the guard.** Copy the cache directory. In the copy, delete the end marker from the
   cached page (the cache holds one JSON file per URL; `grep -l` for the marker finds it).
   Point `LAWLIBRARY_HTTP_CACHE` at the copy and run the puller. It must refuse, and
   `git status --short library/` must show nothing new.
6. **Run it twice.** The second run must leave every file unchanged. If the HTTP validators
   change on each run, pass `record_validators=False` to `build_document()`.
7. **Make the final run live.** Unset `LAWLIBRARY_HTTP_CACHE` and run once more, so that
   `retrieved` is the day the text was really fetched.

## 7. Finish the record

- In `corpus.yaml`, write `description` and `coverage_notes`. The puller's docstring and
  `coverage_notes` should say the same thing about what is included and what is left out.
- A rule corpus owned by a court must be listed in that court's `rules`, with a `scope` and an
  `authority` entry that supports `rules` (`add-court`, step 5). Validation fails otherwise.
- Where a jurisdiction's or a court's notes cite a URL for a provision the library now holds,
  change the source to the library reference.
- `tests/test_pullers.py` checks every puller in the repository against its corpus record. Add
  tests there for any parsing helper of your own that holds real logic. They must not touch
  the network.

Then finish as `expand-library` section 5 describes.

## When the source cannot be read

A refusal by robots.txt, a 403, a challenge page, a login, text built by script, or PDF only:

1. Do not work around it, and do not type or paste the text.
2. Delete the puller skeleton and the `puller` line in `corpus.yaml`. A puller stays in the
   repository only once it has produced its corpus.
3. Leave the corpus as a stub. In `coverage_notes` say what the corpus will hold, what blocked
   it, and the date you tried.
4. Tell the user. A person may be able to get permission, or a bulk download the publisher
   offers.
