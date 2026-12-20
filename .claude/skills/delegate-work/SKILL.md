---
name: delegate-work
description: >
  Use this skill to grow lawlibrary with several agents at once, or to
  hand units of library work to cheaper models: "delegate this", "do
  these in parallel", "use subagents", "have workers add the counties",
  "split this up", "run the expansion as a team", "orchestrate the
  library work". It is for the agent that coordinates. It splits the work
  into units (one jurisdiction, one court or one corpus), orders the ones
  that depend on each other, decides which model tier each unit needs,
  gives each worker its own git worktree and work directory, writes a
  brief the worker can follow without asking, keeps one worker per
  publisher at a time, reviews each result with review-unit, lands the
  units one at a time with the index rebuilt, and bumps the plugin
  version once at the end. The worker's own rules are in
  references/worker-contract.md. Project-scoped maintainer skill; not
  shipped in the plugin.
version: 0.6.2
---

# Delegate Library Work

> Project-scoped maintainer skill, for the agent that coordinates. A worker reads
> `references/worker-contract.md` and the one skill its brief names, and nothing here.

The library grows one unit at a time, and units that do not depend on each other can be made
at the same time by different workers. What makes that safe is not the worker's judgment. It
is three things the worker cannot get around: the rail (`tools/lib/pull.py`) that every fetch
goes through, the unit check (`tools/check_unit.py`) that proves where each word and each
statement came from, and your review of what no check can judge.

You stay responsible for everything that lands. A worker's report is a claim, and
`review-unit` is how you test it.

## 1. What to delegate and what to keep

| Work | Who |
|---|---|
| A unit whose skill exists and whose sources the rail can read | A worker |
| A stub for a source the rail will not read | A worker |
| Anything under `tools/`, `tests/`, `schema/`, `docs/`, `.claude/` or `.github/` | You |
| A decision the skills do not settle: how to split a very large body of law into documents, a new corpus type, a placement that could go two ways, a licence the checklist leaves open | You, or a person |
| A source that needs a format the helpers cannot read | You: the adapter comes first |
| Clearing `license.needs_review`, or choosing to hold text a publisher reserved | A person, never an agent |

## 2. Split the work into units

A unit is one jurisdiction, one court or one corpus, with its index change. `tools/check_unit.py`
refuses a change that holds two.

Order them by what each needs to exist first:

1. a jurisdiction needs its parent and every jurisdiction it names in `within` or `member_of`;
2. a court needs the jurisdiction it is filed under, its `system`, the places in its
   `territory`, every court in `appeals_to`, and a corpus (a stub will do) for each rule set in
   `rules`;
3. a corpus needs its owner, a jurisdiction or a court;
4. a note that cites a section of the library needs the corpus that holds the section;
5. a court whose `territory_note` names a place gets a unit of its own after that place has
   landed: the place goes into `territory` (`add-court`, its last section).

Units in one chain run one after another, and each is landed before the next begins. Units in
different chains run at the same time.

Two limits on running at the same time:

- **One worker per publisher.** Give each worker a different site to read. The rail makes
  processes on one machine take turns at a site, so two workers on one site only wait for each
  other, and the publisher sees one slow client either way. A unit that only looks at a
  source (a page and a file or two, as a second look at a stub does) may share a publisher
  with another such unit: there is little to wait for.
- **No more than you can review.** Every unit is read by you before it lands. Three to five
  at a time is a batch.

## 3. Scout before you brief

Settle what a worker should not have to decide, and give it as `FACTS`:

- the ID, the name and the level or kind, by the rules in `docs/conventions.md`;
- for a corpus: the owner, the name, the type, and how the text divides into documents;
- the addresses you already opened, each with what the probe said:

  ```bash
  python3 tools/probe.py --rules https://kingcounty.gov/en/court/superior-court
  ```

- anything the probe refused. A worker told at the start that a publisher is closed leaves a
  stub in minutes. One that finds out alone may try to get around it.
