---
name: expand-library
description: >
  Use this skill when asked to grow or maintain the lawlibrary corpus
  without a more specific instruction: "expand the library", "what is
  missing", "what should we add next", "add more law", "work on the
  library", "add <place>", "add <a body of law>", "add the courts for
  <place>", "what does the coverage report say". It reads
  tools/coverage_report.py, picks the next target in the order
  docs/roadmap.md sets, and routes to add-jurisdiction, add-court,
  add-corpus or refresh-corpus, or to delegate-work when several units
  can be made at once by other agents, with review-unit before anything
  lands. It also holds the rules every change follows: law text is pulled
  from its publisher and never typed, every statement the library makes
  in its own voice stands on a quote from its source, and each unit ends
  with tools/check_unit.py. Project-scoped maintainer skill; not shipped
  in the plugin.
version: 0.3.4
---

# Expand the Library

> Project-scoped maintainer skill, for agents working in this repository. Agents that only read
> the library use `library/README.md` and the plugin's `law-library` skill instead.

## What the library is for

lawlibrary is a law library for agents doing legal work for people: any place, any kind of
primary law, and the courts that apply it. A reader has to be able to trust four things:

1. the text under a heading is the publisher's text and nothing else;
2. operative law can be told apart from notes, history and superseded text;
3. each document says how current it is, and each corpus says what it leaves out;
4. what the library does not hold is stated, never guessed around.

Every rule below protects one of those. When a rule gets in the way of adding something, the
rule wins and the thing goes in as a stub that points to its official source.

## 1. See where things stand

```bash
python3 tools/coverage_report.py
```

| Report section | What it means | Skill |
|---|---|---|
| Records still containing TODO | A scaffold that was never finished. Finish it or remove it before starting anything new. | whichever made it |
| Stub or partial corpora | No text yet (`stub`), or part of the source left out (`partial`). Read `coverage_notes` first: some corpora are stubs on purpose, because the publisher reserved its pages or a person has to decide. A stub whose note gives a reason that no longer holds is looked at again. | `add-corpus`, and its last section for a second look |
| Courts whose rules are not all in the library | The rule sets named are stubs. One shared set (statewide or federal rules) clears several courts at once. | `add-corpus` |
| Courts that also serve places the library does not hold | Add the places, then add them to the court's `territory`. | `add-jurisdiction`, then `add-court` (its last section) |
| Territory notes that name a place the library holds | The place was added after the court's record was written, and the record still says it is missing. Each line is a unit: the place goes into `territory` and out of the note. Do these before anything new. | `add-court` (its last section) |
| Jurisdictions no trial court in the library serves | The place has law in the library and no court to apply it. | `add-court` |
| Planned jurisdictions not yet created | Entries in a `children_planned` list. | `add-jurisdiction` |
| Jurisdictions with no corpora | A registry entry with no text. Start with its founding document. | `add-corpus` |
| Corpora whose licence needs review | A person decides this, not an agent. Never clear the flag yourself. You can help by finding a publisher whose terms allow the text to be held. | `add-corpus` (licence checklist) |
| Corpora retrieved more than N days ago | Snapshots that may be out of date. | `refresh-corpus` |
| Courts and notes verified more than N days ago | Statements nobody has checked lately. | `refresh-corpus` (its last section) |

`--json` gives the same report for a script. `--stale-days` changes the age limit (default 180).

## 2. Pick the target

1. **What the user asked for.** Check its prerequisites first: a corpus needs its jurisdiction
   or court, a court needs the jurisdictions it serves, a jurisdiction needs its parent. Add
   what is missing, top down.
2. **Unfinished work.** TODO records, then anything a previous run left half done.
3. **Depth before breadth.** Finish the chain the library has already started before opening
   another place. For a place in the library, in this order: its founding document, the rules of
   the courts that serve it, its statutes or code, its regulations, its ordinances, then the
   places and courts still missing from its chain (a county's cities, a city's municipal court).
4. **Breadth.** New jurisdictions and courts with verified official sources, even before any
   text is pulled. A registry entry lets a reader learn where the official text lives.
5. **Freshness.** Stale corpora and stale records.

`docs/roadmap.md` says which chain comes first and why. If the user's request and this order
disagree, do what the user asked and mention what the report shows.

