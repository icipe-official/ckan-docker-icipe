# Scope: icipe Data Portal

Coarse list of what to build. `/scope` owns this file; `/architect` and `/develop` update a feature's own entry.

## At a glance

| Feature | Status | Spec |
|---|---|---|
| icipe wording across the portal | done | [0002](../specs/0002-portal-wording-icipe-terms/index.md) |
| Challenge before file downloads | done | [0004](../specs/0004-challenge-file-downloads/index.md) |
| icipe terms in the visitor's language | paused | [0003](../specs/0003-icipe-terms-translated/index.md) |
| Schema text in the visitor's language | planned |  |
| Platform form placeholder | planned |  |
| Test DB guard for every test file | planned |  |
| Invite email against real mail | planned |  |

## icipe wording across the portal · done

Remove every user facing "CKAN" and show Projects, Themes and Platforms instead of datasets, organizations and groups, in every offered language.

Done when: public pages, forms, facets, flash messages and the invite email show only icipe terms, and the leak guard test passes.

Spec: [0002](../specs/0002-portal-wording-icipe-terms/index.md) · from spec 0002 · code in `ckan/src/ckanext-icipecustomization/`

- [x] Design it (spec)
- [x] Build it: /develop icipe wording across the portal
  - [x] Catalog mechanism proven on one string, all locales, plural rules intact (AC-2, AC-5, AC-10)
  - [x] Template overrides: sidebars, card counts, search count lines, invite email (AC-1, AC-2, AC-3, AC-6, AC-8)
  - [x] Full catalog and scheming labels, `--candidates` empty (AC-4, AC-5, AC-7, AC-12)
  - [x] Leak guard test, then ship and sweep production (AC-9, AC-10, AC-11): test passes (29/29); production sweep PASS
- [x] Verify it: /check verify icipe wording across the portal (PASS 2026-12-15; invite form send not driven, dev SMTP is a placeholder)
- [x] Review it: /check review icipe wording across the portal (approve with nits, [docs/reviews/2026-12-15-master.md](../reviews/2026-12-15-master.md))
- [x] Test it: /test icipe wording across the portal

## Challenge before file downloads · done

Ask visitors to pass a quick bot challenge (reCAPTCHA or similar) before they download a file stored on the portal, so bots and scrapers stop pulling large files. Real people pass quickly. Adapted from an existing implementation in another project, which you share at design time. Only uploaded files (the `/download/` route) are covered. External links and the API (including resource URLs returned by `package_show` and `resource_show`) are not protected; the spec should say so plainly so nobody assumes otherwise. Related: spec 0001 already runs Anubis in front of filtered searches.

Done when: a client that cannot pass the challenge never receives an uploaded file, a real browser gets the file after passing it, external links and the API behave as before, and the spec records that adding datastore or datatablesview to `CKAN__PLUGINS` needs a new decision first on gating `datastore_search`, dump and export.

Spec: [0004](../specs/0004-challenge-file-downloads/index.md) · code in `ckan/src/ckanext-icipecustomization/`

- [x] Design it (spec)
- [x] Build it: /develop challenge before file downloads
  - [x] Config, startup guards and a thin 403 gate for anonymous upload downloads (AC-1, AC-6, AC-7, AC-8, AC-10, AC-11, AC-15, AC-16)
  - [x] ALTCHA puzzle, passes in Redis and the challenge page (AC-2, AC-3, AC-4, AC-5, AC-12, AC-13, AC-17); a phone solves in about 2 s at difficulty 5000, recorded in the spec
  - [x] Previews solve in the background (AC-9); built as view pages that solve themselves, as the spec describes since e4a28cd
  - [x] Local check behind nginx, host proxy check, deploy and production sweep (AC-14): deployed 1c65d76 on 2026-12-16, host proxy needed no change, production sweep PASS
