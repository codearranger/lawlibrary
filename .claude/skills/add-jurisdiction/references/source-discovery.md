# Finding and checking official sources

Use this with `add-jurisdiction` and `add-court`. Every URL in a record is one a reader may be
sent to when the library does not hold the text, so each must be the publisher's own page and
must have been opened today.

## Whose page counts as official

In order of preference:

1. **The body that made the law, publishing it itself**: the legislature's code site, the
   official gazette, the court that issued the rules, the clerk of the council.
2. **A government publisher acting for it**: a government printing office, a law revision
   office, a state-run legal information service.
3. **A republisher the lawmaker names as its official publisher.** Many cities publish their
   code only through a commercial codifier. Record the page, and read the licence checklist
   before planning to pull from it: the text is often pointer-only.

Not official, and not to be recorded as an official source: a commercial database, a free
mirror, an encyclopedia, a law firm's summary. A mirror may be the only page a puller can
read; that is a question for `add-corpus`, and the record still points to the official page.

## Where to start looking

| Need | Start from |
|---|---|
| A country's legislation | The parliament's or justice ministry's site, which links the official legislation database and the gazette |
| Treaties | The depositary's site, and the UN Treaty Collection for status and parties |
| A supranational body | Its official journal or legislation portal |
| A state or province | The legislature's site for the constitution and statutes; the courts' site for rules and opinions |
| A county or city | The clerk of the council. The code page usually says who publishes it. |
| A court | The court's own site: its rules, orders, forms, fees, e-filing and calendar pages |
| ISO 3166 codes | The ISO Online Browsing Platform. Check a second listing if you take a code from anywhere else. |
| Open Civic Data IDs | The `ocd-division-ids` repository's country files |
| U.S. FIPS codes | The Census Bureau's code files |

A web search, or a directory of legal sources if you have one, gives candidates. Candidates
are not sources until they pass the checks below.

## Checking a URL

1. **Open it.** Fetch the page and read enough to confirm three things: who publishes it, which
   jurisdiction or court it covers, and what kind of law it holds.
2. **Note where it ends up.** If it redirects, record the address you arrive at.
3. **Prefer a stable address**: a landing page or a documented permanent link, not a URL
   carrying a session token, a search query or an internal document number that may change.
4. **Use https.** The schemas accept http for a publisher that offers nothing else, but note
   sources and court authority sources must be https.
5. **Do not record a URL you did not open today.** A URL from memory is a guess.

For a quick look at a page, send a generic client name and nothing that identifies you or this
project:

```bash
curl -sSL -A "Mozilla/5.0 (compatible; reference-check)" -o /dev/null \
    -w "%{http_code} %{url_effective}\n" "https://example.gov/code"
```

## When a site refuses

- A 403, a 429, a challenge page or a login wall means the site does not want automated
  readers on that path. Do not work around it with another client name, a proxy or a headless
  browser.
- Record the URL in `official_sources` all the same, with `notes` saying it refuses automated
  access. A person can still follow it.
- Plan the corpus as a stub (`add-corpus`, with `--no-puller`), and say in its
  `coverage_notes` what was tried and on what date.

## Sources for notes and for a court's authority

A `notes` entry or an `authority` entry needs the text of the law itself:

- If the library holds it, cite the library reference down to the heading
  (`us/wa/corpora/constitution/constitution#article-iv-section-5`). Check that it resolves:

  ```bash
  python3 tools/lookup.py us/wa/corpora/constitution/constitution#article-iv-section-5
  ```

- Otherwise cite the https URL of the provision on the official site, as close to the
  provision as the site allows (the section's own page, not the code's front page).
- A page that describes the law (an "about the court" page, a guide for the public) can go in
  `official_sources`. It does not support a statement of law.
