---
name: refresh-corpus
description: >
  Use this skill to bring lawlibrary up to date: "refresh the library",
  "re-pull the Washington constitution", "update stale corpora", "has the
  King County Charter changed", "rerun the pullers", "check for
  amendments", "re-verify the court records", "the puller is failing".
  It finds stale corpora and stale records with tools/coverage_report.py,
  reruns each corpus's puller against the live source from a new, empty
  cache, and reads the diff to tell a real amendment from parser drift
  and from lost text. It repairs a puller the source's layout has broken
  without loosening its checks, records a publisher that has since
  reserved its pages, re-reads the notes and court records that cite
  changed provisions with a quote for each, and proves the result with
  tools/check_unit.py. Project-scoped maintainer skill; not shipped in
  the plugin.
version: 0.4.3
---

# Refresh a Corpus

> Project-scoped maintainer skill. A snapshot that nobody re-checks turns into wrong law with a
> confident citation, so refreshing is part of what the library promises.

A document changes only by running its puller. Never edit a document by hand to bring it up to
date, even for one word.

If you were given a brief, read `.claude/skills/delegate-work/references/worker-contract.md`
first. It tells you where you work and how you finish. One refreshed corpus is one unit.

## 1. Choose what to refresh

```bash
python3 tools/coverage_report.py --stale-days 180
```

Refresh what the user or the brief named. Otherwise take "Corpora retrieved more than N days
ago", then "Courts and notes verified more than N days ago" (section 6). The `puller` field in
a corpus's `corpus.yaml` names its script. A stub has no text to refresh; that is `add-corpus`.

## 2. Rerun the puller from a new, empty cache

Point `LAWLIBRARY_HTTP_CACHE` at a new, empty directory outside the repository (a worker's
`PREFIX` line already does), and keep it for the whole unit. Every page is then fetched from
the publisher today, and the unit check reads the same pages again. Never reuse a cache from
another day: the check fails a corpus whose cache holds pages from a day other than its
`retrieved` date.

```bash
python3 pullers/us/wa/king-county/charter.py
git diff --stat library/
```

The puller either writes the corpus or prints `REFUSING TO WRITE:` and leaves it untouched.

A puller that fetches with `via="firecrawl"` reads its pages through the FireCrawl server that
`FIRECRAWL_API_URL` and `FIRECRAWL_API_KEY` name. When they are not set, its fetch fails:
stop and report it, and fetch nothing another way.

## 3. If the puller wrote: read the diff

| What changed | Meaning | Do |
|---|---|---|
| Only `retrieved` (and the "Retrieved" line under the title) | The source is byte for byte what it was: `source_sha256` is the same | Go to section 7. The change records that the text was checked. |
| `source_sha256`, and no text | The publisher changed its markup, not its words. Or the page carries a value its server writes anew on each request, and the fingerprint changes on every run | Run `python3 tools/probe.py <url> --between <start> <end> --twice` on a source page. When the two copies differ, declare the value in the puller's `VOLATILE` list and run the puller again: the refresh then also makes the fingerprint steady. Go to section 7. |
| Text, where the source shows an amendment | A real amendment | Confirm it on the live page: the new wording, and the amendment or ordinance the source cites for it. Go on to section 5. |
| Text, with the same words differently split or spaced | Parser drift | Fix the puller so that its output is stable, rerun, and confirm the drift is gone |
| Text missing or cut short | Lost text | Treat it as a failure. Restore that corpus's directory with `git checkout --` and fix the puller, adding the guard that would have caught it. |

Read a changed passage on the live page with the probe, and compare it with the new text:

```bash
python3 tools/probe.py --text 'Section 110' --context 1500 https://aqua.kingcounty.gov/council/clerk/code/03_Charter.htm
python3 tools/lookup.py us/wa/king-county/corpora/charter/charter#section-110
```

Look at `source_updated` and `currency_note` in the diff too. If the text changed and they did
not, the puller is not reading the page's currency statement correctly.

**A corpus pulled from a PDF.** A PDF is fingerprinted by its bytes, so any new file changes
`source_sha256`. A new file can be laid out differently from the old one, and no check sees
a paragraph break that moved. Whenever the fingerprint of a PDF changed, compare the
document with the file by eye again, as step 5 of
`../add-corpus/references/pdf-sources.md` says, also when the diff shows no change of
text.

## 4. If the puller refused

Read the message. It names the rail that stopped it.

