# Placing and describing a jurisdiction, level by level

Use this with `add-jurisdiction`. It says where each kind of jurisdiction goes, what to record,
and which document to add first.

This file is a guide to research, not a source. Its examples say what to look for. Never copy
a statement from here into a `notes` entry: read the provision and cite it.

## The two questions for every placement

1. **Which one jurisdiction always wholly contains this type of place?** That is the parent
   directory. If the answer can vary from place to place or over time, it is not the parent.
2. **Which other jurisdictions' law can apply there?** Those go in `within` (geography) or
   `member_of` (supranational bodies). Either one puts that layer into the place's
   `applicable` list in the index.

`within` and `member_of` say a layer's law *can* apply, not how far. A `hierarchy` note with
sources says how far.

When you work out the scheme for a country that is new to the library, write it down once in a
`placement` note on that country's record, so the next agent files the country's other units
the same way.

## International root (`int`)

Exists already. A treaty, convention or founding instrument that is not the law of any one
state is a corpus under `int`, not a new jurisdiction.

## Supranational body (`int/<name>`)

A body is a jurisdiction when it has its own law-making organs or its own court, so that there
is a body of law to file under it.

| Field | What to record |
|---|---|
| ID | The body's usual short name, lower case: `int/eu`, `int/coe` |
| `level` | `supranational` (the validator requires it for a child of `int`) |
| `legal_system` | `international-law` |
| `languages` | The authentic languages of its law. `--languages` is required. |
| `notes`, topic `hierarchy` | Whether and how its acts bind members, each kind of act separately, citing the founding treaty's articles |
| `official_sources` | Its official journal or legislation database, its treaty office, its court |
| First corpus | The founding treaties |

Members name the body in `member_of`. Add that to each member's record that the library
holds, with a source for the membership in a note.

## Country (top-level directory)

| Field | What to record |
|---|---|
| ID | ISO 3166-1 alpha-2, lower case: `ca`, `gb`, `de`. Use the ISO code even where another abbreviation is more common (`gb`, not `uk`). |
| `level` | `country`, with `parent: int` |
| `iso_code` | The same code in upper case |
| `ocd_id` | `ocd-division/country:<code>` |
| `legal_system` | The system its own official sources describe: `common-law`, `civil-law`, `mixed`, `religious`, `customary`. Use `mixed` when the country says so or when its parts differ, and say which in a note. `--legal-system` is required. |
| `languages` | Languages in which the law is officially published. Say in a note which text is authentic where there are several. `--languages` is required. |
| `notes`, topic `hierarchy` | The supremacy of the constitution, federal or unitary structure, how treaties take effect in domestic law, whether courts review legislation. Cite the constitutional provisions. |
| `official_sources` | Constitution, legislation database, official gazette, regulations, highest courts |
| First corpus | The constitution. Where it is not one document, say so in `description` and start with the instruments the country's own publisher lists as constitutional. |

At the top level, `country` is a position in the tree: an entry filed under its own ISO 3166-1
code. It is not a finding about statehood. `kind` gives the place's own term.

### Dependencies, territories and disputed places

- A territory goes under the state that governs it, as a first-level subdivision, when that
  state's legislature and courts have authority there and its ISO 3166-2 list includes the
  place. Use the ISO 3166-2 suffix and `level: territory`.
- A place that runs its own legal order (its own legislature and its own final courts for most
  matters), or whose status is disputed, gets the top-level directory of its own ISO 3166-1
  code. If another state's law can apply there, name that state in `within`.
- Either way, add a `placement` note with sources saying why it is filed where it is. The test
  is practical: whose enactments and whose judgments operate there today. The library files
  law where a reader will look for it and does not rule on sovereignty.

## First-level subdivision (state, province, territory, region)

| Field | What to record |
|---|---|
| ID | The suffix of its ISO 3166-2 code, lower case: `us/or`, `ca/on`, `de/by` |
| `level` | `state`, `province`, `territory` or `region`, whichever is closest. `kind` carries the country's own word (Land, canton, autonomous community, federal district). |
| `iso_code` | ISO 3166-2, upper case (`US-OR`) |
| `ocd_id`, `fips_code` | Where they exist. FIPS is U.S. only; quote it, because it can start with a zero. |
| `notes`, topic `hierarchy` | Its place under national law (cite both the national and its own provision), and what it lets local governments do |
| `official_sources` | Constitution, statutes, administrative code, register, court rules, appellate opinions |
| First corpus | Its constitution or basic statute |

ISO 3166-2 lists more than one tier for some countries. Use the ISO suffix for the first tier
below the country only. Lower tiers are named, and their ISO code goes in `iso_code`.

## County, district, parish, borough

| Field | What to record |
|---|---|
| ID | The place's own name with its type word: `us/wa/king-county`, `us/la/orleans-parish` |
| `level` | `county`, or `region` where "county" would mislead. `kind` carries the local term (home rule charter county, Landkreis). |
| `ocd_id`, `fips_code` | `ocd-division/country:us/state:wa/county:king`; five-digit FIPS, quoted |
| `notes` | Who legislates, under what authority (charter or general law), and the limits state law sets. Cite the state constitution and the charter. |
| `official_sources` | Charter, code, the council clerk's legislation search |
| First corpus | The charter, or the code where there is no charter |

The county's trial courts are filed under the county even when they are state courts. See
`add-court`.

## Municipality (city, town, village)

| Field | What to record |
|---|---|
| ID | The city's name, under the unit that always wholly contains cities. In the United States that is the state, because a city can lie in more than one county: `us/wa/seattle`. |
| `within` | The county or counties it lies in. Each must already be in the library, so add the county first. |
| `level` | `municipality`. `kind` carries the local class (first class charter city, code city, town). |
| `ocd_id` | `ocd-division/country:us/state:wa/place:seattle` |
| `notes` | Charter or general-law city, the limits state law sets, its relation to the county |
| `official_sources` | Charter, municipal code, council legislation. Codes are often hosted by a commercial codifier: read `../../add-corpus/references/license-checklist.md` before planning a puller. |
| First corpus | The charter |

Two places with the same name under one parent: keep the type word that tells them apart
(`us/ny/albany-county` beside `us/ny/albany`).

A consolidated city and county is one jurisdiction. File it once, by the name it uses, and
explain the consolidation in a `placement` note.

## Township

`level: township`, under the unit that always wholly contains it (in most U.S. states, the
county). Add one only when it makes law a user needs.

## Tribal nation

| Field | What to record |
|---|---|
| ID | The nation's own name, under the country that recognizes it: `us/tulalip-tribes`, `us/navajo-nation`. Not under a state: a nation's lands can lie in several. |
| `level` | `tribal` |
| `within` | A state only when you can cite the law under which that state's law reaches the nation's lands, together with a `hierarchy` note saying how far. When in doubt, leave it out and describe the location in `description`. |
| `notes`, topic `hierarchy` | The nation's relation to the national government and to the states around it, from the governing treaties, statutes and the nation's own constitution. This area is easy to get wrong: cite every sentence. |
| `official_sources` | The nation's own published constitution and code, and its court |
| First corpus | Its constitution. Record the licence as the nation states it. Where it states none, the corpus is a stub with `restricted-pointer-only`. |

## Special district

`level: special-district`, under the jurisdiction that created it or that always wholly
contains it (a port, transit, school or utility district). Name any county or city it lies in
with `within`. Add one only when it makes rules a user needs.
