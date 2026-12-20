# PDF sources

Read this when the probe's `page` line says `pdf`. It is the whole procedure for a puller
whose source is a PDF: what to look at, what to decide, what the skeleton needs, and what
you must compare by eye because no check can see it. The rule itself is in
`docs/conventions.md`, sections 7 and 9. The steps of `add-corpus` still apply: this file
replaces what steps 2, 5 and 6 say about markers and tags.

## What a PDF gives a puller

- **Lines, not paragraphs.** The file holds lines of type at positions on a page. The puller
  decides which lines begin a paragraph. A wrong decision changes no word, so the verbatim
  check passes all the same. Only a reader who compares the document with the file can catch
  it. That reader is you, and after you the reviewer.
- **Two readings.** The document is built from one library's reading of the file and
  compared with another library's reading. Where the two differ the puller stops. They
  differ on a page set in columns and on most tables. Such a file stays a stub.
- **Where a word ends.** The file does not say. Each library works it out from where the
  glyphs stand, in its own way, and the two can read the same characters and still split a
  word differently: `verify` in one and `ve rify` in the other. The puller stops there too.
- **The releases of the two libraries.** What a reading finds depends on them. An older
  release of the second library split words in three files that the current release reads
  whole. The reader runs only with the releases that `requirements.txt` names. When the
  probe or a puller says `this machine has ...`, run `pip install -r requirements.txt`,
  start again, and say so in your report.
- **Marks.** A line through text, a line under it, colour, italic type, raised type, a
  glyph in a face of symbols, a picture, a link, a note, a form field. In a redline, struck
  text is text taken out and underlined text is text put in. The puller holds one sentence
  for each kind of mark the file uses, and it refuses to run while a kind has no sentence.
- **Page furniture.** Running heads, running feet and page numbers are no part of the text.
  The puller names them by pattern, and the reader takes them out of both readings.
- **What the file calls a glyph.** The file says in a table of its own which character each
  glyph is, and both libraries read that table. Where the table is wrong, both readings hold
  the same wrong character and every check passes. It happens in faces of symbols: one
  court's file shows a section sign on the page and calls it an apostrophe. The probe counts
  the glyphs set in such faces as the mark `symbol`. Whether the page shows what the file
  says is seen only on the page, so you look at the page. A file can also draw a glyph and
  give no character for it at all. The probe counts those, and a line shows each as `�`.

## 1. Look at the file

Keep `LAWLIBRARY_HTTP_CACHE` set as step 2 of `add-corpus` says, so the puller and the unit
check read the copy you looked at.

```bash
python3 tools/probe.py https://www.example.gov/rule.pdf
python3 tools/probe.py --lines --limit 200 https://www.example.gov/rule.pdf
python3 tools/probe.py --marks --limit 200 https://www.example.gov/rule.pdf
python3 tools/probe.py --text 'shall be filed' --context 300 https://www.example.gov/rule.pdf
python3 tools/probe.py --twice https://www.example.gov/rule.pdf
python3 tools/probe.py --save <work directory>/view https://www.example.gov/rule.pdf
```

