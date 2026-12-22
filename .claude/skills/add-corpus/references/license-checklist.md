# Licence checklist

Work through this before fetching a whole text. The question is narrow: **may the library hold
this text and pass it on?** The answer goes in the corpus's `license` block:

| Field | Content |
|---|---|
| `status` | `public-domain`, `government-open`, `permitted-with-attribution`, `restricted-pointer-only` or `unknown` |
| `basis` | Why: `us-federal-work`, `edict-of-government`, `open-license`, `publisher-permission`, `expired`, `none` or `unknown` |
| `terms_url` | The publisher's terms or licence page, when it has one |
| `needs_review` | `true` when a person should confirm the position |
| `notes` | One or two sentences: who publishes the copy, what its terms say, why the status fits |

This is a record of what you found, not legal advice to the project. When in doubt, say so
with `needs_review`. A person decides.

## 1. Two things can be restricted

- **The text itself.** Enacted law, court rules and treaties are usually free to reproduce,
  but the rule differs by country.
- **This copy of it.** A site's terms of use can restrict copying of its pages even when the
  text is law, and a publisher's additions (annotations, summaries, indexes, a private
  codifier's arrangement) can be protected even where the law is not.

Look at both, and record both in `notes`.

## 2. Who wrote each part of what you would copy

| Written by | Usually | Record |
|---|---|---|
| A legislature, council, agency or court, as law | Free | Go on to step 3 |
| The government publisher, about the law (history notes, cross-references) | Free where the government wrote it | Go on to step 3. Keep it under notes headings. |
| A commercial publisher (annotations, headnotes, summaries) | Protected | Leave it out of the pull and say so in `coverage_notes`. If it cannot be separated from the law text, the corpus is pointer-only. |
| A private body whose text a government adopted (a model code, a uniform act, a technical standard) | Protected | `restricted-pointer-only` |

## 3. Read the publisher's terms

Find the site's terms of use, copyright or licence page and read it. Put its address in
`terms_url` and quote its operative words in `notes`. A site with no terms page has no
`terms_url`; say "no terms page found" in `notes`.

## 4. Read what robots.txt reserves

The probe prints the publisher's rules for automated readers before anything else:

```bash
python3 tools/probe.py --rules https://www.un.org/en/about-us/un-charter/full-text
```

When its verdict is `OPEN`, go on to step 5. If the probe printed `ai-train=no`, the page may
still be read, because the library trains no model: quote the signal in the licence `notes`.

When it is `REFUSED` by robots.txt (the path is disallowed, a `Content-Signal` line says no to
a use other than training, or the page is closed to named AI readers), the publisher has reserved something that
the terms page may not mention. Do not weigh that reservation against the status of the text,
and do not look for a way around it. Record it and stop:

- the corpus is a stub with no puller (`--no-puller`) and no text;
- `status: unknown`, `basis: unknown`, `needs_review: true`;
- `notes` quotes the line or lines of robots.txt that reserve the page, as the probe printed
  them, with today's date, and says that no text was fetched;
- `coverage_notes` says what the corpus would hold and that a person decides whether the text
  may be held, and how.

The same holds for a corpus that already has text when a refresh meets a new reservation:
keep the snapshot, set `needs_review: true`, quote the reservation in `notes`, and report it.
A person decides whether the text stays.

## 5. Choose the status and the basis

| Status | When | Basis |
|---|---|---|
| `public-domain` | No copyright exists in the text | `us-federal-work` (a work of the United States Government) or `expired` |
| `government-open` | Law text a government body publishes for the public, where law text is free to reproduce or the government releases it | `edict-of-government`, or `open-license` when the government names a licence |
| `permitted-with-attribution` | A licence or terms page allows redistribution on conditions | `open-license` or `publisher-permission` |
| `restricted-pointer-only` | The terms forbid redistribution, or the text is a private body's | `none` |
| `unknown` | You cannot tell | `unknown`, with `needs_review: true` |

The validator holds the record to this:

- A status that lets the library hold text needs a basis that says why. `none` and `unknown`
  are refused there.
- A `restricted-pointer-only` corpus is always a stub and never holds a document.
- Text under status `unknown` is an error unless `needs_review` is `true`.

For `permitted-with-attribution`, write the attribution the terms require into the document's
notice (the extra lines of `verbatim_notice()`) and into `license.notes`.

## 6. When to set `needs_review`

- The publisher's robots.txt reserves the page (step 4).
- The text is law but this copy's terms restrict redistribution.
- You could not find, in an official source, the rule of that country on copying official
  texts.
- The publisher mixes its own material with the law and you are not sure you separated them.
- Anything else you had to guess.

Never clear `needs_review` yourself, and never leave it out to make a result look finished.
Report it: to the user, or under `FOR A PERSON` in a worker's report.

## 7. Hold the text, or leave a stub?

- **Hold it, flagged**, only when the text itself is plainly law and the doubt is about this
  copy. That is the position of the UN Charter in the library today: a treaty text taken from
  a site whose terms restrict redistribution, recorded as `unknown` with `needs_review`.
- **Leave a stub** when the doubt is about the text itself: a model code, a standard, a
  private compilation, a translation someone else made. And always when the publisher's
  robots.txt reserves the page (step 4): nothing is fetched, so there is nothing to hold.
- **Better than either**: find another official publisher of the same text whose terms allow
  it (the depositary's certified copy of a treaty, a government printing), and pull from
  there.

## Common situations

These are starting points for your own check, not authority.

| Source | Usual result |
|---|---|
| U.S. federal statutes, regulations, federal court rules and orders, from a federal site | `public-domain`, `us-federal-work` |
| U.S. state or local law text from the government's own site | `government-open`, `edict-of-government` |
| A state or city code hosted by a commercial codifier | Run the probe first: several codifiers reserve their pages in robots.txt (step 4). Then read the terms. Often pointer-only, unless the government also publishes the text itself. |
| Model and uniform acts, restatements, codes and standards adopted by reference | `restricted-pointer-only`, `none` |
| A treaty | Free as text in most places. Take it from the depositary or a government printing, and check that page's terms. |
| Another country's legislation | Find the provision of its copyright law on official texts, or the government's own licence, and cite it in `notes`. If you cannot, `unknown` with `needs_review`, and prefer a stub. |
| A tribal nation's constitution or code | As the nation states. Where it states nothing, `restricted-pointer-only`. |
| A translation | A separate work from the original. Hold it only when its own licence allows, and never as a substitute for the authentic text. |

## What the records in the library say

Read these for the level of detail expected in `notes`:

```bash
python3 tools/lookup.py int/corpora/un-charter
python3 tools/lookup.py us/corpora/constitution
python3 tools/lookup.py us/wa/corpora/constitution
```
