---
name: refresh-corpus
description: >
  Use this skill to bring lawlibrary up to date: "refresh the library",
  "re-pull the Washington constitution", "update stale corpora", "has the
  King County Charter changed", "rerun the pullers", "check for
  amendments", "re-verify the court records", "the puller is failing".
  It finds stale corpora and stale records with tools/coverage_report.py,
  reruns each corpus's puller against the live source, and reads the diff
  to tell a real amendment from parser drift and from lost text. It
  repairs a puller the source's layout has broken without loosening its
  checks, re-checks the notes and court records that cite changed
  provisions, updates verified dates, and commits each corpus with a
  rebuilt index and a plugin version bump. Project-scoped maintainer
  skill; not shipped in the plugin.
version: 0.2.0
---

# Refresh a Corpus

> Project-scoped maintainer skill. A snapshot that nobody re-checks turns into wrong law with a
> confident citation, so refreshing is part of what the library promises.

A document changes only by running its puller. Never edit a document by hand to bring it up to
date, even for one word.

## 1. Choose what to refresh

```bash
python3 tools/coverage_report.py --stale-days 180
```

Refresh what the user named. Otherwise take "Corpora retrieved more than N days ago", then
"Courts and notes verified more than N days ago" (section 6). The `puller` field in a
corpus's `corpus.yaml` names its script. A stub has no text to refresh; that is `add-corpus`.

## 2. Rerun the puller, live

Make sure `LAWLIBRARY_HTTP_CACHE` is not set, so that `retrieved` records a real fetch:

```bash
unset LAWLIBRARY_HTTP_CACHE
python3 pullers/us/wa/king-county/charter.py
git diff --stat library/
```

The puller either writes the corpus or prints `REFUSING TO WRITE:` and leaves it untouched.

## 3. If the puller wrote: read the diff

| What changed | Meaning | Do |
|---|---|---|
| Only `retrieved` (and the "Retrieved" line under the title) | The source is byte for byte what it was: `source_sha256` is the same | Commit. It records that the text was checked. |
| `source_sha256`, and no text | The publisher changed its markup, not its words | Commit. |
| Text, where the source shows an amendment | A real amendment | Confirm it on the live page: the new wording, and the amendment or ordinance the source cites for it. Go on to section 5. |
| Text, with the same words differently split or spaced | Parser drift | Fix the puller so that its output is stable, rerun, and confirm the drift is gone. |
| Text missing or cut short | Lost text | Treat it as a failure. Restore that corpus's directory with `git checkout --` and fix the puller, adding the guard that would have caught it. |

Look at `source_updated` and `currency_note` in the diff too. If the text changed and they did
not, the puller is not reading the page's currency statement correctly.

## 4. If the puller refused

Read the message. It names the rail that stopped it.

| Message | Cause | Do |
|---|---|---|
| A start or end marker was not found | The page layout changed | Probe the page again (`add-corpus`, step 3) and choose new markers |
| The source uses markup the puller does not account for | The publisher started using a tag it did not use before | Look at what the tag marks. It may be how the page now shows amended or repealed text. Add it to `HANDLED` with a sentence that says so, and handle it. |
| The verbatim check failed | The parser no longer fits the page | `../add-corpus/references/puller-lessons.md` lists the usual causes |
| The text does not begin or end as expected | A boundary moved, or the first or last provision really changed | Check the live page before touching `FIRST_WORDS` or `LAST_WORDS` |
| Fewer units than the minimum | The parse lost units, or the source really has fewer | Count on the live page. Change `MIN_UNITS` only when the source's own count changed, and say which units went in the commit message. |
| A redirect, a robots.txt refusal, a 403 | The page moved, or the site no longer wants automated readers | If it moved, find the new official address and update the puller, `source_urls` and the jurisdiction's `official_sources`. If the site refuses, do not work around it: keep the last snapshot and add to `coverage_notes` that refreshing has been refused since today's date. |

Never loosen a check to make a refusal go away. A check may change only because the source
really changed, and the commit message says what changed.

## 5. After a real amendment

1. **Statements that cite the changed text.** Find them:

   ```bash
   grep -rn "us/wa/king-county/corpora/charter/charter#" library --include=*.yaml
   ```

   Read each cited heading again. Correct or remove any note or authority entry the amendment
   made untrue, and update its `verified` date. `tools/validate.py` catches a reference whose
   heading no longer exists, and nothing catches a note that has quietly become wrong.
2. **The corpus record.** Bring `coverage_notes` and `description` in line when units were
   added or repealed.
3. **The puller's constants.** Raise `MIN_UNITS` when the source grew, so that the guard keeps
   its strength.

## 6. Records go stale too

For each court and note the report lists as stale:

1. Open every source in its `authority` and `notes` entries and read the provision again.
2. Correct what has changed. Remove a statement you can no longer source.
3. Open each `official_sources` URL. Replace a dead one with the publisher's current page.
4. Set `verified` to today on each entry you checked, and on the court record as a whole.

## 7. Finish

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 -m pytest -q
python3 tools/plugin_version.py --bump
```

Commit one corpus per commit, with its `index/` changes. The message says what changed in the
law ("King County Charter: Section 230.40 amended by Ordinance N, effective D") or that the
refresh found no change. The version bump is what carries the new text to people who installed
the plugin.

A corpus whose licence has `needs_review: true` stays flagged after a refresh. Only a person
clears it.
