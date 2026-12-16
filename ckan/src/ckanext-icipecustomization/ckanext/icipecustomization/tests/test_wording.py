"""Leak guard for the icipe wording (spec 0002).

Renders the public pages in `en` and `fr` and fails on any CKAN wording
(CKAN, dataset, organization, group), and checks that the compiled catalogs
match their source. A CKAN upgrade that brings the old words back fails here.

These tests write to the database. Run them against the test database, never
your dev data (the container's CKAN_SQLALCHEMY_URL points at the dev one):

    bin/compose exec ckan-dev bash -c 'cd /srv/app/src_extensions/ckanext-icipecustomization && CKAN_SQLALCHEMY_URL=${CKAN_SQLALCHEMY_URL%/*}/ckan_test CKAN_SITE_ID=ckan_test CKAN_REDIS_URL=redis://redis:6379/2 python -m pytest --ckan-ini=test.ini ckanext/icipecustomization/tests'
"""
import gettext
import importlib.util
import os
import re
import shutil

import pytest
from bs4 import BeautifulSoup

from ckan.lib.i18n import get_ckan_i18n_dir
from ckan.plugins import toolkit
from ckan.tests import factories

import ckanext.icipecustomization.plugin as plugin

# Same list as CKAN__PLUGINS, minus envvars: config comes from the markers
# below, not from the container's environment.
PLUGINS = (
    "scheming_datasets scheming_groups scheming_organizations "
    "scheming_nerf_index resource_proxy geo_view geojson_view wmts_view "
    "shp_view gallery pdf_view stats text_view image_view icipecustomization"
)

pytestmark = [
    pytest.mark.ckan_config("ckan.plugins", PLUGINS),
    pytest.mark.ckan_config(
        "scheming.dataset_schemas", "file:///srv/app/schemas/ckan_dataset.yaml"),
    pytest.mark.ckan_config(
        "scheming.organization_schemas", "file:///srv/app/schemas/theme.yaml"),
    pytest.mark.ckan_config("scheming.presets", "ckanext.scheming:presets.json"),
    pytest.mark.ckan_config("scheming.dataset_fallback", "false"),
    pytest.mark.ckan_config("ckan.default.organization_type", "theme"),
    # Set the way production sets them in /ckan-admin/config (AC-11).
    pytest.mark.ckan_config("ckan.site_title", "icipe Data Portal"),
    pytest.mark.ckan_config("ckan.site_intro_text", "Test intro."),
    pytest.mark.ckan_config("ckan.auth.create_user_via_web", "true"),
    # Rendering /user/register needs public sign up on, which the download
    # gate refuses to start with (spec 0004, AC-15). Turn the gate off here;
    # the challenge page gets its own leak check with the gate on.
    pytest.mark.ckan_config("ckanext.icipe.download_gate.enabled", "false"),
    pytest.mark.usefixtures("with_plugins"),
]

LEAK_EN = r"ckan|datasets?|organi[sz]ations?|groups?"
LEAK_FR = LEAK_EN + r"|groupes?|organisations?|jeux? de données"

ATTRS = ("title", "placeholder", "alt", "aria-label")


# -- helpers ----------------------------------------------------------------

