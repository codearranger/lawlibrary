# Contributing

The library grows one unit at a time: a jurisdiction, a court or a corpus. Each unit is
complete and checked before the next begins.

Agents: use the maintainer skills in `.claude/skills/`. `expand-library` is the entry point,
and it routes to `add-jurisdiction`, `add-court`, `add-corpus` and `refresh-corpus`. The
checklists below are the short form of those skills. To have several agents make units at the
same time, the agent that coordinates follows `delegate-work` and reviews each unit with
`review-unit` before it lands.

Read [docs/conventions.md](docs/conventions.md) first. To see what is missing:

```bash
python3 tools/coverage_report.py
```

## Rules every change follows

1. **Text is pulled, never typed.** Law text reaches `library/` only through a puller. If it
   cannot be pulled, leave a stub that points to the official source.
2. **Our own statements cite law.** A `notes` or `authority` entry cites the provision you
   read, and you keep a quote from each source to prove it. What you cannot source, leave
   out. Nothing is written from memory.
3. **Path is identity.** Decide where a thing goes before you create it. A rename changes its
   ID.
4. **Records are honest.** Record the licence, the currency and the gaps as they are. Never
   clear `license.needs_review` yourself, and never commit text whose licence is
   `restricted-pointer-only`.
5. **Fetch as a guest.** Read a publisher's page only with `tools/probe.py` or a puller: one
   request at a time, a generic User-Agent, robots.txt respected, including a `Content-Signal`
   that reserves a use of the pages (`ai-train=no` does not stop a fetch: the library trains no
   model). Do not work around a site that refuses automated readers.
6. **Do not weaken a check.** If the validator, the verbatim check or a test fails, the content
   is wrong until shown otherwise.

## Add a jurisdiction

1. Decide the ID with the placement rule (conventions, section 3). The parent must exist.
2. Find its official sources: constitution or charter, legislation, courts. Open each with
   `tools/probe.py`.
3. Scaffold it. The command for Seattle:
   ```bash
   python3 tools/new_jurisdiction.py us/wa/seattle --name Seattle --level municipality --kind "first class charter city" --within us/wa/king-county --ocd-id ocd-division/country:us/state:wa/place:seattle
   ```
4. Fill in `description` and `official_sources`, and add sourced `notes` (how its law relates
   to the layers above and below, with the provisions that say so). For each source of a note,
   copy the passage that carries it into an evidence file outside the repository.
5. Finish (below). Then check the new entry's `applicable` list in `index/jurisdictions.json`.

## Add a court

1. The jurisdiction it is filed under, its `system`, every jurisdiction in its `territory` and
   every court in its `appeals_to` must exist. Add a system's courts from the top down.
2. Find the law first: the provisions that create the court, define its jurisdiction, fix its
   territory, and say where its decisions are reviewed. Keep the passage of each in an evidence
   file outside the repository.
3. Scaffold it. The command that began the King County Superior Court record:
   ```bash
   python3 tools/new_court.py us/wa/king-county superior-court --name "King County Superior Court" --system us/wa --kind trial-general --site-url https://kingcounty.gov/en/court/superior-court --authority us/wa/corpora/constitution/constitution#article-iv-section-5 --authority "https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010"
   ```
4. Complete the record: `divisions`, `appeals_to`, `rules`, the official sources (rules,
   orders, e-filing, forms, fees, calendar), and an `authority` entry behind each statement.
5. Add the court's rule sets as corpora, as stubs if they cannot be pulled yet, and list each
   in `rules`.
6. Finish (below). Then check `courts_serving` for the places the court serves.

## Add a corpus

1. Define it: the owner (a jurisdiction or a court), a short name, a type, and how it divides
   into documents.
2. Settle the licence before fetching the text.
3. Probe the source with `tools/probe.py`: whether the publisher lets the page be read, the
   page that holds the whole text, the markers that bound it, the markup it uses.
4. Scaffold the stub record and a puller skeleton:
   ```bash
   python3 tools/new_corpus.py us/wa rcw --title "Revised Code of Washington" --type code --authority "Washington State Legislature" --source-url https://app.leg.wa.gov/rcw/ --license-status government-open --license-basis edict-of-government --citation RCW
   ```
   Pass `--pdf` when the source is a PDF, and `--no-puller` for a source the helpers cannot
   read yet. A corpus that is already a stub gets its skeleton from `tools/new_puller.py`.
5. Write the puller from an existing one of the same kind. It uses only `tools/lib/pull.py`,
   bounds the text on both sides, says how it treats each kind of markup, and checks a count of
   its own.
6. Run it, then read a sample of the output against the live source. The unit check proves
   the guards: it runs the puller again, feeds it pages cut short, which it must refuse, and
   feeds it a second copy of a source page, which must give the same files.
7. Write `coverage_notes`. If the source cannot be read, delete the skeleton and the `puller`
   line and leave the stub.
8. Finish (below).

## Refresh a corpus

Run its puller from a new, empty page cache, then read the diff. A change in the text should
match a real amendment that you can find at the source. A change you cannot explain is parser
drift: restore the corpus and fix the puller. A refusal to write is the puller doing its job;
find out what changed on the page before touching a marker or a count.

## Finish

Rebuild the index. This also writes the three tables in `README.md`, which are never edited by
hand:

```bash
python3 tools/build_index.py
```

Prove the unit. The check runs the validator, the index check and the tests, runs the puller
again, and finds each quote of the evidence file in its source. It must end in `UNIT OK`:

```bash
python3 tools/check_unit.py
```

```bash
python3 tools/check_unit.py --evidence /somewhere/outside/the/repository/evidence.yaml
```

After the last unit of a pull request:

```bash
python3 tools/plugin_version.py --bump
```

- Commit each unit by itself, together with its `index/` change. Commit the version bump and
  both manifests at the end.
- An agent working from a brief does not commit: it ends with the report that
  `.claude/skills/delegate-work/references/worker-contract.md` describes.
- Bump a skill's `version:` when you change that skill.
- In the pull request, say what was added, what was left as a stub and why, and anything a
  person has to decide (a licence review, a placement that could go two ways).
