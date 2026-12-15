# Verify: icipe wording across the portal · spec 0002 · updated 2026-12-15
_Steps derived from spec 0002 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Dev runs on `http://localhost:5000`. Production is `https://data.icipe.org` (read only checks; avoid filtered search URLs, Anubis challenges them, spec 0001; a challenge page counts as "not checked", never as a pass).

## UI / manual
- [x] Open `/theme/` → sidebar "What are Themes?" with the AC-1 text; count line "N themes found" (N = number of Themes; "1 theme found" for one) → AC-1
- [ ] Open the Theme create page (`/theme/new`, logged in) → same sidebar heading and text → AC-1
- [x] Open `/group/` → breadcrumb "Platforms", "N platforms found", placeholder "Search platforms...", sidebar "What are Platforms?" with the AC-2 text → AC-2
- [ ] Search `/group/?q=<part of a title>` → `N platform(s) found for "<q>"`; a query with no match → `No platforms found for "<q>"` → AC-2
- [x] Theme and Platform cards → "1 Project", "N Projects" or "0 Projects", never "Dataset" → AC-3
- [x] `/dataset/` → page title "Projects" (plural); "N projects found"; facet titles read Themes, Platforms (no Organizations, Groups) → AC-4
- [ ] Log in as a Theme editor; open `/dataset/new` and a Project's edit form → labels, help text, buttons show Project / Theme / Platform only; URL placeholder reads "eg. smart-army-worm-surveillance" → AC-4
- [ ] Delete a test Project (or trigger any flash message) → the flash says "Project", not "Dataset" → AC-4
- [x] Switch the footer language to Français → `/fr/group/` breadcrumb reads "Platforms" (not "Groupes"), cards "N Projects", members line as core's fr catalog gives it → AC-5
- [x] Footer language picker no longer lists Tagalog (`tl`); Français, Deutsch and the others are still there → AC-5 (tl hidden by `CKAN__LOCALES_FILTERED_OUT=tl`)
- [ ] The API note on `/dataset/` reads API ("access this registry using the API"), not "CKAN API" → AC-7
- [ ] Home intro and `/about` show the text set in `/ckan-admin/config`, unchanged → AC-11
- [ ] Invite a new user to a Theme (`/theme/member_new/<theme>`, admin) → email body says "You have been added to the Theme <title>"; to a Platform → "the Platform <title>" → AC-6
- [ ] As sysadmin, check `/ckan-admin` still works; mixed icipe and CKAN wording there is accepted (spec Consequences) → scope boundary

## Commands
- [ ] `bin/compose exec -u "$(id -u)" ckan-dev python /srv/app/src_extensions/ckanext-icipecustomization/scripts/build_catalogs.py --check` → `ok: 57 catalogs match the source .po (163 entries)` → AC-10
- [ ] `bin/compose exec -u "$(id -u)" ckan-dev python /srv/app/src_extensions/ckanext-icipecustomization/scripts/build_catalogs.py --candidates` → `0 candidates` → AC-4, AC-5, AC-7
- [ ] Rebuild with no source change, then `git status` → no `.mo` file changed (deterministic build) → AC-10
- [ ] Run the extension tests against the test database (never the dev one): `bin/compose exec ckan-dev bash -c 'cd /srv/app/src_extensions/ckanext-icipecustomization && CKAN_SQLALCHEMY_URL=${CKAN_SQLALCHEMY_URL%/*}/ckan_test CKAN_SITE_ID=ckan_test CKAN_REDIS_URL=redis://redis:6379/2 python -m pytest --ckan-ini=test.ini ckanext/icipecustomization/tests'` → 29 passed → AC-1 to AC-12
- [ ] Same command without the three variables → stops with "Refusing to run against database 'ckandb'" (guard protects dev data)
- [ ] `bin/ckan translation js` → `JS translation build: SUCCESS` → build plan task 5
- [x] Production, after deploy: `curl -s https://data.icipe.org/group/ | grep -o 'What are [A-Za-z]*?'` → `What are Platforms?` → AC-2
- [x] Production sweep: fetch `/`, `/dataset/`, one Project page, `/theme/`, one Theme page, `/group/`, one Platform page, `/stats`, `/user/login`, `/fr/group/`; visible text contains none of CKAN, dataset(s), organization(s), group(s) (for `/fr/`, also Groupe(s), Organisation(s), Jeu(x) de données) → AC-1 to AC-5, AC-7, AC-12

## Value sourcing checks
- [ ] Renamed core string: change one msgstr in the source `.po` without rebuilding → `--check` fails "stale"; rebuild → passes; the page shows the new text after `bin/reload` → source `.po` entry
- [ ] Locale list: `ls ckan/src/ckanext-icipecustomization/ckanext/icipecustomization/i18n` → `en` plus exactly the folder names in core's i18n folder (`pt_BR`, `sr_Latn`, `zh_Hans_CN` spelled as core spells them) → core i18n directory names
- [ ] Plural header: in `fr`, `ja` and `ru`, a Platform card with 2 or more members shows exactly what core's catalog returns for that count (test `test_core_plurals_follow_core_catalog`, `test_merged_plural_function_is_core`) → core `Plural-Forms` per locale
- [ ] Card count `n`: add a Project to an empty Platform → its card changes from "0 Projects" to "1 Project"; add a second → "2 Projects" → `package_count`
- [ ] Search count wording by `type`: `/dataset/` says projects, `/group/` platforms, `/theme/` themes → snippet `type` param
- [ ] Invite email label: invite to a Theme, then to a Platform, in `en` and with the site in `fr` → "Theme" / "Platform" both times (mailer's `_('organization')` / `_('group')` arrive as `theme` / `platform` via the catalog) → `group_type`
- [ ] Sidebar texts: compare `/theme/` and `/group/` sidebars word for word with AC-1 and AC-2 → literal msgids in the override templates
- [ ] Leak guard counts: the test expects "1 theme found" and "2 platforms found" from its fixtures (1 Theme, 2 Platforms) → fixture counts

## Acceptance-criteria coverage
- AC-1 … `/theme/` steps, `test_themes_list`, leak sweep
- AC-2 … `/group/` steps, `test_platforms_list`, production grep
- AC-3 … card step, `test_platforms_list`, `test_themes_list`
- AC-4 … `/dataset/` and form steps, `test_projects_page_title_is_plural`, flash step, `test_no_ckan_wording_on_public_pages`, `test_api_error_says_project`, `--candidates`
- AC-5 … Français step, `tl` picker step, `test_platforms_list_in_french_keeps_icipe_terms`, plural tests, `fr` leak sweep
- AC-6 … invite email step, `test_invite_email_names_theme_and_platform`
- AC-7 … API note step, `test_projects_page_api_note_reads_api`
- AC-8 … code review: all new text in `_()`, `ungettext()` or `{% trans %}` (templates under `templates/`)
- AC-9 … `test_no_ckan_wording_on_public_pages` in `en` and `fr`
- AC-10 … `--check`, deterministic rebuild, `test_check_fails_on_*`, `test_every_core_locale_loads_our_catalog`
- AC-11 … home and about step, `test_home_shows_configured_intro`, `--check` refuses placeholder home msgids
- AC-12 … `test_visibility_choice_labels` (schema labels, values unchanged)