- for a PDF: the four counts the probe prints for the file.

  ```bash
  python3 tools/probe.py https://www.example.gov/rule.pdf
  ```

  Give out a puller for a PDF only when the pages read differently, the glyphs with no
  character and the words split differently are all zero, and no more than one line in fifty
  ends in a letter and a hyphen. Any other file is a second look that ends in a stub's note
  (`../add-corpus/references/pdf-sources.md`, "A file that cannot be pulled yet"), and that
  is a unit for the small tier.

Do not scout the unit to its end. Finding the provisions and reading them is the worker's job,
and the evidence file shows whether it was done.

## 4. Choose the tier for each unit

Three tiers: **small** is the cheapest model that follows a long procedure reliably, **mid** is
the everyday model, **strong** is the most capable one. The repository names no models. Name
one when you start the worker.

| Unit | Tier | Why |
|---|---|---|
| A stub corpus with its record | small | Scaffold, licence fields, coverage notes. No judgment about text. |
| A second look at a stub (`add-corpus`, "A stub that is looked at again") | small | The probe's counts decide whether a puller can read the source. You read the note line by line, and for a PDF you look at its pages yourself. |
| A jurisdiction record | small or mid | A few sourced statements. The check proves each quote. You judge whether the quote carries the statement. |
| A court record | mid | Every field is a statement of law, and the provisions have to be found |
| A place the library now holds, added to a court's `territory` (`add-court`, its last section) | small | One passage from the source that supports `territory`, and a note to shorten |
| A puller for one page with regular headings | mid | The rails catch what goes wrong. The headings and notes need care. |
| A puller for many pages, or a page that mixes current text with history | mid with a close review, or strong | What a paragraph is can depend on type and position |
| A puller for a PDF | mid with a close review, or strong | Where a paragraph begins is the puller's own reading of the file, and no check sees it. The reviewer compares paragraphs with the file (`review-unit`, section 5). |
| A refresh where the puller writes and only dates change | small | |
| A refresh where the puller refuses or the text changed | mid | Telling an amendment from parser drift is judgment |
| A rail, a tool, a schema, an adapter, a skill | not delegated | |

Start lower when in doubt, and read the result. A unit that comes back wrong costs one review.
Move a kind of unit up a tier when the same tier has failed it twice.

What the first two batches showed: a worker of either tier finishes a unit in two to four
minutes, and three run side by side without getting in each other's way. The small tier
writes a stub or a jurisdiction record that passes the check, and words its statements and
notes more loosely than the quotes allow, so read those line by line. The mid tier finds the
provisions for a court record and gets a puller's text right. What a unit costs is the
review, so brief well and keep each unit small.

What a batch of five second looks at stubs showed: the small tier opened the right pages and
reported the right counts in all five, in one and a half to six minutes each, side by side.
Its notes were written in the probe's labels and had to be written again, which is why
`add-corpus` now says how a stub's note is worded. And the two real findings came from the
review, from looking at rendered pages: a file that both libraries read alike and that still
calls section signs by wrong characters, and "underlining" that was the white borders of
table cells. No count showed either. A file's pages are looked at by the reviewer before
anything is said about what a puller can do with it.

What a batch of three second looks and one PDF puller showed:

- With the rules for a stub's note in `add-corpus`, the small tier wrote its notes in plain
  sentences, got every count right, and looked at the rendered pages itself: what it said a
  page shows held in each place the review looked. The notes were still written again, to
  one pattern and with what the publisher's page said about the edition, which one worker
  of three had quoted.
- The mid tier, given a puller for a PDF that the probe called readable, wrote the whole
  puller, and the verbatim check stopped the run on a word the two libraries split
  differently. The worker did what `add-corpus` says: it loosened nothing, deleted the
  puller, left the stub with a note and named the cause. The probe now prints that count,
  and section 3 says to read it first.
- That split word was no fact about the file. The coordinating machine had an older release
  of the second PDF library than `requirements.txt` asked for, and the older release split
  words that the current one reads whole. Notes, a fix and a step of the roadmap were
  written from it before the tests failed on a machine with the current release. The
  requirements now name one release of each library, and the reader runs with no other.
  Before a batch, run `pip install -r requirements.txt` on the machine the workers use. And
  when the same odd finding turns up in files from publishers that share nothing, look at
  the machine before the files.
