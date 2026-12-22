# Conventions

The rules that keep the library readable as it grows from four jurisdictions to every country.
`library/README.md` is the reader's side of this contract. This file is the maintainer's side:
how to name, place and record things so that a reader can trust what is there.

`tools/validate.py` enforces most of these rules. `python3 tools/validate.py --help` lists what
it checks.

## 1. IDs are paths

Every ID is a path under `library/`. Nothing else names a thing.

| Thing | ID (example) | On disk |
|---|---|---|
| Jurisdiction | `us/wa/king-county` | A directory that holds `jurisdiction.yaml` |
| Court | `us/wa/king-county/courts/superior-court` | A directory that holds `court.yaml` |
| Corpus owned by a jurisdiction | `us/wa/corpora/constitution` | A directory that holds `corpus.yaml` and its documents |
| Corpus owned by a court | `us/courts/wawd/corpora/local-rules` | The same, under the court |
| Document | `us/wa/corpora/constitution/constitution` | That path with `.md` added |
| Section | `us/wa/corpora/constitution/constitution#article-i-section-7` | A `##` or `###` heading in the document |

- `corpora` and `courts` are the two reserved directory names. Every other directory under
  `library/` is a jurisdiction.
- A path segment is lower case `a-z`, `0-9` and hyphens.
- A record's `id` equals its path. Its `parent`, `jurisdiction`, `court` and `corpus` fields
  agree with where it sits.
- `library/` holds jurisdiction directories and `README.md`. A jurisdiction directory holds
  `jurisdiction.yaml`, `corpora/`, `courts/` and child jurisdictions. A court directory holds
  `court.yaml` and `corpora/`. A corpus directory holds `corpus.yaml` and its documents.
  Anything else is an error.
- Renaming a directory changes an ID. Before you do it, search the tree for the old ID: it can
  appear in `within`, `member_of`, `territory`, `appeals_to`, `rules`, `authority` and `notes`.

## 2. Naming a directory

| What | Rule | Examples |
|---|---|---|
| International root | `int` | `int` |
| Supranational body | Its usual short name, under `int/` | `int/eu`, `int/coe` |
| Country | ISO 3166-1 alpha-2 code, even where another abbreviation is more common | `us`, `ca`, `gb` |
| First-level subdivision | The suffix of its ISO 3166-2 code | `us/wa`, `ca/on`, `de/by` |
| Anything lower | The place's own name with its type word, hyphenated | `us/wa/king-county`, `us/la/orleans-parish`, `us/wa/seattle` |
| Tribal nation | The nation's own name, under the country that recognizes it | `us/navajo-nation` |
| Court | The court's short name within its directory | `supreme-court`, `superior-court`, `wawd` |
| Corpus | The body of law's own short name | `constitution`, `charter`, `rcw`, `local-rules` |

- The display form is `name` in the record (`King County`). The directory uses a hyphen where
  the name has a space, because spaces break URLs and shell commands.
- Keep the type word (`king-county`, not `king`). It tells a county from a city of the same
  name and matches how the place is cited.
- A corpus name does not repeat its owner: `us/wa/corpora/constitution`, not `wa-constitution`.
- Where one directory holds many courts of the same kind, use the short form the court system
  itself uses (`wawd`, `ca9`).

## 3. Placement and relations

**The placement rule.** A jurisdiction sits under the one jurisdiction that always wholly
contains its type. Anything that can differ from place to place, or change over time, is a
relation and not the parent.

| Relation | Meaning | Example |
|---|---|---|
| `parent` | The containing directory. A country's parent is `int`. | `us/wa/king-county` has parent `us/wa` |
| `within` | Jurisdictions this one lies inside without being their child | A city names its county or counties |
| `member_of` | Supranational bodies the jurisdiction belongs to | A member state names `int/eu` |

The index combines the three into each place's `applicable` list: the jurisdiction itself, then
`within`, then ancestors, then the bodies any of them belongs to. A relation says a layer's law
can apply. A note with topic `hierarchy` and its sources say how far.

**Levels.** `level` is a normalized ladder for comparing across countries: `international`,
`supranational`, `country`, `state`, `province`, `territory`, `region`, `county`,
`municipality`, `township`, `special-district`, `tribal`. `kind` carries the jurisdiction's own
term (`home rule charter county`, `Land`, `parish`). The validator ties level to position:

- `int` is `international`.
- A top-level directory is `country`.
- A child of `int` is `supranational`.
- Nothing deeper uses those three.
- `member_of` names supranational bodies only. `within` cannot name the jurisdiction itself,
  one of its ancestors, or a place inside it.