| The probe says | Meaning | Do |
|---|---|---|
| `page      pdf, ... page(s), ... lines of text` | Both libraries can read the file | Go on |
| `REFUSED: ...` under the `page` line | A scan, an encrypted file, or a download cut short. The line says which, and names the page of a scan. | "When the source cannot be read" in the skill. Fetch nothing more. |
| `REFUSED: ... the file cannot be read as a PDF: ...` with the name of an error | The reader itself failed. That is a fault in the tools and says nothing about the file. | Change nothing in the record. Stop, and give the line under `INSTRUCTIONS` in your report. |
| `WARNING: page 3: the two readings ...` ending in `A puller refuses this file` | The two libraries do not read that page alike | "A file that cannot be pulled yet", below |
| `STOPPED: this machine has pypdf ..., and the PDF reader is checked with pypdf ...` | Nothing about the file: this machine has another release of a library than the reader is checked with | Run `pip install -r requirements.txt` and probe again |
| `glyphs the file gives no character for: 12 on 2 of 9 page(s)` | The file draws those glyphs and does not say which characters they are | The same section, below |
| `words the two libraries split differently: 3`, with a line for each word | The two libraries read the same characters and do not agree where those words end | The same section, below |
| `marks a puller must account for (HANDLED): struck x20, underlined x96` | The kinds of mark in the file, each with a count | One `HANDLED` sentence for each kind (step 2) |
| `face of symbols WPTypographicSymbols: the file gives ' (U+0027) x29` | A face that holds symbols, with the character the file gives for each of its glyphs and how often | Compare each with the page: "Look at the page", below |
| `saved     ...` | Where `--save` wrote the file as it was fetched | Open it to see a page as a person sees it |
| `twice     the second copy is the same file, byte for byte` | The fingerprint of the file is steady | Go on |
| `twice     the second copy is a different file` | The server builds the file anew on each request | Leave a stub and say so in `coverage_notes` |

Set `--limit` above the number of lines that the `page` line gives, for `--lines` and for
`--marks` alike. A list that was cut short says `the first 200` in its first row: run it
again with a higher limit. Send the output to a
file in your work directory, and read it. For a file of up to about 30 pages read every
line. For a longer one read the first three pages, the last page, and every page whose
layout differs from the others: a table of contents, an appendix, a form, a table.

One row of `--lines`:

```text
p1 at 108.0 to 504.7 gap   1.1 size 11.0 -- | (1) Assignment of Case to Judge. The clerk
```

| Part | Meaning |
|---|---|
| `p1` | The page |
| `at 108.0 to 504.7` | Where the line starts and ends, in points from the left edge of the page |
| `gap   1.1` | The white space above the line, in points. `top` on the first line of a page. |
| `size 11.0` | The type size |
| `B-`, `-I`, `BI`, `--` | `B` when every letter and digit of the line is bold, `I` when every letter is italic |
| after the bar | The text: struck runs `~~like this~~`, linked words as a Markdown link |

One row of `--marks` gives the page, the glyphs on the line, and how many of them are struck
(`s`), underlined (`u`), coloured (`c`), italic (`i`), raised (`r`), set in a face of
symbols (`y`) and without a character in the file (`n`). It lists only the lines that hold
a mark.

### Look at the page

The probe shows what the file says. A person reads what the page shows. The two can differ,
and only a look finds it. `--save` writes the file into a directory outside the repository
and prints its path on the `saved` line. Open that file with a tool that shows a page as a
picture: in Claude Code, the Read tool with `pages` set to a few pages at a time. Never run a
program on it. Look at:

- every line that `--marks` lists with a `y` count above 0. Compare each of its glyphs with
  the character the probe gives for that face. A face is counted when its name says that it
  holds symbols, or when the file takes hardly a letter from it and it is no bold or italic
  form of a face the words are set in. When more than ten lines have a `y` count, look at
  one line for each character of each face instead: the probe's `face of symbols` lines list
  them, and a file calls one glyph by one character wherever it stands. Say in your report
  which you looked at and on which pages.
- the first page, the last page and two pages between them, each beside its `--lines` rows:
  the same words and the same signs, and nothing on the page that the rows lack. Look hard
  at section signs, quotation marks, apostrophes, dashes and fractions.

When the page shows another character than the file gives, stop: the file is of the last
shape below. Write down which glyphs you compared and on which pages. Your report gives
them under `DECISIONS`.

`--twice` fetches the file a second time, to see that its fingerprint is steady. Only a
puller needs that. Leave it out when the file stays a stub for another reason.

## A file that cannot be pulled yet

Decide this before anything else. Five shapes of file stop here, and many printed
pamphlets have the first, the third and the fourth.

