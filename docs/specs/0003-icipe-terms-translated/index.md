# 0003. Translate the icipe terms into the visitor's language

**Date**: 2026-12-15
**Status**: Proposed

## Summary

Spec 0002 made the portal say Projects, Themes and Platforms, but only in English: every other language shows those English words inside an otherwise translated page. This spec extends the catalog pipeline so a language can carry real translations of the icipe strings, starting with French as a trial. A translation goes live only when a native reviewer has signed it off, and a language goes live whole or not at all. Every other language keeps today's English icipe terms and never falls back to CKAN's own translation (such as French "Jeux de données").

## Requirements

**User stories**:
- As a French speaking visitor, I want the icipe terms (Projets, Thèmes, Plateformes) in French so that the page reads as one language.
- As a visitor in any language not yet translated, I want the portal to keep showing the English icipe terms so that I never see CKAN's words.
- As a native reviewer, I want one file listing only the English icipe texts with a draft beside each, plus a glossary, so that I review terms, not CKAN jargon.
- As a maintainer, I want the check to block unreviewed French from shipping, and a simple way to take a language offline, so that neither a bad draft nor a CKAN upgrade can strand the portal.

**Scope**: the distinct English texts from spec 0002's 164 rename entries plus the 38 msgids our own templates and Python add (7 of them plurals; "icipe Data Portal" excluded). Texts shared by a rename and an own msgid (for example "Projects") are one entry, so a locale `.po` holds fewer than 202 entries; `--sync` computes the count, the spec fixes none. Out of scope: scheming schema text (first follow up, prepared for here), user content (project titles and descriptions), the `/ckan-admin/config` intro and About text, `CKAN__SITE_TITLE`, and every language except French.