**What `country` means at the top level.** It marks an entry filed under its own ISO 3166-1
code. ISO 3166-1 also gives codes to territories and to places whose status is disputed, so the
level says where an entry is filed. It is not a finding about statehood.

**Dependencies, territories and disputed places.**

- A territory goes under the state that governs it, as a first-level subdivision, when that
  state's legislature and courts have authority there and its ISO 3166-2 list includes the
  place. It takes the ISO 3166-2 suffix and `level: territory` (`us/pr`).
- A place that runs its own legal order, or whose status is disputed, takes the top-level
  directory of its own ISO 3166-1 code. If another state's law can apply there, it names that
  state in `within`.
- Either way the record carries a `placement` note, with sources, that says why the entry is
  filed where it is. The test is practical: whose enactments and whose judgments operate there
  today. The library files law where a reader will look for it and does not rule on
  sovereignty.

**The United States, spelled out.**

| What | Where | Notes |
|---|---|---|
| Federal law | `us` | |
| States, the federal district, territories on the ISO 3166-2 list | `us/<suffix>` | `level` is `state` or `territory`; `kind` carries the local word |
| Counties, parishes, boroughs | Under the state, with the type word | `us/wa/king-county` |
| Cities, towns, villages | Under the state, never under a county | A city can lie in more than one county, so the county goes in `within` |
| Townships | Under the unit that always wholly contains them, usually the county | Add one only when it makes law a reader needs |
| Tribal nations | Under `us`, never under a state | A nation's lands can lie in several states |
| Special districts | Under the jurisdiction that created them | `within` names any county or city they lie in |
| Federal courts | `us/courts/` | |
| Statewide courts | `us/<state>/courts/` | |
| A county's trial courts | Under the county, with `system` naming the state | They are state courts that sit by county |

When you work out the scheme for a country that is new to the library, write it once in a
`placement` note on that country's record, so the next maintainer files its other units the
same way.

## 4. Jurisdiction records

Schema: `schema/jurisdiction.schema.json`. Scaffold with `tools/new_jurisdiction.py`.

| Field | Rule |
|---|---|
| `id`, `name`, `official_name` | `id` is the path. `name` is the display name as the place calls itself. |
| `level`, `kind` | See section 3. |
| `parent`, `within`, `member_of` | See section 3. |
| `iso_code`, `ocd_id`, `fips_code` | Codes in other systems, where they exist. Quote a FIPS code, because it can start with a zero. |
| `legal_system` | `common-law`, `civil-law`, `mixed`, `religious`, `customary` or `international-law`, as the jurisdiction's own sources describe it. |
| `languages` | BCP 47 tags of the languages in which the law is officially published. |
| `description` | What the entry covers in the library. It states no law, and nothing that the next unit will make untrue ("not yet in the library", "will be added"). |
| `notes` | The library's own statements of law, each sourced and dated. See section 8. |
| `official_sources` | Where the official text is published. At least one, each with a `kind`. |
| `case_law_sources` | Where decisions are published. The library holds no case law. |
| `children_planned` | Direct children that belong here and are not in the library yet. Remove an entry when the child is added. |

## 5. Courts

Schema: `schema/court.schema.json`. Scaffold with `tools/new_court.py`.

**Where a court goes.** Under the place or government it is named for: `us/courts/wawd`,
`us/wa/courts/supreme-court`, `us/wa/king-county/courts/superior-court`. `system` records whose
judicial power the court exercises, so a county's superior court in Washington sits under the
county with `system: us/wa`.

| Field | Rule |
|---|---|
| `system` | A jurisdiction in the library: the one the court is filed under, or one whose law applies there. |
| `kind` | `last-resort`, `appellate`, `trial-general`, `trial-limited`, `specialized` or `tribunal`. The library's own classification, for comparing systems. |
| `territory` | The jurisdictions the court serves, limited to those the library holds and to the court's system. |
| `territory_complete`, `territory_note` | `false` when the court also serves places the library does not hold; the note then names them. |
| `divisions` | Each with its own `territory`, and a `territory_note` and `seat` where known. |
| `appeals_to` | Where review is sought, most usual first, each with the `route` and its limits. The target must be a court in the library, so add a system's courts from the top down. |
| `rules` | The rule sets that govern practice in the court, most specific first, each with its `scope`. A court's own `court-rule` corpus must be listed here. |
| `official_sources` | The court's site, rules, orders, e-filing, forms, fees, calendar, directory, opinions. At least one. |
| `identifiers` | The court's ID in other systems. Only values checked against that system; leave the field out otherwise. |
| `authority` | The law behind the statements above. See below. |
| `notes` | Sourced, dated statements, like a jurisdiction's. |
| `verified` | The date the record was last checked against its sources. |

