# CLAUDE.md

Guidance for Claude Code when maintaining this repository.

## What this repo is

`lawlibrary` is a law library for AI agents: verbatim primary law filed by jurisdiction, with a
record for every jurisdiction, court and corpus, and a generated index. Agents read it when
doing legal work for people. It is universal: it is not built for any one agent, product or
plugin, and plain file access plus `library/README.md` is enough to use it.

The repository is also a Claude Code marketplace with one plugin, `plugins/lawlibrary/`, a thin
adapter that ships the `law-library` skill with links to `library/` and `index/`.

> **NOT LEGAL ADVICE.** The library holds snapshots of primary-source text. Check the official
> source before relying on it.

## The rules

1. **Path is identity.** Every ID is a path under `library/`: jurisdiction `us/wa/king-county`,
   court `us/wa/king-county/courts/superior-court`, corpus `us/wa/corpora/constitution`,
   document `us/wa/corpora/constitution/constitution`, section `...#article-i-section-7`.
   `corpora` and `courts` are the two reserved directory names.
2. **Place by containment, relate by fields.** A jurisdiction sits under the one jurisdiction
   that always wholly contains its type. Anything many-valued is a relation: `within` (a city's
   counties) or `member_of` (supranational bodies, which sit under `int/`).
3. **Text is verbatim; headings are ours.** Pullers fetch from the official source and never
   alter the text. Never type, paste or recall law text. When a source cannot be pulled, leave
   a `status: stub` corpus that points to it.
4. **Our own statements cite law.** `description` fields state no law. `notes`, and every
   `authority` entry of a court record, carry sources that the validator resolves. Read the
   provision before writing the note, and leave out what you cannot source.
5. **Records are honest about gaps.** Licence, currency and `coverage_notes` say what is known
   and what is not. Only a person clears `license.needs_review`.
6. **Fetch as a guest.** Pullers use only `tools/lib/pull.py`, which asks robots.txt, paces
   requests and refuses redirects. When a site refuses automated readers, do not work around
   it.
7. **The index is generated and committed.** CI fails when `index/` is stale, and when
   `library/` or `index/` changed without a plugin version bump.
8. **Do not weaken a check to get green.** A failing validator, verbatim check or test means
   the content is wrong until shown otherwise.

Full rules: `docs/conventions.md`. Direction: `docs/roadmap.md`.

## Commands

```bash
pip install -r requirements.txt
python3 tools/validate.py                 # must pass
python3 tools/build_index.py              # regenerate index/ after any library change
python3 tools/build_index.py --check      # what CI runs
python3 -m pytest -q
python3 tools/coverage_report.py          # what is missing or stale
python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-i-section-7
python3 tools/plugin_version.py --bump    # after library/, index/ or plugins/lawlibrary/ changed
python3 tools/new_jurisdiction.py <id> --name <Name> --level <level>
python3 tools/new_court.py <jurisdiction> <slug> --name <Name> --system <id> --kind <kind> --site-url <url> --authority <source>
python3 tools/new_corpus.py <owner> <name> --title <Title> --type <type> --authority <Body> --source-url <url> --license-status <status> --license-basis <basis>
```

Each tool's `--help` has worked examples. The pullers:

```bash
python3 pullers/int/un_charter.py
python3 pullers/us/constitution.py
python3 pullers/us/wa/constitution.py
python3 pullers/us/wa/king-county/charter.py
python3 pullers/us/wa/king-county/courts/superior-court/local_rules.py
```

A puller run stamps today's date into `retrieved`, so run one only to add or refresh a corpus.
Set `LAWLIBRARY_HTTP_CACHE` to a directory while developing a puller, and run the final pull
with it unset.

## Maintainer skills

Project-scoped skills in `.claude/skills/` drive library growth. They are tooling for agents
working on this repository and do not ship in the plugin.

| Skill | Use it to |
|---|---|
| `expand-library` | Start here: read the coverage report, pick the next target, route to the others |
| `add-jurisdiction` | Add a country, state, county, city, tribal nation or supranational body |
| `add-court` | Add a court, with the law behind each of its fields, and its rule sets |
| `add-corpus` | Add a body of law: licence first, probe, scaffold, write the puller, verify |
| `refresh-corpus` | Pull a corpus again and separate real amendments from parser drift |

## When changing things

- After running a puller or editing anything under `library/`: run `tools/validate.py`, then
  `tools/build_index.py`, then `python3 -m pytest -q`, then `tools/plugin_version.py --bump`.
  Commit `index/` and both manifests with the change.
- Keep the three tables in `README.md` ("What is in it") equal to `index/`. A test compares
  them.
- New jurisdiction, court or corpus: use the scaffolding tool and the matching skill. Follow
  `CONTRIBUTING.md`.
- A court's own `court-rule` corpus must be listed in that court's `rules`.
- A puller stays in the repository only once it has produced its corpus. Delete an unfinished
  skeleton and leave the stub.
- Docs and skills name only files, tools and flags that exist. `tests/test_docs.py` checks
  this. Examples use URLs already recorded in the library, or `example.gov`.
- Skill changes: frontmatter `name` equals the directory, `description` is at most 1,024
  characters, and the skill's `version:` is bumped. A maintainer skill change needs no plugin
  version bump; a change to `plugins/lawlibrary/skills/law-library/SKILL.md` does.
- One unit of growth per commit: one jurisdiction, one court or one corpus, with its index
  change.