def visible_text(html):
    """The text a visitor sees (AC-4): text nodes outside script, style and
    noscript, the title, a few attributes, and the value of input buttons
    (shown as their label). A <button>'s value is never shown: it is form
    data, like save=go-dataset-complete. URLs are out of scope (/dataset/
    stays), so URL tokens are dropped."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    parts = [soup.get_text(" ")]
    for tag in soup.find_all(True):
        parts += [tag[a] for a in ATTRS if tag.get(a)]
        is_input_button = tag.name == "input" and tag.get("type") in (
            "submit", "button", "reset")
        if is_input_button and tag.get("value"):
            parts.append(tag["value"])
    text = " ".join(" ".join(parts).split())
    # Only whole tokens that start a URL; "Themes/Datasets" is still text.
    return re.sub(r"(?<!\S)(https?://|/)\S*", " ", text)


def leaks(text, pattern):
    out = []
    for m in re.finditer(r"\b(%s)\b" % pattern, text, re.I):
        out.append(text[max(0, m.start() - 40):m.end() + 40])
    return out


def get(app, url, user=None, status=None):
    headers = {"Authorization": user["token"]} if user else {}
    res = app.get(url, headers=headers, status=status)
    return res.body if hasattr(res, "body") else res.get_data(as_text=True)


def load_build_script():
    # plugin.py -> icipecustomization -> ckanext -> extension root
    root = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(plugin.__file__))))
    path = os.path.join(root, "scripts", "build_catalogs.py")
    spec = importlib.util.spec_from_file_location("build_catalogs", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- fixtures ---------------------------------------------------------------

@pytest.fixture(scope="module", autouse=True)
def refuse_dev_database():
    """clean_db wipes the database: never let it touch dev data."""
    url = toolkit.config.get("sqlalchemy.url") or ""
    name = url.rsplit("/", 1)[-1].split("?")[0]
    if not name.endswith("_test"):
        pytest.exit("Refusing to run against database %r: point "
                    "CKAN_SQLALCHEMY_URL at a *_test database (see the "
                    "module docstring)." % name, returncode=2)


def _user(name, **kw):
    user = factories.User(name=name, fullname=name.title(), **kw)
    user["token"] = factories.APIToken(user=user["name"])["token"]
    return user


@pytest.fixture
def portal(clean_db, clean_index):
    """One Theme, two Platforms, one Project with one resource; neutral
    titles so only CKAN's own wording can leak."""
    editor = _user("test-editor", about="A test user.")
    admin = _user("theme-admin", about="A test user.")
    helper_a = _user("helper-a")
    helper_b = _user("helper-b")
    theme = factories.Organization(
        type="theme", name="test-theme", title="Test Theme",
        description="A test theme.",
        users=[{"name": editor["name"], "capacity": "editor"},
               {"name": admin["name"], "capacity": "admin"}])
    platform = factories.Group(
        name="test-platform", title="Test Platform",
        description="A test platform.",
        users=[{"name": helper_a["name"], "capacity": "member"},
               {"name": helper_b["name"], "capacity": "member"}])
    empty_platform = factories.Group(
        name="field-platform", title="Field Platform",
        description="Another test platform.")
    project = factories.Dataset(
        name="test-project", title="Test Project", notes="A test project.",
        owner_org=theme["id"], groups=[{"id": platform["id"]}])
    resource = factories.Resource(
        package_id=project["id"], name="Test data",
        description="Test data file.", url="http://example.com/data.csv",
        format="CSV")
    return {
        "editor": editor, "admin": admin, "theme": theme,
        "platform": platform, "empty_platform": empty_platform,
        "project": project, "resource": resource,
    }


def page_set(p):
    """The in scope pages (spec 0002, Leak guard test): (path, user)."""
    name, rid = p["project"]["name"], p["resource"]["id"]
    return [
        ("/", None),
        ("/dataset/", None),
        ("/dataset/%s" % name, None),
        ("/dataset/groups/%s" % name, None),
        ("/dataset/%s/resource/%s" % (name, rid), None),
        ("/dataset/resources/%s" % name, p["editor"]),
        ("/dataset/edit/%s" % name, p["editor"]),
        ("/dataset/new", p["editor"]),
        # Not in the spec's list: the resource form holds the visibility
        # choices of AC-12.
        ("/dataset/%s/resource/new" % name, p["editor"]),
        ("/theme/", None),
        ("/theme/%s" % p["theme"]["name"], None),
        ("/theme/members/%s" % p["theme"]["name"], p["admin"]),
        ("/group/", None),
        ("/group/%s" % p["platform"]["name"], None),
        ("/stats", None),
        ("/user/login", None),
        ("/user/register", None),
        ("/user/%s" % p["editor"]["name"], None),
        ("/dashboard/datasets", p["editor"]),
        ("/dataset/no-such-project", None),
    ]


# -- leak sweep (AC-1, AC-4, AC-5, AC-9, AC-12) -----------------------------

@pytest.mark.parametrize("locale, pattern", [("en", LEAK_EN), ("fr", LEAK_FR)])
def test_no_ckan_wording_on_public_pages(app, portal, locale, pattern):
    prefix = "" if locale == "en" else "/" + locale
    found = {}
    for path, user in page_set(portal):
        status = 404 if path.startswith("/dataset/no-such") else 200
        text = visible_text(get(app, prefix + path, user, status=status))
        hits = leaks(text, pattern)
        if hits:
            found[prefix + path] = hits[:5]
    assert not found, "CKAN wording leaked:\n%s" % "\n".join(
        "%s: %s" % (k, v) for k, v in found.items())


