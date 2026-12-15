# 0002. Replace CKAN wording with icipe terms

**Date**: 2026-12-15
**Status**: Accepted

## Summary

The portal still shows CKAN's own words in many places: "What are Organizations?", "CKAN Groups", "2 groups found", "12 Datasets" on cards, and more in search facets, flash messages and emails. We will add one English translation catalog (a file that maps CKAN's built in text to our text) to the icipe extension, and ship it for every language the footer offers. Our terms (Projects, Themes, Platforms) then show in English everywhere, while everything else keeps its translation. A few templates get small overrides: the two sidebar explanations get new icipe text, and the count wording (the only plural strings) gets new text there. A test then renders the main pages and fails if CKAN wording comes back.

## Requirements

**User stories**:
- As a visitor, I want the portal to speak icipe's language (Projects, Themes, Platforms) so that I am not confused by software jargon.
- As a visitor using another language in the footer picker, I want icipe's terms to stay recognisable so that the portal reads consistently.
- As a portal maintainer, I want a test that catches returning CKAN wording so that a CKAN upgrade cannot quietly undo this work.

**Scope**: public pages, for logged out visitors and logged in regular users (including the Project create and edit forms, user pages, login and register, error pages) and the invite email. Out of scope: `/ckan-admin` pages (sysadmin only), URLs (`/dataset/`, `/theme/`, `/group/` stay), API field names (`owner_org`, `groups`), the home intro and About text (set in `/ckan-admin/config`, never overridden by a template), and the word "resource".

