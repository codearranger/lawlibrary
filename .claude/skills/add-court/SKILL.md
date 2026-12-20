---
name: add-court
description: >
  Use this skill to add a court to lawlibrary, or to bring a court record
  up to date: "add the Seattle Municipal Court", "add the courts for
  Pierce County", "add the Oregon Supreme Court", "add the Eastern
  District of Washington", "which courts serve <place> and are they in
  the library", "add this court's rules", "update the court's territory".
  It decides where the court is filed, finds the law that establishes the
  court, its kind, its territory, its divisions and where its decisions
  are reviewed, scaffolds court.yaml with tools/new_court.py, and
  completes the record: official sources (site, rules, orders, e-filing,
  forms, fees, calendars), routes of appeal, the rule sets that govern
  practice there, and an authority entry behind every statement. The
  court's own rules, orders and fee schedules are corpora added with
  add-corpus. Project-scoped maintainer skill; not shipped in the plugin.
version: 0.2.0
---

# Add a Court

> Project-scoped maintainer skill. The court model is described for readers in
> `library/README.md` ("Courts") and defined in `schema/court.schema.json`.

A court record states law: whose judicial power the court exercises, what kind of court it
is, which places it serves, where its decisions are reviewed, and which rules govern practice
there. An agent will use it to tell a person where to file and what rules to follow. So every
one of those statements is backed by an `authority` entry that cites the provision, and a
statement you cannot source is left out.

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

## 3. Find the law first

Open the official text of each provision (`../add-jurisdiction/references/source-discovery.md`
says what counts). You need:

| Statement | What to find |
|---|---|
| `system`, `kind` | The provision that creates the court and vests judicial power in it, and the one that defines its jurisdiction |
| `territory` | The provision that fixes the area it serves: its county, its district, its circuit |
| `divisions` | The provision that divides the court and assigns places to each division |
| `appeals_to` | The provision that says which court reviews its decisions, and by what kind of review |
| `rules` | The provision that gives the rule-making power, or that applies a rule set to this court |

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
- `--territory` lists the jurisdictions served (default: the one the court is filed under).
  List only jurisdictions the library holds. When the court also serves places the library
  does not hold, name them with `--territory-note`, citing the provision; the record then gets
  `territory_complete: false`.
- List the largest jurisdiction the court serves in full. A state supreme court's territory
  is the state; do not also list its counties.

## 5. Complete the record

Open `library/<court id>/court.yaml`. The records under `library/us/courts/` and
`library/us/wa/` show every field in use.

**`description`** (replace the TODO). What the entry covers. No statement of law.

**`official_sources`**. The scaffold holds the court's site. Add the pages a litigant needs,
each opened today: `kind` is one of `site`, `rules`, `orders`, `efiling`, `forms`, `fees`,
`calendar`, `directory`, `opinions`, `other`.

**`divisions`**. For a court that sits in divisions with their own areas: `name`, `territory`
(jurisdictions the library holds, possibly an empty list) and `territory_note` for the rest.
Give `seat` only with a source in `authority` or a note.

**`appeals_to`**. Where review is sought, most usual first. Each entry has `court` (an ID in
the library) and `route`: the kind of review and its limits, with the citation in words
("Petition for review, granted at the discretion of the supreme court (RCW 2.06.030)").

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

A corpus of type `court-rule` filed under a court must be listed in that court's `rules`, or
validation fails. Pulling the text is `add-corpus`.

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
Replace the scaffold's TODO note with what each source establishes.

**`notes`**. Other sourced statements a litigant needs, with `topic` (`overview`,
`jurisdiction`, `procedure`, `filing`, `other`), `text`, `sources` and `verified`: mandatory
e-filing, appeals the court itself hears, a monetary limit. The sourcing rule is the same as
for a jurisdiction's notes: read it today, cite the provision, or leave it out.

**`identifiers`**. The court's ID in other systems. Add a value only after checking it against
that system's own listing today. A guessed identifier sends a reader to the wrong court's
decisions, so an absent one is better.

**`verified`**. The date you last checked the whole record against its sources.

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

## 7. The court's own procedures

A court's own rules, orders and schedules are corpora owned by the court, added with
`add-corpus` using the court as owner:

| What | Corpus type |
|---|---|
| Local rules | `court-rule` |
| General orders, standing orders, administrative orders | `court-order` |
| Practice guides and manuals the court publishes | `practice-guide` |
| The court's list of forms | `form-index` |
| Its fee schedule | `fee-schedule` |

## 8. Keeping a record true

When a jurisdiction the court serves is added to the library:

1. Add its ID to `territory`, or to the right division's `territory`.
2. Take the place out of the `territory_note` it was named in.
3. When no note names a missing place any more, set `territory_complete: true` and remove the
   empty notes.
4. Re-check the record against its sources, update `verified`, and run step 6 again.

When the coverage report lists the court under stale records, re-read every source in
`authority` and `notes`, correct what has changed, and update the `verified` dates.