**Acceptance criteria**:
- **AC-1**: In a translated locale (French once released), the main nav shows the locale's msgstr for "Projects", "Themes" and "Platforms" (as written in that locale's `.po`). The count lines on `/fr/group/` and `/fr/theme/` show the locale's plural form for the fixture count (the form the locale's plural rule picks from the `.po` entry). Theme and Platform cards show the locale's form of `{num} Project(s)`, and the locale's msgstr for our msgid "0 Projects". The invite email body, rendered under the translated locale, uses the locale's entry for our invite msgid.
- **AC-2**: The leak guard renders spec 0002's full page set in each translated locale and finds no English leak term (`CKAN`, `dataset(s)`, `organization(s)`, `organisation(s)`, `group(s)`) and no locale leak word. Locale leak words are core's own translations, in that locale's core `ckan.mo`, of the core msgids for Dataset(s), Organization(s) and Group(s) (for fr: "Jeu(x) de données", "Organisation(s)", "Groupe(s)"). Before matching, the guard deletes from the extracted text the exact locale msgstr of every entry named in the glossary leak allowlist; there is no locale wide word waiver. Each core msgstr is one leak phrase ("Jeux de données" matches whole; "données" alone never does), matched after NFC normalization and case folding, whole word, with spaces as `\s+`.
- **AC-3**: Inside a translated locale, a renamed core msgid with no usable entry shows the English icipe text (for example "Projects"), never core's translation. Our own msgid with no usable entry shows its English msgid, by count for plurals.
- **AC-4**: A plural entry in a locale `.po` has exactly as many msgstrs as `nplurals` in core's `Plural-Forms` for that locale (fr 3, am 2). Every compiled `.mo` still carries core's `Plural-Forms` header for its locale. Spec 0002's plural safety checks in fr, ja and ru still pass.
- **AC-5**: Every locale not in `RELEASED` compiles exactly today's English rename pairs. The fallback proof moves from fr to es: the es page set shows "Projects", "Themes" and "Platforms", with no English leak term and no es leak word.
- **AC-6**: `--check` fails when a locale in `RELEASED` has any fuzzy, empty or missing entry, has no `.po`, or has a `GLOSSARY.md` that is not `Status: Confirmed` with a `Reviewer:` name and date. Removing a locale from `RELEASED`, then running `--sync` and a plain build, gives a passing `--check` for that locale (the sanctioned escape hatch after a CKAN upgrade when no reviewer is free; `--sync` is needed because the `.pot` staleness rule also trips after a CKAN change).
- **AC-7**: `--check` fails for any locale `.po` (draft or released) that: sits in a folder that is not a core locale (or is `en` or in `BABEL_SKIP`); has a `Plural-Forms` header different from core's; holds a non obsolete msgid not in the `.pot`; lacks a `.pot` msgid; has a plural entry where the `.pot` entry is singular (or the reverse); has the wrong number of plural forms; or has a non empty msgstr (any form) whose placeholders and tags differ from the English text's.
- **AC-8**: `--check` fails on any non empty msgstr in a locale `.po`, fuzzy or not, that contains an English leak term or a leak word for its locale, unless the `(English msgid, word)` pair is listed in that locale's `GLOSSARY.md` leak allowlist with a reason.
- **AC-9**: `i18n/ckanext-icipecustomization.pot` lists every translatable English text once: each rename msgstr, and each msgid extracted from our templates and Python (not tests) that core does not know, minus `TRANSLATE_SKIP` ("icipe Data Portal"), plus texts from the files in `SCHEMA_SOURCES` (empty). Each entry carries one `#. core: "<msgid>"` comment per core msgid it renames, and `#:` locations (the extension file, or core's locations for a rename). `--check` fails when the committed `.pot` differs from a fresh generation, comparing parsed entries (id, plural, comments, locations), never bytes or dates. For a stable file: entries sorted by msgid; `#:` locations are file paths only, no line numbers (extension paths relative to the extension root, core paths as in `ckan.pot`); a fixed header with no creation date; `#. core:` comments sorted, quoted as in a `.po` msgid.
- **AC-10**: `--sync` regenerates the `.pot` and updates every locale `.po` with Babel's `Catalog.update`. New texts get empty entries; a reworded text keeps its old translation marked `#, fuzzy`; removed texts become obsolete `#~` lines. Babel options: fuzzy matching on, `update_header_comment=False`, Babel's default line width; each locale header keeps core's `Plural-Forms`. Fuzzy matching can carry a translation across near texts (for example "Platform" onto "Platforms"), which is why the review workflow checks number and gender on every carried over entry. `--init <locale>` creates that locale's `.po` from the `.pot` (core's `Plural-Forms`, every entry empty) and a `GLOSSARY.md` skeleton with `Status: Draft`.
- **AC-11**: `--coverage` prints one line per locale that has a `.po`, exactly `<locale>: reviewed N, fuzzy N, missing N, obsolete N, released yes|no`. Reviewed is non fuzzy, non empty, not obsolete; fuzzy is any flagged entry, even empty; missing is empty and not flagged; obsolete is `#~`. `--check` prints the same lines before its result.
- **AC-12**: `--preview <locale>` compiles that locale from every non empty entry, fuzzy included, stamped `X-Icipe-Translation: preview`. The leak guard and the AC-1 checks run for every locale whose `.mo` is stamped `preview` or `reviewed`. `--check` fails on any `preview` `.mo`, so `test_committed_catalogs_pass_check` fails while one is present (expected during verify), and the production `ckan/Dockerfile` runs `--check-stamps`, so an image with a preview `.mo` fails to build. `--check-stamps` fails only when some `.mo` is stamped `preview`; it reads the `.mo` headers alone and needs no core, stats or scheming msgid lookup, so an upstream msgid change never fails a deploy. The full `--check` stays in pytest (`test_committed_catalogs_pass_check`) and the dev workflow. `--preview` builds every other locale exactly as a plain build, and a plain build overwrites any leftover preview `.mo`.
- **AC-13**: Adding a schema file to `SCHEMA_SOURCES` and running `--sync` adds its non core `label`, `help_text` and `form_placeholder` texts (found at any depth under `dataset_fields`, `resource_fields` and `fields`, including `choices[].label` and subfields; a value that is already a language dict is skipped) to the `.pot` and to each locale `.po`, and `--check` accepts their entries, with no other code change. Shown by a test with a temporary YAML file.
- **AC-14**: `i18n/fr/LC_MESSAGES/ckanext-icipecustomization.po` holds every `.pot` entry with a draft msgstr marked `#, fuzzy` (3 forms for plurals). Each draft reuses core's French msgstr for the matching core msgid and changes only the icipe term. `i18n/fr/GLOSSARY.md` has `Status: Draft`, no reviewer, and the provisional terms projet (m.), thème (m.), plateforme (f.). fr is not in `RELEASED`.
- **AC-15**: After a named native reviewer confirms the glossary and clears every fuzzy flag, fr is added to `RELEASED`, `--check` and the tests pass, and a read only sweep of production `/fr/` pages finds French icipe terms and no leak words.

## Decision

**Chosen option**: Option 1: a translator catalog per locale keyed by the English icipe text, merged on top of the English rename pairs, behind an all or nothing release list and a native review gate.

Each translated locale gets a `.po` whose msgids are the English icipe texts. The build lays the English rename pairs underneath, maps each reviewed entry back onto its core msgids (and our own msgids) on top, and writes one `.mo` per locale with core's plural header. Only locales in `RELEASED` get translations; all others compile as today.

## Rationale

Reasoning, options, and the string and locale inventory: see [rationale.md](rationale.md).

## Feature design

**Data model**: none in the database. The "data" is files, all under `ckan/src/ckanext-icipecustomization/ckanext/icipecustomization/i18n/`:

| File | Who edits | Holds |
|---|---|---|
| `en/LC_MESSAGES/ckanext-icipecustomization.po` | hand (as today) | The 164 rename entries: core msgid to English icipe text. Rules unchanged from spec 0002: core msgids only, no plurals. |
| `ckanext-icipecustomization.pot` | generated by `--sync` | Every translatable English text (AC-9), sorted by msgid, with `#. core:` comments and `#:` locations. Plural entries only for our own plurals. |
| `<locale>/LC_MESSAGES/ckanext-icipecustomization.po` | `--init`, `--sync`, translator, reviewer | msgid = English text from the `.pot`; msgstr = translation; `#, fuzzy` until reviewed. Header `Plural-Forms` copied from core. Exists for fr only in this spec. |
| `<locale>/GLOSSARY.md` | reviewer | Status, reviewer, term table, leak allowlist (format below). |
| `<locale>/LC_MESSAGES/ckanext-icipecustomization.mo` | generated by build | As today, plus our plural entries and a stamp header. |

`GLOSSARY.md` format (the script parses the two header lines and the allowlist table; the term table is for people):

```markdown
# fr glossary

Status: Draft
Reviewer:

## Terms

| English | fr | Notes |
|---|---|---|
| Project, Projects | projet, projets | masculine: un projet, le projet, les projets |
| Theme, Themes | thème, thèmes | masculine: un thème, le thème |
| Platform, Platforms | plateforme, plateformes | feminine: une plateforme, la plateforme |
| icipe | icipe | always lowercase, never translated |

## Leak allowlist

| English msgid | Word | Reason |
|---|---|---|
```

`Status:` is `Draft` or `Confirmed`. `Reviewer:` is `<name>, <YYYY-MM-DD>`, required for `Confirmed`: the name is everything before the last comma, the date must parse as ISO. The allowlist is the markdown table under `## Leak allowlist`, header row first, one entry per row; empty rows are ignored. An allowlist row waives one leak word in one entry's msgstr (for example "groupe" used in its everyday sense).

**State transitions** (per locale): `untranslated` (no `.po`, English pairs) → `draft` (`.po` exists, not in `RELEASED`, compiles English pairs) → optional `preview` (local build only, never committable) → `released` (in `RELEASED`, glossary Confirmed, zero fuzzy or missing; compiles translations, stamped `reviewed`). `released` → `draft` by removing the locale from `RELEASED`, then running `--sync` and a plain build (escape hatch, AC-6). A CKAN upgrade or an English rewording turns entries fuzzy through `--sync`, which makes a released locale fail `--check` until it is reviewed again or taken out of `RELEASED`.

**Interface** (`scripts/build_catalogs.py`, run inside the dev container as today):

| Command | Does | Fails when |
|---|---|---|
| (default) build | Writes `en` and every core locale `.mo`, merged as below, stamped | source `.po` errors (as today), or a `RELEASED` locale would fail the release gate |
| `--preview <locale>` | Like build, but that locale merges every non empty entry, fuzzy included, stamped `preview` | the locale has no `.po` |
| `--check` | All of spec 0002's checks, plus AC-6, AC-7, AC-8, AC-9 and the preview stamp rule (AC-12); prints coverage first | any rule breaks |
| `--check-stamps` | Reads the `X-Icipe-Translation` header of every `.mo` under `i18n/`; no CKAN import, no msgid lookup (AC-12) | any `.mo` is stamped `preview` |
| `--sync` | Regenerates the `.pot`, runs Babel `Catalog.update` on every locale `.po` (AC-10) | source `.po` errors |
| `--init <locale>` | Creates the locale `.po` and `GLOSSARY.md` skeleton (AC-10) | not a core locale, or a `.po` already exists |
| `--coverage` | Prints the coverage lines (AC-11) | never (exit 0) |
| `--candidates` | Unchanged | unchanged |

**Merge rule** (what each `.mo` holds):
1. Start with the English rename pairs: core msgid → English text (the source `en` `.po`).
2. If the locale is in `RELEASED` (or is the `--preview` locale), take its usable entries: non fuzzy, non empty, non obsolete (for preview: any non empty, non obsolete). For each, look up the English text in the `.pot` mapping and set, for every core msgid it renames, `pairs[core msgid] = translation`, and if it is one of our own msgids, `pairs[own msgid] = translation`. Plural entries are written as gettext plural records (key `msgid\0msgid_plural`, value the forms joined by `\0`).
3. Never add anything for an entry that is not usable, so rule 1 or gettext's own English fallback applies (AC-3).
4. Header: as today (`Language`, `Content-Type`, `Plural-Forms` from core for that locale), plus `X-Icipe-Translation: none | reviewed | preview` (`write_mo` gains a stamp argument; read back through `info()["x-icipe-translation"]`). The stale check compares the full merged pairs, plural records included, and the stamp.
5. `en` and every locale outside the release list compile rule 1 only, stamped `none`.

**Value sourcing**

| Action | Value produced / displayed | Source |
|---|---|---|
| `.pot` generation | English text of a rename entry | msgstr of that entry in the source `en` `.po` |
| `.pot` generation | Our own msgids, plural or not, with locations | Babel extraction over the extension's `templates/**.html`, `templates/**.txt` and `**.py`, excluding `tests/`, minus msgids `known_msgids()` already holds, minus `TRANSLATE_SKIP` |
| `.pot` generation | Schema texts | `label`, `help_text`, `form_placeholder` strings at any depth under `dataset_fields`, `resource_fields`, `fields` (including `choices[].label` and subfields) in the YAML files listed in `SCHEMA_SOURCES` (empty now), minus core msgids and language dicts |
| `.pot` generation | `#. core:` comments | Every source `en` `.po` entry whose msgstr equals the English text |
| Merge | Core msgids an entry maps onto | The `.pot` `#. core:` comments for that msgid, read when building, never stored elsewhere |
| Merge, `--init`, `--check` | `Plural-Forms` and `nplurals` | Core `ckan.mo` of that locale (`core_plural_forms`, as today) |
| Merge | Whether a locale is translated | `RELEASED` constant in the script (`frozenset()` now, `{"fr"}` at release); not `.env`, so the check and tests do not depend on it, like `BABEL_SKIP` |
| `--check` release gate | Reviewer and status | `Status:` and `Reviewer:` lines of `<locale>/GLOSSARY.md` |
| `--check`, leak guard | Locale leak words | Core `ckan.mo` of that locale: the non empty msgstrs, different from their msgid, of the singular core msgids `Dataset`, `Datasets`, `dataset`, `datasets`, `Organization`, `Organizations`, `organization`, `organizations`, `Group`, `Groups`, `group`, `groups` (those present in `ckan.pot`). One shared function, used by `--check` and the tests. Each msgstr is one phrase, matched NFC normalized, case folded, whole word, spaces as `\s+`. Python `\b` suits Latin and Ethiopic script; Arabic and CJK need another matcher before those locales are added |
| `--check`, leak guard | Allowlisted words | Leak allowlist table in `<locale>/GLOSSARY.md`; `--check` skips the listed word in that entry's msgstr, the page guard deletes that entry's msgstr from the page text |
| Leak guard | Translated locales to test | Every `i18n/<locale>/.../ckanext-icipecustomization.mo` stamped `reviewed` or `preview` |
| Leak guard (AC-1) | Expected nav words | The locale `.po` msgstrs for msgids "Projects", "Themes", "Platforms" |
| Leak guard (AC-1) | Expected count line | The locale `.po` plural entry for `{number} platform found` / `{number} theme found`, form chosen by the locale's plural function for the fixture count |
| fr draft | Wording of each draft msgstr | Core fr `ckan.mo` msgstr for the matching core msgid, with only the icipe term changed per the glossary; written fresh for our own msgids with no core match |
| Invite email in a locale (AC-1) | Body text | The locale `.po` entry for our invite msgid; the email renders in whatever locale CKAN's mailer uses (`/develop` confirms which); the existing email test is parametrized over translated locales |

**Key invariants**:
- Translations never reach a locale outside `RELEASED`, except through a local `--preview` build that `--check` and the production image build (`--check-stamps`) both reject.
- A translated `.mo` is always a superset of the English rename pairs, so a missing translation shows English icipe text, never core's translation.
- The source `en` `.po` keeps spec 0002's rules: core msgids only, no plurals. Our plurals live only in templates and in locale `.po` files.
- The `.pot` is never hand edited; `--sync` is the only writer.
- msgctxt (message context) is not used now. If one English text ever needs two translations, split it with msgctxt in the `.pot` and locale `.po` as a build time grouping only: the `.mo` is still keyed by the bare core msgid, so the source `en` `.po` entry must say which context its core msgid belongs to (a `#. ctxt:` comment). That is a new spec change, not a translator edit.

**Security model**: no change. Text only. Translated `{% trans %}` and `_()` output keeps core's autoescaping; the placeholder and tag check (AC-7) stops a translation from adding markup.

**Configuration required**: none in `.env`. `RELEASED`, `TRANSLATE_SKIP` and `SCHEMA_SOURCES` are constants in `scripts/build_catalogs.py`. The production `ckan/Dockerfile` gains one step, as root, right after the `COPY` of the extension (it needs only the copied files):

```dockerfile
RUN python /srv/app/src/ckanext-icipecustomization/scripts/build_catalogs.py --check-stamps
```

It is deliberately not the full `--check`: `ckan/Dockerfile` uses the floating `ckan/ckan-base:2.11` tag and an unpinned `ckanext-scheming`, so a full check in the image build would fail an unrelated deploy whenever upstream rewords a msgid.

**Developer commands** (from the repo root; `S=/srv/app/src_extensions/ckanext-icipecustomization/scripts/build_catalogs.py`):

```bash
bin/compose exec -u "$(id -u)" ckan-dev python $S --sync          # after any template, source .po or CKAN change
bin/compose exec -u "$(id -u)" ckan-dev python $S --coverage
bin/compose exec -u "$(id -u)" ckan-dev python $S --preview fr    # local look at the draft; never commit
bin/compose exec -u "$(id -u)" ckan-dev python $S                 # plain build, restores committable .mo
bin/reload
```

**Review workflow**:
1. `/develop` runs `--init fr` and drafts every entry as `#, fuzzy` (AC-14).
2. A native reviewer opens `i18n/fr/LC_MESSAGES/ckanext-icipecustomization.po` in any `.po` editor (Poedit works as is), fixes `GLOSSARY.md` first, then fixes each entry and clears its fuzzy flag (an entry carried over from another msgid by fuzzy matching is checked for number and gender, not skimmed), adding allowlist rows where an everyday word trips the leak check.
3. The reviewer sets `Status: Confirmed` and `Reviewer: <name>, <date>`. A maintainer adds the locale to `RELEASED`, builds, runs `--check` and the tests, and commits.
4. After a CKAN upgrade, `--sync`; if a released locale turns fuzzy and no reviewer is free, remove it from `RELEASED`, then run `--sync` and a plain build, which gives a passing `--check` for that locale (visitors see English icipe terms); add it back after review.

**Critical test scenarios** (`tests/test_wording.py` plus the catalog tests):
- Happy path: with `--preview fr` (verify) or fr released, `/fr/group/` shows the fr nav words, the fr count line for the fixture count, and fr card counts; the invite email renders the fr body, verifies **AC-1**, **AC-4**.
- Plural forms: ngettext through the merged fr catalog (core merged first, ours on top, as flask_babel does) returns the form the fr rule picks for n = 0, 1, 2 and 1000000, verifies **AC-4**.
- Leak sweep: the full page set in every translated locale passes, verifies **AC-2**.
- Fallback: a temporary catalog where fr is released but the "Datasets" entry is fuzzy compiles "Projects" for core msgid "Datasets", never "Jeux de données"; an own plural with no entry returns English by count, verifies **AC-3**.
- Untranslated: the es page set shows English icipe terms and no es leak words; a fresh build leaves every non released locale's pairs equal to the source pairs, verifies **AC-5**.
- Release gate: `--check` fails with fr in `RELEASED` and one fuzzy entry, and with glossary `Status: Draft`; passes after removing fr from `RELEASED`, verifies **AC-6**.
- Structure rules: `--check` fails on a 2 form fr plural, a changed placeholder, a stray msgid, a wrong `Plural-Forms`, verifies **AC-7**.
- Draft leaks: a fuzzy msgstr containing "Jeux de données" fails `--check`; the same with an allowlist row for "groupe" passes, verifies **AC-8**.
- `.pot`: committed `.pot` matches fresh generation; "icipe Data Portal" is absent; "Projects" carries `#. core: "Datasets"`, verifies **AC-9**.
- Sync: rewording one English msgstr and running `--sync` leaves the old fr text fuzzy on the new msgid and the old msgid obsolete, verifies **AC-10**.
- Coverage: output lists fr with correct counts, verifies **AC-11**.
- Preview: `--preview fr` stamps the `.mo`; `--check` then fails, verifies **AC-12**.
- Schema readiness: a temporary YAML in `SCHEMA_SOURCES` adds its texts to the `.pot`, verifies **AC-13**.

## Build plan

Build approach: none recorded in `AGENTS.md`, so this assumes Tracer Bullet, as spec 0002 did: one fr string end to end first, then widen.

1. Thin thread: add `.pot` generation (renames plus own msgids, `TRANSLATE_SKIP`, `#. core:` comments and locations), `--init fr`, the merge rule with plural records and the stamp header, and `--preview`. Hand write two fuzzy fr entries ("Platforms" and the `{number} platform found` plural, 3 forms), run `--preview fr`, and see `/fr/group/` show them while every other string stays English icipe text. Satisfies **AC-1** (partly), **AC-3**, **AC-4**, **AC-9**, **AC-12**.
2. Check rules: locale `.po` structure rules, `GLOSSARY.md` parsing, the release gate, locale leak words from core `.mo` with the allowlist, `.pot` staleness, the preview stamp rule, and `--coverage` (printed by `--check`). Satisfies **AC-6**, **AC-7**, **AC-8**, **AC-9**, **AC-11**, **AC-12**.
3. `--sync` with Babel `Catalog.update`, and the schema extractor with `SCHEMA_SOURCES` empty. Satisfies **AC-10**, **AC-13**.
4. fr draft: Claude drafts every entry, fuzzy, reusing core fr wording; `GLOSSARY.md` at `Status: Draft` with the provisional terms. Satisfies **AC-14**.
5. Tests: parametrize the leak guard and the AC-1 checks over stamped locales; move the English fallback check from fr to es; add the merge, release gate, structure, draft leak, sync, coverage, preview and schema tests. Run the page tests under `--preview fr`, then a plain build and the full suite. Run `ckan translation js` once with the fr `.po` present and confirm it does not fail. Satisfies **AC-1** to **AC-13**.
6. Production guard: add `--check-stamps` (header read only, no CKAN import) and its step to `ckan/Dockerfile` after the extension `COPY`; build the production image locally once clean (passes) and once with a preview `.mo` (fails). Satisfies **AC-12**.
7. Ship the pipeline with fr in draft (scope checkbox "pipeline built and verified"). The deploy changes nothing visible. Satisfies **AC-5**, **AC-14**.
8. Release fr, once a native reviewer is named and done: glossary Confirmed, no fuzzy left, fr in `RELEASED`, build, `--check`, tests, commit, deploy, then a read only `curl` sweep of `/fr/`, `/fr/dataset/`, `/fr/theme/`, `/fr/group/`, one Project, one Theme, one Platform page and `/fr/stats` on `data.icipe.org` (no filtered search URLs, spec 0001; an Anubis challenge page is recorded as "not checked"). Satisfies **AC-15**, **AC-1**, **AC-2**.

## Migration plan

**Strategy**: two deploys, and the second is gated by review.
**Phases**:
1. Pipeline and fr draft ship; every locale renders as today.
2. fr joins `RELEASED` and ships.
**Rollback**: remove fr from `RELEASED`, build, commit, redeploy; French visitors see English icipe terms again. Phase 1 reverts with one commit.
**Risks**: the floating `ckan-base:2.11` tag or an unpinned `ckanext-scheming` can reword msgids at any image build. The production build does not fail on that (it runs only `--check-stamps`), but production can then show a renamed string in English or core wording until someone runs `--sync`, rebuilds and reviews; the full `--check` in pytest catches it on the next dev test run.

## Consequences

**Positive**:
- French visitors get one consistent language on every in scope page, and the same path serves pt and am later as catalog work only.
- A translator never sees CKAN's words, so core's terms cannot leak back through a draft.
- Unreviewed French cannot reach production: the full check, the test and the image build (`--check-stamps`) all refuse a preview `.mo`, and the build only compiles reviewed entries for released locales.
- Deploys never fail because upstream reworded a msgid: the image build checks stamps only.

**Negative / tradeoffs**:
- `build_catalogs.py` roughly doubles in size and gains a `.pot`, a glossary parser and Babel catalog updates; more to own.
- Catalog drift from an upstream msgid change is caught only by the full `--check` in pytest and the dev workflow, not at deploy, so it can reach production unnoticed if nobody runs the tests after an image rebuild.
- The feature cannot be `done` until a native French reviewer exists; that dependency sits outside engineering.
- When an English icipe text changes, every translated locale needs review again before the next release build passes.
- Keying by English text means one translation per English text; a context split needs a spec change (msgctxt rule above).

**Neutral**:
- Swahili, Arabic, pt and am stay English icipe terms; reasons and the pt_PT or pt_BR question are in `rationale.md`.
- `test_committed_catalogs_pass_check` fails during a `--preview` session by design.

## Follow-up

- [ ] Schema text (first follow up): add `ckan_dataset.yaml` and `theme.yaml` to `SCHEMA_SOURCES`, fill the about 180 country names from Babel's CLDR territory names (map English name to code, then to the locale name), so the reviewer checks only the about 50 hand written texts. Catalog work only (AC-13).
- [ ] Portuguese: once a native reviewer is named, they choose pt_PT or pt_BR (facts in `rationale.md`), then `--init`, draft, review, release.
- [ ] Amharic (am): once a native reviewer is named, same path. Core am covers 698 of 1122 strings, so the page stays partly English.
- [ ] Name the fr reviewer (blocks scope checkbox "fr reviewed and released").
- [ ] `/sync`: add the translation workflow (commands, review steps, escape hatch, `GLOSSARY.md`) to `ckan/src/ckanext-icipecustomization/AGENTS.md` and `docs/local-development.md`.
- [ ] Consider pinning `ckan/ckan-base` to an exact 2.11.x tag and `ckanext-scheming` to a version in both `ckan/Dockerfile` and `ckan/Dockerfile.dev`, so msgid changes arrive only with a deliberate bump.
- [ ] Record a project build approach in `AGENTS.md` (this spec assumed Tracer Bullet, as 0002 did).
