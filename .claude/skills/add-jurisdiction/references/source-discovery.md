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

A web search, or a directory of legal sources if you have one, gives candidates. Search for
the place and the kind of law only. Candidates are not sources until they pass the checks
below, and a page of search results is never read in place of the publisher's page.

The surest way to a publisher's page is a link on a page you have already checked: the
parent's site, the clerk's page, the court's home page.

```bash
python3 tools/probe.py --links 'code|charter|rules' https://kingcounty.gov/en/court/superior-court
```

## Checking a URL

Open it with the probe, which reads a page the way a puller will and keeps the publisher's
rules. No other tool reads a publisher's page. When a page's text is built by a script, the
probe reads it as a browser builds it with `--via firecrawl`, behind the same rules: see
`docs/conventions.md`, section 9, "Pages a browser builds".

```bash
python3 tools/probe.py https://kingcounty.gov/en/court/superior-court
python3 tools/probe.py --headings https://kingcounty.gov/en/court/superior-court
python3 tools/probe.py --text 'Superior Court' --context 300 https://kingcounty.gov/en/court/superior-court
```

1. **Read the verdict.** `OPEN` means the page was read. `REFUSED` means it was not: see "When
   a site refuses" below.
   A `WARNING` that the page holds only a few characters of text means the site may have
   answered with a rejection or an error page: read the `text` line, and treat a rejection as
   a refusal.
2. **Read enough to confirm three things**: who publishes it, which jurisdiction or court it
   covers, and what kind of law it holds. The title, the headings and a search with `--text`
   show them.
3. **Note where it ends up.** The probe stops at a redirect and prints where it points. Open
   that address, and record the one that answers.
4. **Prefer a stable address**: a landing page or a documented permanent link, not a URL
   carrying a session token, a search query or an internal document number that may change.
5. **Use https.** The schemas accept http for a publisher that offers nothing else, but note
   sources and court authority sources must be https.
6. **Do not record a URL you did not open today.** A URL from memory is a guess. The unit
   check opens every address a record newly gives, and fails one that does not answer.

## When a site refuses

The probe says `REFUSED` when robots.txt disallows the page, when a `Content-Signal` line
reserves a use of the site's pages other than training, when the page is closed to AI readers, when the site
answers 401, 403 or 429, or when it redirects this client to an error page.

- Do not work around it: no other tool, no other client name, no proxy, no headless browser
  (FireCrawl included: `--via firecrawl` refuses what the probe refuses, and more),
  no copy from a search result or a mirror.
- The address can still be recorded in `official_sources`, so that a person can follow it, but
  only when an official page that the probe does read links to it. Find that page (the
  clerk's page that says where the code is published, the court's page that links its rules):

  ```bash
  python3 tools/probe.py --links 'code' https://kingcounty.gov/en/court/superior-court
  ```

  Then put the link in the evidence file, and say in the source's `notes` that the page
  refuses automated readers, what the probe printed, and today's date:

  ```yaml
  - source: <the address the probe will not read>
    linked_from: <the official page that links to it>
  ```

- An address that no readable official page links to is left out, and named in your report.
- A statement of law can never cite a page the probe will not read. Find the provision on a
  page it does read, or leave the statement out.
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