| Shape | How you see it | Why it stops |
|---|---|---|
| The two readings differ | The probe's line `pages the two libraries read differently:` gives a number above 0, and a `WARNING: page ...` line names each page | `pdf_text()` refuses the whole file when one page reads differently in the two libraries. It does so also when that page is a cover, or when the difference lies in a running head. |
| The two readings split words differently | The probe's line `words the two libraries split differently:` gives a number above 0, and a line under it gives each word both ways: `one library reads 'verify', the other 've rify'` | The document is built from one reading and compared with the other, word by word. A file does not say where a word ends, and the helpers do not yet measure the page to decide between the two. `pdf_text()` refuses the file. |
| The file holds more than the text | Around the rules stand a cover, a title page, a table of contents, an index, forms or an appendix | The helpers cannot yet bound the text inside a file, as `between()` bounds it on a page. The whole file is compared, so the other parts cannot be left out. |
| Words are broken at the ends of lines | The probe's line `lines that end in a letter and a hyphen:` says `more than one in fifty`. In `--lines` such a row ends like `com-` above `pilation`. | The reader keeps such a hyphen, because the file does not say whether it belongs to the word. A text full of broken words cannot be searched or quoted. |
| The file calls a glyph by a wrong character, or by none | The page shows one character and the probe gives another for it: a section sign on the page where the text has an apostrophe. Or the probe's line `glyphs the file gives no character for:` gives a number above 0. | Both libraries read what the file says, so the document would hold the wrong character and every check would pass. A puller may not correct the text, and the helpers cannot yet be told what the page shows. A glyph without a character cannot be written at all. |

A file of any of these shapes stays a stub. Follow "When the source cannot be read" in the
skill, word the note as "How a stub's note is written" there says, and in `coverage_notes`
say after "Holds no text yet.": what the publisher publishes and at which address, the day
you looked, how many pages the file has, and which of the five shapes stops a puller. For a
count, give the number as the probe printed it: the pages read differently, the words split
differently with one of them as an example, the lines that end in a letter and a hyphen,
the glyphs without a character. For a glyph called by a wrong character, give the face, the
character the file gives and the character the page shows. A file can have several shapes:
give each a sentence of its own, as the note of `library/us/corpora/fre/corpus.yaml` does.
Say nothing you did not see in the probe's output or on the page. A person or a later tool
may open such a file, so the note is what the next reader starts from.

A file that is the text and nothing else, apart from its page furniture, goes on to
step 2.

## 2. Decide six things

Each one becomes a constant of the puller. Write down the numbers you read them from: your
report gives them under `DECISIONS`, and the reviewer checks them.

| Decide | Read it off | Becomes |
|---|---|---|
| Which lines are page furniture | In `--lines`, the rows at the top of each page (`gap   top` and the rows right under it) and the rows right before the next page begins. Furniture repeats from page to page: a court's name, a title, `Page 3 of 12`. | `FURNITURE` |
| How far a paragraph's first line is set in | The smallest `at` value is the margin. Lines that go on a paragraph start there. First lines start further right. | `SET_IN` |
| How large the gap above a new block is | The `gap` values fall into two groups: small ones between the lines of one paragraph, larger ones above a heading or a new block | `BLOCK_GAP` |
| What makes a line a heading | The `B` flag, a larger size, a pattern such as `RULE 12.` at the start of the line | The heading test in `parse()`, and `UNIT_HEADING` |
| What each kind of mark means in this file | `--marks`: read the words each mark lies on | `HANDLED` |
| How the text begins and ends | The first and the last line that is not furniture | `FIRST_WORDS`, `LAST_WORDS` |

A worked example, from the three emergency-change files of the King County Superior Court
as they stood on 2026-12-20. Lines start at 72.0 (the margin, which wanders by 0.2), and
first lines at 90.0 or further right, so the smallest set-in is 18 points: `SET_IN = 8.0`.
Gaps inside a block run from 1.1 to 5.2 points and gaps above a new block from 9.6 upward:
`BLOCK_GAP = 9.0`. Choose each value inside the empty band between the two groups, near its
middle where you can. When the two groups overlap, that sign does not work for this file:
leave it out of `starts()` and use the others.

