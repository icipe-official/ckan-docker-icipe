# Scope: icipe Data Portal

Coarse list of what to build. `/scope` owns this file; `/architect` and `/develop` update a feature's own entry.

## At a glance

| Feature | Status | Spec |
|---|---|---|
| icipe wording across the portal | done | [0002](../specs/0002-portal-wording-icipe-terms/index.md) |
| icipe terms in the visitor's language | planned |  |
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

## icipe terms in the visitor's language · planned · needs a decision

Show Projects, Themes, Platforms and every other string in the icipe override catalog in the language the visitor picked, not only in English. UI strings only: project titles and descriptions (user content) and the `/ckan-admin/config` intro and About text stay out. Today the override catalog exists only for `en`, so every other locale falls back to the English icipe terms.

Done when: for each chosen language, every msgid in the icipe override catalog shows translated on the pages spec 0002 covers, plural forms stay correct, and any language without a translation still shows today's English icipe terms (spec 0002 AC-5, AC-8), with the leak guard test still passing.

Open decision for `/architect`: which languages (a shortlist vs all 56 core locales), and who supplies and reviews the translations.

- [ ] Design it (spec): /architect icipe terms in the visitor's language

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
