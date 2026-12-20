# Roadmap

The goal is a law library that agents can rely on when doing legal work for people, for any
place in the world. That needs three things, in this order: text that can be trusted, a record
of what is missing, and breadth.

## Where it stands

The structure is settled: path IDs, a record at every level, courts with their rules, sourced
notes, text-safety rails in every puller, and a generated index. One chain is seeded from
international law down to a county and its courts.

For what the library holds today, see the tables in the `README.md` at the repository root. For
what is missing, run:

```bash
python3 tools/coverage_report.py
```

## Direction

### 1. Finish one complete chain

International, United States, Washington, King County, Seattle: every kind of law and every
court for one place. It is the proof that the model works and the template for every other
place.

- The rule sets that are stubs today: the Federal Rules of Civil Procedure, Evidence,
  Appellate Procedure and Criminal Procedure; the rules of the three federal courts in the
  chain; the Washington State Court Rules; the King County District Court local rules.
- Statutes and regulations: the United States Code and the Code of Federal Regulations, the
  Revised Code of Washington and the Washington Administrative Code, the King County Code.
- Seattle: the city, its charter and municipal code, and its municipal court.
- A court's other procedures: general and standing orders, fee schedules, form indexes.

### 2. Registry breadth

A record for every country and first-level subdivision, every U.S. state and county, and every
federal court, each with verified pointers to its official sources, before the library holds
their text. An agent can then always learn where the official text lives and say honestly that
the library does not hold it yet.

### 3. Format adapters over site scrapers

A puller written for one website opens one corpus. An adapter for a publishing format opens a
whole publisher.

- **PDF.** Most court rules are published only as PDF, and the helpers read only HTML today.
  A PDF text adapter with the same rails (bounded text, a verbatim check, a refusal to write)
  comes first.
- **Structured legislation.** USLM XML for the United States Code, the eCFR API for federal
  regulations, Akoma Ntoso, and the legislation XML that the United Kingdom and the European
  Union publish.

### 4. Scale-out

- **Volumes.** When this repository nears about 500 MB, split it into one repository per
  jurisdiction volume. IDs do not change, because an ID is a path under `library/` and not a
  repository name. The index and the plugin split the same way, and the plugin's size limits
  are already checked.
- **Lookup without file access.** A small lookup and search service over the same index and
  IDs, for agents that cannot read files.
- **Scheduled refresh.** Each document records a fingerprint of its source, so a scheduled job
  can pull again only what changed and open a pull request with the diff.

### 5. Later

- Topic maps across jurisdictions (the same subject in different codes).
- Parallel texts in more than one language, with the authentic text marked and translations
  flagged.
- For treaties: parties, reservations and dates of entry into force.
- Links between corpora where one cites another.
- Earlier versions of a text, for the question "what did the law say on a given date".

## Known gaps in what is held

| Gap | What is needed |
|---|---|
| The UN Charter is held under an unconfirmed licence (`needs_review`) | A person confirms the position, or the text is pulled again from a publisher whose terms allow redistribution |
| The King County Superior Court local rules are `partial` | Emergency changes to three rules are published as separate PDFs. They are linked and not reproduced until the PDF adapter exists. The corpus's `coverage_notes` list what else is left out. |
| Court records carry no IDs from other systems | `identifiers` is left out until each value is checked against the system it comes from |
| The seat of each court division is not recorded | Read it from the provision or order that fixes it |
| Three courts serve places the library does not hold | Each `territory_note` names them. Adding those jurisdictions closes the gap. |
| The library holds no case law | Each jurisdiction's `case_law_sources` points to where decisions are published. Whether to hold decisions is an open question. |
| The verbatim check does not compare white space or list numbers | Spacing next to punctuation, and the numbers the extractor gives to the items of a list, are not checked against the source (`docs/conventions.md`, section 7). A check of list numbers needs the page as a browser renders it. |

## Not planned

- Summaries, practice notes or commentary written by the library. Its own voice is limited to
  sourced notes.
- Text that cannot be pulled from an official source under a licence the library can record.
- Anything that depends on one agent, model or product to read.
