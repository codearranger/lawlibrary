---
name: add-court
description: >
  Use this skill to add a court to lawlibrary, or to bring a court record
  up to date: "add the Seattle Municipal Court", "add the courts for
  Pierce County", "add the Oregon Supreme Court", "add the Eastern
  District of Washington", "which courts serve <place> and are they in
  the library", "add this court's rules", "update the court's territory".
  It decides where the court is filed, finds and reads the law that
  establishes the court, its kind, its territory, its divisions and where
  its decisions are reviewed, scaffolds court.yaml with
  tools/new_court.py, and completes the record: official sources (site,
  rules, orders, e-filing, forms, fees, calendars), routes of appeal, the
  rule sets that govern practice there, and an authority entry behind
  every statement, each standing on a quote from the provision. It ends
  with tools/check_unit.py. The court's own rules, orders and fee
  schedules are corpora added with add-corpus. Project-scoped maintainer
  skill; not shipped in the plugin.
version: 0.6.0
---

# Add a Court

> Project-scoped maintainer skill. The court model is described for readers in
> `library/README.md` ("Courts") and defined in `schema/court.schema.json`.

A court record states law: whose judicial power the court exercises, what kind of court it
is, which places it serves, where its decisions are reviewed, and which rules govern practice
there. An agent will use it to tell a person where to file and what rules to follow. So every
one of those statements is backed by an `authority` entry that cites the provision, every
entry stands on words copied from that provision, and a statement you cannot source is left
out.

If you were given a brief, read `.claude/skills/delegate-work/references/worker-contract.md`
first. It tells you where you work and how you finish.

## 1. Where the court goes

A court is filed under the place or government it is named for:

| Court | ID |
|---|---|
| A national court | `us/courts/scotus`, `us/courts/ca9`, `us/courts/wawd` |
| A statewide court | `us/wa/courts/supreme-court`, `us/wa/courts/court-of-appeals` |
| A county's court, even when it is a state court | `us/wa/king-county/courts/superior-court` |
| A city's court | `<city id>/courts/municipal-court` |

`system` records whose court it is, so a county's superior court sits under the county with
`system: us/wa`.

The directory name is the court's short name within that directory: `superior-court`,
`district-court`, `supreme-court`. Where one directory holds many courts of the same kind
(the federal district courts under `us/courts/`), use the short form the court system itself
uses, such as the one in the court's own web address (`wawd`, `ca9`).

## 2. What must exist first

- The jurisdiction the court is filed under, the `system` jurisdiction, and every jurisdiction
  you will list in `territory` (`add-jurisdiction`).
- Every court named in `appeals_to`. Add a system's courts from the top down: the court of
  last resort, then the intermediate court, then the trial courts.
- Every corpus named in `rules`. A rule set the library does not hold yet goes in as a stub
  (step 5).

Check each with `python3 tools/lookup.py us/wa/courts`, which lists what is filed there. A
missing jurisdiction or court is its own unit, done first: if you have a brief, stop and
report it.

## 3. Find the law first, and keep the words

Open the official text of each provision (`../add-jurisdiction/references/source-discovery.md`
says what counts). You need:

| Statement | What to find |
|---|---|
| `system`, `kind` | The provision that creates the court and vests judicial power in it, and the one that defines its jurisdiction |
| `territory` | The provision that fixes the area it serves: its county, its district, its circuit |
| `divisions` | The provision that divides the court and assigns places to each division |
| `appeals_to` | The provision that says which court reviews its decisions, and by what kind of review |
| `rules` | The provision that gives the rule-making power, or that applies a rule set to this court |

Read each provision where it is published. For text the library holds:

```bash
python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-iv-section-5
```

For a page:

```bash
python3 tools/probe.py --text 'original jurisdiction' --context 800 "https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010"
```

As you read, copy the passage that carries each statement into your evidence file, one entry
for each source:

```yaml
- source: us/wa/corpora/constitution/constitution#article-iv-section-5
  quote: There shall be in each of the organized counties of this state a superior court
- source: https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010
  quote: The superior court shall have original jurisdiction in all cases in equity
```

A quote is one unbroken passage of 30 characters or more, exactly as printed. If you find no
provision for a statement, the statement does not go in the record. The first three (`system`,
`kind`, `territory`) are required: without a provision for each, the court cannot be added
yet, and you stop and say what you looked for.

A provision that creates a class of courts (a superior court in each county, a municipal
court in each city above a given size) does not name your court. Write what the provision
says of the class, in its own words and with every condition it states. To say that your
court is one of that class, cite a source that names the court. If the only one the probe
reads is the court's own official page, say whose words they are and quote them
(`docs/conventions.md`, section 8). Nothing else in the record may rest on such a page.

`kind` is the library's own classification, so that courts can be compared across systems:

