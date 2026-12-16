"""Download gate tests (spec 0004, docs/specs/0004-challenge-file-downloads).

Locks in the lasting checks from the build: the startup checks, the gate on
download and view URLs, the challenge and pass endpoints, the Cache-Control
header, and a leak guard for the challenge page with the gate on. The full
flow runs without a browser: the test fetches a challenge, solves it with
the altcha library, posts it with the page's CSRF token, then downloads.

What stays manual (verify.md, /check verify): the JS widget and the auto
download, previews inside the iframes, the cookies blocked and embed cases,
Redis paused (timing), and the production sweep.

These tests write to the database and to Redis. Run them against the test
database, never your dev data (same command as test_wording.py):

    bin/compose exec ckan-dev bash -c 'cd /srv/app/src_extensions/ckanext-icipecustomization && CKAN_SQLALCHEMY_URL=${CKAN_SQLALCHEMY_URL%/*}/ckan_test CKAN_SITE_ID=ckan_test CKAN_REDIS_URL=redis://redis:6379/2 python -m pytest --ckan-ini=test.ini ckanext/icipecustomization/tests'
"""
import base64
import json
import logging
import os
import re
import time
from urllib.parse import parse_qs, unquote, urlsplit

import altcha
import pytest
import redis
from bs4 import BeautifulSoup

from ckan.plugins import toolkit
from ckan.tests import factories, helpers

from ckanext.icipecustomization import download_gate as dg
from ckanext.icipecustomization.tests.test_wording import (
    LEAK_EN, LEAK_FR, leaks, visible_text)

HOST = "test.ckan.net"  # ckan.site_url in CKAN's test-core.ini
NO_STORE = "no-store, private"
INVALID = {"error": "invalid"}
LOGGER = "ckanext.icipecustomization.download_gate"

FILE_A = b"".join(b"row %04d,value\n" % i for i in range(100))  # 1500 bytes
FILE_B = b"b,c\n3,4\n"
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c63000100000500010d0a2db40000000049454e44"
    "ae426082")

pytestmark = [
    pytest.mark.ckan_config("ckan.plugins", "image_view icipecustomization"),
    # The gate is on by default; difficulty 1 keeps the Python solve fast.
    pytest.mark.ckan_config("ckanext.icipe.download_gate.difficulty", "1"),
    pytest.mark.usefixtures("with_plugins"),
]


# -- helpers ----------------------------------------------------------------

def gate_page(res):
    """The challenge page's working parts: CSRF token, challenge and pass
    URLs, the mode, and the parsed soup."""
    soup = BeautifulSoup(res.get_data(as_text=True), "html.parser")
    main = soup.find(attrs={"data-icipe-dl-gate": "page"})
    assert main is not None, "not the challenge page"
    return {
        "csrf": main["data-csrf-token"],
        "pass_url": main["data-pass-url"],
        "challenge_url": soup.find("altcha-widget")["challenge"],
        "mode": main["data-mode"],
        "soup": soup,
    }


def solve(client, challenge_url):
    res = client.get(challenge_url)
    assert res.status_code == 200, res.get_data(as_text=True)[:200]
    challenge = altcha.Challenge.from_dict(res.json)
    return altcha.Payload(challenge, altcha.solve_challenge(challenge)).to_base64()


def post_pass(client, page, payload, pass_url=None):
    return client.post(pass_url or page["pass_url"], data={"altcha": payload},
                       headers={"X-CSRFToken": page["csrf"]})


def earn_pass(client, url):
    """Load the challenge at url, solve it, post it. Returns the pass response."""
    res = client.get(url)
    assert res.status_code == 403
    page = gate_page(res)
    return post_pass(client, page, solve(client, page["challenge_url"]))


def pass_cookie(res):
    m = re.search(r"icipe_dl_pass=([^;]*)", " ".join(
        res.headers.getlist("Set-Cookie")))
    return m.group(1) if m else None


def signed_payload(rid, secret, expires_in=600):
    """A solved payload built outside the endpoint (for expired and badly
    signed cases)."""
    challenge = altcha.create_challenge(
        algorithm=dg.ALGORITHM, cost=1, expires_at=int(time.time()) + expires_in,
        data={"rid": rid}, hmac_secret=secret)
    return altcha.Payload(challenge, altcha.solve_challenge(challenge)).to_base64()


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


@pytest.fixture(autouse=True)
def clean_gate_keys():
    """Remove the gate's Redis keys before and after each test."""
    def wipe():
        client = dg.get_redis()
        for key in client.scan_iter("icipe:dlgate:*"):
            client.delete(key)
    wipe()
    yield
    wipe()


def _user(name, **kw):
    user = factories.User(name=name, **kw)
    user["token"] = factories.APIToken(user=user["name"])["token"]
    return user


