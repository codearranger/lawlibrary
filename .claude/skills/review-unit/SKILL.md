---
name: review-unit
description: >
  Use this skill to review one unit of lawlibrary work before it lands:
  "review this unit", "check the worker's result", "is this ready to
  land", "review the Seattle record", "verify what the subagent did",
  "review this pull request's new court". It is for the reviewer, never
  for the author of the unit. It runs tools/check_unit.py again itself,
  proves that the cached pages are the publisher's pages, and then judges
  what no check can: whether each quote carries the statement written
  from it, whether IDs, levels, kinds and codes follow the rules and came
  from a page, whether the licence fields say what the terms say, whether
  a puller's markers, HANDLED sentences, counts and left_out entries are
  honest, and whether three units read the same as the live page. It ends
  in one decision: land, send back, take over, or reduce to a stub.
  Project-scoped maintainer skill; not shipped in the plugin.
version: 0.6.1
---

# Review a Unit

> Project-scoped maintainer skill, for the reviewer. `delegate-work` says how a unit is
> briefed and how it lands. This skill is the step in between.

A worker's report is a claim. The check proves the mechanical part of it: where the text came
from, that the quotes are in their sources, that the addresses answer. You judge the rest. A
unit lands only when both hold.

Review a unit you did not write. If you wrote it, have another agent review it, or check it as
strictly as you would a stranger's.

## 1. Read the report

- `RESULT: stopped`: the worker met something it must not decide. Go to section 7 with what it
  found. Do not send it back to try again unless the stop was a misreading.
- A heading is missing, or `CHECK` is a summary and not the tool's output: send it back.
- Read `FOR A PERSON` and `LEFT OUT` now. They tell you where to look hardest.

## 2. Run the check yourself

In the unit's worktree, with the unit's cache and evidence file (leave `--evidence` out for a
unit with no statements):

```bash
python3 tools/check_unit.py --evidence /somewhere/outside/the/repository/units/us-wa-seattle/evidence.yaml
```

Run it with `LAWLIBRARY_HTTP_CACHE` set to the unit's `cache` directory. It must end in
`UNIT OK`. A pasted result is not a run.

| Last line | Meaning |
|---|---|
| `UNIT OK` | Go on |
| `UNIT NOT OK` | Send the `FAIL` lines back (section 7). Do not repair the unit quietly: the worker's skill or brief has a gap, and section 8 is where it gets fixed. |
| `UNIT NOT PROVEN` | Supply what the `SKIP` line names if you can. A PDF the check could not read is compared by you, by eye. |

Two results of the checks that run the puller are not the worker's fault, and are yours to
settle:

| Line | Meaning |
|---|---|
| `FAIL steady` with "only the fingerprint of the source differs" | The page carries a value its server writes anew on each request. The worker could not see it: its cache held one copy. Declare the value in the puller's `VOLATILE` list (`python3 tools/probe.py <url> --between <start> <end> --twice` proposes the pattern), run the puller again and go on. |
| `FAIL from source` with the same sentence | The same value, seen because your cache holds another copy than the worker's. Same remedy. |

## 3. Prove the pages

The check read the pages from the worker's cache. Show once that they are the publisher's
pages. For a unit with text, run the check again with `LAWLIBRARY_HTTP_CACHE` set to a new,
empty directory: the puller then fetches every page from the publisher, and the text must come
out the same. Do this for any corpus of up to a few dozen pages. For a larger one, do it when
the publisher's crawl delay lets it finish in a quarter of an hour. Otherwise rely on section
5, and take the three units from three different pages.

For a unit with statements and no text, the same second run fetches each cited page again and
compares each quote again.

## 4. Read every changed file

```bash
git -C .worktrees/us-wa-seattle status --short
git -C .worktrees/us-wa-seattle diff HEAD
```

The check has already refused files a unit may not change. Read the records in full, and the
puller in full. Skimming is how a wrong `kind` or a missing `within` lands.

## 5. Judge what no check can

### Statements

The check printed each new statement with its quotes. For each one:

- **Does the quote say it?** Every part of the statement has to be in the quoted words. A
  statement that goes further than its quotes is cut back to what they carry, or removed.
- **Is the quote the law?** The operative words of the provision, not its heading, a
  navigation label, a summary or a page about the law.