| `kind` | Use for |
|---|---|
| `last-resort` | The highest court of its system |
| `appellate` | An intermediate court of appeal |
| `trial-general` | The system's trial court of general jurisdiction |
| `trial-limited` | A trial court limited by subject, amount or offence: district, municipal, justice, small claims |
| `specialized` | A court for one subject: bankruptcy, tax, family, probate |
| `tribunal` | A body that adjudicates outside the judiciary: an administrative hearings office, a board of appeals |

Where the court's own law uses other words, say in the authority `note` why the kind fits.

## 4. Scaffold

This is the command that began the King County Superior Court record:

```bash
python3 tools/new_court.py us/wa/king-county superior-court \
    --name "King County Superior Court" --system us/wa --kind trial-general \
    --site-url https://kingcounty.gov/en/court/superior-court \
    --authority us/wa/corpora/constitution/constitution#article-iv-section-5 \
    --authority "https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010"
```

- `--authority` is repeatable and required. Each value is a library reference that resolves,
  or the https URL of the official text. The tool checks library references before it writes.
- `--site-url` is the court's own site, opened with the probe today.
- `--territory` lists the jurisdictions served (default: the one the court is filed under).
  List only jurisdictions the library holds. When the court also serves places the library
  does not hold, name them with `--territory-note`, citing the provision; the record then gets
  `territory_complete: false`.
- List the largest jurisdiction the court serves in full. A state supreme court's territory
  is the state; do not also list its counties.

## 5. Complete the record

Open `library/<court id>/court.yaml`. The records under `library/us/courts/` and
`library/us/wa/` show every field in use. No field may still say TODO when you finish.

**`description`** (replace the TODO). What the entry covers. No statement of law, and nothing
that the next unit will make untrue ("not yet in the library", "will be added").

**`official_sources`**. The scaffold holds the court's site. Add the pages a litigant needs,
each opened with the probe today: `kind` is one of `site`, `rules`, `orders`, `efiling`,
`forms`, `fees`, `calendar`, `directory`, `opinions`, `other`. `calendar` is the court's
hearing calendar. A page of court holidays or opening hours is `other`. Find them from the
court's own site:

```bash
python3 tools/probe.py --links 'rule|order|form|fee|filing|calendar' https://kingcounty.gov/en/court/superior-court
```

**`divisions`**. For a court that sits in divisions with their own areas: `name`, `territory`
(jurisdictions the library holds, possibly an empty list) and `territory_note` for the rest.
Give `seat` only with a source in `authority` or a note.