A unit is one jurisdiction, one court or one corpus. Finish one before the next that depends
on it.

## 3. Route

| Job | Skill |
|---|---|
| A country, state, county, city, tribal nation, special district or supranational body | `add-jurisdiction` |
| A court, its territory, its routes of appeal, the rule sets that govern it | `add-court` |
| A body of law with a puller: constitution, code, rule set, treaty, orders, fee schedule | `add-corpus` |
| An existing corpus that may be out of date, or records to re-check | `refresh-corpus` |
| Several units that do not depend on each other, or units to hand to other agents | `delegate-work` |
| A unit someone else made, before it lands | `review-unit` |

Before any of them, read `docs/conventions.md` once. It is the full statement of the layout,
the naming and placement rules, and what a document looks like.

Two tools serve every skill:

| Tool | Use |
|---|---|
| `tools/probe.py` | Look at a source the way a puller will: what its robots.txt says, whether the page may be read, its headings, links and text. Every page is read with it, or by a puller. |
| `tools/check_unit.py` | Prove a finished unit: only a unit's files changed, the text is what its puller writes, the puller refuses a page cut short, a second copy of a source page gives the same files, every new address answers, and every new statement stands on a quote from its source |

## 4. Rules every change follows

- **Law text is pulled, never typed.** Text reaches `library/` only through a puller that
  fetched it from the publisher and passed the checks in `tools/lib/pull.py`. Never write law
  text from memory, paste it from a chat, correct a typo in it or fill a gap in it. If the
  source cannot be read, the corpus stays a `stub`.
- **The library's own statements stand on a quote.** A `notes` entry or a court's `authority`
  entry is a statement of law in our words. Each cites a source you opened and read today: a
  library reference that resolves, or the https URL of the official text. For each source, a
  passage copied from it goes into an evidence file, and the unit check finds the passage in
  the source. No passage, no statement.
- **Nothing is written from memory.** An address, a code, a date or a citation is taken from
  a page opened today.
- **Path is identity.** Every ID is the path under `library/`. Follow the naming and placement
  rules; do not invent a scheme for one place.
- **Records say what is true, including what is missing.** `status`, `coverage_notes`,
  `currency_note`, `license` and `territory_complete` are read by agents deciding whether to
  rely on the text. An honest "partial" is worth more than an optimistic "complete".
- **Fetch as a guest.** Pages are read only through `tools/probe.py` and the pullers. They ask
  robots.txt, keep to the site's crawl delay, send a generic client name, and stop when the
  site disallows the page, reserves a use other than training with a `Content-Signal`, or closes the
  page to AI readers. Never work around a refusal with another tool, another client name or
  a copy found elsewhere. Leave a stub, say what was tried in `coverage_notes`, and let a
  person decide.
- **Do not weaken a check to get a result through.** A failing verbatim check, markup census,
  unit check or validator rule means the output is not yet right. Find out why.

## 5. Finish every unit the same way

```bash
python3 tools/build_index.py
python3 tools/check_unit.py
```

- `build_index.py` rewrites `index/` and the three tables in `README.md`. Never edit either by
  hand.
- `check_unit.py` runs the validator, the index check and the tests as well as its own checks.
  It takes `--evidence` with the file of quotes when the unit adds statements, and reads pages
  from `LAWLIBRARY_HTTP_CACHE` when that is set. Its last line must be `UNIT OK`.
  `UNIT NOT OK` names what to fix in the unit. `UNIT NOT PROVEN` names what it could not
  compare.

Then it depends on who you are:

- **A worker with a brief** (the brief names `UNIT`, `SKILL`, `WORKTREE` and `WORK`): do not
  commit and do not bump the version. Write the report that
  `.claude/skills/delegate-work/references/worker-contract.md` describes.
- **Working alone**: commit the unit by itself, with a message that names what was added and
  where it came from. After the last unit of the pull request, run:

  ```bash
  python3 tools/plugin_version.py --bump
  ```

  An install is cached by version, so text that changes without a bump never reaches the
  people who installed the plugin. CI checks this on every pull request.

Then tell the user plainly: what was added, with counts (units, documents, courts); what was
left as a stub and why; and anything that needs a person, such as a licence to confirm, a
publisher that reserved its pages or a source that refused automated access.