**The sentences of `HANDLED`.** One for each kind the `marks` line names. Each says what the
mark means in this file and what the puller does with it, and each is true of every place
the mark occurs: `--marks` shows them all. The reader does two things by itself: struck text
is written `~~like this~~`, and the words under a link become a Markdown link. Every other
mark is counted and the text is kept without it. So a sentence for underlining in a redline
says that underlining marks added text and that the text is kept without a mark, and the
notice at the top of the document says the same to its reader (`verbatim_notice()` takes
extra lines). A mark you cannot explain from the text it lies on is a reason to stop and
report, not to write a guess.

The sentence for `symbol` is written from the page and from nothing else. It names each
character the probe lists for a face of symbols and says that the page shows the same one:
"Bullets before the items of a list, set in a face of symbols. The page shows a bullet at
each, as the file says." A sentence cannot make a wrong character right: where the page
shows another one, the file is not pulled.

Call a face a face of symbols only when its name says so. The probe counts a second kind of
face under the same label: one from which the file takes hardly a letter (step 1). Of such a
face say what you saw and no more: "Two glyphs that the file takes from another face than
the rest of its text (CourierNewPSMT) and gives as an equals sign (=)". The probe's label
is how the tool sorts the glyph. It is no finding about the face.

A file can also give a character that looks wrong and is what the page shows: an equals
sign in "marshal=s", where the same word has an apostrophe elsewhere in the file. That is
the publisher's text. Keep it, say in the `symbol` sentence that the page shows the same
sign, and name each place in `coverage_notes`. Only a character the page does not show
stops a puller.

**Furniture patterns.** A pattern is a regular expression that matches a whole line. It
takes a line only at the top or the bottom of a page. The run prints, for each pattern, how
many lines it took and up to three different ones of them. Write the pattern as narrowly
as the lines allow: `Page \d+ of \d+`, never `.*\d+`.

## 3. Scaffold

For a new corpus add `--pdf` to the command of step 4. For a corpus that is already a stub:

```bash
python3 tools/new_puller.py us/wa/corpora/court-rules --pdf
```

The skeleton comes from `tools/templates/pdf_puller.py.tmpl`. It is on the rails already:
`pdf_text()` reads the file with your `HANDLED` table and `FURNITURE` list, `parse()` groups
the lines with `pdf_paragraphs()` and joins each group with `pdf_join()`, `expect_edges()`
holds the first and last words, and `build_document()` fingerprints the file by its bytes
(`fragments=[source.data]`) and compares the document with the second reading
(`verify_text=text.check_text`). Do not change those calls.

## 4. Fill it in

| Constant | What it fixes |
|---|---|
| `PUBLISHER` | The publisher's name, as it reads in the notice at the top of the document |
| `HANDLED` | One sentence per kind of mark (step 2). Written to `markup` in `corpus.yaml`, where readers see it. |
| `FURNITURE` | The patterns of step 2. Leave the list empty for a file with no running lines. |
| `SET_IN`, `BLOCK_GAP` | The two numbers of step 2, with a comment that gives the bands you measured |
| `LONGEST` | A paragraph longer than this stops the puller, because it means paragraphs ran together. Raise it only for a file that really has a longer one. |
| `UNIT_HEADING`, `MIN_UNITS`, `MIN_COVERAGE`, `FIRST_WORDS`, `LAST_WORDS`, `CURRENCY_NOTE` | As step 5 of `add-corpus` says |

In `parse()`, the function `starts(previous, line)` says whether `line` begins a new
paragraph. The skeleton lists five signs. Keep the ones this file uses and delete the rest:

