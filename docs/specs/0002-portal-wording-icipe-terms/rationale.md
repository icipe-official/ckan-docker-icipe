# 0002. Replace CKAN wording with icipe terms: rationale

## Context

The portal presents datasets as Projects, organizations as Themes and groups as Platforms, but only where the icipe extension already overrides a template (header, Project breadcrumbs and create flow, user page). Everything else still shows CKAN's defaults: the Themes and Platforms sidebars ("What are Organizations?", "You can use CKAN Groups…"), the Platforms breadcrumb and search line ("Groups", "2 groups found"), card counts ("12 Datasets"), search facet titles, flash messages and page titles.

The text comes from three places, and each needs a different reach:
- **Hardcoded template text**: the two sidebar snippets, card counts, search count lines and the invite email body.
- **`humanize_entity_type`** (a helper that names a type for titles and buttons): it returns `None` for the default types `dataset` and `group`, so templates fall back to `_('Datasets')` / `_('Groups')`. It already says "Themes" because the organization type is `theme` (scheming `theme.yaml`).
- **Python `_()` strings**: facet titles, flash messages, API errors. No template can reach these.

Three constraints shaped the choice:
- **Languages**: the footer offers about 60 locales (`ckan.locales_offered` is empty) and must keep doing so. The icipe terms must show in English in every locale, the way `_('Themes')` already falls back today, until a later translation pass.
- **Plural rules**: CKAN merges extension catalogs after core, then copies the plural function of the last catalog merged onto the whole locale (`flask_babel` `Domain.get_translations`, the `translations.plural = catalog.plural` workaround). French core uses `nplurals=3`; an English header merged last would break French plurals site wide.
- **Shipping**: prod copies the extension into the image at build time; dev mounts `ckan/src` at runtime, and the `Dockerfile.dev` build context (`ckan/`) does not include it, so a dev image build step cannot compile anything.

## Options considered

### Option 1: Hybrid, override catalog per locale plus a few templates (chosen)

One English source `.po`, compiled for `en` and every core locale with that locale's own plural header. Template overrides only where text is prose or plural.

**Pros**: reaches Python strings; few copied templates; English fallback in every locale; core plurals intact; `--candidates` makes upgrades cheap.
**Cons**: about 60 generated binaries in git; a build script to own; API error messages change.

### Option 2: Template overrides only

Override every template that shows a leak.

**Pros**: no translation machinery; each change visible in one template.
**Cons**: cannot reach facet titles, flash messages or API errors; many full core copies to diff on every upgrade.

### Option 3: Catalog only

Put everything in the catalog, sidebars and plurals included.

**Pros**: no template overrides at all.
**Cons**: sidebar msgids are long `{% trans %}` blocks that break silently when CKAN rewords them; plural entries cannot be correct in locales with other plural rules; no room for icipe specific sidebar text.

### Option 4: Scheming group type `platform` plus catalog

A scheming group type so `humanize_entity_type` says "Platforms" by itself.

**Pros**: mirrors how Themes already work.
**Cons**: changes `/group/` URLs to `/platform/` and needs a data migration of the 8 production groups; still needs the catalog for "Datasets", facets and flashes.

### Shipping sub choice

Committed generated `.mo` (chosen) beat a prod `RUN` step plus a dev entrypoint hook (two code paths, and the hook would try to write into a read only source tree in prod) and a prod `RUN` step plus a manual dev command (a fresh dev setup would show CKAN wording until someone runs it).

## Rationale

Option 1 is the only one that reaches Python built strings, which make up about a third of the leaks (55 of 171 public strings), while keeping copied templates few. The language constraint rules out a plain `en` catalog: shipping the same pairs per locale gives the English fallback the engineer asked for, and taking each locale's plural header from core keeps the merge from rewriting plural rules. That same constraint is why plural strings go to templates with new msgids: gettext falls back to the English singular or plural by `n` when a msgid is missing, which is correct in every locale. The engineer chose the hybrid, all locales, public pages only, committed `.mo`, "API" labels with doc links kept, the generic Theme text, the short Platform text and a pytest leak guard.

Option 4 solves only one third of the vocabulary and costs a URL change, so it is not worth it now.

## String inventory (2026-12-15, CKAN 2.11 dev container)

Core `ckan.pot` has 1,122 messages. Messages containing a leak term: `CKAN` 17, `dataset` 100, `organization` 61, `group` 67 (with overlap). Leaving out `admin/`, `example_*` and disabled core plugins leaves **171 public messages: 116 from templates, 55 from Python**.

Plural messages (all go to template overrides, none in the catalog):

| msgid (singular form) | Template |
|---|---|
| `{num} Dataset` | `group/snippets/group_item.html`, `organization/snippets/organization_item.html` |
| `{number} dataset found` / `… for "{query}"` | `snippets/search_result_text.html` |
| `{number} group found` / `… for "{query}"` | `snippets/search_result_text.html` |
| `{number} organization found` / `… for "{query}"` | `snippets/search_result_text.html` |

Public messages naming CKAN: `CKAN API`, `CKAN Association` and `Powered by … CKAN` (core footer, already replaced by the icipe footer), the two sidebar paragraphs, `A CKAN Dataset is a collection…` (`package/base_form_page.html`), `Your profile lets other CKAN users know…` (`user/edit.html`), `CKAN Data API` and its doc link sentence (datastore, not enabled today), `Welcome to CKAN` and the placeholder intro and about text (`home/snippets/`, shown only when the admin config is empty; production has config values, so no override).

Plugins: scheming has 8 such `_()` calls (`Create Organization`, `Dataset not found`, `Save Group` and similar); gallery, geoview and pdfview have none. The core `stats` plugin is enabled and its public `/stats` template has 28 `_()` calls, several with leak terms ("Largest Groups"); found by the cross check, so `stats` joined the inclusion rule. Scheming YAML: `ckan_dataset.yaml` visibility choices are labelled "Any Organization Members (Trusted Users)" and "Same Organization Members" (values `any_organization`, `same_organization` stay unchanged). Scheming has no catalog of its own, so these msgids resolve through the core domain and our catalog. Core JavaScript has no such strings.

Emails: `invite_user.txt` prints the raw `{{ group_type }}`; `reset_password.txt` and both subjects have no leak terms.

French core translations, used by the `fr` leak check: Datasets → "Jeux de données", Groups → "Groupes", Organizations → "Organisations".