**Every statement of law in a court record has authority.** An `authority` entry names what it
`supports` and gives `sources`. `system`, `kind` and `territory` always need an entry.
`divisions`, `appeals_to` and `rules` need one when the record has them. A statement that
cannot be sourced is left out.

A court's own procedures are corpora owned by the court: local rules, general and standing
orders, practice guides, form indexes, fee schedules. Rules that a higher court makes for a
whole system belong to the jurisdiction (`us/wa/corpora/court-rules`).

## 6. Corpora

Schema: `schema/corpus.schema.json`. Scaffold with `tools/new_corpus.py`.

A corpus is one coherent body of law from one source. Its owner is the jurisdiction whose law
it is, or the court that issued it.

**Types.**

| Type | Use for |
|---|---|
| `constitution` | A constitution or basic law |
| `charter` | The founding instrument of a local government |
| `treaty` | An international agreement, including the founding treaty of an organization |
| `statute` | Acts as enacted: one act, or session laws |
| `code` | A codification of enacted law arranged by subject, at any level (a national code, a state code, a county or city code) |
| `regulation` | Rules made by an agency under a statute, single or codified |
| `ordinance` | Local enactments as enacted, where no code holds them |
| `executive-order` | Orders and proclamations of a chief executive |
| `court-rule` | Rules of procedure, evidence and practice |
| `court-order` | General, standing and administrative orders of a court |
| `practice-guide` | A manual a court or agency publishes about its own practice |
| `form-index` | A court's or agency's list of forms, with where to get each |
| `fee-schedule` | A schedule of fees |
| `guidance` | Agency guidance and interpretive statements that are not regulations |
| `model-act` | Model or uniform text that is not law until enacted. Usually pointer-only. |
| `case-law` | Reserved. The library points to where decisions are published and holds none. |

**Status.** `complete` holds the whole instrument. `partial` leaves some of the source out, and
`coverage_notes` says what. `stub` holds no text and points to the official source. A stub is
the honest record of a gap: the library never fills one with typed or remembered text.

**`coverage_notes`** says what is included and what is deliberately left out, so a reader can
tell "not in the law" from "not in our copy".

**Licence.** `license` records whether the library may hold and pass on the text.

| Field | Meaning |
|---|---|
| `status` | `public-domain`, `government-open`, `permitted-with-attribution`, `restricted-pointer-only` or `unknown` |
| `basis` | Why: `us-federal-work`, `edict-of-government`, `open-license`, `publisher-permission`, `expired`, `none` or `unknown` |
| `terms_url` | The publisher's terms or licence, when it states any |
| `needs_review` | `true` when a person still has to confirm the position |
| `notes` | Anything else, such as the attribution the publisher asks for |

The validator's licence rule:

- A status that says the text may be held needs a basis other than `none` or `unknown`.
- A `restricted-pointer-only` corpus is always a stub and holds no documents.
- Text under status `unknown` is an error unless `needs_review` is `true`.

Settle the licence before fetching the text. Only a person clears `needs_review`.

**Currency.** Four fields, written by the puller:

| Field | Meaning |
|---|---|
| `text_status` | `consolidated` (current text with amendments worked in), `as-enacted` (original text, later changes held separately) or `historical` (no longer in force) |
| `source_updated` | The date the publisher states the text was last updated, or null when it states none. Never the retrieval date. |
| `currency_note` | What the source says about how current the text is, including signals that disagree |
| `retrieved` | The date the library fetched the text |

**`unit_heading`** is a regular expression that every `###` heading in the corpus matches.
**`markup`** records how the puller treated each kind of meaningful markup the source uses.
Both are written by the puller.

## 7. Documents

Schema: `schema/document.schema.json`. A document is one Markdown file with YAML frontmatter.
Pullers write both through `build_document()` and `write_corpus()`; nobody writes a document by
hand.

**Size.** One document per instrument while it stays under 1,048,576 bytes, which the validator
enforces. A larger body is split at its top division, one document per title, chapter or rule
set, named by that division's own short name (`lcr`, `title-15`).

**Body layout.**

1. One `# ` title, equal to the frontmatter `title`. Then a short list (citation, source,
   retrieval date) and a notice in a block quote that says what the document is and how to
   read its marks.
2. `## ` for a division (article, chapter, part).
3. `### ` for each citable unit (section, article, rule), qualified with its parent so that a
   search lands on it without context: `### Article I, Section 7. INVASION OF PRIVATE AFFAIRS
   OR HOME PROHIBITED`, `### LCR 7. Civil Motions`.
4. Under each heading, the source's text.

