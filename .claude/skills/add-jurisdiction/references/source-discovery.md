# Finding and verifying official sources

## Order of preference

1. The **enacting body's own publication**: legislature's code site, official gazette, the
   court that issues the rules, the council clerk.
2. A **government publisher** acting for it (GovInfo, a national legal information institute run
   by the state, a state law revision office).
3. A **reputable mirror** only when the official site blocks automated access, and only if its
   text matches the official one on a spot check. Record why in `notes`.
4. Never commercial databases behind a login, and never a codifier whose terms forbid
   redistribution (record those as `restricted-pointer-only`).

## Where to look

| Need | Start here |
|---|---|
| Which sources exist for a country | Legal Data Hunter MCP: `discover_countries`, then `discover_sources` for the country code (lists courts, codes, gazettes with URLs and date ranges) |
| National legislation | The country's official legislation site (e.g. legislation.gov.uk, laws-lois.justice.gc.ca, gesetze-im-internet.de, legifrance.gouv.fr), usually linked from the parliament or ministry of justice |
| Official gazette | Ministry of justice or the government printer |
| Treaties | UN Treaty Collection (treaties.un.org), the depositary's site, HCCH for Hague conventions |
| EU law | EUR-Lex (eur-lex.europa.eu) |
| U.S. federal | uscode.house.gov, ecfr.gov, federalregister.gov, govinfo.gov, uscourts.gov |
| U.S. state | The legislature's site for constitution and code; the courts' site for rules and opinions |
| U.S. county / city | Clerk of the council; the code may be hosted by a codifier |
| ISO 3166 codes | ISO Online Browsing Platform (iso.org/obp) or the Wikipedia ISO 3166-2 page for the country, cross-checked |
| OCD-IDs | github.com/opencivicdata/ocd-division-ids (country CSV files) |
| U.S. FIPS | census.gov FIPS / ANSI code files |

Use web search or FireCrawl to find candidate URLs, then verify each one directly.

## Verifying a URL

1. Fetch it with the lawlibrary User-Agent and record the final URL after redirects.
2. Confirm the page is what you claim (title, publisher, the right jurisdiction) by reading it.
3. Prefer stable landing pages over deep links with session parameters or GUIDs that look
   temporary.
4. If it returns 403/429 to scripts but works in a browser, note "blocks automated access" and
   plan a stub corpus rather than a puller.
5. Never record a URL you have not fetched or confirmed this session.
