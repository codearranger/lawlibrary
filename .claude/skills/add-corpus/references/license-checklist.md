# Choosing `license.status`

Work through these in order and record the reason in `license.notes`.

1. **Is it enacted or official law text** (constitution, statute, regulation, court rule,
   ordinance, treaty, judicial opinion)? In the U.S., edicts of government are not
   copyrightable (*Georgia v. Public.Resource.Org*, 590 U.S. 255 (2020)), and U.S. federal works
   are public domain (17 U.S.C. § 105).
   - U.S. federal text: `public-domain`.
   - U.S. state or local official text from the government's own site: `government-open`.
   - Pre-1929 text anywhere: `public-domain`.
2. **Does the publisher state a license?** Check the site's terms, copyright, or reuse page.
   - Open government licences (UK OGL, Canada Open Government Licence, EU reuse decision
     2011/833/EU for EUR-Lex): `permitted-with-attribution`, name the licence in `notes`.
   - UN and other intergovernmental bodies: usually reproduction permitted with attribution:
     `permitted-with-attribution`.
   - Crown copyright or similar with explicit reuse permission: `permitted-with-attribution`.
3. **Is the text hosted by a private codifier or publisher** (Municode, American Legal
   Publishing, Code Publishing, LexisNexis, Westlaw, private annotations)?
   - Unannotated law text is still not copyrightable in the U.S., but the site's terms of use
     may forbid scraping. If the terms forbid it: `restricted-pointer-only`. If there is an
     official alternative, use that instead.
   - Annotations, headnotes, summaries, and editorial headings are the publisher's work: never
     copy them.
4. **Model acts and private standards** (UCC official comments, ALI Restatements, model codes,
   building codes incorporated by reference): `restricted-pointer-only` unless the publisher
   permits reuse. The enacted version on the government's own site is fine.
5. **Can't tell**: `unknown`, keep it a stub, and ask the user before committing text.

`restricted-pointer-only` corpora keep metadata, `source_urls`, and `coverage_notes` only.
Never commit their text, even partially.