**Headings are ours; text is theirs.** A heading is built from the source's own designation and
catchline. Nothing under it is corrected, modernized, summarized or translated.

**Anchors.** The anchor of a heading is the slug of its text up to the first `. `, `: ` or
` - `: lower case, with each run of characters that are not letters or digits turned into one
hyphen. So an anchor survives a change of catchline. Anchors are unique in a document across
`##` and `###`.

| Heading | Anchor |
|---|---|
| `Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED` | `article-i-section-7` |
| `Section 230.40. Referendum` | `section-230-40` |
| `RCW 19.16.250. Prohibited practices` | `rcw-19-16-250` |
| `Rule 56. Summary Judgment` | `rule-56` |

Start a heading with the designation and put the first full stop after it. A heading that
begins `15 U.S.C. § 1692g. Validation of debts` cuts at the first `. ` and gets the anchor
`15-u-s-c`. Write `Section 1692g. Validation of debts` instead.

**Operative text and notes.** A document uses two `####` headings and no others:

- `#### Notes (not operative text)` begins a block that is not operative: annotations,
  amendment history, superseded versions, editorial notes, official comments.
- `#### Text` marks the return to operative text when no `##` or `###` heading does. It follows
  a notes heading in the same unit.

Material that is not the law in force never sits outside a notes block.

**Marks inside the text.** A Markdown link is a link the source itself made, kept because it
carries meaning. `~~text~~` is text the source shows struck through. A list item begins with
the marker the source's list gives it. A table row is one paragraph with its cells separated by
a vertical bar with a space on each side. What each mark means in a corpus is recorded in that
corpus's `markup`.

**What verbatim means.** The words, spelling and punctuation are the source's. Three things are
normalized, because they are layout and not text:

- Every run of white space, including a no-break space, becomes one ordinary space, and
  paragraphs are separated by one blank line.
- The soft hyphen, the zero width space and the byte order mark are removed.
- Markup is dropped, except the kinds a puller declares it keeps.

**What the check compares.** Before a document is written, `verbatim_check()` reads the source
a second time, through different code from the code that built the document, and compares:

- Each paragraph, character for character. Letters, digits, punctuation, symbols and capital
  letters must be the source's, in one unbroken run. The marks described above (list markers,
  cell separators, link targets, strike marks) are set aside first. A strike or a link can
  begin or end inside a word. The second reading of a page has a gap there, where the tag
  stood, and the second reading of a PDF has none, so the check takes such a word parted or
  whole, whichever the source has at that place. The characters are compared either way.
- The order. Paragraphs follow one another as they do in the source.
- What is passed over. Source text that lies between two paragraphs must have become the
  headings the document puts there: it has words, and they are, in order, among theirs. A
  line of asterisks is text, not a heading. A mark at either edge of the passage that could
  belong to a neighbouring paragraph, such as a full stop before a heading or an opening
  bracket after one, is refused unless our heading keeps it at that place. Anything else a
  puller leaves out on purpose it names in `left_out`, and an entry that is not used is an
  error. The Washington Constitution names one: the source prints the heading "Certificate"
  twice.

**What the check does not compare.** Three things, so that nobody reads more into "verbatim"
than was tested:

- White space. A space added or lost next to punctuation goes unseen, and so does a space
  lost at the place where a strike mark or a link begins or ends. A space added or lost
  between two words anywhere else changes the words, and that is caught.
- Headings. They are ours. The check asks that their words account for the source's heading,
  not that capitals agree or that punctuation inside the heading does.
- What the extractor adds. A list number is counted from the source's list; it is not text of
  the source. An ordered list that sets a start value, a numbering type other than `1` or
  `a`, a reversed order or an item value is refused, because the extractor would number it
  differently from a browser. Numbering set only by a style sheet cannot be seen, so compare
  a few lists with the page when writing a puller.

**When the source is a PDF.** A PDF holds glyphs at positions on a page, so the two readings
come from two libraries that share no code: the document is built from the first reading
(pdfminer.six), and the check compares it with the second (pypdf). A character the two read
differently stops the puller. So does a word the two split differently. A file does not say
where a word ends: each library works that out from where the glyphs stand, in its own way,
and a space between two letters or digits that only one of them finds makes two words of
one. The helpers do not yet measure the page to decide between them, so such a file is not
pulled. What a library finds also depends on its release: an older release of the second
library split words in three files of court rules that the current one reads whole. So
`requirements.txt` names one release of each library, the reader (`tools/lib/pdf.py`,
`LIBRARIES`) runs only with those two, and a change of either release is a change of the
reader, after which every PDF the library holds is read again from its file. Three more
things are not compared, because the file does not hold them:

- Where a paragraph begins. The file has lines, not paragraphs. The puller says which lines
  start one, from where a line begins, the gap above it, its type size and its face. No check
  can see a wrong break, so compare the paragraphs of a new document with the file by eye.
- The join at the end of a line. Lines are joined with a space. A line that ends in a letter
  and a hyphen is joined to a line that starts with a small letter without one, and the
  hyphen stays, since the file does not say whether it belongs to the word.
- Typesetting. A ligature glyph is written as its letters, and a no-break space as a space.

One thing lies beyond both readings: what the page shows. The file says in a table of its own
which character each glyph is, and both libraries read that table. Where it is wrong, both
hold the same wrong character and the check passes. It has been seen in a face of symbols: a
court's file shows a section sign on the page and calls it an apostrophe. The reader counts
the glyphs set in a face of symbols as the mark `symbol`. Such a face is one whose name says
so, or one the file takes hardly a letter from and that is no bold or italic form of a face
it sets words in. The puller accounts for the mark from a look at the page, and a file that
calls a glyph by another character than the page shows is not pulled, since a puller may not
correct the text. A file can also draw a glyph and give no character for it at all: one
pamphlet, set wholly in faces the file draws itself, gave none for any letter of its text.
The reader counts such glyphs and writes each as the sign for a character that is not known,
and the file is not pulled. The count of symbols cannot find every wrongly named glyph. So a page of each new document is
compared with the file as a person sees it, when the document is written and again when it
is reviewed.

Struck text in a PDF is text with a rule drawn through it. The reader finds the rule by where
it lies and writes the run `~~like this~~`, as for a page. A rule that leaves no trace on the
page is no mark: a file made from a table often draws the borders of its cells in white, under
every line of the text. A link in a PDF is a rectangle laid
over the page with an address behind it: the words under it are written as a Markdown link. A
link that lies on no words cannot be written, and the puller prints it. Pages are read from
the top down: a page set in columns is read wrongly, the two readings then disagree on the
order, and the puller stops.

A document never holds leftover HTML tags or entities, control characters, or the replacement
character. The validator rejects each of them.

## 8. What the library says in its own voice

The library's promise is verbatim text, so its own words are kept apart and marked.

| Field | What it is | Rule |
|---|---|---|
| `description` | What an entry covers | States no law. Needs no source. |
| `notes` | The library's statements of law | Each has a `topic`, `text`, `sources` and a `verified` date |
| `authority` (courts) | The law behind a court record's fields | Each names what it `supports` and gives `sources` |

- A source is a library reference that resolves (a document ID with `#anchor`, or a corpus,
  court or jurisdiction ID) or the https URL of official text. The validator resolves every
  library reference down to the heading.
- Read the provision before you write the note. Never write one from memory, and never copy
  one from a guide or a skill.
- A statement keeps the provision's own words and every condition it states.
- A provision about a class (each county, a city of a given size, every court of a kind) does
  not say that a named place or court belongs to the class. A statement says what the
  provision says of the class. To say that this place belongs to it, the statement cites a
  source that names the place: its charter, an ordinance, a court rule. Where the only such
  source this client can read is the place's or the court's own official page, the statement
  says whose words they are (`The City Clerk says that ...`) and quotes them.
- A page about the law (an official "about" page, a guide) is a source in two cases only. The
  first is the one above: the page names the place or the court as a member of a class. The
  second: a place's own official page describes the place's own institutions, and the
  instrument behind the description (its charter, its code) is published only where this
  client is not given it. In both cases the statement says whose words they are and quotes
  them, and never repeats them in the library's own voice. In the second it also says that the
  instrument was not read.
- A statement stands on a quote. For each source an entry cites, one unbroken passage copied
  from that source is kept in an evidence file while the unit is made, and
  `tools/check_unit.py` finds the passage in the source, word for word. The check prints each
  statement beside its quotes, and a reviewer judges whether the quotes carry it. Section 12
  describes the file.
- A statement that cannot be sourced is removed. A reader treats a note as a pointer to its
  sources, never as authority.
- `verified` is the date the statement was last checked against its sources. Setting it is a
  claim that the sources were read that day, so an entry whose date changes needs its quotes
  again. The coverage report lists records that have gone stale.
- Every web address in a record was opened on the day it was written, with `tools/probe.py`.
  An address this client is not given (robots.txt, a 401, 403 or 429, a redirect) may still be
  recorded as an official source for a person to follow, but only when an official page that
  can be read links to it, and a statement never cites such a page.
- Our own words are plain: short sentences, and no em dash or en dash, so that a dash in the
  library is always the source's.

## 9. Pullers

A puller is the script that fetches one corpus from its official source and writes it.