**`appeals_to`**. Where review is sought, most usual first. Each entry has `court` (an ID in
the library) and `route`: the kind of review and its limits, with the citation in words
("Petition for review, granted at the discretion of the supreme court (RCW 2.06.030)").
A provision often names the reviewing court by class ("the superior court of the county in
which the city is located"). The `authority` entry for `appeals_to` then needs a second source
that puts this court's place in that court's territory, such as the county's own list of its
cities, with a quote that names the place. Do not leave `appeals_to` out because the
provision names no court: find that second source. The record of
`us/wa/seattle/courts/municipal-court` shows the form.

**`rules`**. The rule sets that govern practice in the court, most specific first: its own
local rules, then the statewide or national sets. Each entry has `ref` (a corpus ID) and
`scope` (what that set governs here). For a rule set the library does not hold, create the
stub first, as was done for the Western District of Washington:

```bash
python3 tools/new_corpus.py us/courts/wawd local-rules --type court-rule \
    --title "Local Rules of the United States District Court for the Western District of Washington" \
    --authority "United States District Court for the Western District of Washington" \
    --source-url https://www.wawd.uscourts.gov/local-rules-and-orders \
    --license-status public-domain --license-basis us-federal-work --no-puller
```

Replace the TODO that the tool leaves in the stub's `coverage_notes` with what the corpus will
hold and why it holds no text yet, in words that stay true once the text is pulled ("Holds no
text yet." and never "Not pulled yet."). Three things are read from the page before the stub
is written, not taken from another court's stub:

- **The licence.** Find the publisher's terms page in the footer of the rules page, open it,
  and work through `.claude/skills/add-corpus/references/license-checklist.md`. Pass
  `--license-terms-url` and `--license-notes` with what that page says and the date you
  read it.

  ```bash
  python3 tools/probe.py --links 'terms|copyright|polic|legal' https://www.seattle.gov/courts/for-attorneys/local-court-rules
  ```

- **What the court calls its rules.** A court can number its rules with more than one prefix
  (the Seattle Municipal Court uses SMCLR and SMCLIR). List the headings of the rules page
  with `--find` and name every prefix in the stub's `--description` and in the `scope` of the
  court's `rules` entry.
- **The description.** Pass `--description`: the tool writes none by itself.

 A corpus of type `court-rule` filed under a court must be
listed in that court's `rules`, or validation fails. Pulling the text is `add-corpus`, a unit
of its own.

**`authority`**. One entry per group of statements that share their sources:

```yaml
authority:
- supports: [system, kind, territory]
  sources:
  - us/wa/corpora/constitution/constitution#article-iv-section-5
  - https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010
  note: >-
    Article IV, section 5 puts a superior court in each organized county. RCW 2.08.010 gives
    it original jurisdiction in all cases not vested exclusively in another court.
```

`supports` takes `system`, `kind`, `territory`, `divisions`, `appeals_to` and `rules`. The
first three must always be covered, and the other three whenever the record has that field.
Replace the scaffold's TODO note with what each source establishes, in words your quotes
carry. Every source listed needs a quote in the evidence file.

**`notes`**. Other sourced statements a litigant needs, with `topic` (`overview`,
`jurisdiction`, `procedure`, `filing`, `other`), `text`, `sources` and `verified`: mandatory
e-filing, appeals the court itself hears, a monetary limit. The sourcing rule is the same as
for `authority`: read it today, copy the passage, cite the provision, or leave it out. A page
about the court (an "about us" page, a guide for the public) does not support a statement of
law. The one exception is in section 3: the court's own page, quoted as the court's words,
for the fact that a provision about a class of courts applies to this court.

**`identifiers`**. The court's ID in other systems. Add a value only after finding it in that
system's own listing today. A guessed identifier sends a reader to the wrong court's
decisions, so an absent one is better.

**`verified`**. The date you checked the whole record against its sources: today, from
`date +%F`.

## 6. Validate, index, and read the result

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 tools/lookup.py us/wa/king-county/courts/superior-court
```

Then read `courts_serving` for each place the court serves, in `index/jurisdictions.json`.
The list runs one court system at a time, nearest system first, from the lowest court to the
highest. Check that the new court is there, in the right position, and that a court with
divisions shows the right division for the place. An empty `divisions` list in the index
means the record does not say which division serves the place: fix the division territories.

`python3 tools/coverage_report.py` should no longer list a served place under "no trial
court", and lists the court under "rules not all in the library" until its rule sets hold
text.

## 7. Check the unit

```bash
python3 tools/check_unit.py --evidence /somewhere/outside/the/repository/evidence.yaml
```

Pass your own evidence file. The last line must be `UNIT OK`. The `sources` check opens every
address the record gives, looks for every quote in its source, and prints each authority entry
and note beside its quotes. Read that part yourself: does each quote carry what the entry
says, and nothing less?

| The check says | Do |
|---|---|
| an address "does not answer" | Open the right page with the probe and record that address |
| "this client is not given" an address | The site turns automated readers away. It cannot support a statement. As an official source it needs a `linked_from` entry in the evidence file (`../add-jurisdiction/references/source-discovery.md`). |
| "no quote in the evidence file stands in" a source | Add the passage, or remove the source and whatever rested on it alone |
| "the quote is not in ... word for word" | Copy the passage again from what the probe or `tools/lookup.py` prints. Do not retype it. |
| "the quote stands in text that ... strikes through" | Struck text is text taken out, and nothing rests on it. Quote the text that stands, or remove the statement. |
| "is a PDF the check could not read" | Say so in your report. A reviewer compares it by eye. |

Then finish as `expand-library` section 5 says: a worker with a brief writes its report and
does not commit; someone working alone commits the unit.

## 8. The court's own procedures

A court's own rules, orders and schedules are corpora owned by the court, added with
`add-corpus` using the court as owner. Each is a unit of its own:

| What | Corpus type |
|---|---|
| Local rules | `court-rule` |
| General orders, standing orders, administrative orders | `court-order` |
| Practice guides and manuals the court publishes | `practice-guide` |
| The court's list of forms | `form-index` |
| Its fee schedule | `fee-schedule` |

## 9. Keeping a record true

When a jurisdiction the court serves is added to the library, the coverage report lists the
court under "Territory notes that name a place the library holds". The change is a unit of
its own:

1. Read the source that supports `territory` again (the `authority` entry names it), find the
   passage that names the place, and put it in the evidence file as section 3 says. The unit
   check then shows that the passage stands in the source on the day of the change.
2. Add the place's ID to `territory`, or to the right division's `territory`.
3. Take the place out of the `territory_note` it was named in, and correct every other
   sentence of the record that says the place is not held.
4. When no note names a missing place any more, set `territory_complete: true` and remove the
   empty notes.
5. Run steps 6 and 7 again, with `--evidence`. Leave the `verified` dates as they are, unless
   you read every source of the record again: they say when that was last done, and this
   change read one source.

When the coverage report lists the court under stale records, re-read every source in
`authority` and `notes`, correct what has changed, and update the `verified` dates. An entry
you rewrite needs its quotes in the evidence file like a new one.
