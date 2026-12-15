# 0003. Translate the icipe terms: rationale

## Context

Spec 0002 ships one English override catalog, compiled into every core locale with that locale's own plural header. A French visitor therefore sees "Platforms" and "Projects" inside an otherwise French page. That was the deliberate first step (spec 0002 AC-5, AC-8); this spec is the "later translation pass" its Follow-up names.

Three kinds of string carry icipe wording, and they behave differently:
- **Renames** (164): core msgids such as "Datasets" whose English msgstr is the icipe term. They are looked up by the core msgid, and core already has a translation for most of them in each locale. If our catalog drops one in French, core's "Jeux de données" shows. So a translated locale must keep the English pair as a floor.
- **Our own msgids** (39, 7 of them plurals; 38 once the brand name is excluded): new text in our templates (nav, sidebars, count lines, cards, invite email). Core has no translation for them, so gettext falls back to the English msgid by itself. Plurals need as many forms as the locale's rule (fr and pt_PT 3, am 2, ar 6).
- **Scheming schema text** (about 230, about 180 of them country names): plain YAML labels that scheming passes through gettext. Not in spec 0002's catalog.

Today's `--check` rejects any msgid not in core, stats or scheming, and any plural entry, because the single source `.po` was only ever meant to rename core strings. Any translation design has to change those rules, not only the build. Three more forces apply: no native reviewer is named yet; a CKAN upgrade can reword msgids at any time, and deploys must not wait on a translator; and production is built from the committed files, so anything committed reaches visitors at the next image build.

## Options considered

### Option 1: English keyed translator catalog, layered merge, release list (chosen)

One `.pot` of English icipe texts; one `.po` per translated locale keyed by those texts; the build maps entries back to core and own msgids on top of the English pairs; only `RELEASED` locales get translations, gated by a glossary sign off.

**Pros**: the translator never sees CKAN words; "Datasets"→"Projects" and our own "Projects" share one translation; an English rewording automatically invalidates the translation (fuzzy via `--sync`); standard `.po` tooling works.
**Cons**: a mapping step to own (English text back to core msgids); one translation per English text unless msgctxt is added later.

### Option 2: Locale `.po` keyed by core msgid, English as a comment

Copy the source `.po` per locale and translate msgstrs in place; add own msgids alongside.

**Pros**: no mapping; the `.po` mirrors the `.mo` one to one.
**Cons**: the translator reads "Datasets" and is pulled toward core's wording; the same English term is translated once per core msgid that uses it; when the English icipe text changes, the French entry is not marked stale, so it silently drifts.

### Option 3: Compile whatever is reviewed, no release list

Each reviewed entry goes live at once; the rest fall back to English.

**Pros**: feedback reaches production entry by entry; no release step.
**Cons**: pages mix "Projets" and "Projects" for weeks; a partial machine draft looks finished; nothing ties going live to a named reviewer.

### Option 4: Machine translate all 56 locales

Draft every core locale and ship.

**Pros**: every visitor sees their language at once.
**Cons**: no reviewers exist for almost all of them; gender and terminology errors ship at scale; RTL (Arabic) has never been checked against our CSS; 56 times the review debt at each CKAN upgrade.

## Rationale

Option 1 is the only one that answers the fallback force and the reviewer force together. The layered merge (English pairs first, reviewed entries on top) makes "never core's translation" a property of the build rather than of translator diligence. Keying by English text means the reviewer works in icipe's vocabulary, and Babel's fuzzy matching turns every English rewording or CKAN upgrade into a visible review task instead of silent drift. The release list makes the state of a language binary for visitors (the engineer chose all or nothing), and the glossary file makes "released" mean a named person signed off. The escape hatch (remove from `RELEASED`) keeps deploys independent of translator availability, which the "keep master deployable" rule requires.