**Naming.** The corpus ID without `corpora/`, with the hyphens of its last part turned into
underscores:

| Corpus | Puller |
|---|---|
| `us/wa/king-county/corpora/charter` | `pullers/us/wa/king-county/charter.py` |
| `int/corpora/un-charter` | `pullers/int/un_charter.py` |
| `us/wa/king-county/courts/superior-court/corpora/local-rules` | `pullers/us/wa/king-county/courts/superior-court/local_rules.py` |

A corpus that holds text names its puller, and every puller in the repository is named by a
corpus. A puller that has not yet produced its corpus does not stay in the repository: delete
the skeleton and leave the corpus a stub.

**The rails.** Pullers use `tools/lib/pull.py` and nothing else: the standard library plus
PyYAML. A puller can pass a structural count and still produce unsafe text, so each rail closes
one way of doing that.

| Rail | What it prevents |
|---|---|
| `fetch_source()` | Reading an error page as the source, or a page the site asked not to be fetched |
| `between()` | A missing end marker pulling in the rest of the page. Both markers must be present. |
| `require_handled()` | Dropping markup that carries legal meaning. Links, struck text, insertions, underlining, italics, superscripts and subscripts, tables and images are counted, and the puller must say how it treats each kind that occurs. |
| `verbatim_check()` | Altered, invented, reordered or dropped text. Every paragraph must be one unbroken run of the source, character for character apart from white space, and source text the document passes over must have become a heading or be named in `left_out`. |
| `pdf_text()` | Reading a PDF as if it were plain text. Two libraries must read the same characters on every page and split them into the same words, and the file must give a character for every glyph. Struck text comes marked `~~like this~~` and the words under a link as a Markdown link. Struck and underlined text, colour, italics, raised glyphs, pictures, links, notes, form fields and ruled lines are counted, and the puller must say how it treats each kind that occurs. A scan, an encrypted file and a file cut short are refused. Running heads and page numbers are taken out only by patterns the puller names, and the lines each pattern took are printed. |
| `expect_edges()` | A boundary that moved. The text must begin and end with the words the puller expects. |
| `build_document()` | A document that skipped the checks. It runs them, counts the headings and fingerprints the source. |
| `build_document(volatile=...)` | A fingerprint that changes when the source did not. It names the values a server writes anew on each request, and refuses a pattern that would take out anything else. |
| `write_corpus()` | Stale files. It writes the documents and the record together and removes documents no longer produced. |
| `run()` | A half-written corpus. On a layout or fetch problem it prints `REFUSING TO WRITE` and exits 1 with nothing written. |

Each puller also checks a structural count of its own (the least number of units it expects).

**The fingerprint.** `source_sha256` is the SHA-256 of the bounded source the text was parsed
from, so the next refresh can tell whether the publisher changed anything. Some pages carry
values that their server writes anew on each request: an id built for a folding list, a nonce.
They sit in the markup, never in the text, and they would change the fingerprint on every
fetch. A puller names them in its `VOLATILE` list, as regular expressions, which goes to
`build_document(volatile=...)`. Each value they match is left out of the fingerprint and of
nothing else: the text is still parsed from, and compared with, the page as it was served. A
pattern is refused when it matches nothing, when a match is not one unbroken value, or when
the text or the counted markup would read differently without the matches.
`python3 tools/probe.py <url> --between <start> <end> --twice` fetches a page a second time,
shows the values that differ between the two copies and proposes the patterns. When the
server's `ETag` or `Last-Modified` only say when the page was generated, pass
`record_validators=False` for the same reason. A PDF is fingerprinted as the file it is:
`source_sha256` covers its bytes, and no pattern is tried on them. A server that builds the
file anew on each request cannot be fingerprinted that way, and `--twice` says so.

**Fetching as a guest.**

- The default User-Agent is generic (`lawlibrary-puller/0.2`). Only a person sets
  `LAWLIBRARY_USER_AGENT`, to identify themselves to a publisher. An agent never sets it, and
  never changes the client name to get past a refusal.
- `fetch_source()` asks the site's robots.txt first. A robots.txt that answers with a 4xx status
  allows everything; any other failure to read it means nothing is fetched from that site.
