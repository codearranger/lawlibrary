# What to record at each level

Use this list when filling `jurisdiction.yaml`. The "first corpus" column says which document
to add first with `add-corpus`.

## International root (`int`)

Exists already. New international instruments go in as corpora under `int`, not as new
jurisdictions. Exception: a body with its own law-making organs (EU, Council of Europe, African
Union, ASEAN, OAS) becomes a supranational child.

## Supranational body (`int/<acronym>`)

| Field | Guidance |
|---|---|
| `level` | `supranational` |
| `legal_system` | `international-law`, even for the EU; explain direct effect and primacy in `hierarchy_notes` |
| `languages` | All official/authentic languages of its instruments |
| `hierarchy_notes` | Whether its acts bind member states directly (EU regulations: direct effect and primacy; directives: need transposition; Council of Europe conventions: bind states that ratify, enforced by its court) |
| `official_sources` | Official journal or gazette (EUR-Lex), treaty office, its court |
| First corpus | Founding treaty (TEU + TFEU; Statute of the Council of Europe + ECHR) |

## Country (`<iso2>`)

| Field | Guidance |
|---|---|
| `level` | `country`, `parent: int` |
| `iso_code` | ISO 3166-1 alpha-2 uppercase |
| `ocd_id` | `ocd-division/country:<iso2>` |
| `legal_system` | `common-law` (UK, US, Canada except Quebec, Australia, India), `civil-law` (most of Europe, Latin America, East Asia), `mixed` (Quebec within Canada at province level, Scotland, South Africa, Philippines, Louisiana at state level), `religious` or `customary` where that is the primary source |
| `languages` | Languages in which law is officially published; note which is authentic if translations exist |
| `hierarchy_notes` | Constitution's supremacy clause, federal vs unitary structure, monist or dualist treatment of treaties, whether courts can strike down statutes |
| `official_sources` | Constitution text, legislation database, official gazette, regulations, highest courts |
| First corpus | National constitution (or Basic Law / constitutional statutes where uncodified, e.g. UK: note the absence and start with a key statute) |

## First-level subdivision (state, province, territory, region)

| Field | Guidance |
|---|---|
| `level` | `state`, `province`, `territory`, or `region` (as the country names them) |
| `iso_code` | ISO 3166-2 (`US-OR`, `CA-ON`, `DE-BY`) |
| `ocd_id` | `ocd-division/country:us/state:or`, `ocd-division/country:ca/province:on` |
| `fips_code` | U.S. state FIPS (2 digits, quoted) |
| `hierarchy_notes` | Subordination to national law (cite the national supremacy clause and the state's own acknowledgment), what local governments may do (home rule, Dillon's rule) |
| `official_sources` | State constitution, statutes, administrative code, register, court rules, appellate opinions |
| First corpus | State constitution |

U.S. state checklist: constitution, code (RCW, ORS, ...), administrative code, register, court
rules page, supreme court and court of appeals opinions. claude-legal covers WA, OR, CA, CO, IN,
NY, OH, TN, MI, AZ, ID, TX, GA: record its corpora in `external_corpora`.

## County, district, borough

| Field | Guidance |
|---|---|
| `level` | `county` (use `region` for non-U.S. second-level units if "county" is wrong) |
| `ocd_id` | `ocd-division/country:us/state:wa/county:king` |
| `fips_code` | 5-digit county FIPS, quoted |
| `summary` | Charter or general-law county; who legislates (council, commissioners) |
| `hierarchy_notes` | Charter authority (state constitution article), limits (no conflict with general law), where county ordinances apply (unincorporated areas vs countywide functions), local court rules sitting under state rules |
| `official_sources` | Charter, county code, legislation search, local court rules |
| First corpus | Charter (home-rule counties) or county code |

## Municipality (city, town, village)

| Field | Guidance |
|---|---|
| `level` | `municipality` |
| `ocd_id` | `ocd-division/country:us/state:wa/place:seattle` |
| `hierarchy_notes` | Charter vs code city, limits under state law, relation to the county |
| `official_sources` | City charter, municipal code (often hosted by a codifier such as Municode, American Legal Publishing, or Code Publishing: check the license, many are `restricted-pointer-only`), council legislation, municipal court |
| First corpus | City charter |

## Tribal nation

`level: tribal`, placed under the country that recognizes it (`us/<slug>`). `hierarchy_notes`
must describe tribal sovereignty and the federal/state relationship accurately (for the U.S.:
inherent sovereignty, federal plenary power, Public Law 280 where it applies). Use the nation's
own published constitution and code as sources; record the license as stated by the nation and
default to `restricted-pointer-only` when it is not stated.

## Special district

`level: special-district`, under the jurisdiction that created it (port, transit, school,
utility district). Usually only resolutions and a few statutes; add only when a user needs it.
