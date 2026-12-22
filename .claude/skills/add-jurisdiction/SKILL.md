---
name: add-jurisdiction
description: >
  Use this skill to add a jurisdiction to lawlibrary at any level: a
  country, a state or province, a county, a city, a tribal nation, a
  special district, or a supranational body. Triggers: "add Seattle",
  "add Oregon", "add Canada", "add the European Union", "add Pierce
  County", "add the Tulalip Tribes", "create the jurisdiction for
  <place>", or any entry in a children_planned list. It decides the ID
  and where the directory goes (the naming and placement rules), opens
  the official publishers of the place's law with tools/probe.py,
  scaffolds jurisdiction.yaml with tools/new_jurisdiction.py, and fills
  the record: description, official sources, the relations within and
  member_of, and notes on how the place makes law and how its law relates
  to the layers above it, each standing on a quote from its source. It
  ends with tools/check_unit.py. It adds no law text (that is add-corpus)
  and no courts (that is add-court). Project-scoped maintainer skill; not
  shipped in the plugin.
version: 0.4.2
---

# Add a Jurisdiction

> Project-scoped maintainer skill. The rules it applies are stated in full in
> `docs/conventions.md` (sections 1 to 4 and 8); `tools/validate.py` enforces them.

A jurisdiction entry is a registry record: who the lawmaker is, where its law is officially
published, and how its law relates to the layers around it. It is worth adding even before any
text is pulled, because it tells a reader where the official text lives.

If you were given a brief, read `.claude/skills/delegate-work/references/worker-contract.md`
first. It tells you where you work and how you finish.

## 1. Decide the ID

The ID is the path under `library/`, and it never changes afterwards, so get it right first.
If your brief gives the ID, check it against these rules, and stop if it breaks one.

| What | Rule | Examples |
|---|---|---|
| International law | the root | `int` |
| Supranational body with its own law | a short lowercase name under `int/` | `int/eu`, `int/coe` |
| Country | top-level directory, ISO 3166-1 alpha-2, lower case | `us`, `ca`, `gb`, `de` |
| First-level subdivision | the suffix of its ISO 3166-2 code | `us/wa`, `ca/on`, `de/by` |
| Anything lower | the place's own name with its type word, hyphenated ASCII | `us/wa/king-county`, `us/la/orleans-parish`, `us/wa/seattle` |

**Placement rule.** A jurisdiction sits under the one jurisdiction that always wholly contains
its type. Anything that can be many-valued is a relation, not a parent:

- A county sits under its state. A city also sits under its state and names its county or
  counties in `within`, because a city can span counties and can change them.
- A country sits at the top level with `parent: int`. Membership of a supranational body is
  `member_of`, never a parent.
- `corpora` and `courts` are reserved names and cannot be jurisdictions.

`references/level-guides.md` works through each level, including tribal nations, special
districts, territories, capital districts and name clashes. Read the part for your level.

If the place is listed in a parent's `children_planned`, use that ID unless it breaks a rule
above. If it does, use the right ID and correct the list.

## 2. Check what exists

```bash
python3 tools/lookup.py us/wa
```

The parent must exist. A jurisdiction named in `--within` or `--member-of` must exist too. A
missing one is its own unit of work, done first: if you have a brief, stop and report it.

## 3. Research before you scaffold

Follow `references/source-discovery.md`. Open every page with the probe, never from memory:

```bash
python3 tools/probe.py https://kingcounty.gov/en/dept/council/governance-leadership/county-legislation-codes/king-county-code
python3 tools/probe.py --links 'charter|code' https://kingcounty.gov/en/dept/council/governance-leadership/county-legislation-codes/king-county-code
```

Keep a list of each address you open and the probe's verdict. You need, each from a page you
opened:

| What | Where it comes from | If you cannot open a page for it |
|---|---|---|
| The name the place uses for itself, and its formal name if that differs | Its own site, or its founding document | Stop: you do not know what you are adding |
| Its own term for what it is (`kind`): "home rule charter county", "first class city", "parish", "Land" | Its founding document, or the law that classifies it | Leave `kind` out |
| The county or counties a city lies in (`within`) | An official page that says so. The county's own list of its cities counts: the note then says that it is a list. | Stop |
| Its codes: ISO 3166, the Open Civic Data division ID, FIPS in the United States | The listings `references/source-discovery.md` names | Leave the code out. Never guess one. |
| Its legal system and the languages its law is officially published in | Inherited from the parent unless the place differs | Leave them to be inherited |
| The official publisher of each kind of law it makes | The clerk's or legislature's own pages | Leave that source out |
| Where its courts' decisions are published | The courts' own site | Leave it out |

When the probe says `REFUSED` for a publisher's page, do not read the page another way. The
address can still be recorded, so that a person can follow it, when an official page you can
read links to it. Find that link:

```bash
python3 tools/probe.py --links 'charter' https://kingcounty.gov/en/dept/council/governance-leadership/county-legislation-codes/king-county-code
```

`references/source-discovery.md`, "When a site refuses", says how to record it.

## 4. Scaffold

```bash
python3 tools/new_jurisdiction.py us/wa/seattle --name Seattle --level municipality \
    --kind "first class charter city" --within us/wa/king-county \
    --ocd-id ocd-division/country:us/state:wa/place:seattle
```

```bash
python3 tools/new_jurisdiction.py ca --name Canada --level country --iso-code CA \
    --legal-system mixed --languages en fr
```

```bash
python3 tools/new_jurisdiction.py int/eu --name "European Union" --level supranational \
    --legal-system international-law --languages en fr de
```

- `--level` is the normalized ladder used to compare across countries. `--kind` is the
  place's own term. Use both.
- A top-level directory must be `country` and a child of `int` must be `supranational`; the
  tool refuses anything else. Both need `--legal-system` and `--languages`, because nothing is
  inherited from the international layer. Lower levels inherit them from the parent unless
  you say otherwise.
- Pass only the codes you took from a page in step 3. The commands above show the form:
  their values are not facts about your place. `--kind` and every code option may be left
  out.
- The tool takes the new entry out of the parent's `children_planned`.

## 5. Fill in the record

Open `library/<id>/jurisdiction.yaml`. An existing record such as
`library/us/wa/king-county/jurisdiction.yaml` shows the shape. No field may still say TODO
when you finish.

**`description`** (replace the TODO). What the entry covers in the library and where related
entries are filed: where its cities sit, that its courts are under `courts/`. It states no
law. If a sentence could be wrong about the law, it belongs in `notes` with a source. Write
nothing that the next unit will make untrue: not "not yet in the library", not "will be
added".

**`official_sources`** (at least one, or validation fails). One entry per publisher page:
`name`, `url`, `kind` and optional `notes`. `kind` is one of `constitution`, `legislation`,
`regulations`, `courts`, `court-rules`, `gazette`, `treaties`, `charter`, `code`, `portal`,
`other`. Every URL is one you opened in step 3. It must be the publisher's own page for that
kind of law, not a search result, a mirror or a commercial republisher. Prefer the page a
puller would start from. For an address the probe refused, say so in that entry's `notes`.

**`case_law_sources`**. Where decisions are published: `name`, `url`, `notes`. The library
holds no case law, so this is the only pointer a reader gets.

**`children_planned`**. The jurisdictions that belong directly beneath this one and are not
in the library yet: `id`, `name`, `level`, optional `notes`. Give each the ID it will have
under the naming rule. For a long list, name the ones likely to be added first and say
"and the remaining ..." in the last entry's `notes`. List only places an official page names.

**`notes`**. The library's own statements about this place's law. Each note has:

| Field | Content |
|---|---|
| `topic` | `overview`, `lawmaking`, `hierarchy`, `courts`, `placement` or `other` |
| `text` | One statement, in plain words. Quote the operative words where you can. |
| `sources` | At least one. A library reference that resolves to a real heading (`us/wa/corpora/constitution/constitution#article-xi-section-4`), or the https URL of the official text. |
| `verified` | Today's date, as `YYYY-MM-DD`. Take it from `date +%F`, not from memory. |