- Three things in robots.txt stop a fetch:

  | robots.txt says | Why it stops a puller |
  |---|---|
  | The page is disallowed for this client | The site asked not to be fetched |
  | A `Content-Signal` says no to a use, other than training (`ai-input=no`, `search=no`) | The library copies the text into a public repository, where no later reader sees the publisher's condition |
  | The page is closed to an AI reader by name (the list is `AI_READERS` in `tools/lib/pull.py`) | The library is read by AI agents, so a door closed to one of them is closed to its puller |

  `ai-train=no` alone does not stop a fetch. It reserves the pages from training a model, and
  the library trains none. The probe still prints the signal, and a corpus pulled from such a
  site quotes it in its licence `notes`, so that a later reader of the text sees it.

  None of the three is worked around. The corpus stays a stub, its licence fields record what
  the site said, and a person decides. `python3 tools/probe.py <url>` shows what a site says
  before any page is fetched.
- Requests to one site go one after another, never in parallel, at least one second apart, and
  keep to the longer of the puller's own delay and the site's Crawl-delay. The wait is shared
  by every process on the machine, so pullers and probes that run at the same time are one
  polite client. `LAWLIBRARY_FETCH_STATE` names the directory where the times are kept; the
  default is in the system's temporary directory.
- A redirect to a different page stops the puller. Some sites answer a request they do not like
  with a redirect to an error page, and a page that moved means the recorded source URL is out
  of date.
- A refusal is final: a 4xx answer is not retried, apart from the three that ask for a later
  try (408, 425, 429). When a site refuses automated readers, do not work around it. Leave a
  stub that points to the official source.
