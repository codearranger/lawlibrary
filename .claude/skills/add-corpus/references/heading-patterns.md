# Heading patterns

Headings are added by the puller for navigation; the text under them is verbatim. The `###`
heading must identify the unit without any surrounding context, so `grep '^### Article I, Section 7'`
lands on exactly one place. Use the citation form lawyers use for that body of law.

| Document type | `##` (top division) | `###` (citable unit) | Example in repo |
|---|---|---|---|
| U.S. Constitution | `## Article I`, `## Amendment XIV` | `### Article I, Section 8`, `### Amendment XIV, Section 1` | `library/us/corpora/us-constitution/` |
| State constitution | `## Article I. DECLARATION OF RIGHTS` | `### Article I, Section 7. INVASION OF PRIVATE AFFAIRS OR HOME PROHIBITED` | `library/us/wa/corpora/wa-constitution/` |
| Charter (numbered sections) | `## Article 2 - THE LEGISLATIVE BRANCH` | `### Section 230.40. Referendum` | `library/us/wa/king/corpora/king-county-charter/` |
| Treaty | `## Chapter VII: ...` (or `## Part III`) | `### Article 51` | `library/int/corpora/un-charter/` |
| U.S. Code | `## Chapter 41, Subchapter V` | `### 15 U.S.C. § 1692g. Validation of debts` | |
| CFR | `## Part 1006` | `### 12 CFR § 1006.34. Notice for validation of debts` | |
| State code (RCW, ORS) | `## RCW Chapter 19.16` | `### RCW 19.16.250. Prohibited practices` | |
| Court rules | `## Superior Court Civil Rules (CR)` | `### CR 56. Summary Judgment` | |
| Local court rules | `## King County Local Civil Rules` | `### KCLCR 4. Case Schedule` | |
| Municipal code | `## Title 22` | `### SMC 22.206.160. Duties of owners` | |
| Civil-law code | `## Book I, Title II` | `### Art. 1240 Code civil` / `### § 823 BGB` | |

Rules:

- Keep the source's numbering exactly (Roman vs Arabic, decimal points, letters).
- Normalize punctuation in headings only for grep-ability ("Article. I." to "Article I").
- Use the authentic language for non-English sources; if a translation is added, it is a
  separate document (`<stem>.<lang>.md`) with the same headings.
- Non-unit text that the source sets as a heading (preamble sub-headings, "PROCEDURE"
  sub-groupings inside a chapter) becomes **bold** text, not a heading, so heading counts stay
  equal to unit counts.
- Record the number of `###` units in frontmatter `sections`.