@pytest.fixture
def portal(create_with_upload):
    """A public project with two uploads (A, B), an external link, an image
    upload with a view, and a private project with an upload."""
    theme = factories.Organization(name="gate-theme")
    project = factories.Dataset(
        name="gate-project", owner_org=theme["id"], private=False)
    other = factories.Dataset(
        name="gate-other", owner_org=theme["id"], private=False)
    private = factories.Dataset(
        name="gate-private", owner_org=theme["id"], private=True)
    a = create_with_upload(FILE_A, "a.csv", package_id=project["id"],
                           name="Test file A", url="a.csv")
    b = create_with_upload(FILE_B, "b.csv", package_id=project["id"],
                           name="Test file B", url="b.csv")
    image = create_with_upload(PNG, "pic.png", package_id=project["id"],
                               name="Test picture", url="pic.png",
                               format="PNG")
    # CKAN usually adds a default image view on upload; reuse it if so.
    views = [v for v in helpers.call_action(
        "resource_view_list", id=image["id"]) if v["view_type"] == "image_view"]
    view = views[0] if views else helpers.call_action(
        "resource_view_create", resource_id=image["id"],
        view_type="image_view", title="Picture")
    link = factories.Resource(package_id=project["id"], name="Test link",
                              url="https://example.org/data.csv")
    secret = create_with_upload(b"x\n", "secret.csv", package_id=private["id"],
                                name="Secret upload name", url="secret.csv")
    return {"theme": theme, "project": project, "other": other,
            "private": private, "a": a, "b": b, "image": image,
            "view": view, "link": link, "secret": secret}


def dl(p, key, pkg=None, filename=None, prefix=""):
    pkg = pkg or p["project"]["name"]
    url = "%s/dataset/%s/resource/%s/download" % (prefix, pkg, p[key]["id"])
    return url + ("/" + filename if filename else "")


def view_url(p, prefix=""):
    return "%s/dataset/%s/resource/%s/view/%s" % (
        prefix, p["project"]["name"], p["image"]["id"], p["view"]["id"])


# -- check_settings, pure (AC-10, AC-11, AC-15) -----------------------------

SECRET = "s" * dg.MIN_SECRET_LENGTH


def settings_for(**overrides):
    config = {dg.KEY_SECRET: SECRET}
    config.update(overrides)
    return dg.check_settings(config)


def test_check_settings_defaults_with_a_secret():
    result, errors = settings_for()
    assert errors == []
    assert result == {"enabled": True, "secret": SECRET,
                      "pass_ttl": dg.DEFAULT_PASS_TTL,
                      "difficulty": dg.DEFAULT_DIFFICULTY}


def test_check_settings_unset_means_on():
    """AC-11 value sourcing: no enabled key means the gate is on."""
    result, errors = dg.check_settings({})
    assert result["enabled"] is True
    assert any(dg.KEY_SECRET in e for e in errors)


@pytest.mark.parametrize("value", ["false", "0", "no", False])
def test_check_settings_off_needs_nothing_else(value):
    result, errors = dg.check_settings({
        dg.KEY_ENABLED: value, dg.KEY_PASS_TTL: "abc",
        "ckan.auth.create_user_via_web": "true"})
    assert errors == []
    assert result["enabled"] is False


@pytest.mark.parametrize("secret", [None, "", "short", " " * 40,
                                    "s" * (dg.MIN_SECRET_LENGTH - 1)])
def test_check_settings_refuses_missing_or_short_secret(secret):
    """covers: AC-10"""
    _, errors = dg.check_settings({dg.KEY_SECRET: secret})
    assert len(errors) == 1 and dg.KEY_SECRET in errors[0]


def test_check_settings_strips_the_secret():
    result, errors = settings_for(**{dg.KEY_SECRET: "  %s  " % SECRET})
    assert errors == [] and result["secret"] == SECRET


@pytest.mark.parametrize("ttl", ["0", "59", "86401", "abc", "1.5", "-60",
                                 True, 0])
def test_check_settings_refuses_bad_pass_ttl(ttl):
    """covers: AC-10"""
    _, errors = settings_for(**{dg.KEY_PASS_TTL: ttl})
    assert len(errors) == 1 and dg.KEY_PASS_TTL in errors[0]


@pytest.mark.parametrize("ttl, expected", [
    ("60", 60), ("86400", 86400), (" 120 ", 120), (300, 300),
    ("", dg.DEFAULT_PASS_TTL), (None, dg.DEFAULT_PASS_TTL)])
def test_check_settings_accepts_pass_ttl(ttl, expected):
    result, errors = settings_for(**{dg.KEY_PASS_TTL: ttl})
    assert errors == [] and result["pass_ttl"] == expected


@pytest.mark.parametrize("difficulty", ["0", "-1", "abc", "2.5", 0])
def test_check_settings_refuses_bad_difficulty(difficulty):
    """covers: AC-10"""
    _, errors = settings_for(**{dg.KEY_DIFFICULTY: difficulty})
    assert len(errors) == 1 and dg.KEY_DIFFICULTY in errors[0]


@pytest.mark.parametrize("difficulty, expected", [
    ("1", 1), ("100000", 100000), ("", dg.DEFAULT_DIFFICULTY)])
def test_check_settings_accepts_difficulty(difficulty, expected):
    result, errors = settings_for(**{dg.KEY_DIFFICULTY: difficulty})
    assert errors == [] and result["difficulty"] == expected