- **Pages a browser builds.** Some official sites send HTML that holds only a script, and the
  law appears once a browser runs it. Such a page is read through FireCrawl:
  `fetch_source(url, via="firecrawl")` in a puller, `--via firecrawl` in the probe.
  `tools/lib/firecrawl.py` asks the FireCrawl MCP server that `FIRECRAWL_API_URL` and
  `FIRECRAWL_API_KEY` name (a person sets them; the project's `.mcp.json` reads the same two)
  for the HTML the browser ended up with. Everything above still applies, before FireCrawl is
  asked: the same robots.txt check, the same pacing, the same stop on a redirect. One more
  rule applies: robots.txt must not close the page to FireCrawl's own reader
  (`FirecrawlAgent`), and a `Content-Signal` addressed to it counts. A 401, 403 or 429 that
  the site gives FireCrawl is a refusal. Every request asks for the page as an ordinary
  visitor gets it today: the basic proxy only, never one built to get past a block, and
  nothing from FireCrawl's own cache. FireCrawl is for pages a plain request reads without
  their text, never for a page that a site refuses: a refusal stays final. A PDF is always
  fetched with a plain request. A cached copy records `via`, and the unit check fetches its
  second look the same way.

**The page cache.** Set `LAWLIBRARY_HTTP_CACHE` to a directory and each URL is fetched once
and read from there afterwards, by the puller, the probe and the unit check alike. Start each
corpus, and each refresh, with a new, empty directory outside the repository. The text a
puller writes carries the day it ran as `retrieved`, so the pages it read must have been
fetched on that day: `tools/check_unit.py` fails a corpus whose cache holds pages from
another day. With the variable unset every page is fetched each time.

**Formats.** The helpers read HTML and PDF.

A ZIP archive that holds one text file is read as that file: `fetch_source()` gives its text in
`Source.text`, as for a page. An archive that holds more than one file, a PDF, another archive
or an encrypted file is refused. The House of Representatives publishes each title of the
United States Code this way, and `tools/lib/usc.py` reads those files.

A PDF is fetched like a page: `fetch_source()` keeps the file in `Source.data`, and its text
is read only with `pdf_text()`. The reader gives lines, each with where it starts and ends,
the gap above it, its type size, whether it is bold or italic, and how wide its first word
is. The puller groups them into paragraphs with `pdf_paragraphs()`: a line set in from the
margin, a larger gap, a change of size, or room left at the end of the line above
(`pdf_room_left()`) can each begin one. It joins each with `pdf_join()`, passes the file's bytes
as `fragments` and the second reading as `verify_text`, and says with `expect_edges()` how
the text begins and ends. `python3 tools/probe.py --lines <url>` shows the lines before a
puller is written, `--marks` shows which of them carry struck, underlined, coloured,
italic or raised type, a glyph in a face of symbols or one with no character, and `--save` writes the file out so
that a page can be looked at. One puller can read pages and PDFs: it then declares the tags of its
pages in `HANDLED` and the marks of its files in `PDF_HANDLED`, as
`pullers/us/wa/king-county/courts/superior-court/local_rules.py` does.

What cannot be pulled yet is recorded as a stub, or as a `partial` corpus whose
`coverage_notes` name what is linked and not reproduced: a scanned PDF, an encrypted PDF, a
PDF set in columns or read differently by the two libraries on any page, a PDF whose words
the two libraries split differently, a PDF that holds
more than the text (a cover, a table of contents, an index), since the helpers cannot yet
bound the text inside a file, a PDF that breaks words at the ends of its lines throughout,
since the reader cannot tell such a hyphen from one that belongs to the word, a PDF that
calls a glyph by another character than its page shows or gives no character for it, and a
page whose text is built by a script when FireCrawl cannot read it either (see "Pages a
browser builds", above).

## 10. The index

`tools/build_index.py` writes four kinds of file under `index/`, all with
`"format_version": 2`:

| File | Holds |
|---|---|
| `index/jurisdictions.json` | Every jurisdiction with its relations, its `applicable` list and the courts that serve it |
| `index/courts.json` | Every court: system, kind, territory, divisions, routes of appeal, rule sets and the status of each |
| `index/catalog.json` | Every corpus, without its documents |
| `index/catalog/<jurisdiction id>.json` | The documents of one jurisdiction's corpora, including corpora owned by its courts |

The index holds identity, relations and pointers. Explanations stay in the YAML record that
each entry's `record` field points to. Every file is deterministic and committed, and CI runs
`python3 tools/build_index.py --check`, so a stale index fails the build. Readers go to the
index first and the tree second.

## 11. The plugin and its version

The library does not depend on any one agent or tool: plain file access and
`library/README.md` are enough. The Claude Code plugin in `plugins/lawlibrary/` is a thin
adapter. It holds the `law-library` skill and two relative links, `library` and `index`, which
are copied in when the plugin is installed. Tests, tools and pullers do not ship.

- **Version.** A plugin install is cached by version, so text that changes without a bump never
  reaches the people who installed it. The version is a date and a counter, `YYYY.MMDD.N`:
  `2026.1219.0`, and `2026.1219.1` for a second release the same day. The month and day are
  written without a leading zero, so 1 January 2027 is `2027.101.0`. The form is valid semantic
  versioning and sorts in date order.
- **When to bump.** Whenever `library/`, `index/` or the plugin's own files change, run
  `python3 tools/plugin_version.py --bump`. It writes the version into
  `plugins/lawlibrary/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`. CI
  fails a pull request that changes those directories without a higher version.
- **Size.** claude.ai and Cowork cap a plugin at 5,000 files and 200 MB. The same check fails
  when the payload goes over.
- **Skills.** A skill's frontmatter `name` equals its directory, its `description` is at most
  1,024 characters, and its `version:` is bumped when the skill changes. The plugin's skill
  lives in `plugins/lawlibrary/skills/`. Maintainer skills live in `.claude/skills/` and do not
  ship.

## 12. Units of growth

The library grows one unit at a time: one jurisdiction, one court or one corpus, with the
index change that goes with it, in one commit.

- **What a unit may change.** `library/`, `pullers/`, `index/` and the generated tables in
  `README.md`. Tools, tests, schemas, docs, skills, CI and the version manifests change in
  commits of their own.
- **Generated files.** `python3 tools/build_index.py` writes `index/` and the three tables in
  `README.md`. Neither is edited or merged by hand.
- **The unit check.** `python3 tools/check_unit.py` proves a unit before it is reported,
  reviewed or landed: only a unit's files changed, there is one unit, no scaffold is left
  unfinished, every new address answers, every new statement stands on a quote, the text is
  what its puller writes when it runs again, the puller refuses pages cut short, and a second
  copy of its first source pages, fetched then, gives the same files. It also runs the
  validator, the index check and the tests. Its last line is `UNIT OK`,
  `UNIT NOT OK` or `UNIT NOT PROVEN`.
- **The evidence file.** A YAML list kept outside the repository while a unit is made. An
  entry is a `source`, spelled as the record cites it, with a `quote` of 30 characters or
  more copied from that source, or with `linked_from`, the readable official page that links
  to an address this client is not given. `python3 tools/check_unit.py --help` has the form.
- **Many hands.** Units that do not depend on each other can be made at the same time by
  different agents, each in its own git worktree under `.worktrees/` (ignored by git) with a
  page cache of its own, and one agent per publisher at a time, except that two units that
  only look at a source may share one. An agent that makes a unit from a brief does not
  commit, and uses no tool that acts outside its worktree and its work directory. The agent
  that coordinates reviews each unit and lands them one at a time, rebuilding the index for
  each. `.claude/skills/delegate-work/SKILL.md` and
  `.claude/skills/review-unit/SKILL.md` describe the work, and
  `.claude/skills/delegate-work/references/worker-contract.md` says what a worker may and
  may not do.
- **What a check cannot do.** It proves where words came from. Whether a statement says what
  its quote says, whether a record's fields are right, and whether a publisher's reservation
  is recorded fairly are judged by whoever lands the unit, after reading it.
