# Scope: icipe Data Portal

Coarse list of what to build. `/scope` owns this file; `/architect` and `/develop` update a feature's own entry.

## At a glance

| Feature | Status | Spec |
|---|---|---|
| icipe wording across the portal | in-progress | [0002](../specs/0002-portal-wording-icipe-terms/index.md) |

## icipe wording across the portal · in-progress

Remove every user facing "CKAN" and show Projects, Themes and Platforms instead of datasets, organizations and groups, in every offered language.

Done when: public pages, forms, facets, flash messages and the invite email show only icipe terms, and the leak guard test passes.

Spec: [0002](../specs/0002-portal-wording-icipe-terms/index.md) · from spec 0002 · code in `ckan/src/ckanext-icipecustomization/`

- [x] Design it (spec)
- [ ] Build it: /develop icipe wording across the portal
  - [x] Catalog mechanism proven on one string, all locales, plural rules intact (AC-2, AC-5, AC-10)
  - [x] Template overrides: sidebars, card counts, search count lines, invite email (AC-1, AC-2, AC-3, AC-6, AC-8)
  - [x] Full catalog and scheming labels, `--candidates` empty (AC-4, AC-5, AC-7, AC-12)
  - [ ] Leak guard test, then ship and sweep production (AC-9, AC-10, AC-11): test passes (29/29); ship and production sweep pending
- [x] Verify it: /check verify icipe wording across the portal (PASS 2026-12-15; invite form send not driven, dev SMTP is a placeholder)
- [x] Review it: /check review icipe wording across the portal (approve with nits, [docs/reviews/2026-12-15-master.md](../reviews/2026-12-15-master.md))
- [ ] Test it: /test icipe wording across the portal
