# claude-legal to lawlibrary migration map

Paths on the left are relative to the claude-legal repo root. Verbatim corpora only: the
hand-written guide files in each `<state>-law-references/references/` (`citation-format.md`,
`civil-rules.md`, `evidence-rules.md`, `family-rules.md`, `fees-and-costs.md`, `key-cases.md`,
`legal-data-apis.md`, `local-rules.md`, `online-sources.md`) are drafting guidance, not law text,
and stay in claude-legal.

Suggested order: federal first (every state depends on it), then Washington (the jurisdiction
already in the tree), then other states as their jurisdictions are added.

## Federal (`us`)

| claude-legal source | claude-legal puller | lawlibrary corpus (under `library/us/corpora/`) |
|---|---|---|
| `plugins/claude-legal-federal-laws/references/federal-debt-laws/` FDCPA, FCRA, TILA, ECOA, EFTA, Garnishment | `scripts/pull_federal_debt_laws.py` | one corpus per act: `fdcpa`, `fcra`, `tila`, `ecoa`, `efta`, `ccpa-garnishment` (type `statute`) |
| same dir: RESPA, SCRA, FHA | same | `respa`, `scra`, `fair-housing-act` |
| same dir: Reg B, DD, E, F, M, N, P, V, X, Z | same | `cfr-12-reg-b`, `cfr-12-reg-f`, ... (type `regulation`) |
| same dir: TSR | same | `cfr-16-tsr` |
| `plugins/claude-legal-federal-laws/references/federal-bankruptcy/` | `scripts/pull_federal_debt_laws.py` | `usc-title-11` (one document per chapter) |
| `plugins/claude-legal-federal-laws/references/ada-laws/` | `scripts/pull_ada.py` | `ada` (statute), `cfr-29-part-1630`, `cfr-28-part-35`, `cfr-28-part-36` |
| `plugins/claude-legal-federal-laws/references/ucc-model/` | `scripts/pull_ucc.py` | Model text, not enacted law. Check the license first (`../../add-corpus/references/license-checklist.md`): the ALI/ULC text and official comments are likely `restricted-pointer-only`. Enacted UCC belongs under each state. |
| `plugins/claude-legal-immigration-laws/references/immigration-statutes/` | `scripts/pull_ina.py` | `ina` (8 U.S.C. ch. 12) |
| `plugins/claude-legal-immigration-laws/references/immigration-regulations/` | `scripts/pull_immigration_cfr.py` | `cfr-8`, `cfr-22-visas-passports` |
| `plugins/claude-legal-immigration-laws/references/foreign-affairs-manual/` | `scripts/pull_fam.py` | `foreign-affairs-manual` (type `guidance`) |
| `plugins/claude-legal-immigration-laws/references/court-rules/` (EOIR stubs) | `scripts/pull_eoir_manuals.py` | `eoir-practice-manuals` (`status: stub`) |

## Washington (`us/wa`, `us/wa/king`)

| claude-legal source | claude-legal puller | lawlibrary corpus |
|---|---|---|
| `plugins/wa-court-docs/skills/wa-law-references/references/wa-rcw-debt/` | `scripts/pull_wa_rcw.py` | `library/us/wa/corpora/rcw/` (`partial`; one document per chapter, `chapter-19.16.md`) |
| `plugins/wa-court-docs/skills/wa-law-references/references/court-rules/` statewide sets (GR, CR, ER, RAP, CRLJ, ...) | `scripts/pull_court_rules.py` (manifest `_manifest.json`) | `library/us/wa/corpora/court-rules/` (one document per rule set) |
| same dir, King County local rule sets (if present) | same | `library/us/wa/king/corpora/local-court-rules/` |

## Other states

Create the state jurisdiction first (`add-jurisdiction`), then:

| State | claude-legal corpora (under `plugins/<st>-court-docs/skills/<st>-law-references/references/`) | Pullers | lawlibrary corpora |
|---|---|---|---|
| Oregon `us/or` | `court-rules/`, `or-ors-debt/` | `pull_oregon_rules.py`, `pull_oregon_ors.py` | `court-rules`, `ors` |
| California `us/ca` | `court-rules/`, `ca-statutes-debt/` (19 files hand-curated: skip them) | `pull_ca_court_rules.py`, `pull_ca_statutes.py` | `court-rules`, `ca-codes` |
| Colorado `us/co` | `court-rules/` (CJDs verbatim; C.R.C.P. stubs), `co-statutes-debt/` | `pull_co_court_rules.py`, `pull_co_statutes.py` | `chief-justice-directives`, `court-rules` (stub), `crs` |
| Indiana `us/in` | `court-rules/`, `in-statutes-debt/` | `pull_indiana_rules.py`, `pull_indiana_statutes.py` (API key) | `court-rules`, `indiana-code` |
| New York `us/ny` | `court-rules/`, `ny-statutes-debt/` | `pull_ny_court_rules.py`, `pull_ny_statutes.py` (API key; Cloudflare) | `nycrr-22`, `consolidated-laws` |
| Ohio `us/oh` | `court-rules/`, `local-rules/`, `oh-statutes-debt/` | `pull_ohio_court_rules.py`, `pull_ohio_statutes.py` | `court-rules`, `orc` |
| Tennessee `us/tn` | `court-rules/`, `tn-statutes-debt/` | `pull_tn_court_rules.py`, `pull_tn_statutes.py` (Justia, often blocked: stub) | `court-rules`, `tca` |
| Michigan `us/mi` | `court-rules/`, `mi-statutes-debt/` | `pull_michigan_rules.py`, `pull_michigan_statutes.py` | `court-rules`, `mcl` |
| Arizona `us/az` | `court-rules/`, `az-statutes-debt/` | `pull_arizona_rules.py`, `pull_arizona_statutes.py` | `court-rules`, `ars` |
| Idaho `us/id` | `court-rules/`, `id-statutes-debt/` | `pull_idaho_rules.py`, `pull_idaho_statutes.py` | `court-rules`, `idaho-code` |
| Texas `us/tx` | `court-rules/`, `tx-statutes-debt/` | `pull_texas_rules.py`, `pull_texas_statutes.py` | `court-rules`, `texas-statutes` |
| Georgia `us/ga` | `court-rules/`, `ga-statutes-debt/` | `pull_georgia_rules.py`, `pull_georgia_statutes.py` | `court-rules`, `ocga` (official text is paywalled; check the license before committing mirrored text) |

Some claude-legal pullers fetch from third-party mirrors (courtrules.net, Justia, FindLaw)
because the official sites are bot-gated. Prefer the official source when it can be fetched
politely; when only a mirror works, check that mirror's terms against the license checklist
before committing text, and record the mirror in `source_urls` and `coverage_notes`.