| Message | Cause | Do |
|---|---|---|
| A start or end marker was not found | The page layout changed | Look at the page again (`add-corpus`, step 2) and choose new markers |
| The source uses markup the puller does not account for | The publisher started using a tag it did not use before | Look at what the tag marks. It may be how the page now shows amended or repealed text. Add it to `HANDLED` with a sentence that says so, and handle it. |
| The verbatim check failed | The parser no longer fits the page | `../add-corpus/references/puller-lessons.md` lists the usual causes |
| A PDF: marks the puller does not account for, two libraries that read the file differently, a furniture pattern that matches nothing, a paragraph that is too long | The publisher's new file is marked or laid out differently | `../add-corpus/references/pdf-sources.md` has a table of these messages. Look at the new file with `--lines` and `--marks` before changing a constant. |
| The text does not begin or end as expected | A boundary moved, or the first or last provision really changed | Check the live page before touching `FIRST_WORDS` or `LAST_WORDS` |
| Fewer units than the minimum | The parse lost units, or the source really has fewer | Count on the live page. Change `MIN_UNITS` only when the source's own count changed, and say which units went. |
| A redirect, a 404 | The page moved | Find the page's present address on the publisher's site with the probe. Update the puller, `source_urls` and the jurisdiction's `official_sources`. |
| robots.txt: a disallowed path, a `Content-Signal` that says no to a use other than training, a page closed to AI readers | The publisher has reserved its pages since the last pull | Do not work around it. Keep the last snapshot as it is, and record the reservation as the next paragraph says. |
| A 403, a challenge page, a redirect to an error page | The site no longer answers automated readers | Do not work around it. Keep the last snapshot, and add to `coverage_notes` that refreshing has been refused since today's date, in the probe's own words. |

**A publisher that has reserved its pages.** The text already held was fetched when the site
allowed it. Whether it stays is a person's decision, not yours. Add to `coverage_notes` that
refreshing has been refused since today's date. In the licence fields set
`needs_review: true` and quote the reservation in `notes`, as
`../add-corpus/references/license-checklist.md` says (step 4 there). Remove nothing, and say
so in your report under `FOR A PERSON`.

Never loosen a check to make a refusal go away. A check may change only because the source
really changed, and your report or commit message says what changed.

## 5. After a real amendment

1. **Statements that cite the changed text.** Find them:

   ```bash
   grep -rn "us/wa/king-county/corpora/charter/charter#" library --include=*.yaml
   ```

   Read each cited heading again with `tools/lookup.py`. Correct or remove any note or
   authority entry the amendment made untrue, and set its `verified` date to today. Each entry
   you change needs a quote in the evidence file for every source it cites, as section 5 of
   the worker contract describes. `tools/validate.py` catches a reference whose heading no
   longer exists, and nothing catches a note that has quietly become wrong.
2. **The corpus record.** Bring `coverage_notes` and `description` in line when units were
   added or repealed.
3. **The puller's constants.** Raise `MIN_UNITS` when the source grew, so that the guard keeps
   its strength.

## 6. Records go stale too

For each court and note the report lists as stale:

1. Open every source in its `authority` and `notes` entries and read the provision again:
   `tools/probe.py` with `--text` for a page, `tools/lookup.py` for a library reference.
2. Copy the passage that carries the statement into the evidence file, one entry per source.
3. Correct what has changed. Remove a statement you can no longer source.
4. Open each `official_sources` address with the probe. Replace a dead one with the
   publisher's current page.
5. Set `verified` to today (`date +%F` prints it) on each entry you checked, and on the court
   record as a whole. The unit check asks for a quote for every entry whose date you changed:
   a date is a claim that the source was read.

## 7. Check the unit

```bash
python3 tools/build_index.py
python3 tools/check_unit.py
```

Run both with `LAWLIBRARY_HTTP_CACHE` still set to the cache of step 2. Add `--evidence` with
the evidence file when you changed a note, an authority entry or a `verified` date. The last
line must be `UNIT OK`.

| Check | When it fails |
|---|---|
| `from source` | The text was touched after the pull, or the puller's output is not stable. Run the puller again and change nothing by hand. |
| `from source`, "holds pages fetched on" another day | The cache was not empty when you began. Run the puller once more with `LAWLIBRARY_HTTP_CACHE` set to a new, empty directory, and use that directory from then on. |
| `cut short` | The puller wrote part of a text from a page cut short. Give it the guard it lacks. |
| `steady` | A second copy of a source page gives another `source_sha256`, or another text. The check says which. For the fingerprint, declare the generated value in the puller's `VOLATILE` list as the check describes. For the text, the publisher changed it between two requests or the markers take in something generated: look with the probe's `--twice`. |
| `sources` | A statement has no quote, or the quote is not in its source word for word. Read the source again and copy the passage exactly. |

Then finish as `expand-library` section 5 says. A worker with a brief writes its report and
does not commit. Someone working alone commits one corpus per commit, with its `index/`
changes and a message that says what changed in the law ("King County Charter: Section 230.40
amended by Ordinance N, effective D") or that the refresh found no change, and after the last
unit of the pull request runs:

```bash
python3 tools/plugin_version.py --bump
```

The version bump is what carries the new text to people who installed the plugin.

A corpus whose licence has `needs_review: true` stays flagged after a refresh. Only a person
clears it.