Engineer choices recorded: fr first as the trial, pt and am queued behind named reviewers, Swahili and Arabic deferred; renames plus own msgids now with schema text as the first follow up, prepared by an empty `SCHEMA_SOURCES` so it stays catalog work; English text as the key with msgctxt as a later escape; files beside the `.mo` plus one `.pot`; Claude drafts fr as fuzzy, reusing core's French wording and changing only the icipe term; glossary per locale as the review record; Babel update with fuzzy matching; coverage as command output; draft leak check with a per locale allowlist; `--preview` blocked by both the test and the production image build; full page set; es as the fallback proof; the brand name excluded.

Calls made in the spec (pick, why, runner up):
- **Merge order**: English pairs, then reviewed entries; runner up was omitting English pairs in translated locales, rejected because any untranslated rename would leak core's word.
- **Plural records in the `.mo`**: standard gettext plural keys (`msgid\0msgid_plural`); runner up was splitting plurals into per count singular msgids, rejected because it would need template changes and break AC-8 of spec 0002.
- **`RELEASED` as a script constant**: same reasoning as `BABEL_SKIP` (check and tests independent of `.env`); runner up was an env var, rejected because production `.env` is edited by hand and would drift from the repo.
- **Leak words from core `.mo`**: the msgstrs of the Dataset, Organization and Group msgids; runner up was a hand list per locale, rejected because it would need a list per new language and could miss core's exact wording.
- **Stamp header `X-Icipe-Translation`**: lets the test discover translated locales and lets `--check` reject preview builds without extra state files; runner up was a marker file beside the `.mo`, rejected as one more file to forget.
- **Dockerfile step runs `--check-stamps`, not the full `--check`** (engineer's correction): `ckan/Dockerfile` uses the floating `ckan/ckan-base:2.11` tag and an unpinned `ckanext-scheming`, so a full check at image build time would fail an unrelated deploy whenever upstream rewords a msgid. The narrow check reads only `.mo` headers and blocks just the one thing that must never ship, a preview build. The full `--check` stays in pytest and the dev workflow. Runner up was a CI job, rejected because the extension's workflow never runs on GitHub (extension `AGENTS.md`).

## Inventory (2026-12-15, CKAN 2.11 dev container)

**Strings**: 164 rename entries in the source `en` `.po`. 44 msgids extracted from our templates and Python: 39 not in core (7 plurals: six search count lines and `{num} Project(s)`), 5 core msgids reused (`Datasets` and `Organizations`, already renamed; `About`, `Add data`, `Create one now?`, already translated by core). Excluded from the 39: "icipe Data Portal", leaving 38 (header logo `aria-label`; the visible site name is `CKAN__SITE_TITLE`, which gettext never translates, so translating the label alone would make screen readers and tab titles disagree). Schema text in `ckan_dataset.yaml` and `theme.yaml`: about 230 texts not in core, about 180 of them country names.

**Core locales considered** (`ckan.pot` has 1122 msgids):

| Locale | Core coverage | Plural forms | Decision |
|---|---|---|---|
| fr | 799 (71%) | 3, `(n == 0 \|\| n == 1) ? 0 : n != 0 && n % 1000000 == 0 ? 1 : 2` | Now, as the trial |
| pt_PT | 710 (63%) | 3, same rule as fr | Queued; reviewer chooses pt_PT or pt_BR |
| pt_BR | 1122 (100%) | 3, same rule as fr | Alternative to pt_PT: a fully Portuguese page, but Brazilian usage; pt_PT suits Mozambique and Angola readers better |
| am | 698 (62%) | 2, `(n > 1)` | Queued, needs a named reviewer |
| ar | 863 (77%) | 6 | Deferred: right to left layout never checked against our CSS and the full template copies |
| sw | none (no core catalog) | n/a | Deferred: the page would be mostly English around our terms, and `--check` rejects a non core locale folder |
| es | 981 (87%) | 3, `n == 1 ? 0 : ...` | English fallback proof in tests |

Keyed by English text, a rename and an own msgid with the same English ("Datasets" renamed to "Projects", and our own "Projects") are one entry, so a locale `.po` holds the distinct English texts of 164 renames plus 38 own msgids, fewer than 202. `--sync` computes the count.