- Two of the four reports named a fault in the tools under `INSTRUCTIONS`: a file that
  stopped the reader with an error of its own, and the probe and the check disagreeing
  about one file. Each became a fix with a test before the next batch.
- A rail that learns to see more can make older notes say too little. When a rail changes,
  run the probe again on every stub of that format and correct each note as a unit of its
  own.

What the same PDF puller showed once the machine had the named releases: the mid tier wrote
it in about four minutes, and its first report ended in `UNIT OK`. Every paragraph of the
document was the file's. The review derived the paragraphs a second way from the probe's
lines, found the same blocks with the same text, and looked at all thirteen pages. What the
review changed was the worker's own sentences: a `HANDLED` sentence that repeated the
probe's label for a face, a note that quoted a date put together again from parsed numbers,
a notice that was true of some rules and not of others, and two comments. So for a file the
probe calls readable, the mid tier is enough for the text of a PDF. The review still
compares every paragraph with the file, and it reads each sentence the unit says in its own
voice as closely as it reads the text.

## 5. Prepare a worktree and a work directory

From the branch the units will land on:

```bash
git worktree add .worktrees/us-wa-seattle -b work/us-wa-seattle HEAD
mkdir -p /somewhere/outside/the/repository/units/us-wa-seattle
```

- `.worktrees/` is ignored by git, and the tools and tests do not look inside it.
- The work directory is new and empty for each unit. The unit check fails a cache that holds
  pages from another day than the text it produced.
- A worktree made from `HEAD` holds every unit landed so far. Make it when the unit is ready
  to start, not earlier.

## 6. Write the brief

The brief is everything the worker knows. Use this form, with absolute paths:

```text
You are doing one unit of work on the lawlibrary repository. Do not ask questions. When
something is unclear, the contract says what to do.

UNIT      us/wa/seattle (a new jurisdiction)
SKILL     .claude/skills/add-jurisdiction/SKILL.md
WORKTREE  /abs/path/to/repository/.worktrees/us-wa-seattle
WORK      /abs/path/outside/units/us-wa-seattle
PREFIX    cd /abs/path/to/repository/.worktrees/us-wa-seattle && export LAWLIBRARY_HTTP_CACHE=/abs/path/outside/units/us-wa-seattle/cache &&

Read these first, in this order, in the worktree:
1. .claude/skills/delegate-work/references/worker-contract.md, all of it
2. the SKILL file, and each reference file it names when you reach the step that names it
3. docs/conventions.md, the sections the skill points to

FACTS (found on 2026-12-20; check each before you rely on it)
- ...

DECISIONS ALREADY MADE (do not reopen them)
- ...

LEAVE OUT
- ...

Start every shell command with the PREFIX line. Use only the tools that read, search and edit
files, the shell, and a web search where the contract allows one. Your last message is the
report the contract describes, with every heading.
```

Write facts as facts with their source ("the City Clerk's page links the code at ..."), and
leave out what you only believe. Name the fact a worker is to find, never the line of a tool
it is to copy: a worker told to record "the words after `verdict`" wrote the probe's advice
to pullers into a record. Under `DECISIONS ALREADY MADE` put what is settled and not
the worker's to change: the ID, the licence fields of a stub that is getting its text, a
heading form the neighbouring corpora use. Under `LEAVE OUT`, name the neighbouring units by ID, so the
worker does not wander into them: the place's courts, its corpora, its children.

A decision that touches a rail is given with the rail's own condition, or left to the skill.
One brief said to name a file's own title in `left_out`. The check refuses such an entry
when the document's title carries the words of that line, which it did. The worker left the
entry out and said so under `DECISIONS`, which was right, and the brief was wrong.

## 7. Start the workers

- Start the workers of one batch in one message, so that they run at the same time.
- Use the `library-worker` agent (`.claude/agents/library-worker.md`) where the session offers
  it. Otherwise start a general agent with the same brief. The brief alone is enough.