@pytest.mark.parametrize("key", ["ckan.auth.create_user_via_web",
                                 "ckan.auth.create_user_via_api"])
def test_check_settings_refuses_public_account_creation(key):
    """covers: AC-15"""
    _, errors = settings_for(**{key: "true"})
    assert len(errors) == 1
    assert key in errors[0] and dg.SPEC_REF in errors[0]


def test_check_settings_reports_every_error_at_once():
    _, errors = dg.check_settings({
        dg.KEY_PASS_TTL: "0", dg.KEY_DIFFICULTY: "0",
        "ckan.auth.create_user_via_web": "true",
        "ckan.auth.create_user_via_api": "true"})
    assert len(errors) == 5


@pytest.fixture
def isolated_settings(monkeypatch):
    """Let configure() run without changing the live settings."""
    monkeypatch.setattr(dg, "settings", dict(dg.settings))
    monkeypatch.setattr(dg, "_redis_client", None)


def test_configure_refuses_to_start_naming_each_setting(isolated_settings):
    """covers: AC-10"""
    with pytest.raises(dg.DownloadGateConfigError) as err:
        dg.configure({dg.KEY_PASS_TTL: "abc"})
    message = str(err.value)
    assert "will not start" in message
    assert dg.KEY_SECRET in message and dg.KEY_PASS_TTL in message


def test_configure_off_logs_a_warning(isolated_settings, caplog):
    """covers: AC-11"""
    caplog.set_level(logging.WARNING, logger=LOGGER)
    dg.configure({dg.KEY_ENABLED: "false"})
    assert dg.settings["enabled"] is False
    assert any("icipe download gate: the download gate is OFF" in r.message
               for r in caplog.records)


# -- small pure helpers -----------------------------------------------------

@pytest.mark.parametrize("endpoint, mode", [
    ("resource.download", "download"),
    ("dataset_resource.download", "download"),
    ("project_resource.download", "download"),
    ("resource.view", "preview"),
    ("dataset_resource.view", "preview"),
    ("resource.read", None),
    ("dataset_resource.read", None),
    ("dataset.read", None),
    ("icipe_download_gate.challenge", None),
    ("api.action", None),
    ("", None),
    (None, None),
])
def test_gated_mode(endpoint, mode):
    """Endpoint match (verify.md value sourcing)."""
    assert dg._gated_mode(endpoint) == mode


@pytest.mark.parametrize("rsc, filename, expected", [
    ({"id": "rid", "name": "Named"}, "f.csv", "Named"),
    ({"id": "rid", "name": ""}, "f.csv", "f.csv"),
    ({"id": "rid", "name": None}, None, "rid"),
])
def test_resource_name_fallback(rsc, filename, expected):
    assert dg._resource_name(rsc, filename) == expected


# -- the gate on download URLs (AC-1, AC-3, AC-4) ---------------------------

@pytest.mark.parametrize("form", ["no filename", "filename", "fr"])
def test_anonymous_download_gets_403_challenge(app, portal, form):
    """covers: AC-1"""
    url = {"no filename": dl(portal, "a"),
           "filename": dl(portal, "a", filename="a.csv"),
           "fr": dl(portal, "a", filename="a.csv", prefix="/fr")}[form]
    res = app.get(url, status=403)
    assert res.headers["Cache-Control"] == NO_STORE
    assert res.mimetype == "text/html"
    page = gate_page(res)
    assert page["mode"] == "download"
    assert FILE_A not in res.data


def test_anonymous_head_gets_403_no_store(app, portal):
    """covers: AC-1"""
    res = app.test_client().head(dl(portal, "a"))
    assert res.status_code == 403
    assert res.headers["Cache-Control"] == NO_STORE


def test_full_flow_pass_then_file_200_206_head(app, portal):
    """covers: AC-2 (server side), AC-4. The browser flow without a browser."""
    client = app.test_client()
    res = earn_pass(client, dl(portal, "a", filename="a.csv"))
    assert res.status_code == 204
    assert res.headers["Cache-Control"] == NO_STORE

    res = client.get(dl(portal, "a", filename="a.csv"))
    assert res.status_code == 200 and res.data == FILE_A
    assert res.headers["Cache-Control"] == NO_STORE

    res = client.get(dl(portal, "a"), headers={"Range": "bytes=0-99"})
    assert res.status_code == 206 and res.data == FILE_A[:100]
    assert res.headers["Cache-Control"] == NO_STORE

    res = client.head(dl(portal, "a"))
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == NO_STORE

    # A pass also opens the /fr/ form and the URL with the project id (AC-16).
    assert client.get(dl(portal, "a", prefix="/fr")).status_code == 200
    by_id = dl(portal, "a", pkg=portal["project"]["id"])
    assert client.get(by_id).status_code == 200