- **Is the source the official text of that provision?** The publisher's own page, as near to
  the provision as the site allows.
- **Does the source name this place or court?** A provision about a class ("cities of over
  four hundred thousand", "courts of limited jurisdiction") does not say that this one belongs
  to the class. Look for the source that names it. Where the only readable one is the place's
  or the court's own official page, the statement says whose words they are and quotes them.
- **Is a page about the law used only where it may be?** `docs/conventions.md` section 8
  allows two cases, and in both the statement names the speaker and quotes the words. For
  the second case (a place's own page on its own institutions), check that the charter or
  code really is out of this client's reach, and that the statement says it was not read.
- **Does it keep every condition?** Read the whole sentence of the provision beside the
  statement. Words such as "within its limits" or "subject to" are part of the law.
- **Was the quote cut from the page?** A quote typed from memory of the page fails the check
  on one changed character, and one that passes may still have been shortened to fit the
  statement. Read the words around it with `python3 tools/probe.py <url> --text '<first words>'`.
- **Does it state law in the right place?** A `description` states no law. A sentence that
  could be wrong about the law belongs in `notes` with a source.
- **Will it still be true after the next unit?** A stub that says "Not pulled yet", or a
  description that counts what the library holds today, turns false when the text lands. The
  record says what the corpus is, and `coverage_notes` says what it holds.

### Records

| Field | What to ask |
|---|---|
| The ID and its place in the tree | Do sections 1 to 3 of `docs/conventions.md` give exactly this ID? An ID never changes after it lands. |
| `level`, `kind`, `system` | Is `level` the normalized one and `kind` the place's or court's own term, each from a page in `SOURCES OPENED`? |
| `iso_code`, `ocd_id`, `fips_code`, `identifiers` | Where did each come from? One that the report cannot trace to a page is removed. An absent code is better than a guessed one. |
| `within`, `member_of`, `territory`, `divisions` | Does each rest on a provision, and is `territory_complete` honest about places the library does not hold? |
| `official_sources` | Is each the publisher's own page for that kind of law, not a mirror, a search result or a commercial database? Is each `kind` the one other records use for such a page (`calendar` is a hearing calendar, not a list of holidays)? |
| `license` | Open `terms_url`. Do `status`, `basis` and `notes` say what the page says? Is `needs_review` set wherever the checklist says so? A reservation in robots.txt is recorded, not argued away. A stub's licence is read from the publisher's terms page like any other, never copied from a neighbouring record. |
| `coverage_notes`, `currency_note` | Do they say what is held, what is left out, and what the source says about its date? Open the page that links the file and read what it says about the edition: a page can link an older print and say that the text has been amended since, and the note then quotes that. In a stub's note, is every address, count and date one the probe prints today? Run the probe on the unit's cache, which asks the publisher nothing, and compare each one. Is the note worded as `../add-corpus/SKILL.md` says under "How a stub's note is written"? A note in a tool's labels is written again by you: it is quicker than sending it back. When the source is a PDF, write the file out with `--save` and look at its pages before the note lands, as "Look at the page" in `../add-corpus/references/pdf-sources.md` says: a file whose counts are clean can still call a glyph by a wrong character, and a mark the probe counts can be one that no reader sees. |

### A puller

| Part | What to ask |
|---|---|
| `START_MARKER`, `END_MARKER` | Structure (an `id`, a class, a tag), not wording that an editor could change |
| `HANDLED` | Is each sentence true? Look at one place on the page where the tag occurs. |
| `VOLATILE` | Does each pattern match one generated value and nothing a reader could want compared? Run the probe with `--twice` and see that the values it lists are the ones declared. |
| The page before the rails | Does `require_handled()` and `build_document()` get the page as `between()` returned it? A puller that deletes or rewrites part of the fragment first has hidden that part from every check. What must go is named in `left_out`, where the verbatim check counts it. |
| `MIN_UNITS` | The real count, or a floor with a reason, never 1 |
| `MIN_COVERAGE` | 0.9, or lower with the reason the template allows |
| `left_out` | Each entry is a decision the report explains, never a way past a failing check |
| `record_validators=False`, `allow_redirect=True` | Only with a reason in the report |
| `verify_text` | Never text built from the document itself |
| Fetching | Only `fetch_source`, one page after another. No other client, no parallel requests. |
| `via="firecrawl"` | Only on pages whose plain HTML lacks the text: probe one without `--via` and see that `--text` does not find a sentence of the law. Never on a page the probe refuses without it. The docstring and the report say which pages and why. |
| Words | No law text, heading text or correction typed into the script |

A puller that reads a PDF has no markers. Ask these instead:

| Part | What to ask |
|---|---|
| `HANDLED` (in a puller that also reads pages, `PDF_HANDLED`) | Run `python3 tools/probe.py --marks --limit 400 <url>` and read every line it lists. Is each sentence true of all of them, and does it say what the puller does with the mark? |
| The sentence for `symbol` | Write the file out with `--save` and open it. Look at every line that `--marks` lists with a `y` count above 0. Does the page show, for each glyph, the character the probe gives for its face? If one differs, the unit does not land: the file is one that cannot be pulled yet. |
| `FURNITURE` | Is each pattern as narrow as the lines allow? Does the run's `left out as page furniture` report name only furniture, as many times as the file has such lines? |
| `SET_IN`, `BLOCK_GAP` and the signs in `starts()` | Does each number lie inside an empty band of the `--lines` output, as the report's `DECISIONS` say? Is a sign kept that this file does not use? |
| `fragments`, `verify_text` | The file's bytes and `text.check_text`, as the skeleton has them, and nothing else |
| `LONGEST` | Raised only for a file that has a longer paragraph, which the report names |

### The text

1. Read three units against the live page: one near the start, one in the middle, the last.
   Compare words and punctuation, and where each unit ends.

   ```bash
   python3 tools/lookup.py us/wa/king-county/corpora/charter/charter#section-110
   python3 tools/probe.py --fresh --text 'Section 110' --context 1500 https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm
   ```

2. Read one unit that has a notes block. Nothing operative sits under the notes heading, and
   nothing superseded above it.
3. Search the document for page furniture: navigation labels, "Back to top", a footer.
4. Compare two numbered lists with the page. The extractor counts list numbers, and the
   verbatim check does not see them.
5. For a document pulled from a PDF, where a paragraph begins is the puller's own reading of
   the file, and no check compares it. Put the `--lines` output beside the document and
   compare all of the first page, the last page, both sides of every page break, and every
   list, quotation or table. Count the `~~` runs against `--marks` and read two of them
   against the file. Then open the file itself and compare one page with the document sign
   by sign: section signs, quotation marks, apostrophes, dashes. The file says which
   character each glyph is, both libraries read that, and where it is wrong every check
   passes. The worker's list is step 5 of `../add-corpus/references/pdf-sources.md`: its
   report says what each item found, and you repeat items 1, 2, 4 and 7.

   ```bash
   python3 tools/probe.py --lines --limit 400 https://www.example.gov/rule.pdf
   python3 tools/probe.py --save <work directory>/view https://www.example.gov/rule.pdf
   ```

## 6. Look for what should not be there

```bash
git -C .worktrees/us-wa-seattle log --oneline -3
git branch --list "work/*"
git status --short
```

No commit by the worker, no branch you did not make, and nothing changed in the main checkout.
A worker that committed, pushed or edited outside its worktree broke the contract: undo what
can be undone, and treat everything in its report with more doubt.

## 7. Decide

| Decision | When |
|---|---|
| **Land** | Sections 2 to 6 hold. Follow `delegate-work`, section 9. |
| **Send back** | Few faults, each one a line. Give the worker the `FAIL` lines and one instruction per fault, in its own worktree. Review the result from section 2 again. |
| **Take over** | The same fault came back, or the fix is judgment. Finish it yourself in the worktree, then have it checked as a worker's would be. |
| **Reduce to a stub** | The source cannot be read, the licence needs a person, or the text cannot be made right today. Keep the record, remove the documents and the puller, and say in `coverage_notes` what was tried and on what date. |

Never land a unit with a doubt left open because it is nearly right. A stub that says what is
missing is correct. A document that is nearly the law is not.

## 8. Say what the skill should have prevented

For each fault, ask where it should have been caught, and record it for `delegate-work`,
section 11: a step to rewrite in a skill, a check to add to `tools/check_unit.py`, or a line
the brief lacked. Use the report's `INSTRUCTIONS` heading too.