# -- specific wording (AC-1, AC-2, AC-3, AC-4, AC-12) ------------------------

def test_themes_list(app, portal):
    text = visible_text(get(app, "/theme/"))
    assert "What are Themes?" in text
    assert ("Themes are icipe's main research areas. Every project belongs "
            "to one Theme, so you can browse all of icipe's work in an area "
            "such as plant or human health.") in text
    assert "1 theme found" in text
    assert "1 Project" in text


def test_platforms_list(app, portal):
    text = visible_text(get(app, "/group/"))
    assert "Platforms" in text
    assert "2 platforms found" in text
    assert "Search platforms..." in text
    assert "What are Platforms?" in text
    assert ("Platforms are the specialist units that support icipe's "
            "research across all Themes. A project can be linked to more "
            "than one Platform.") in text
    assert "1 Project" in text and "0 Projects" in text
    query = visible_text(get(app, "/group/?q=field"))
    assert '1 platform found for "field"' in query
    none = visible_text(get(app, "/group/?q=nothing-here"))
    assert 'No platforms found for "nothing-here"' in none


def test_platforms_list_in_french_keeps_icipe_terms(app, portal):
    text = visible_text(get(app, "/fr/group/"))
    assert "Platforms" in text
    assert not leaks(text, r"groupes?")


def test_projects_search_count(app, portal):
    assert "1 project found" in visible_text(get(app, "/dataset/"))


def test_visibility_choice_labels(app, portal):
    """The choices live in the schema's `restricted` resource field. It uses
    `subfields:` (scheming renders only `repeating_subfields:`), so no page
    shows them today: check the loaded schema, and that the resource form
    never shows the old label."""
    from ckan.tests import helpers
    schema = helpers.call_action(
        "scheming_dataset_schema_show", type="dataset")
    restricted = next(f for f in schema["resource_fields"]
                      if f["field_name"] == "restricted")
    level = next(f for f in restricted["subfields"]
                 if f["field_name"] == "level")
    choices = {c["value"]: c["label"] for c in level["choices"]}
    # Labels reworded; stored values unchanged, so no migration.
    assert choices["any_organization"] == "Any Theme Members (Trusted Users)"
    assert choices["same_organization"] == "Same Theme Members"
    url = "/dataset/%s/resource/new" % portal["project"]["name"]
    assert "Organization Members" not in get(app, url, portal["editor"])


def test_projects_page_api_note_reads_api(app, portal):
    """AC-7: the icipe footer has no API link; the API is named in the note
    under the /dataset/ results, which must read "API", never "CKAN"."""
    soup = BeautifulSoup(get(app, "/dataset/"), "html.parser")
    link = soup.find("a", href=re.compile(r"/api/3/?$"))
    assert link is not None and link.get_text(strip=True) == "API"
    note = link.find_parent("small")
    assert note is not None and not leaks(note.get_text(" "), r"ckan")


def test_projects_page_title_is_plural(app, portal):
    title = BeautifulSoup(get(app, "/dataset/"), "html.parser").title
    assert title.get_text().split(" - ")[0].strip() == "Projects"


# -- plural safety (AC-5) ---------------------------------------------------

@pytest.mark.parametrize("locale", ["fr", "ja", "ru"])
def test_core_plurals_follow_core_catalog(app, portal, locale):
    """Our catalog's plural header becomes the locale's plural function, so
    a core plural must render exactly what core's own catalog returns."""
    from ckan.tests import helpers
    core = gettext.translation("ckan", get_ckan_i18n_dir(), [locale])
    counts = {g["name"]: g["member_count"] for g in helpers.call_action(
        "group_list", all_fields=True, include_member_count=True)}
    n = counts[portal["platform"]["name"]]
    expected = core.ngettext(
        "{num} Member", "{num} Members", n).format(num=n)
    text = visible_text(get(app, "/%s/group/" % locale))
    assert expected in text


