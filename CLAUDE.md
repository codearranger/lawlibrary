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
   provision before writing the note, keep a quote from each source, and leave out what you
   cannot source. Nothing is written from memory: not an address, a code, a date or a
   citation.
5. **Records are honest about gaps.** Licence, currency and `coverage_notes` say what is known
   and what is not. Only a person clears `license.needs_review`.
6. **Fetch as a guest.** A publisher's page is read only by a puller or by `tools/probe.py`.
   Both go through `tools/lib/pull.py`, which asks robots.txt, paces requests, refuses
   redirects, and stops when a publisher disallows a page, reserves a use of it with a
   `Content-Signal` (other than `ai-train=no`: the library trains no model), or closes it to
   AI readers. When a site refuses automated readers, do not work around it, and never set
   `LAWLIBRARY_USER_AGENT`: only a person does. A page whose law a browser has to build is
   read through FireCrawl with `via="firecrawl"` (the probe's `--via firecrawl`), behind the
   same rules and one more: robots.txt must not close the page to FireCrawl's reader.
   FireCrawl is never a way past a refusal.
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
python3 tools/new_puller.py <corpus id>   # a puller skeleton for a corpus that is already a stub; --pdf when its source is a PDF
python3 tools/probe.py <url>              # look at a source the way a puller will; --help lists the views
python3 tools/check_unit.py               # prove the uncommitted unit: must end in UNIT OK
python3 tools/check_unit.py --evidence <file>   # when the unit adds notes or authority entries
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
Start each corpus or refresh with `LAWLIBRARY_HTTP_CACHE` set to a new, empty directory
outside the repository. The puller, the probe and the unit check then read the same pages,
all fetched that day. The unit check fails a cache that holds pages from another day.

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
| `delegate-work` | Hand units to other agents, also cheaper models, in parallel: units, tiers, worktrees, briefs, landing |
| `review-unit` | Review one unit someone else made before it lands: rerun the check, judge what no check can |

## When changing things

- After running a puller or editing anything under `library/`: run `tools/build_index.py`,
  then `tools/check_unit.py`, which also runs the validator, the index check and the tests.
  It must end in `UNIT OK`. Commit the unit with its `index/` change. After the last unit of
  a pull request run `tools/plugin_version.py --bump` and commit both manifests.
- The three tables in `README.md` ("What is in it") are written by `tools/build_index.py`.
  Never edit them by hand. A test compares them with `index/`.
- Several units at once, or units for a cheaper model: follow `delegate-work`. Each worker
  gets a worktree under `.worktrees/` and a brief, never commits, and ends with a report.
  Every unit is reviewed with `review-unit` before it lands. Tools, tests, schemas, docs and
  skills are not delegated.
- New jurisdiction, court or corpus: use the scaffolding tool and the matching skill. Follow
  `CONTRIBUTING.md`.
- A court's own `court-rule` corpus must be listed in that court's `rules`.
- A puller stays in the repository only once it has produced its corpus. Delete an unfinished
  skeleton and leave the stub.
- The PDF reader runs only with the releases of pdfminer.six and pypdf that
  `requirements.txt` names, because what a reading finds depends on the release. Run
  `pip install -r requirements.txt` before work on a PDF. A change of either release is a
  change of the reader: read every PDF the library holds again from its file.
- Docs and skills name only files, tools and flags that exist. `tests/test_docs.py` checks
  this. Examples use URLs already recorded in the library, or `example.gov`.
- Skill changes: frontmatter `name` equals the directory, `description` is at most 1,024
  characters, and the skill's `version:` is bumped. A maintainer skill change needs no plugin
  version bump; a change to `plugins/lawlibrary/skills/law-library/SKILL.md` does.
- One unit of growth per commit: one jurisdiction, one court or one corpus, with its index
  change.