| Sign | Says a paragraph begins when | It misleads when |
|---|---|---|
| `line.bold != previous.bold` | Bold type starts or stops | A paragraph opens with a bold catchline on a line of its own type. Then test the heading another way. |
| `line.size != previous.size` | The type size changes | A line holds mostly raised or small type |
| `line.gap is not None and line.gap >= BLOCK_GAP` | White space stands above the line | The file sets every line far apart, or sets no space between paragraphs |
| `line.indent >= margin + SET_IN` | The line is set in from the margin | A whole block is set in, such as a quotation or a list: every line of it then looks like a first line. Compare with the line above instead (`line.indent >= previous.indent + SET_IN`), or rely on the gap. |
| `pdf_room_left(previous, line, right)` | The line above ended with room to spare for this line's first word, so the break was made on purpose | Blocks of different widths share one `right`. Give a narrower block its own right edge, or leave the sign out. |

`line.gap` is `None` on the first line of a page, so a paragraph that runs over a page break
stays one paragraph unless another sign speaks. That is what you want. Check it by eye at
every page break (step 5).

Headings are ours. Say in `parse()` what makes a line a heading in this file, and write it
as `## ` for a division or `### ` for a unit, as `references/heading-patterns.md` says. A
heading of two lines is joined into one. Text that is not operative (a history line, a
comment, a note) goes under `notes_heading()` as in any puller. Raise `LayoutError` on
anything you did not expect: text before the first heading, a heading of an unknown shape,
a number that goes backwards.

Three things about headings that the first whole rule set showed:

- **The second line of a centred heading comes as a group of its own.** It is set in, so the
  set-in sign of `starts()` cuts it off. Join it to the heading in `parse()`: a group in the
  heading's type that stands closer than `BLOCK_GAP` under the heading and is no heading
  itself.
- **A caption inside a unit is text.** A line such as "(a) Scope" on a line of its own stays
  a paragraph of its own, whether the file sets it in bold type or in plain type. One file
  did both, from one rule to the next. Never tell a caption by its type alone, and never
  make it a heading.
- **The file's own title.** A file that opens with a title over the first unit ("SUPPLEMENTAL
  ADMIRALTY RULES") has one line that belongs to no unit. Drop it in `parse()`, and stop
  when the file opens another way. Whether `left_out` names the line depends on the
  document's title: when the title, or a heading, carries the words of that line in order,
  the check counts the line as kept and refuses a `left_out` entry for it. Otherwise name
  the line in `left_out`. The same holds for a heading the file prints in another form than
  yours ("LAR102 THROUGH 104" for "LAR 102 THROUGH 104"): the two differ, so name the
  file's line.

When you are done, delete the two lines at the top of `main()` that stop a scaffold, and
every comment that says TODO.

## 5. Run it, then compare by eye

Run the puller. It prints what it left out as furniture, each link it could not write, and
the result of the verbatim check. Then do all of this, with the `--lines` output beside
the document:

1. **Furniture.** Read each `left out as page furniture` line of the run. Every line named
   there must be furniture, and each count must be the one you expect: a page number on
   every page is taken as many times as the file has pages. Then search the document for
   a page number or a running title that got through.
2. **Paragraphs.** Compare where each paragraph begins and ends with the file: all of the
   first page, the last page, both sides of every page break, and every place where the
   file sets a list, a quotation or a table. A heading at the top of a page must not be
   joined to the paragraph before it, and a sentence that runs over a page break must be one
   paragraph.
3. **Line ends.** Lines are joined with a space. A line that ends in a letter and a hyphen is
   joined to a line that starts with a small letter without a space, and the hyphen stays.
   Search the document for such words and say in your report how many there are.
4. **Struck text.** Count the `~~` runs in the document and compare them with `--marks`.
   Read two of them against the file.
5. **Links.** Each Markdown link lies on the words the file lays it over. The run prints
   `not written:` for a link that lies on no words: name those in `coverage_notes`.
6. **Three units against the file**, as step 6 of `add-corpus` says, with `--text`.
7. **The page.** Open the saved file and compare one unit of the document with the page it
   stands on, sign by sign. Compare every glyph of a face of symbols with the document
   again ("Look at the page", step 1).

Give the result of each of the seven under `DECISIONS` in your report. The reviewer repeats
1, 2, 4 and 7.

## When the puller refuses