@pytest.mark.parametrize("locale", ["fr", "ja", "ru"])
def test_merged_plural_function_is_core(app, locale):
    """The plural function CKAN uses for the locale (copied from our .mo,
    merged last) picks the same form as core's for every count."""
    import flask_babel
    core = gettext.translation("ckan", get_ckan_i18n_dir(), [locale])
    environ = {"CKAN_LANG": locale, "CKAN_LANG_IS_DEFAULT": False}
    with app.flask_app.test_request_context(
            "/%s/" % locale, environ_base=environ):
        flask_babel.refresh()
        merged = flask_babel.get_translations()
        assert str(flask_babel.get_locale()) == locale
        assert merged.gettext("Groups") == "Platforms"
        assert [merged.plural(n) for n in range(121)] == [
            core.plural(n) for n in range(121)]


# -- API errors (AC-4) ------------------------------------------------------

@pytest.mark.ckan_config("ckan.auth.allow_dataset_collaborators", "true")
def test_api_error_says_project(app, portal):
    """package_show answers a missing id with a bare "Not found"; this
    action is one that names the type ("Dataset not found" in core)."""
    sysadmin = factories.SysadminWithToken()
    res = app.post(
        "/api/3/action/package_collaborator_create",
        json={"id": "no-such-project", "user_id": portal["editor"]["id"],
              "capacity": "editor"},
        headers={"Authorization": sysadmin["token"]}, status=404)
    message = res.json["error"]["message"]
    assert "Project not found" in message
    assert not leaks(message, LEAK_EN)


# -- invite email (AC-6) ----------------------------------------------------

def test_invite_email_names_theme_and_platform(app, portal):
    from ckan import model
    from ckan.lib.mailer import get_invite_body
    user = model.User.get(portal["editor"]["name"])
    with app.flask_app.test_request_context("/"):
        theme_body = get_invite_body(user, portal["theme"], "editor")
        platform_body = get_invite_body(user, portal["platform"], "member")
    assert "You have been added to the Theme Test Theme" in theme_body
    assert "You have been added to the Platform Test Platform" in platform_body
    for body in (theme_body, platform_body):
        assert not leaks(body, LEAK_EN), body


# -- config text untouched (AC-11) ------------------------------------------

def test_home_shows_configured_intro(app, portal):
    text = visible_text(get(app, "/"))
    assert "Test intro." in text
    assert "Welcome to" not in text


# -- catalogs (AC-10) -------------------------------------------------------

@pytest.fixture
def catalogs(tmp_path, monkeypatch):
    """The build script, pointed at a copy of i18n/ we can break."""
    script = load_build_script()
    copy = tmp_path / "i18n"
    shutil.copytree(script.I18N_DIR, copy)
    monkeypatch.setattr(script, "I18N_DIR", str(copy))
    monkeypatch.setattr(script, "SOURCE_PO", str(
        copy / "en" / "LC_MESSAGES" / (script.DOMAIN + ".po")))
    return script


def test_committed_catalogs_pass_check():
    assert load_build_script().cmd_check() == 0


def test_no_uncovered_core_strings():
    assert load_build_script().cmd_candidates() == 0


def test_check_fails_on_stale_mo(catalogs):
    po = catalogs.SOURCE_PO
    text = open(po, encoding="utf-8").read()
    text = text.replace('msgstr "Platforms"', 'msgstr "Platforms!"', 1)
    open(po, "w", encoding="utf-8").write(text)
    assert catalogs.cmd_check() == 1


def test_check_fails_on_wrong_plural_header(catalogs):
    pairs, _ = catalogs.read_source()
    catalogs.write_mo(catalogs.mo_path("fr"), pairs, "fr",
                      "nplurals=2; plural=(n != 1);")
    assert catalogs.cmd_check() == 1


def test_check_fails_on_misspelt_msgid(catalogs):
    po = catalogs.SOURCE_PO
    text = open(po, encoding="utf-8").read()
    text = text.replace('msgid "Groups"', 'msgid "Groupz"', 1)
    open(po, "w", encoding="utf-8").write(text)
    catalogs.cmd_build()
    assert catalogs.cmd_check() == 1


def test_every_core_locale_loads_our_catalog():
    from babel.core import Locale
    from babel.support import Translations
    script = load_build_script()
    for locale in script.core_locales():
        if locale in script.BABEL_SKIP:
            continue
        loaded = Translations.load(
            script.I18N_DIR, [Locale.parse(locale)], script.DOMAIN)
        assert isinstance(loaded, Translations) and loaded._catalog, locale
        assert loaded.gettext("Groups") == "Platforms", locale
