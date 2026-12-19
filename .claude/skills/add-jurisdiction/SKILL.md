---
name: add-jurisdiction
description: >
  Use this skill to add a jurisdiction to the lawlibrary tree at any
  level: a country, supranational body, state or province, county,
  city, tribal nation, or special district. Triggers include "add
  Canada", "add Oregon", "add Seattle", "add Pierce County", "add the
  European Union", "create a jurisdiction for <place>", "add
  <place> to the library". Scaffolds library/<id>/jurisdiction.yaml
  with tools/new_jurisdiction.py, then researches and fills the
  official sources, codes (ISO 3166, OCD-ID, FIPS), legal system,
  languages, hierarchy notes, case-law sources, and planned children,
  verifying every URL. Project-scoped maintainer skill; not shipped
  in the plugin.
version: 0.1.0
---

# Add a Jurisdiction

> Project-scoped maintainer skill. Rules: `docs/conventions.md` sections 1-2.

## 1. Decide the ID

- Parent must exist. Create missing ancestors first (top-down).
- Country: ISO 3166-1 alpha-2 lowercase (`ca`). Supranational: acronym under `int/`
  (`int/eu`). First-level subdivision: ISO 3166-2 suffix lowercase (`ca/on`, `us/or`).
  Lower levels: lowercase slug without the generic word (`us/wa/pierce`,
  `us/wa/king/seattle`). See `docs/conventions.md` for tribal and special-district placement
  and cities spanning counties.
- Check the parent's `children_planned`: if the entry is there, reuse its `id` and `name`.

## 2. Scaffold

```bash
python3 tools/new_jurisdiction.py us/wa/king/seattle --name Seattle --level municipality \
  --ocd-id ocd-division/country:us/state:wa/place:seattle
```

Pass `--iso-code`, `--legal-system`, and `--languages` for countries and subdivisions; lower
levels inherit legal system and languages from the parent.

## 3. Research and fill `jurisdiction.yaml`

Use `references/level-guides.md` for what each level needs and
`references/source-discovery.md` for how to find and verify sources. Fill:

- `official_name`, `iso_code`, `ocd_id`, `fips_code` (U.S. only), verified against a source.
- `summary`: who makes law here (legislature, executive rule-makers, courts' rule-making,
  initiative), in two or three sentences.
- `hierarchy_notes`: how this layer's law relates to its parent and children. Cite the
  controlling provision (supremacy clause, home-rule article, preemption statute, treaty
  incorporation rule). Agents use this to resolve conflicts between layers, so be precise.
- `official_sources`: one entry per publisher with the right `kind`. Every URL must return
  HTTP 200 when you check it (step 4). Prefer the official publisher over aggregators.
- `case_law_sources`: pointers only (CourtListener for U.S., Legal Data Hunter with the
  country code otherwise, the official courts' opinion pages).
- `children_planned`: the next level down that matters most (largest counties or cities,
  capital), with a `notes` entry saying the rest are pending. Do not list every child.
- `external_corpora`: if claude-legal already holds law for this jurisdiction, record its path
  with `status: migration-planned`.

Replace every TODO. Write prose in plain sentences; do not paste law text here.

## 4. Verify URLs

```bash
curl -s -o /dev/null -w '%{http_code} %{url_effective}\n' -L -A 'lawlibrary/0.1 (+https://github.com/codearranger/lawlibrary)' --max-time 30 <url>
```

Record the final URL after redirects. A 403 from a real browser-facing site can mean bot
gating: keep the URL if you can confirm it from another source (search results, the parent
jurisdiction's site), and add `notes: blocks automated access`.

## 5. Update the parent and finish

- Remove the new jurisdiction from the parent's `children_planned`.
- Add a corpus for the founding instrument (constitution, charter, treaty) with the
  `add-corpus` skill, or at least a stub corpus pointing at it.
- Run `python3 tools/validate.py`, `python3 tools/build_index.py`, `python3 -m pytest -q`.
- `python3 tools/coverage_report.py` must not list the new file under "still containing TODO".
- Commit the jurisdiction, any corpus, and `index/` together.
