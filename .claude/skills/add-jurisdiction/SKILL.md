---
name: add-jurisdiction
description: >
  Use this skill to add a jurisdiction to lawlibrary at any level: a
  country, a state or province, a county, a city, a tribal nation, a
  special district, or a supranational body. Triggers: "add Seattle",
  "add Oregon", "add Canada", "add the European Union", "add Pierce
  County", "add the Tulalip Tribes", "create the jurisdiction for
  <place>", or any entry in a children_planned list. It decides the ID
  and where the directory goes (the naming and placement rules),
  researches the official publishers of the place's law, scaffolds
  jurisdiction.yaml with tools/new_jurisdiction.py, and fills the record:
  description, official sources, the relations within and member_of, and
  sourced notes on how the place makes law and how its law relates to the
  layers above it. It adds no law text (that is add-corpus) and no courts
  (that is add-court). Project-scoped maintainer skill; not shipped in
  the plugin.
version: 0.2.0
---

# Add a Jurisdiction

> Project-scoped maintainer skill. The rules it applies are stated in full in
> `docs/conventions.md`; `tools/validate.py` enforces them.

A jurisdiction entry is a registry record: who the lawmaker is, where its law is officially
published, and how its law relates to the layers around it. It is worth adding even before any
text is pulled, because it tells a reader where the official text lives.

## 1. Decide the ID

The ID is the path under `library/`, and it never changes afterwards, so get it right first.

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
districts, territories, capital districts and name clashes.

If the place is listed in a parent's `children_planned`, use that ID unless it breaks a rule
above. If it does, use the right ID and correct the list.

## 2. Check what exists

```bash
python3 tools/lookup.py us/wa
```

The parent must exist. Create missing ancestors first, top down, each as its own unit of work.
A jurisdiction named in `--within` or `--member-of` must exist too.

## 3. Research before you scaffold

Follow `references/source-discovery.md`. You need, each from an official page you opened:

- the name the place uses for itself, and its formal name if that differs;
- its own term for what it is (`kind`): "home rule charter county", "first class city",
  "parish", "Land", "autonomous community";
- its codes: ISO 3166, Open Civic Data division ID, and FIPS in the United States;
- its legal system and the languages its law is officially published in;
- the official publisher of each kind of law it makes, and where its courts' decisions are
  published.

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
- The tool takes the new entry out of the parent's `children_planned`.

## 5. Fill in the record

Open `library/<id>/jurisdiction.yaml`. An existing record such as
`library/us/wa/king-county/jurisdiction.yaml` shows the shape.

**`description`** (replace the TODO). What the entry covers in the library and where related
entries are filed: where its cities sit, that its courts are under `courts/`. It states no
law. If a sentence could be wrong about the law, it belongs in `notes` with a source.

**`official_sources`** (at least one, or validation fails). One entry per publisher page:
`name`, `url`, `kind` and optional `notes`. `kind` is one of `constitution`, `legislation`,
`regulations`, `courts`, `court-rules`, `gazette`, `treaties`, `charter`, `code`, `portal`,
`other`. Open every URL. It must be the publisher's own page for that kind of law, not a
search result, a mirror or a commercial republisher. Prefer the page a puller would start
from.

**`case_law_sources`**. Where decisions are published: `name`, `url`, `notes`. The library
holds no case law, so this is the only pointer a reader gets.

**`children_planned`**. The jurisdictions that belong directly beneath this one and are not
in the library yet: `id`, `name`, `level`, optional `notes`. Give each the ID it will have
under the naming rule. For a long list, name the ones likely to be added first and say
"and the remaining ..." in the last entry's `notes`.

**`notes`**. The library's own statements about this place's law. Each note has:

| Field | Content |
|---|---|
| `topic` | `overview`, `lawmaking`, `hierarchy`, `courts`, `placement` or `other` |
| `text` | One statement, in plain words. Quote the operative words where you can. |
| `sources` | At least one. A library reference that resolves to a real heading (`us/wa/corpora/constitution/constitution#article-xi-section-4`), or the https URL of the official text. |
| `verified` | Today's date, as `YYYY-MM-DD`. |

Rules for notes:

- Write a note only after reading its source today. If you cannot find an official source for
  a statement, leave the statement out. An absent note is honest; a confident unsourced one is
  the defect this library exists to avoid.
- Every sentence of `text` must be supported by a listed source. Cite the provision, not a
  summary page, an encyclopedia or a law firm article.
- `hierarchy` notes matter most. They tell a reader which layer wins: supremacy, preemption,
  home rule, how treaties take effect. Give one for the relation to each layer above.
- `placement` explains an unusual position in the tree (a city in two counties, a
  consolidated city and county).
- When the library will hold the founding document, add that corpus first (`add-corpus`) and
  cite its sections. A library reference is checked by the validator on every run; a URL is
  not.

Leave out `iso_code`, `ocd_id` and `fips_code` when the place has none. Do not guess a code.

## 6. Validate, index, and read the result

```bash
python3 tools/validate.py
python3 tools/build_index.py
python3 tools/lookup.py us/wa/seattle
```

Then read the new entry in `index/jurisdictions.json`. Its `applicable` list must name every
layer whose law can apply there, nearest first: the place itself, the `within` entries, each
ancestor, and any `member_of` bodies. If a layer is missing, a relation is missing from the
record.

## 7. What follows

- **Courts that were waiting for this place.** Search the court records for its name in a
  `territory_note` (`grep -rn "<name>" library --include=court.yaml`). Add the new ID to that
  court's `territory`, or to the right division's, and follow the last section of `add-court`.
- **Its founding document**: `add-corpus`. **Its own courts**: `add-court`.
- Finish as `expand-library` section 5 describes: tests, `python3 tools/plugin_version.py
  --bump`, the README table, one commit.