| The run says | Meaning | Do |
|---|---|---|
| `the file uses marks this puller does not account for: underlined x96 (...)` | A kind of mark has no `HANDLED` sentence | Look at it with `--marks`, then write the sentence. Never add a sentence you have not checked against the lines, and for `symbol` against the page. |
| `the two libraries read the file differently. ...` | The two readings disagree on a page: columns, a table, or type one library cannot read | Read the page it names. If the text is set in columns or in a table, the file cannot be pulled: leave a stub that says so. Do not pick one reading. |
| `the furniture pattern ... matches no line at the top or bottom of a page` | A pattern takes nothing | Read the first and last rows of a page in `--lines` again and correct the pattern, or remove it |
| `matches the furniture pattern ... but has text between it and both edges of the page. Tighten the pattern` | A pattern also matches a line of the text | Make the pattern narrower |
| `the first reading has the furniture line ... at an edge of the page and the second reading does not` | The two libraries place the line differently | Report it. The file may not be readable on that page. |
| `a paragraph of ... characters, beginning ...` | Paragraphs ran together | The signs in `starts()` miss this file's breaks. Read the lines around the place it names and look at `SET_IN` and `BLOCK_GAP` again. |
| `text does not begin with ...` or `text does not end with ...` | The edges moved | Furniture got through, or the file changed. Look at the first and last lines. |
| `verbatim check: ...` | The document and the second reading differ | Read `references/puller-lessons.md`. The usual cause in a PDF is a line the puller dropped or moved. |
| `the file does not end the way a PDF ends` | The download was cut short | Fetch it again with `--fresh`. If it stays that way, report it. |
| `is a picture of a page (a scan)` or `the file is encrypted` | The publisher's text cannot be read from the file | Leave a stub. "When the source cannot be read" in the skill. |

Never change a constant to get a failing run through. Each refusal means the puller's
picture of the file is wrong, or the file is one the helpers cannot read.

## When the address of the file stands on a page

A publisher often puts a date into the name of a file, and the name changes with the next
amendment. Then the corpus's `source_urls` is the page that links the file, and the puller
reads the address from that page on every run:

- `fetch_source()` the page, and take the links with `page_links(page.text, page.url)`, which
  gives the address and the words of each. Take the one link whose words name the set. Stop
  with a `LayoutError` unless there is exactly one, and unless its address is an `https`
  address that ends in `.pdf`.
- Fetch that address with `fetch_source()`. This second source is the document's
  (`sources=[source]`, `fragments=[source.data]`), and the document's header names both
  addresses.
- A date that the page prints beside the link is the publisher's statement about the file.
  Match it with a pattern anchored on the words around it, parse `source_updated` from the
  match, and stop when the pattern no longer matches. The `currency_note` quotes the words
  the pattern matched (`match.group(1)`), never a date put together again from the numbers:
  the page printed "Effective of 3/17/2014.", and a note that quotes it says exactly that.
  The note also says where the date stands (on the page, or in the file) and what the file
  itself states.

## Many files

A rule set published as one PDF per rule is one corpus: one document per set, one unit per
file, the files fetched one after another with `fetch_source(url, delay=...)`. Take the list
of files from the publisher's own index page and guard its length. Read each file with the
same `HANDLED`, `SET_IN` and `BLOCK_GAP`, and look at the `--lines` output of at least five
files from different parts of the list before you trust one set of numbers for all of
them. A furniture pattern that matches no line of a file is refused. Where only some of
the files carry a running line, give each file the patterns that match one of its lines,
as the `Change` class of the model does.

There are two models. `pullers/us/courts/wawd/local_rules.py` reads one file that is a whole
set of rules: the address of the file comes from a link on the court's page, headings come
from centred lines in bold type, and its only source of text is a PDF, so it keeps the
names of the skeleton. `pullers/us/wa/king-county/courts/superior-court/local_rules.py`
reads pages and files in one puller, which is why its two tables have two names: its
`PDF_HANDLED` table, its `PDF_FURNITURE` list, `change_paragraphs()` and the `Change` class
show a redline and many files.
