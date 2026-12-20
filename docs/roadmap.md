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

Growth is organized so that many agents can share it, including cheaper models: the work is
cut into units, each unit is proven by `tools/check_unit.py`, and an agent that coordinates
reviews and lands them (`docs/conventions.md`, section 12).

## Direction

### 1. Finish one complete chain

International, United States, Washington, King County, Seattle: every kind of law and every
court for one place. It is the proof that the model works and the template for every other
place.

- The rule sets that are stubs today: the Federal Rules of Civil Procedure, Evidence,
  Appellate Procedure and Criminal Procedure; the Rules of the Supreme Court and the Ninth
  Circuit Rules; the Washington State Court Rules. Of the five sets of local rules of the
  W.D. Wash., one is held, the Local Supplemental Admiralty Rules. The local rules of the
  King County Superior Court, the King County District Court and the Seattle Municipal Court
  are held.
- Statutes and regulations: the United States Code and the Code of Federal Regulations, the
  Revised Code of Washington and the Washington Administrative Code, the King County Code.
  Held so far: chapter 5 of Title 28 of the United States Code, and Titles 2 and 3 of the
  RCW. The other chapters of Title 28 that the court records cite are not held, because on
  2026-12-20 no page of govinfo.gov that was read linked their pages. The RCW is held with
  its licence marked for review: the Legislature's disclaimer says the Statute Law Committee
  claims copyright in the code.
- The other counties of Washington: Pierce, Snohomish and Spokane are held.
- Seattle: the city, its municipal court and the court's local rules are held. On 2026-12-20
  the charter and the municipal code were published through a codifier whose robots.txt
  reserves its pages, so they are stubs until a person decides whether and how the text may
  be held.
- A court's other procedures: general and standing orders, fee schedules, form indexes.

### 2. Registry breadth

A record for every country and first-level subdivision, every U.S. state and county, and every
federal court, each with verified pointers to its official sources, before the library holds
their text. An agent can then always learn where the official text lives and say honestly that
the library does not hold it yet.

### 3. Format adapters over site scrapers

A puller written for one website opens one corpus. An adapter for a publishing format opens a
whole publisher.