- The agent file gives a worker the tools that read, search and edit files, the shell and a
  web search, and nothing else. A session may offer a general agent far more: tools that
  message, schedule, publish or start other sessions. The brief's sentence on tools and rule
  10 of the contract are then the only limit, so never leave that sentence out. One worker
  without it started an empty session by mistake.
- Before the first batch of a session, ask one worker what it has. Start a `library-worker`
  on the small tier with a prompt that is no brief: it asks for the name of every tool the
  worker can call, and tells it to call none. The answer should be the tools the agent file
  names and the tool that hands the report back, and none that belongs to a connector. When
  the answer holds more, the agent file is not in force in that session, and the sentence in
  the brief is the only limit.
- Name the model tier when you start each worker.
- While a worker has a unit, leave the unit alone. Do your own work elsewhere: the next
  briefs, a review, a tool.

## 8. Review each result

Follow `review-unit` for every unit, including the ones that look fine. It ends in one of
four decisions:

| Decision | When | Do |
|---|---|---|
| Land | The check passes when you run it, and what it cannot judge holds up | Section 9 |
| Send back | The faults are few and each can be named in a line | Continue the same worker with the `FAIL` lines and one instruction per fault. It keeps its worktree. |
| Take over | The same fault came back, or the fix needs judgment the worker did not show | Finish the unit yourself in its worktree, then check it as if it were a worker's |
| Reduce to a stub | The source cannot be read, or the licence needs a person | Keep the record, drop the text and the puller, say why in `coverage_notes` |

## 9. Land one unit at a time

Land from a main checkout with nothing else uncommitted in it: the unit check counts every
uncommitted file as part of the unit.

In the worker's worktree, stage everything, so that new files are part of the difference:

```bash
git -C .worktrees/us-wa-seattle add -A
```

In the main checkout, on the branch the units land on, take the unit's own files and build
the generated ones here:

```bash
git -C .worktrees/us-wa-seattle diff --cached --binary HEAD -- library pullers | git apply --index
python3 tools/build_index.py
git add index README.md
```

`index/` and the README tables are never merged, only rebuilt, so two units made at the same
time cannot conflict there. If `git apply` refuses, two units changed the same record: read
both changes and put them together by hand.

Then prove what is about to be committed, with the worker's cache and evidence:

```bash
python3 tools/check_unit.py --evidence /somewhere/outside/the/repository/units/us-wa-seattle/evidence.yaml
```

Run it with `LAWLIBRARY_HTTP_CACHE` set to that unit's `cache` directory. It must end in
`UNIT OK`. The one other ending a unit may land with is `UNIT NOT PROVEN` whose only `SKIP`
is a PDF the check could not read: compare each quote with the file yourself first, and say
in the commit message that you did. Commit the unit alone, with a message that says what was
added and where the text came from. Then remove the worktree and its branch:

```bash
git worktree remove --force .worktrees/us-wa-seattle
git branch -D work/us-wa-seattle
```

## 10. Finish the batch

After the last unit of the pull request, see what the batch left behind:

```bash
python3 tools/coverage_report.py
```

Read "Territory notes that name a place the library holds". Each line is a court whose record
still says that a place landed in this batch is missing. A worker that adds a place does not
touch the courts, so these units are yours to hand out, and the batch is not finished while
the list has a line. One batch landed a county, and the two courts that serve it said for
three more batches that the library did not hold it.

Then:

```bash
python3 tools/plugin_version.py --bump
python3 tools/validate.py
python3 tools/build_index.py --check
python3 -m pytest -q
```

Commit the version bump, push, and say in the pull request what landed, what was left as a
stub and why, and what a person has to decide. Collect the `FOR A PERSON` lines of every
report there. They are the part of the work that is not finished.

## 11. Make the next batch easier

Read the `INSTRUCTIONS` heading of every report.

- A step that a worker misread is a step to rewrite. Change the skill and bump its `version:`.
- A fault you found by eye that a tool could find is a check to add to `tools/check_unit.py`,
  with a test.
- A fault that came from the brief goes into section 3 or section 6 of this skill.

Never fix a worker's mistake only in the unit. The next worker will make it again.