- [x] Verify it: /check verify challenge before file downloads
- [x] Review it: /check review challenge before file downloads (changes requested, [docs/reviews/2026-12-16-master-download-gate.md](../reviews/2026-12-16-master-download-gate.md); all findings fixed in 1c65d76 and confirmed by verify, except the secret line for `docs/local-development.md`, which /sync adds)
- [x] Test it: /test challenge before file downloads

## icipe terms in the visitor's language · paused

Show Projects, Themes, Platforms and every other string in the icipe override catalog in the language the visitor picked, not only in English. UI strings only: project titles and descriptions (user content) and the `/ckan-admin/config` intro and About text stay out. French first, as the trial; every other language keeps the English icipe terms.

Done when: French is reviewed by a named native speaker and released, every icipe string shows in French on the pages spec 0002 covers with correct plurals, untranslated languages still show the English icipe terms, and the leak guard passes in fr and es.

Spec: [0003](../specs/0003-icipe-terms-translated/index.md) · accepted, paused until a French reviewer is lined up

- [x] Design it (spec)
- [ ] Build it: /develop icipe terms in the visitor's language
  - [ ] Pipeline built and verified (fr draft, off RELEASED): `.pot`, merge, `--preview`, check rules, `--sync`, `--coverage`, `--check-stamps` in the Dockerfile, fr draft and glossary, tests (AC-1 to AC-14)
  - [ ] fr reviewed and released: named reviewer confirms glossary and clears fuzzy, fr in RELEASED, deploy, production `/fr/` sweep (AC-15, AC-1, AC-2). The feature is done only here.
- [ ] Verify it: /check verify icipe terms in the visitor's language
- [ ] Review it: /check review icipe terms in the visitor's language
- [ ] Test it: /test icipe terms in the visitor's language

## Schema text in the visitor's language · planned

Translate our own scheming schema text (labels, help text, placeholders in `ckan_dataset.yaml` and `theme.yaml`) in released languages. Country names come from Babel's CLDR territory names, so a reviewer checks only the about 50 hand written texts. Catalog work only, once spec 0003's pipeline is built: add the two files to `SCHEMA_SOURCES`, then `--sync`.

Done when: in every released language, the Project and Theme forms show translated schema text, and `--check` passes.

from spec 0003

- [ ] Build it: /develop schema text in the visitor's language (after icipe terms in the visitor's language)

## Platform form placeholder · planned

`/group/new` still shows the core "my-group" placeholder in the URL field. Replace it with an icipe style example.

Done when: `/group/new` shows no "my-group" text, and the leak guard covers that page.

- [ ] Build it: /develop platform form placeholder

## Test DB guard for every test file · planned

The guard that refuses to run against a database not named `*_test` lives in `test_wording.py` only, so `test_plugin.py` (and any future test file) can still wipe dev data. Move the guard so it protects the whole test run.

Done when: running any test file in the extension against a non test database stops before touching it.

- [ ] Build it: /develop test DB guard for every test file

## Invite email against real mail · planned

The invite email wording passed review, but no invite has ever been sent through a real mail server (dev SMTP in `.env.example` is a placeholder). Confirm a real send arrives and reads right.

Done when: an invite sent from the portal reaches a real inbox with icipe wording, working links, and no "CKAN" text.

- [ ] Verify it: /check verify invite email against real mail (needs real SMTP settings first)

## Deferred

- Portuguese (pt_PT or pt_BR, the reviewer chooses) and Amharic (am) translations: catalog work on spec 0003's pipeline, each only once a native reviewer is named. From spec 0003.
- Swahili and Arabic translations: Swahili has no core CKAN locale; Arabic needs a right to left check of our CSS and template copies first. From spec 0003.
- Pin `ckan/ckan-base` to an exact 2.11.x tag and `ckanext-scheming` to a version in both Dockerfiles, so msgid changes arrive only with a deliberate bump. From spec 0003.
- A limit on issuing download passes, only if a week of `icipe download gate:` log lines shows abuse. From spec 0004.