- **PDF.** Most court rules are published only as PDF. `pdf_text()` reads a PDF that holds
  its text in one column, with the same rails as a page: two libraries must read the same
  characters and end each word in the same place, struck and underlined text and the other
  marks are counted and must be accounted for, and a scan, an encrypted file, a file cut
  short and a file that gives no character for a glyph are refused (`docs/conventions.md`,
  sections 7 and 9). The reader runs only with the release of each library that
  `requirements.txt` names, since what a reading finds depends on it.
  `tools/new_corpus.py --pdf` scaffolds a puller for one, and `tools/probe.py` gives the
  four counts that say whether a file can be read as it stands, with `--lines` and `--marks`
  for the layout and the marks. The first text pulled this way is the emergency changes to
  three local rules of the King County Superior Court. Eleven
  more files of court rules were looked at on 2026-12-20, and their corpora say what each
  look showed. One could be read as it stands, the Local Supplemental Admiralty Rules of the
  W.D. Wash. (13 pages), and it is held now: the first whole set of rules pulled from a PDF.
  Still to come for the others, in this order:
  1. Bounding the text inside a file that also holds a cover, a table of contents or an
     index, and taking page furniture out before the two readings are compared, since two
     libraries can order the parts of a running head differently.
  2. A rule for words broken at the ends of lines. The Rules of the Supreme Court need steps
     1 and 2: 4 of 86 pages read differently, a table of contents and an index, and about
     one line in eight ending in a letter and a hyphen.
  3. A way for a puller to say what the page shows for a glyph the file calls by a wrong
     character. The W.D. Wash. magistrate judge rules need this step alone. The pamphlets of
     the Federal Rules of Evidence, of Civil Procedure and of Criminal Procedure need steps
     1 to 3 at the least, with 37 of 44, 132 of 142 and 86 of 95 pages read differently.
  4. Tables and pages set in columns.
  5. Scans, and files that give no characters for their glyphs, which need character
     recognition and a second reading to check it against. The pamphlet of the Federal Rules
     of Appellate Procedure is such a file, and the bodies of its forms are pictures.

  The Ninth Circuit's handbook and the W.D. Wash. civil, criminal and patent rules read
  differently on nearly every page, and why has not been looked into. Which edition of the
  federal rules to hold is open as well: on 2026-12-20 the publisher's pages said the
  evidence and the appellate rules were amended effective December 1, 2026, and the
  pamphlets they linked were still the ones dated December 1, 2025. And where a word ends is
  settled today only by two libraries agreeing: a file on which they do not agree is
  refused, and measuring the gap the page leaves between glyphs would decide such a file.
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
| Where a paragraph begins in a document pulled from a PDF is the puller's reading | A PDF holds lines, not paragraphs, so no check compares a paragraph break with the file. Each such document is compared with its file by eye when it lands and whenever the file changes (`docs/conventions.md`, section 7). A second, independent reading of paragraphs would close the gap. |
| A PDF can call a glyph by a wrong character, and no check sees it | Both libraries read the file's own table of characters. The reader counts the glyphs in faces of symbols, where this has been seen (section signs that a file of the W.D. Wash. local rules calls apostrophes), and a page of each new document is compared with the file as a person sees it (`docs/conventions.md`, section 7). A reading taken from the picture of the page would close the gap. |
| Text that a redline puts in carries no mark | Struck text is written `~~like this~~`. Underlined text is kept without a mark, and the document and its corpus's `markup` say so. Whether added text gets a mark of its own is a convention still to decide. The emergency changes to three King County Superior Court rules are the first case. |
| A stub does not say in a field when its source was last looked at | The day stands in the prose of `coverage_notes`. A field for it would let `tools/coverage_report.py` list the stubs whose last look is old, and the ones whose reason may no longer hold. |
| Court records carry no IDs from other systems | `identifiers` is left out until each value is checked against the system it comes from |
| The seat of each court division is not recorded | Read it from the provision or order that fixes it |
| Three courts serve places the library does not hold | Each `territory_note` names them. Adding those jurisdictions closes the gap. |
| The library holds no case law | Each jurisdiction's `case_law_sources` points to where decisions are published. Whether to hold decisions is an open question. |
| The Washington State Court Rules are a stub | The publisher's list page answered the generic client with a redirect to an error page (2026-12-19 and 2026-12-20). On 2026-12-20 the site did give the client one file of the rules, the one-page PDF of RAP 4.1 that a court record cites, and the PDF reader can take it. Without a list, which files make up the rules is not known, and no address is guessed. A person decides whether to identify the client to the publisher. |
| A statement's quote is checked when its unit lands, and is not kept | The evidence file lives outside the repository. Keeping each quote in the record would let a refresh check every statement again without an agent. That is a schema change. |
| Four court records cite the United States Code at addresses that redirect | The records of the three federal courts and of the Washington Supreme Court cite sections of the Code through the link service of govinfo.gov, at twelve addresses written before the probe existed. The one read again on 2026-12-20, for 28 U.S.C. 128, answered with a redirect to the section's page in the 2024 edition. The rail stops at a redirect, so the probe and the unit check can read the page the redirect names and not the address the record gives. The records need an address the rail reads: the page of an edition, or the section in the library once the Code is held. |
| A charter that only a reserved site publishes is described from the place's own page | Where a charter or code cannot be read, a note may quote the place's own official page about its own institutions, names the speaker, and says the instrument was not read (`docs/conventions.md`, section 8). Pierce County's lawmaking note is the first. Reading the instrument itself closes the gap. |
| Pierce County's record has no `kind`, OCD ID or FIPS code | No source this client could read gave them on 2026-12-20. A readable official listing, or a person, supplies them. |
| Publishers that reserve their pages in robots.txt | A `Content-Signal` that says no to a use, or a door closed to AI readers, stops the puller, and five sites that publish city or county codes carried one on 2026-12-20. Each such corpus stays a stub with `needs_review` until a person decides, for example by asking the publisher or the city for a copy that may be held. |
| The verbatim check does not compare white space or list numbers | Spacing next to punctuation, and the numbers the extractor gives to the items of a list, are not checked against the source (`docs/conventions.md`, section 7). A check of list numbers needs the page as a browser renders it. |

## Not planned

- Summaries, practice notes or commentary written by the library. Its own voice is limited to
  sourced notes.
- Text that cannot be pulled from an official source under a licence the library can record.
- Anything that depends on one agent, model or product to read.
