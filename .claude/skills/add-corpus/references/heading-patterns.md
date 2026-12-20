# Heading patterns

Headings are the library's own. They are how a reader finds a provision without reading the
whole file, and how other records cite it, so their shape is fixed by a few rules that
`tools/validate.py` enforces.

## The levels

| Line | Meaning | Rule |
|---|---|---|
| `# Title` | The document title | Exactly one, first, equal to the frontmatter `title`. `build_document()` writes it. |
| `## ...` | A division: article, chapter, title, part | Optional. Counted in `divisions`. |
| `### ...` | A citable unit: section, article, rule | Must match the corpus's `unit_heading`. Counted in `units`. |
| `#### Notes (not operative text)` | Everything from here to the next heading is not operative | One of only two `####` headings allowed. |
| `#### Text` | Operative text resumes inside the same unit | Only after a notes heading in the same unit. |

No other heading level is used. A source heading below the unit level (a subsection caption)
stays in the text as a paragraph, exactly as printed. `build_document()` refuses a text
paragraph that starts with `#`.

## The anchor rule shapes every heading

A heading's anchor is the slug of its text **up to the first `. ` (period and space), `: ` or
` - `**: lower case, with each run of other characters turned into one hyphen. References
between records use it: `us/wa/corpora/constitution/constitution#article-i-section-7`.

So write a heading as `<identifier>. <catchline>`:

- The identifier is everything a citation needs to find the unit, **qualified with its
  parent**, so that a search for the heading works without context.
- The identifier must be unique among the `##` and `###` headings of the document.
- The identifier must not itself contain `. `, `: ` or ` - `. An abbreviation with a period
  and a space cuts the anchor short.
- The catchline is the source's own, exactly as printed, capitals included. Where the source
  gives none, the heading is the identifier alone.

| Heading | Anchor | |
|---|---|---|
| `Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED` | `article-i-section-7` | good |
| `Amendment XIV, Section 1` | `amendment-xiv-section-1` | good: no catchline in the source |
| `Section 230.40. Referendum` | `section-230-40` | good |
| `LGR 2(d). Judicial Day` | `lgr-2-d` | good |
| `Chapter VII: Action with Respect to Threats to the Peace` | `chapter-vii` | good |
| `Art. I, Sec. 7. Invasion of Private Affairs` | `art` | wrong: every section in the article gets the same anchor |
| `15 U.S.C. § 1692g. Validation of debts` | `15-u-s-c` | wrong: the abbreviation ends the anchor |

Check a pattern before you build on it:

```bash
python3 - <<'EOF'
import sys
sys.path.insert(0, "tools")
from lib.library import anchor

print(anchor("RCW 19.16.250. Prohibited practices"))
EOF
```

## Patterns in the library

| Corpus | Division | Unit | `unit_heading` |
|---|---|---|---|
| `int/corpora/un-charter` | `## Chapter VII: Action with Respect to ...` | `### Article 51` | `^Article \d+$` |
| `us/corpora/constitution` | `## Article I`, `## Amendment XIV` | `### Article I, Section 8`, `### Amendment XIV, Section 1` | see `pullers/us/constitution.py` |
| `us/wa/corpora/constitution` | `## Article I. DECLARATION OF RIGHTS` | `### Article I, Section 7. INVASION OF ...` | see `pullers/us/wa/constitution.py` |
| `us/wa/king-county/corpora/charter` | `## Article 2 - THE LEGISLATIVE BRANCH` | `### Section 230.40. Referendum` | `^Section \d{3}(\.\d{2})*\. .+$` |
| King County Superior Court local rules | none: one document per rule set | `### LCR 7. Civil Motions` | see the puller under `pullers/us/wa/king-county/courts/` |

Each corpus's pattern is also in its `corpus.yaml`, as `unit_heading`.

An article or amendment with no sections is a `##` division with its text directly beneath
it, as in the U.S. Constitution's amendments. It has an anchor like any other heading.

## Shapes for kinds of law not yet in the library

These satisfy the anchor rule. Settle the exact form when you see the source.

| Kind | Division | Unit | Anchor |
|---|---|---|---|
| State code | `## Chapter 19.16. COLLECTION AGENCIES` | `### RCW 19.16.250. Prohibited practices` | `rcw-19-16-250` |
| National code, one title per document | `## Chapter 41. CONSUMER CREDIT PROTECTION` | `### Section 1692g. Validation of debts` | `section-1692g` |
| Regulations | `## Part 1006. Debt Collection Practices (Regulation F)` | `### 12 CFR 1006.34. Notice for validation of debts` | `12-cfr-1006-34` |
| Rules of procedure | `## Title VII. Judgment` | `### Rule 56. Summary Judgment` | `rule-56` |
| Municipal code | `## Chapter 1.04. General Provisions` | `### Section 1.04.010. Definitions` | `section-1-04-010` |

Use the abbreviation a citation uses (`RCW`, `LCR`) when it has no period and space in it.
Otherwise use the word (`Section`, `Rule`, `Article`), and let the document's `citation`
field carry the citation form.

## Notes blocks

```
### Article II, Section 1. LEGISLATIVE POWERS, WHERE VESTED

(the section as it reads now)

#### Notes (not operative text)

(the publisher's cross-references, amendment history and superseded versions)
```

Under a notes heading go: amendment and adoption history lines, superseded and repealed
versions, the publisher's annotations and cross-references, official comments, reviser's
notes, and notices about the text (for example that emergency changes were adopted
elsewhere).

- A unit can hold more than one notes block. Use `#### Text` to come back to operative text
  inside the same unit. A new `##` or `###` heading ends a notes block by itself.
- Decide what is a note from how the source marks it (a label, a type style, brackets), not
  from what the words seem to mean, and make the puller stop when it meets a mark it does not
  know. `pullers/us/wa/constitution.py` stops on an italic passage outside a notes block.
- Say in the document's notice what the notes blocks hold, with `verbatim_notice(publisher,
  "extra line", ...)`.

## Units with no current text

Keep the heading and print what the source prints: "[Repealed.]", "Reserved", "(rescinded)".
A reader who looks for the unit should find it and learn its status. Do not drop the unit, and
do not write a status the source does not state.

A bracketed line is a note when it follows operative text ("[Adopted effective September 1,
2020.]" goes under the notes heading). When a bracketed line is all the source prints under a
unit ("[Repealed effective September 1, 2012.]"), it is the unit's text: put it directly under
the `###` heading and open no notes block, so that the unit is never an empty heading
followed by notes.

## Inside the text

The extractor in `tools/lib/pull.py` writes these the same way in every corpus:

| Source | Document |
|---|---|
| An ordered or lettered list item | A paragraph starting with the marker the list gives it: `1. `, `a. ` |
| A bulleted list item | A paragraph starting with `- ` |
| A table row | One paragraph, cells separated by a vertical bar with a space on each side |
| Struck text (`del`, `s`, `strike`) | `~~text~~` |
| A link, when the puller's `link` function keeps it | A Markdown link |
| Italic and bold | Plain text. A puller that needs to know where they were uses `annotated_paragraphs()`. |

Whatever the puller does with a tag goes in its `HANDLED` table, one sentence per tag, and
from there into `markup` in `corpus.yaml`.

## Splitting a large instrument

One document per instrument while it stays under 1,048,576 bytes. Above that, one document per
top division, named by the division's own short name in lower case with hyphens (`lcr`,
`title-15`). Anchors only have to be unique inside one document, and each document's
frontmatter carries its own `divisions` and `units`.