Write each note in this order:

1. **Open the provision and read it.**

   ```bash
   python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-xi-section-10
   python3 tools/probe.py --text 'original jurisdiction' --context 800 "https://app.leg.wa.gov/RCW/default.aspx?cite=2.08.010"
   ```

2. **Copy the passage that carries the statement into the evidence file**, one entry for each
   source the note will cite:

   ```yaml
   - source: us/wa/corpora/constitution/constitution#article-xi-section-4
     quote: subject to the Constitution and laws of this state
   ```

   The quote is one unbroken passage of 30 characters or more, exactly as printed. `source`
   is spelled exactly as in the note.
3. **Write the note**, saying no more than the passages say.

Rules for notes:

- If you cannot find an official source for a statement, leave the statement out. An absent
  note is honest; a confident unsourced one is the defect this library exists to avoid.
- Cite the provision, not a summary page, an encyclopedia or a law firm article. A page the
  probe refused cannot be a source for a note.
- Keep the provision's own words and every condition it states. "A population of ten thousand
  or more at the time of its organization" is not "ten thousand or more people". Quote the
  operative words inside the note, in quotation marks, where you can.
- A provision about a class (every county, a city of a given size) does not say that your
  place belongs to the class. Say what the provision says of the class. To say that your
  place belongs to it, cite a second source that names the place. If the only one the probe
  reads is the place's own official page, say whose words they are and quote them, as the
  `overview` note in `library/us/wa/seattle/jurisdiction.yaml` does. This is the one use of a
  page about the law as a source (`docs/conventions.md`, section 8).
- `hierarchy` notes matter most. They tell a reader which layer wins: supremacy, preemption,
  home rule, how treaties take effect. Give one for the relation to each layer above, where
  you can source it.
- `placement` explains an unusual position in the tree (a city in two counties, a
  consolidated city and county).
- When the library holds the provision, cite the library reference. A library reference is
  checked by the validator on every run; a URL is not.
- Three well-sourced notes are better than eight thin ones.

Leave out `iso_code`, `ocd_id` and `fips_code` when the place has none, or when you could not
open a listing that gives it.

## 6. Validate, index, and read the result

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 tools/lookup.py us/wa/king-county
```

Then read the new entry in `index/jurisdictions.json`. Its `applicable` list must name every
layer whose law can apply there, nearest first: the place itself, the `within` entries, each
ancestor, and any `member_of` bodies. If a layer is missing, a relation is missing from the
record.

## 7. Check the unit

```bash
python3 tools/check_unit.py --evidence /somewhere/outside/the/repository/evidence.yaml
```

Pass your own evidence file. The last line must be `UNIT OK`. The `sources` check opens every
address the record gives and looks for every quote in its source, and it prints each note
beside its quotes. Read that part yourself: does each quote really carry its note?

| The check says | Do |
|---|---|
| an address "does not answer" | You mistyped it, or the page is gone. Open the right page with the probe and record that address. |
| "this client is not given" an address | The site turns automated readers away. Record the address only with a `linked_from` entry in the evidence file, as `references/source-discovery.md` says. |
| "no quote in the evidence file stands in" a source | Add the passage, or remove the source from the note |
| "the quote is not in ... word for word" | Copy the passage again from what the probe or `tools/lookup.py` prints. Do not retype it. |
| "verified says ..." | Write today's date |

## 8. What follows

Finish as `expand-library` section 5 says: a worker with a brief writes its report and does
not commit; someone working alone commits the unit.

These are other units. Name them in your report, and do not start them inside this one:

- **Courts that were waiting for this place.** With the record written, run
  `python3 tools/coverage_report.py` and read "Territory notes that name a place the library
  holds". It lists each court, and each division, whose `territory_note` names the new place.
  Every line is a unit of its own, done with the last section of `add-court` once this unit
  has landed. Until then that court's record says the place is not held, which is no longer
  true, so name each line in your report.
- **Its founding document**: `add-corpus`. **Its own courts**: `add-court`.