def test_pass_cookie_flags_and_lifetime(app, portal):
    """Pass lifetime: cookie Max-Age and Redis TTL equal pass_ttl; Secure is
    off on an http site_url."""
    client = app.test_client()
    res = earn_pass(client, dl(portal, "a"))
    cookie = " ".join(res.headers.getlist("Set-Cookie"))
    token = pass_cookie(res)
    ttl = dg.settings["pass_ttl"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    assert "HttpOnly" in cookie and "Path=/" in cookie
    assert "SameSite=Lax" in cookie and "Max-Age=%d" % ttl in cookie
    assert "Secure" not in cookie
    key = dg._pass_key(token, portal["a"]["id"])
    assert ttl - 5 <= dg.get_redis().ttl(key) <= ttl


def test_pass_ttl_never_grows_on_use(app, portal):
    """covers: AC-4. Using a pass never renews it."""
    client = app.test_client()
    token = pass_cookie(earn_pass(client, dl(portal, "a")))
    key = dg._pass_key(token, portal["a"]["id"])
    dg.get_redis().expire(key, 30)
    for _ in range(3):
        assert client.get(dl(portal, "a")).status_code == 200
    assert 0 < dg.get_redis().ttl(key) <= 30


def test_expired_pass_gets_the_challenge_again(app, portal):
    """covers: AC-4"""
    client = app.test_client()
    token = pass_cookie(earn_pass(client, dl(portal, "a")))
    dg.get_redis().delete(dg._pass_key(token, portal["a"]["id"]))
    assert client.get(dl(portal, "a")).status_code == 403


def test_pass_for_a_does_not_open_b(app, portal):
    """covers: AC-3"""
    client = app.test_client()
    assert earn_pass(client, dl(portal, "a")).status_code == 204
    res = client.get(dl(portal, "b"))
    assert res.status_code == 403
    assert res.headers["Cache-Control"] == NO_STORE


def test_second_pass_reuses_the_token(app, portal):
    """Token reuse (verify.md value sourcing): one cookie, one pass key per
    resource."""
    client = app.test_client()
    first = pass_cookie(earn_pass(client, dl(portal, "a")))
    second = pass_cookie(earn_pass(client, dl(portal, "b")))
    assert first == second
    assert client.get(dl(portal, "a")).status_code == 200
    assert client.get(dl(portal, "b")).status_code == 200


def test_made_up_token_is_refused_and_replaced(app, portal):
    """covers: AC-17"""
    forged = "A" * 43
    client = app.test_client()
    client.set_cookie(dg.COOKIE_NAME, forged, domain=HOST)
    assert client.get(dl(portal, "a")).status_code == 403
    res = earn_pass(client, dl(portal, "a"))
    assert res.status_code == 204
    token = pass_cookie(res)
    assert token and token != forged


def test_malformed_cookie_is_ignored(app, portal):
    client = app.test_client()
    client.set_cookie(dg.COOKIE_NAME, "not a token", domain=HOST)
    assert client.get(dl(portal, "a")).status_code == 403


# -- the challenge endpoint -------------------------------------------------

def test_challenge_is_signed_for_this_resource(app, portal):
    """Challenge (verify.md value sourcing): data.rid is the resource id,
    cost is the difficulty, expires in 10 minutes, signed with the secret."""
    url = "/dataset/%s/resource/%s/download-challenge" % (
        portal["project"]["name"], portal["a"]["id"])
    before = int(time.time())
    res = app.get(url, status=200)
    assert res.headers["Cache-Control"] == NO_STORE
    challenge = altcha.Challenge.from_dict(res.json)
    params = challenge.parameters
    assert params.data == {"rid": portal["a"]["id"]}
    assert params.cost == dg.settings["difficulty"] == 1
    assert params.algorithm == dg.ALGORITHM
    assert before + dg.CHALLENGE_LIFETIME <= params.expires_at <= (
        int(time.time()) + dg.CHALLENGE_LIFETIME)
    payload = altcha.Payload(challenge, altcha.solve_challenge(challenge))
    assert altcha.verify_solution(payload, dg.settings["secret"]).verified


def test_challenge_head_is_405(app, portal):
    url = "/dataset/%s/resource/%s/download-challenge" % (
        portal["project"]["name"], portal["a"]["id"])
    res = app.test_client().head(url)
    assert res.status_code == 405


@pytest.mark.parametrize("pkg, key", [
    ("gate-private", "secret"),  # AC-7: private project
    ("gate-project", "link"),    # AC-8: external link
    ("gate-other", "a"),         # AC-16: wrong project
])
def test_challenge_404_where_no_gate_applies(app, portal, pkg, key):
    """covers: AC-7, AC-8, AC-16"""
    url = "/dataset/%s/resource/%s/download-challenge" % (pkg, portal[key]["id"])
    res = app.get(url, status=404)
    assert "Secret upload name" not in res.get_data(as_text=True)


# -- the pass endpoint (AC-5, AC-16, CSRF) ----------------------------------

def test_reused_solution_is_invalid(app, portal):
    """covers: AC-5"""
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    payload = solve(client, page["challenge_url"])
    assert post_pass(client, page, payload).status_code == 204
    res = post_pass(client, page, payload)
    assert res.status_code == 400 and res.json == INVALID
    assert pass_cookie(res) is None
    assert res.headers["Cache-Control"] == NO_STORE


def test_solution_for_another_resource_is_invalid(app, portal):
    """covers: AC-5"""
    client = app.test_client()
    page_a = gate_page(client.get(dl(portal, "a")))
    page_b = gate_page(client.get(dl(portal, "b")))
    payload_a = solve(client, page_a["challenge_url"])
    res = post_pass(client, page_b, payload_a)
    assert res.status_code == 400 and res.json == INVALID
    assert pass_cookie(res) is None
    assert client.get(dl(portal, "b")).status_code == 403


@pytest.mark.parametrize("payload", ["garbage", "", "e30=", "!!!!"])
def test_bad_payload_is_invalid(app, portal, payload):
    """covers: AC-5"""
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    res = post_pass(client, page, payload)
    assert res.status_code == 400 and res.json == INVALID
    assert pass_cookie(res) is None


def test_expired_and_badly_signed_solutions_are_invalid(app, portal):
    """Verify (verify.md value sourcing): every failure gives the same 400."""
    rid = portal["a"]["id"]
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    expired = signed_payload(rid, dg.settings["secret"], expires_in=-60)
    forged = signed_payload(rid, "x" * 64)
    for payload in (expired, forged):
        res = post_pass(client, page, payload)
        assert res.status_code == 400 and res.json == INVALID
        assert pass_cookie(res) is None


def tampered(payload, field, value):
    """The payload with one signed challenge parameter changed, signature
    and solution kept."""
    data = json.loads(base64.b64decode(payload))
    data["challenge"]["parameters"][field] = value
    return base64.b64encode(json.dumps(data).encode()).decode()


@pytest.mark.parametrize("field, value", [
    ("cost", 2),
    ("algorithm", "SHA-256"),
    ("keyPrefix", ""),
    ("keyLength", 1),
    ("expiresAt", int(time.time()) + 86400),
    ("data", {"rid": "00000000-0000-0000-0000-000000000000"}),
])
def test_tampered_payload_is_invalid(app, portal, caplog, field, value):
    """covers: AC-5. Changing any signed parameter (a cheaper cost, another
    algorithm, an empty key prefix, a later expiry, another resource) while
    keeping the signature is refused as a bad signature."""
    caplog.set_level(logging.WARNING, logger=LOGGER)
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    payload = solve(client, page["challenge_url"])
    res = post_pass(client, page, tampered(payload, field, value))
    assert res.status_code == 400 and res.json == INVALID
    assert pass_cookie(res) is None
    assert "reason=bad_signature" in caplog.text
    assert client.get(dl(portal, "a")).status_code == 403


def test_pass_under_another_project_is_404(app, portal):
    """covers: AC-16"""
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    payload = solve(client, page["challenge_url"])
    wrong = re.sub(r"/dataset/[^/]+/", "/dataset/%s/" % portal["other"]["id"],
                   page["pass_url"], count=1)
    assert wrong != page["pass_url"]
    res = post_pass(client, page, payload, pass_url=wrong)
    assert res.status_code == 404 and pass_cookie(res) is None


def test_pass_url_with_project_id_works(app, portal):
    """covers: AC-16. Earn by project id, download by project name."""
    client = app.test_client()
    res = earn_pass(client, dl(portal, "a", pkg=portal["project"]["id"]))
    assert res.status_code == 204
    assert client.get(dl(portal, "a")).status_code == 200


def test_pass_without_csrf_token_is_html_400(app, portal):
    """CSRF token (verify.md value sourcing): CKAN's own 400, not the JSON."""
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    res = client.post(page["pass_url"], data={"altcha": "x"})
    assert res.status_code == 400
    assert "json" not in res.content_type
    assert pass_cookie(res) is None


def test_log_lines_name_resource_never_secrets(app, portal, caplog):
    """covers: AC-12"""
    caplog.set_level(logging.INFO, logger=LOGGER)
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    payload = solve(client, page["challenge_url"])
    token = pass_cookie(post_pass(client, page, payload))
    post_pass(client, page, payload)
    rid = portal["a"]["id"]
    text = "\n".join(r.getMessage() for r in caplog.records
                     if r.name == LOGGER)
    assert "icipe download gate: pass issued, resource=%s ip=" % rid in text
    assert ("icipe download gate: rejected solution, reason=reused "
            "resource=%s ip=" % rid) in text
    for secret in (payload, token, dg.settings["secret"]):
        assert secret not in text


# -- previews: view pages (AC-9) --------------------------------------------

def test_anonymous_view_page_gets_preview_challenge(app, portal):
    """covers: AC-9"""
    res = app.get(view_url(portal), status=403)
    assert res.headers["Cache-Control"] == NO_STORE
    page = gate_page(res)
    assert page["mode"] == "preview"
    noscript = page["soup"].find("noscript").get_text(" ")
    assert "This preview needs JavaScript" in noscript


def test_full_flow_through_a_view_page(app, portal):
    """covers: AC-9 (server side). Solve on the view page, then the view and
    the download open with no second solve."""
    client = app.test_client()
    res = earn_pass(client, view_url(portal))
    assert res.status_code == 204
    res = client.get(view_url(portal))
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == NO_STORE
    assert "data-icipe-dl-gate" not in res.get_data(as_text=True)
    res = client.get(dl(portal, "image"))
    assert res.status_code == 200 and res.data == PNG
    res = client.get(dl(portal, "image"), headers={"Range": "bytes=0-7"})
    assert res.status_code == 206 and res.data == PNG[:8]


# -- the pass probe (AC-9) --------------------------------------------------
# After a pass, download_gate.js sends HEAD to its own URL and reloads only
# on 200; a 403 means the browser did not send the pass cookie. These lock
# in the server answers that probe relies on, and that no stored reload flag
# came back (it blocked sibling preview iframes).

GATE_JS = os.path.join(os.path.dirname(dg.__file__), "assets",
                       "download_gate.js")


def test_gate_script_has_no_reload_flag():
    """covers: AC-9. The HEAD probe replaced the icipe_dl_reloaded flag."""
    with open(GATE_JS, encoding="utf-8") as f:
        script = f.read()
    assert "icipe_dl_reloaded" not in script


def probe_url(p, which):
    """The URL the script probes: its own page (location.href)."""
    return view_url(p) if which == "view" else dl(p, "image",
                                                  filename="pic.png")


@pytest.mark.parametrize("which", ["view", "download"])
def test_probe_head_is_403_without_a_pass(app, portal, which):
    """covers: AC-9"""
    res = app.test_client().head(probe_url(portal, which))
    assert res.status_code == 403
    assert res.headers["Cache-Control"] == NO_STORE


@pytest.mark.parametrize("which", ["view", "download"])
def test_probe_head_is_200_with_a_pass(app, portal, which):
    """covers: AC-9. The answer that lets the script reload."""
    client = app.test_client()
    assert earn_pass(client, probe_url(portal, which)).status_code == 204
    res = client.head(probe_url(portal, which))
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == NO_STORE


@pytest.mark.parametrize("which", ["view", "download"])
def test_probe_head_is_403_when_the_pass_key_is_gone(app, portal, which):
    """covers: AC-9. The cookie is still sent, but its Redis key was
    deleted: the probe must see 403, not a stale 200."""
    client = app.test_client()
    token = pass_cookie(earn_pass(client, probe_url(portal, which)))
    assert token
    dg.get_redis().delete(dg._pass_key(token, portal["image"]["id"]))
    res = client.head(probe_url(portal, which))
    assert res.status_code == 403
    assert res.headers["Cache-Control"] == NO_STORE


def test_resource_page_frames_upload_views_for_visitors(app, portal):
    """covers: AC-9. Image views go in an iframe pointing at the view page,
    with a no JavaScript message; the file is never inline."""
    url = "/dataset/%s/resource/%s" % (portal["project"]["name"],
                                       portal["image"]["id"])
    soup = BeautifulSoup(app.get(url, status=200).body, "html.parser")
    frame = soup.find("iframe", title="Data viewer")
    assert frame is not None
    assert "/view/%s" % portal["view"]["id"] in frame["src"]
    preview = soup.find(class_="ckanext-datapreview")
    assert "This preview needs JavaScript" in preview.find("noscript").get_text()
    assert not soup.find("img", src=re.compile(r"/download/"))


def test_resource_page_inline_for_logged_in_users(app, portal):
    """covers: AC-6, AC-9. Logged in: CKAN's normal view, no gate iframe."""
    user = _user("gate-viewer")
    url = "/dataset/%s/resource/%s" % (portal["project"]["name"],
                                       portal["image"]["id"])
    body = app.get(url, headers={"Authorization": user["token"]},
                   status=200).body
    assert "This preview needs JavaScript" not in body
    soup = BeautifulSoup(body, "html.parser")
    assert not any("/view/%s" % portal["view"]["id"] in (f.get("src") or "")
                   for f in soup.find_all("iframe"))


# -- who skips the gate (AC-6) ----------------------------------------------

def test_active_user_token_gets_the_file(app, portal):
    """covers: AC-6"""
    user = _user("gate-user")
    sysadmin = factories.SysadminWithToken()
    for token in (user["token"], sysadmin["token"]):
        res = app.get(dl(portal, "a"), headers={"Authorization": token})
        assert res.status_code == 200 and res.data == FILE_A


def test_logged_in_session_gets_the_file(app, portal):
    """covers: AC-6, AC-14. The answer is no-store, private, like a gated
    one, so no proxy keeps the file."""
    factories.User(name="gate-session", password="correct123")
    client = app.test_client()
    client.post("/user/login",
                data={"login": "gate-session", "password": "correct123"})
    for prefix in ("", "/fr"):
        res = client.get(dl(portal, "a", filename="a.csv", prefix=prefix))
        assert res.status_code == 200 and res.data == FILE_A
        assert res.headers["Cache-Control"] == NO_STORE


@pytest.mark.parametrize("prefix", ["", "/fr"])
def test_token_download_is_no_store(app, portal, prefix):
    """covers: AC-6, AC-14. A token download (200, 206, HEAD) and a token
    view page are no-store, private on /dataset/ and /fr/dataset/: the host
    nginx caches /fr/ paths, and an exempt answer marked public would let it
    serve the file to the next anonymous visitor."""
    user = _user("gate-token-%s" % (prefix.strip("/") or "en"))
    auth = {"Authorization": user["token"]}
    client = app.test_client()
    url = dl(portal, "a", filename="a.csv", prefix=prefix)

    res = client.get(url, headers=auth)
    assert res.status_code == 200 and res.data == FILE_A
    assert res.headers["Cache-Control"] == NO_STORE

    res = client.get(url, headers=dict(auth, Range="bytes=0-99"))
    assert res.status_code == 206 and res.data == FILE_A[:100]
    assert res.headers["Cache-Control"] == NO_STORE

    res = client.head(url, headers=auth)
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == NO_STORE

    res = client.get(view_url(portal, prefix=prefix), headers=auth)
    assert res.status_code == 200
    assert res.headers["Cache-Control"] == NO_STORE

    # The anonymous request right after still gets the challenge.
    res = app.test_client().get(url)
    assert res.status_code == 403 and FILE_A not in res.data


def test_token_link_redirect_is_left_alone(app, portal):
    """covers: AC-8. Only uploads get the gate's cache header."""
    user = _user("gate-link")
    res = app.test_client().get(dl(portal, "link"),
                                headers={"Authorization": user["token"]},
                                follow_redirects=False)
    assert res.status_code in (301, 302)
    assert "no-store" not in res.headers.get("Cache-Control", "")


@pytest.mark.parametrize("how", ["made up token", "fake session",
                                 "deleted user"])
def test_fake_or_inactive_credentials_get_the_challenge(app, portal, how):
    """covers: AC-6"""
    client = app.test_client()
    headers = {}
    if how == "made up token":
        headers["Authorization"] = "made-up"
    elif how == "fake session":
        client.set_cookie("ckan", "random-session-value", domain=HOST)
    else:
        user = _user("gate-gone")
        helpers.call_action("user_delete", id=user["id"])
        headers["Authorization"] = user["token"]
    res = client.get(dl(portal, "a"), headers=headers)
    assert res.status_code == 403
    gate_page(res)


# -- where the gate stays out of the way (AC-7, AC-8) -----------------------

def test_private_project_upload_is_ckans_answer(app, portal):
    """covers: AC-7. No challenge, no resource name."""
    url = dl(portal, "secret", pkg="gate-private", filename="secret.csv")
    res = app.get(url)
    body = res.get_data(as_text=True)
    assert res.status_code in (403, 404)
    assert "data-icipe-dl-gate" not in body
    assert "Secret upload name" not in body


def test_deleted_and_unknown_resources_are_404(app, portal):
    """covers: AC-7"""
    helpers.call_action("resource_delete", id=portal["b"]["id"])
    for url in (dl(portal, "b"), "/dataset/gate-project/resource/"
                "00000000-0000-0000-0000-000000000000/download"):
        res = app.get(url)
        assert res.status_code == 404
        assert "data-icipe-dl-gate" not in res.get_data(as_text=True)
        assert "Test file B" not in res.get_data(as_text=True)


def test_pass_holder_loses_access_when_project_goes_private(app, portal):
    """covers: AC-7"""
    client = app.test_client()
    assert earn_pass(client, dl(portal, "a")).status_code == 204
    helpers.call_action("package_patch", id=portal["project"]["id"],
                        private=True)
    res = client.get(dl(portal, "a"))
    assert res.status_code in (403, 404)
    assert res.data != FILE_A
    assert b"data-icipe-dl-gate" not in res.data


def test_external_link_still_redirects(app, portal):
    """covers: AC-8"""
    res = app.get(dl(portal, "link"), follow_redirects=False)
    assert res.status_code in (301, 302)
    assert res.headers["Location"] == "https://example.org/data.csv"


def test_pages_and_api_unchanged(app, portal):
    """covers: AC-8"""
    name, rid = portal["project"]["name"], portal["a"]["id"]
    for url in ("/dataset/%s" % name, "/dataset/%s/resource/%s" % (name, rid),
                "/api/3/action/resource_show?id=%s" % rid,
                "/api/3/action/package_show?id=%s" % name,
                "/api/3/action/status_show"):
        res = app.get(url)
        assert res.status_code == 200, url
        assert "data-icipe-dl-gate" not in res.get_data(as_text=True)


# -- Redis down (AC-10) -----------------------------------------------------

class BrokenRedis:
    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise redis.exceptions.ConnectionError("Redis is down")
        return fail


def test_redis_down_answers_503_no_store(app, portal, monkeypatch):
    """covers: AC-10"""
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    monkeypatch.setattr(dg, "get_redis", lambda: BrokenRedis())

    for res in (client.get(dl(portal, "a")),
                client.get(page["challenge_url"]),
                post_pass(client, page, "garbage")):
        assert res.status_code == 503
        assert res.headers["Cache-Control"] == NO_STORE

    user = _user("gate-redis")
    res = client.get(dl(portal, "a"), headers={"Authorization": user["token"]})
    assert res.status_code == 200


@pytest.mark.parametrize("url_value", ["", "not a redis url"])
def test_missing_redis_url_answers_503(app, portal, monkeypatch, url_value):
    """covers: AC-10. No usable ckan.redis.url is a 503, not a 500."""
    client = app.test_client()
    page = gate_page(client.get(dl(portal, "a")))
    monkeypatch.setattr(dg, "_redis_client", None)
    monkeypatch.setitem(toolkit.config, "ckan.redis.url", url_value)

    for res in (client.get(dl(portal, "a")),
                client.get(page["challenge_url"]),
                post_pass(client, page, "garbage")):
        assert res.status_code == 503
        assert res.headers["Cache-Control"] == NO_STORE
        monkeypatch.setattr(dg, "_redis_client", None)


# -- off switch (AC-11) -----------------------------------------------------

@pytest.mark.ckan_config("ckanext.icipe.download_gate.enabled", "false")
def test_gate_off_serves_files_and_hides_endpoints(app, portal):
    """covers: AC-11"""
    res = app.get(dl(portal, "a"), status=200)
    assert res.data == FILE_A
    url = "/dataset/%s/resource/%s/download-challenge" % (
        portal["project"]["name"], portal["a"]["id"])
    app.get(url, status=404)


# -- challenge page content and leak guard (AC-13) --------------------------

@pytest.mark.parametrize("locale, pattern", [("en", LEAK_EN), ("fr", LEAK_FR)])
@pytest.mark.parametrize("which", ["download", "preview"])
def test_challenge_page_has_no_ckan_wording(app, portal, locale, pattern,
                                            which):
    """covers: AC-13. test_wording.py runs with the gate off, so the
    challenge page gets its own leak guard here."""
    prefix = "" if locale == "en" else "/fr"
    url = dl(portal, "a", prefix=prefix) if which == "download" else (
        view_url(portal, prefix=prefix))
    text = visible_text(app.get(url, status=403).body)
    assert not leaks(text, pattern), leaks(text, pattern)
    # noscript text is part of what a visitor sees with JavaScript off.
    soup = BeautifulSoup(app.get(url, status=403).body, "html.parser")
    for tag in soup.find_all("noscript"):
        assert not leaks(tag.get_text(" "), pattern)


def test_download_page_content(app, portal):
    """covers: AC-13. Logo, resource name, no site header or menus, the no
    JavaScript message, and every state block the script switches to."""
    url = dl(portal, "a", filename="a.csv")
    soup = BeautifulSoup(app.get(url, status=403).body, "html.parser")
    assert soup.find("img", class_="icipe-gate__logo")
    assert soup.find(class_="icipe-gate__file").get_text() == "Test file A"
    assert not soup.find("header") and not soup.find("nav")
    assert soup.find("meta", attrs={"name": "robots", "content": "noindex"})
    assert "This download needs JavaScript" in soup.find("noscript").get_text()
    states = {t["data-icipe-state"]: t for t in soup.select("[data-icipe-state]")}
    assert set(states) == {"solving", "loading", "started", "cookies", "error"}
    assert all(t.has_attr("hidden") for t in states.values())
    again = states["started"].find("a")
    assert again.get_text() == "Download again" and again["href"] == url


def test_login_link_returns_to_the_same_fr_url(app, portal):
    """covers: AC-13. The login link keeps the /fr/ prefix and a non ASCII
    filename, and opens outside a preview iframe."""
    url = dl(portal, "a", filename="données-région.csv", prefix="/fr")
    soup = BeautifulSoup(app.get(url, status=403).body, "html.parser")
    link = soup.find("a", href=re.compile(r"/user/login"))
    assert link.get_text() and link["target"] == "_top"
    target = parse_qs(urlsplit(link["href"]).query)["next"][0]
    assert unquote(target) == url


@pytest.mark.parametrize("filename", ["a%3Fb.csv", "a%23b.csv",
                                      "a%25b.csv"])
def test_login_link_keeps_an_encoded_question_mark_or_hash(app, portal,
                                                          filename):
    """covers: AC-13. An encoded ?, # or % in the filename stays in the
    path, so the login next value is the whole URL, not cut short."""
    url = dl(portal, "a", filename=filename, prefix="/fr")
    soup = BeautifulSoup(app.get(url, status=403).body, "html.parser")
    link = soup.find("a", href=re.compile(r"/user/login"))
    query = parse_qs(urlsplit(link["href"]).query)
    assert list(query) == ["next"]
    assert query["next"][0] == url


def test_page_name_falls_back_to_filename(app, portal):
    """Resource name (verify.md value sourcing)."""
    helpers.call_action("resource_patch", id=portal["a"]["id"], name="")
    url = dl(portal, "a", filename="from-url.csv")
    soup = BeautifulSoup(app.get(url, status=403).body, "html.parser")
    assert soup.find(class_="icipe-gate__file").get_text() == "from-url.csv"