**Acceptance criteria**:
- **AC-1**: The Themes list (`/theme/`) and the Theme create page show the sidebar heading "What are Themes?" and the text: "Themes are icipe's main research areas. Every project belongs to one Theme, so you can browse all of icipe's work in an area such as plant or human health." The count line reads "N themes found" (N is the number of Themes, "1 theme found" for one) or "No themes found", with the query variant when searching.
- **AC-2**: The Platforms list (`/group/`) and the Platform create page show the breadcrumb "Platforms", the count line "N platforms found" / "No platforms found" (and the query variants), the search placeholder "Search platforms...", the sidebar heading "What are Platforms?" and the text: "Platforms are the specialist units that support icipe's research across all Themes. A project can be linked to more than one Platform."
- **AC-3**: Theme and Platform cards show "1 Project", "N Projects" or "0 Projects", never "Dataset(s)".
- **AC-4**: On every in scope public page (the page set in *Leak guard test*, including `/stats`), the visible text (text nodes outside `script`, `style` and `noscript`, plus the `<title>`, and the `title`, `placeholder`, `alt`, `aria-label` attributes and the `value` of `input` buttons (a `<button>`'s `value` is never shown, so it is not checked); never raw HTML, so CSS classes like `form-group` do not count) contains none of: `CKAN`, `dataset(s)`, `organization(s)` / `organisation(s)`, `group(s)` (case insensitive, whole word). This includes search facet titles, page titles, breadcrumbs, buttons, form labels and help text, flash messages, and the Project search count ("N projects found").
- **AC-5**: In any non English locale the footer offers (all of them except `tl`, see *Deviations*; `ckan.locales_offered` stays empty), every string this spec renames shows the English icipe text, never CKAN's translation. Example in `fr`: the Platforms breadcrumb reads "Platforms", not "Groupes". The override works by exact msgid match: our msgstr replaces core's translation of the same msgid in that locale; a locale with no core translation for it shows our English text too. Strings this spec does not touch keep their translation, and core plural strings keep their locale's plural rule: in `fr` (3 forms), `ja` (1 form) and `ru` (3 forms), a core plural string such as `{num} Member` / `{num} Members` on a card renders exactly what core's own catalog for that locale returns for the same count.
- **AC-6**: The invite email says "You have been added to the Theme <title>" or "the Platform <title>", never the raw type (`organization`, `theme`, `group`). The subject (`invite_user_subject.txt`) has no leak terms and stays as core.
- **AC-7**: Labels that named CKAN's API read "API" and "Data API"; links to CKAN's API documentation stay.
- **AC-8**: All new or reworded text sits in `_()`, `ungettext()` or `{% trans %}`, so a later translation pass only adds catalogs.
- **AC-9**: A leak guard test renders the page set in AC-4 in `en` and `fr` and fails on any leak term (for `fr`, also `Groupe(s)`, `Organisation(s)`, `Jeu(x) de données`). It passes after this change.
- **AC-10**: A test fails when the committed `.mo` files do not match a fresh build from the source `.po`, when any `.mo` plural header differs from core's for that locale, when a source msgid does not exist in the core, stats or scheming sources, or when a core locale directory fails to load our catalog.
- **AC-11**: The home intro and About page content shows the values set in `/ckan-admin/config`, unchanged by this work (no override of the blocks that render them). CKAN's placeholder intro and about text (`home/snippets/`, shown only when the config is empty) stays untouched and is never added to the catalog.
- **AC-12**: Scheming labels shown in forms and on Project pages use the icipe terms: the visibility choices read "Any Theme Members (Trusted Users)" and "Same Theme Members". Only `label` text changes; stored choice `value`s (`any_organization`, `same_organization`) stay, so existing Projects need no migration. As built, no page renders these labels (the field uses `subfields:`, which scheming ignores), so AC-12 is checked on the loaded schema; see *Deviations*.

## Decision

**Chosen option**: Option 1: Hybrid, one English override catalog shipped per locale, plus a few template overrides.

An `ITranslation` catalog in `ckanext-icipecustomization` renames every short CKAN string. It is compiled for `en` and every core locale, each with that locale's own plural header. Template overrides handle the two sidebar texts, the plural count strings and the invite email, all with new icipe msgids (message ids, the source text gettext looks up) that fall back to English on their own.

## Rationale

Reasoning, options and the string inventory: see [rationale.md](rationale.md).

## Feature design

**Data model**: none. No schema, no data migration, no URL change.

**How the parts fit**

| Part | File (under `ckan/src/ckanext-icipecustomization/`) | What it does |
|---|---|---|
| Plugin hook | `ckanext/icipecustomization/plugin.py` | `IcipecustomizationPlugin` also implements `plugins.ITranslation` and inherits `DefaultTranslation` from `ckan.lib.plugins` (the toolkit does not export it). Domain is `ckanext-icipecustomization`, directory is `ckanext/icipecustomization/i18n`. |
| Source catalog (hand edited) | `ckanext/icipecustomization/i18n/en/LC_MESSAGES/ckanext-icipecustomization.po` | One entry per renamed core msgid, msgid copied verbatim from `ckan.pot`, msgstr in icipe terms. Singular entries only (no `msgid_plural`). |
| Compiled catalogs (generated, committed) | `ckanext/icipecustomization/i18n/<locale>/LC_MESSAGES/ckanext-icipecustomization.mo` | One per locale: `en` plus every directory in CKAN core's i18n folder. Same msgid to msgstr pairs in all of them. |
| Build script | `scripts/build_catalogs.py` | `build` (default): writes every `.mo`, into locale directories named exactly as core's (`pt_BR`, `sr_Latn`, `zh_Hans_CN`), except the locales in the fixed `BABEL_SKIP` set (`tl`). `--check`: exits non zero on any AC-10 failure, comparing parsed catalogs (the `Plural-Forms` header and the msgid to msgstr dict), never bytes. `--candidates`: lists public msgids from core, `stats` and scheming that contain a leak term and are not in the source `.po`. |
| Sidebar texts | `templates/organization/snippets/helper.html`, `templates/group/snippets/helper.html` | Full replacements (the core files are a single block of text). New msgids, text as in AC-1 and AC-2. |
| Projects page title | `templates/package/search.html` | `{% ckan_extends %}`, replace only `{% block subtitle %}` with `_('Datasets')` for `dataset_type` `dataset`, so the `/dataset/` title reads plural "Projects" (core uses singular `_('Dataset')`). |
| Card counts | `templates/group/snippets/group_item.html`, `templates/organization/snippets/organization_item.html` | `{% ckan_extends %}`, replace only `{% block datasets %}` with `ungettext('{num} Project', '{num} Projects', n)` and `_('0 Projects')`. |
| Search count line | `templates/snippets/search_result_text.html` | Full replacement (the core file has no blocks). Same structure as core, with icipe msgids for `type` = `dataset` (projects), `group` (platforms), `organization` and `theme` (themes); the core fallback branch stays for any other type. |
| Invite email | `templates/emails/invite_user.txt` | Full replacement. Sets a label from `group_type`, then a new `{% trans %}` body using it. |
| Scheming labels | `ckan/schemas/ckan_dataset.yaml`, `ckan/schemas/theme.yaml` (repo, not the extension) | `name` placeholder `eg. my-dataset` becomes `eg. smart-army-worm-surveillance`; visibility choice labels become "Any Theme Members (Trusted Users)" and "Same Theme Members". Change `label`, `help_text` and `form_placeholder` text only, never `value`, `field_name` or `preset`. |
| Leak guard test | `ckanext/icipecustomization/tests/test_wording.py` | AC-9 and AC-10. |

**Catalog rules** (how `/develop` writes each msgstr):
- Dataset → Project, Datasets → Projects, dataset → project; Organization / Organisation → Theme; Group → Platform; keep the case of the original. Fix articles ("an organization" → "a theme").
- CKAN: drop or reword. "CKAN API" → "API", "CKAN Data API" → "Data API", "other CKAN users" → "other portal users", "A CKAN Dataset is…" → "A Project is…". Keep any link to CKAN documentation.
- Placeholders (`{num}`, `{query}`, `%(name)s`), HTML tags and their attributes stay exactly as in the msgid. Only visible words change.
- Include a msgid when at least one of its source locations is a public template or Python file of core or of an enabled plugin (`stats`, scheming, gallery, geoview, pdfview), or when it names the API (AC-7). `stats` strings (for example "Largest Groups") are in scope because `/stats` is public. The datastore doc link sentence is left out (datastore is not enabled). Leave out msgids whose only locations are `admin/`, `example_*` or disabled core plugins. Msgids shared with admin pages change there too; that is accepted.
- Msgids that `{% trans %}` blocks produce are whitespace normalised in `ckan.pot`; copy them from `ckan.pot`, never from the template file.

**Value sourcing**

| Action | Value produced / displayed | Source |
|---|---|---|
| Any renamed core string | msgstr | Source `.po` entry for that msgid |
| Catalog build | Locale list | Directory names in `ckan.lib.i18n.get_ckan_i18n_dir()`, plus `en`, minus `BABEL_SKIP` (`tl`, fixed in the script, not read from `.env`) |
| Catalog build | Plural header of each locale's `.mo` | `Plural-Forms` header of that locale's core `ckan.mo` (read from the same directory); `en` uses `nplurals=2; plural=(n != 1);` |
| Catalog build | msgid to msgstr pairs | Source `.po`, identical for every locale |
| Theme / Platform card count | `n` | `group.package_count` / `organization.package_count` (already passed to the snippet) |
| Search count line | Which wording | `type` param of the snippet (`dataset`, `group`, `organization`, `theme`); `count` and `query` as in core |
| Invite email | Type label | `group_type`: `organization` or `theme` → `_('Theme')`, `group` → `_('Platform')`, anything else → `group_type\|title` (no other type exists today) |
| Sidebar texts | Heading and paragraph | Literal new msgids in the override templates (AC-1, AC-2) |
| `--candidates` | Uncovered msgids | Msgids from core `ckan.pot` plus those extracted from the installed `stats` and scheming templates and Python, matching the leak terms under the inclusion rule, minus source `.po` msgids |
| Leak guard test | Expected count N in "N themes found" / "N platforms found" | Number of Themes / Platforms the test fixtures create |
| Leak guard test | Expected plural text in `fr`, `ja`, `ru` | Core's own catalog for that locale (`gettext.translation('ckan', get_ckan_i18n_dir(), [locale]).ngettext(...)`) at test time, never a hardcoded string |
| Production sweep | Leak result per page | `curl` of the page on `data.icipe.org`, visible text grepped for the leak terms |

**Key invariants**:
- The source `.po` has no plural entries. Every plural string is handled by a template override with new msgids, since an English plural entry cannot be shipped correctly into a locale with a different plural rule.
- Each compiled `.mo` carries the same `Plural-Forms` header as core's catalog for that locale. CKAN copies the plural function of the last merged catalog (ours) onto the whole locale (see `flask_babel` `Domain.get_translations`), so a mismatched header would break core plurals (fr has 3 forms).
- `icipecustomization` is the only extension that implements `ITranslation`, so its catalog merges after core and wins. If another `ITranslation` plugin is ever added, confirm the merge order again.
- Every msgstr keeps the msgid's placeholder set; `build` fails on a mismatch.
- Locale directory names are copied verbatim from core. A misnamed directory loads nothing and raises no error, which is why AC-10 checks that each locale loads.
- No template overrides the blocks that render the home intro or About text (AC-11).

**Security model**: no change. Text only; no new permissions, inputs or data. Override templates keep core's autoescaping. New `{% trans %}` blocks only interpolate values core already passes (`user_name`, `site_title`, `group_title`, `role_name`, `reset_link`, `site_url`) plus the new label.

**Configuration required**: `CKAN__LOCALES_FILTERED_OUT=tl` in `.env` (in `.env.example`; production `.env` was updated by hand). It hides Tagalog from the footer picker. `CKAN__LOCALES_OFFERED` stays unset (all other locales), as chosen. The plugin is already in `CKAN__PLUGINS` and installed in both Dockerfiles.

**Developer commands** (run from the repo root; `-u "$(id -u)"` so the mounted files stay owned by you):

```bash
bin/compose exec -u "$(id -u)" ckan-dev python /srv/app/src_extensions/ckanext-icipecustomization/scripts/build_catalogs.py
bin/compose exec -u "$(id -u)" ckan-dev python /srv/app/src_extensions/ckanext-icipecustomization/scripts/build_catalogs.py --candidates
bin/reload   # translations are cached per process
```

**Leak guard test** (`tests/test_wording.py`):
- **Text extraction**: BeautifulSoup (already in CKAN's test dependencies). Remove `script`, `style`, `noscript`; collect text nodes, `<title>`, and the `title`, `placeholder`, `alt`, `aria-label` attributes and the `value` of `input` buttons (`submit`, `button`, `reset`). A `<button>`'s `value` is form data, never shown, so it is not checked. Match the leak terms as whole words, case insensitive, on that text only.
- **Fixtures** (CKAN factories, every title and name free of leak terms, for example "Test Theme", "Test Platform", "Test Project"): one Theme (organization of type `theme`), one Platform (group), one Project in both with one resource, a user with the `editor` role on the Theme, and a user with the `admin` role on the Theme for the members page.
- **Plugins and locale**: `@pytest.mark.ckan_config("ckan.plugins", ...)` with the same plugin list as `CKAN__PLUGINS` (including `icipecustomization`, `stats`, the scheming plugins) and `with_plugins`; set config only through markers, never mid test (translations are cached per app). Also set `ckan.site_intro_text` (and `ckan.site_about`, if `/about` is ever added to the page set) to a neutral value such as "Test intro." through the `ckan_config` marker, the way production sets them in `/ckan-admin/config`; otherwise `/` renders CKAN's placeholder "Welcome to CKAN" text and fails AC-4. Render other locales through the URL prefix (`/fr/group/`), with `ckan.locales_offered` unset.
- **Page set** (logged out unless noted): `/`, `/dataset/`, the Project page, its Platforms tab (`/dataset/groups/<name>`), its resource page, `/dataset/resources/<name>` and `/dataset/edit/<name>` (Theme editor), `/dataset/new` (Theme editor), `/theme/`, the Theme page, the Theme members page (Theme admin), `/group/`, the Platform page, `/stats`, `/user/login`, `/user/register`, the editor's user page, `/dashboard/datasets` (Theme editor), and a 404.

**Critical test scenarios**:
- Happy path: as a logged out visitor in `en`, `/group/` shows "Platforms", "N platforms found" (N from the fixtures), "What are Platforms?" and Platform cards with "N Projects", verifies **AC-2**, **AC-3**.
- Leak sweep: the page set in `en`; no leak term in the extracted text, verifies **AC-1**, **AC-4**, **AC-9**, **AC-12**.
- Locale: the page set in `fr` shows "Platforms" and "Themes", no `Groupes` / `Organisations` / `Jeux de données`, verifies **AC-5**, **AC-9**.
- Plural safety: on the Platform card with 2 members, the members line in `fr`, `ja` and `ru` equals core's own `ngettext` result for that locale, verifies **AC-5**.
- Catalog integrity: `build_catalogs.py --check` passes on the committed files; it fails after changing a msgstr without rebuilding, after editing a `.mo` plural header, and with a misspelt source msgid; every core locale directory loads a non empty catalog of our domain, verifies **AC-10**.
- API errors: `package_collaborator_create` (with `ckan.auth.allow_dataset_collaborators` on) for a missing id returns "Project not found", verifies **AC-4**. (`package_show` answers a bare "Not found", so it cannot prove this.)
- Email: render `emails/invite_user.txt` with `group_type` `theme` and `group`; the body names "Theme" and "Platform", verifies **AC-6**.
- Config text: set a custom intro in `ckan.site_intro_text`; the home page shows it unchanged, verifies **AC-11**.

## Build plan

Build approach: none recorded in `AGENTS.md`, so this plan assumes Tracer Bullet (prove the whole mechanism on one string, then widen).

1. Thin thread: make the plugin implement `ITranslation` (`DefaultTranslation` from `ckan.lib.plugins`); add the source `.po` with one entry (`Groups` → `Platforms`); write `scripts/build_catalogs.py` (`build`, `--check`, `--candidates`, placeholder check, per locale plural header); build and commit the `.mo` files. Confirm in the browser that `/group/` shows "Platforms" in `en` and `fr`, and that a `fr` plural string is unchanged. Satisfies **AC-2** (breadcrumb), **AC-5**.
2. Template overrides: the two `helper.html` sidebars, the `datasets` block in `group_item.html` and `organization_item.html`, `snippets/search_result_text.html`, and `emails/invite_user.txt`, all with new msgids. Satisfies **AC-1**, **AC-2**, **AC-3**, **AC-6**, **AC-8**.
3. Full catalog: run `--candidates`, write every msgstr by the catalog rules (including "CKAN API", "CKAN Data API" and the `stats` strings), rebuild, and run until `--candidates` returns nothing. Satisfies **AC-4**, **AC-5**, **AC-7**.
4. Scheming labels: grep `ckan/schemas/ckan_dataset.yaml` and `theme.yaml` for the leak terms in `label`, `help_text` and `form_placeholder`; reword only those texts (the `name` placeholder, the two visibility choice labels), never `value`s; then `bin/reload`. Satisfies **AC-12**, **AC-4**.
5. Leak guard: add `tests/test_wording.py` as described in *Leak guard test* and *Critical test scenarios*; run it with the existing dev container test command. Once, run `ckan translation js` in the dev container and confirm it does not fail with our `en` `.po` present. Satisfies **AC-9**, **AC-10**, **AC-5**, **AC-6**, **AC-11**.
6. Manual pass: click through the in scope pages in `en` and one more locale, and fix anything the test page set missed (add that page to the test). Satisfies **AC-4**, **AC-5**.
7. Ship and sweep production: rebuild the prod image (`ckan/Dockerfile` copies the extension, `.mo` files included). Then run a read only `curl` sweep of the public pages on `data.icipe.org` (home, `/dataset/`, one Project page, `/theme/`, one Theme page, `/group/`, one Platform page, `/stats`, `/user/login`, and `/fr/group/`), grepping the visible text for the leak terms. Use no filtered search URLs (Anubis challenges them, spec 0001). If a response is the Anubis challenge page, record that page as "not checked", never as a pass. Satisfies **AC-1** to **AC-5**, **AC-7**, **AC-12** on production.

## Deviations from the design (as built)

Found during build and review (2026-12-15). The sections above already reflect them; this list records what changed and why.

- **Tagalog hidden** (AC-5, Configuration): Babel reads the core locale `tl` as `fil_PH`, so no catalog for it ever loads (neither CKAN's nor ours) and `/tl/` showed raw CKAN English. `tl` is hidden from the footer picker with `CKAN__LOCALES_FILTERED_OUT=tl` (`.env.example`; production `.env` updated by hand). `scripts/build_catalogs.py` skips it through a fixed `BABEL_SKIP` set, not by reading `.env`, so `--check` and the tests do not depend on `.env`.
- **`DefaultTranslation` import** (Plugin hook): imported from `ckan.lib.plugins`, because `ckan.plugins.toolkit` does not export it.
- **Button value** (AC-4, Leak guard test): only `input` buttons have their `value` checked. A `<button>`'s `value` is form data, never shown to the visitor.
- **API error test** (Critical test scenarios): uses `package_collaborator_create`, because `package_show` returns a bare "Not found" that never names the type.
- **AC-12 labels not rendered**: the visibility choices sit in the `restricted` resource field, which uses `subfields:`. Scheming renders only `repeating_subfields:`, so no form or page shows them today. The test checks the loaded schema (labels changed, values unchanged) and that the resource form never shows the old label. Whether to render this field is a possible future decision (see Follow-up).
- **Projects page title** (new override): `templates/package/search.html` overrides `{% block subtitle %}` so `/dataset/` reads plural "Projects"; core uses singular `_('Dataset')`, which the catalog turns into "Project".

## Consequences

**Positive**:
- One catalog reaches text that templates cannot (facets, flashes, API error messages, page titles), with no copied core templates for short strings.
- `--candidates` turns a CKAN upgrade into a short list of new strings to word, instead of a hunt.

**Negative / tradeoffs**:
- About 60 small generated binaries in git; each wording change means a rebuild and a commit. The stale catalog test guards drift but adds one more step to remember.
- Action API error messages change too (for example "Project not found"). API clients that match on message text would notice; field names and status codes do not change.
- Non English visitors see English icipe terms inside otherwise translated pages until a later translation pass.
- Three more full template copies (`helper.html` × 2 is small; `search_result_text.html`, `invite_user.txt`) to diff on each CKAN upgrade, adding to `package/base.html` and `user/read.html`.
- Shared msgids also change on admin pages, so sysadmins see a mix of icipe and CKAN wording there.

**Neutral**:
- Production picks up the catalogs with the next image rebuild, plus one `.env` key (`CKAN__LOCALES_FILTERED_OUT=tl`); no data change.
- Tagalog is no longer offered in the footer picker. It never worked: `/tl/` showed raw CKAN English.

## Follow-up

- [ ] `/sync`: add the catalog workflow (edit the source `.po`, run `build_catalogs.py`, commit `.mo`, `bin/reload`) to `ckan/src/ckanext-icipecustomization/AGENTS.md` and `docs/local-development.md`, and list the new full template copies under Gotchas.
- [ ] Later translation pass: add real `fr` (or other) msgstrs for the icipe msgids and the source entries. Only catalog work; no template changes needed (AC-8).
- [ ] Consider simplifying `package/base.html` and `user/read.html` once the catalog covers their wording, so fewer full core copies remain.
- [ ] Record a project build approach in `AGENTS.md` (this spec assumed Tracer Bullet).
- [ ] Possible future decision (`/architect`): should the `restricted` resource field render? It uses `subfields:`, which scheming ignores, so the AC-12 labels are never shown. Options: change it to `repeating_subfields:`, flatten it into plain fields, or remove it.
- [ ] `/sync`: list `templates/package/search.html` among the template overrides, and note `CKAN__LOCALES_FILTERED_OUT=tl` (and why) in the extension's `AGENTS.md`.
- [ ] `/sync`: record in the extension's `AGENTS.md` that after any CKAN image bump (even a patch release, which can reword msgids) you run `build_catalogs.py --candidates` and `--check` and reword what they list.
