"""Download gate: a challenge before uploaded file downloads (docs/specs/0004).

Visitors who are not logged in must solve an ALTCHA proof of work puzzle
before CKAN serves an uploaded file. A solve earns a pass for that one
resource, kept in Redis for ``pass_ttl`` seconds and never renewed. Active
logged in users and valid API tokens skip the gate.

Pieces:
- ``check_settings``: pure startup checks, called from ``IConfigurable``.
- ``gate``: a Flask ``before_request`` hook on CKAN's download view.
- ``blueprint``: ``download-challenge`` (GET) and ``download-pass`` (POST).
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import time
from typing import Any, Optional
from urllib.parse import quote

import flask
import redis
from flask import Blueprint, request

import ckan.plugins.toolkit as toolkit
from ckan.common import current_user

log = logging.getLogger(__name__)

LOG_PREFIX = "icipe download gate:"

KEY_ENABLED = "ckanext.icipe.download_gate.enabled"
KEY_SECRET = "ckanext.icipe.download_gate.secret"
KEY_PASS_TTL = "ckanext.icipe.download_gate.pass_ttl"
KEY_DIFFICULTY = "ckanext.icipe.download_gate.difficulty"

DEFAULT_PASS_TTL = 3600
DEFAULT_DIFFICULTY = 5000  # ALTCHA's documented PBKDF2/SHA-256 cost
MIN_SECRET_LENGTH = 32
PASS_TTL_RANGE = (60, 86400)

ALGORITHM = "PBKDF2/SHA-256"
CHALLENGE_LIFETIME = 600  # 10 minutes, a fixed constant (spec 0004)
USED_SOLUTION_TTL = CHALLENGE_LIFETIME + 60

COOKIE_NAME = "icipe_dl_pass"
# secrets.token_urlsafe(32) gives 43 URL safe characters.
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43}$")

REDIS_TIMEOUT = 1  # seconds, for connect and every call

SPEC_REF = "docs/specs/0004-challenge-file-downloads"

# Filled by configure(); read by the hook and views.
settings: dict[str, Any] = {
    "enabled": False,
    "secret": "",
    "pass_ttl": DEFAULT_PASS_TTL,
    "difficulty": DEFAULT_DIFFICULTY,
}
_redis_client: Optional[redis.Redis] = None


class DownloadGateConfigError(Exception):
    """CKAN must not start with this download gate configuration."""


# ---------------------------------------------------------------------------
# Startup checks
# ---------------------------------------------------------------------------


def _as_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def check_settings(config: Any) -> tuple[dict[str, Any], list[str]]:
    """Validate the gate settings. Pure: config in, (settings, errors) out.

    ``config`` is any mapping with ``.get``. An empty error list means the
    settings are safe to start with.
    """
    errors: list[str] = []
    enabled = toolkit.asbool(config.get(KEY_ENABLED, True))
    result: dict[str, Any] = {
        "enabled": enabled,
        "secret": "",
        "pass_ttl": DEFAULT_PASS_TTL,
        "difficulty": DEFAULT_DIFFICULTY,
    }
    if not enabled:
        return result, errors

    secret = config.get(KEY_SECRET) or ""
    if not isinstance(secret, str) or len(secret.strip()) < MIN_SECRET_LENGTH:
        errors.append(
            f"{KEY_SECRET} must be set to at least {MIN_SECRET_LENGTH} "
            "characters while the download gate is on "
            "(generate one with: openssl rand -hex 32)."
        )
    else:
        result["secret"] = secret.strip()

    raw_ttl = config.get(KEY_PASS_TTL, DEFAULT_PASS_TTL)
    ttl = _as_int(DEFAULT_PASS_TTL if raw_ttl in (None, "") else raw_ttl)
    low, high = PASS_TTL_RANGE
    if ttl is None or not low <= ttl <= high:
        errors.append(
            f"{KEY_PASS_TTL} must be a whole number of seconds from "
            f"{low} to {high}, got {raw_ttl!r}."
        )
    else:
        result["pass_ttl"] = ttl

    raw_difficulty = config.get(KEY_DIFFICULTY, DEFAULT_DIFFICULTY)
    difficulty = _as_int(
        DEFAULT_DIFFICULTY if raw_difficulty in (None, "") else raw_difficulty
    )
    if difficulty is None or difficulty < 1:
        errors.append(
            f"{KEY_DIFFICULTY} must be a positive whole number, "
            f"got {raw_difficulty!r}."
        )
    else:
        result["difficulty"] = difficulty

    for key in (
        "ckan.auth.create_user_via_web",
        "ckan.auth.create_user_via_api",
    ):
        if toolkit.asbool(config.get(key, False)):
            errors.append(
                f"{key} is true while the download gate is on. Public account "
                "creation makes the login exemption unsafe: anyone could sign "
                f"up and skip the challenge. See {SPEC_REF}."
            )
    return result, errors


def configure(config: Any) -> None:
    """Load settings or refuse to start. Called from IConfigurable."""
    global _redis_client
    result, errors = check_settings(config)
    if errors:
        raise DownloadGateConfigError(
            "Download gate configuration is invalid, CKAN will not start:\n- "
            + "\n- ".join(errors)
        )
    settings.update(result)
    _redis_client = None
    if not settings["enabled"]:
        log.warning(
            "%s the download gate is OFF (%s = false): anyone can download "
            "uploaded files without a challenge.",
            LOG_PREFIX,
            KEY_ENABLED,
        )


# ---------------------------------------------------------------------------
# Redis
# ---------------------------------------------------------------------------


def get_redis() -> redis.Redis:
    """The plugin's own client, with 1 s timeouts (CKAN's pool has none).

    Raises ``redis.exceptions.RedisError`` when ``ckan.redis.url`` is
    missing or unusable, so every caller answers 503 like any Redis failure.
    """
    global _redis_client
    if _redis_client is None:
        url = toolkit.config.get("ckan.redis.url")
        if not url:
            raise redis.exceptions.ConnectionError("ckan.redis.url is not set")
        try:
            _redis_client = redis.Redis.from_url(
                url,
                socket_timeout=REDIS_TIMEOUT,
                socket_connect_timeout=REDIS_TIMEOUT,
            )
        except ValueError as err:
            raise redis.exceptions.ConnectionError(
                "ckan.redis.url is not a valid Redis URL"
            ) from err
    return _redis_client


def _token_key(token: str) -> str:
    return f"icipe:dlgate:tok:{token}"


def _pass_key(token: str, rsc_id: str) -> str:
    return f"icipe:dlgate:pass:{token}:{rsc_id}"


def _used_key(solution_id: str) -> str:
    return f"icipe:dlgate:used:{solution_id}"


def _cookie_token() -> Optional[str]:
    token = request.cookies.get(COOKIE_NAME)
    if token and _TOKEN_RE.match(token):
        return token
    return None


def has_pass(rsc_id: str) -> bool:
    """True if the cookie token holds a pass for this resource.

    Raises ``redis.exceptions.RedisError`` when Redis fails or is slow.
    """
    token = _cookie_token()
    if not token:
        # No pass is possible, but still answer 503 while Redis is down:
        # the challenge could not earn a pass anyway (spec 0004, AC-10).
        get_redis().ping()
        return False
    return bool(get_redis().exists(_pass_key(token, rsc_id)))


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _client_ip() -> str:
    # For the record only, never for a decision (spec 0004).
    return request.headers.get("X-Real-IP") or request.remote_addr or "-"


def _no_cache() -> None:
    """Make the final header ``Cache-Control: no-store, private``.

    CKAN's after_request sets ``private`` (not ``public, max-age``) when
    ``__no_cache__`` is in the environ; the callback adds ``no-store``.
    """
    request.environ["__no_cache__"] = True

    @flask.after_this_request
    def _add_no_store(response: flask.Response) -> flask.Response:
        response.cache_control.no_store = True
        # send_file adds no-cache; no-store already covers it.
        response.cache_control.no_cache = None
        return response


def _is_exempt_user() -> bool:
    """Active logged in users (session or API token) skip the gate."""
    return bool(
        current_user.is_authenticated
        and getattr(current_user, "state", None) == "active"
    )


def _lookup(pkg_id: str, rsc_id: str) -> Optional[dict[str, Any]]:
    """``resource_show`` and ``package_show`` with the view's own context.

    Returns the resource dict, with the project's real id under
    ``_icipe_pkg_id``, or None when CKAN would answer 403 or 404.
    """
    context = {"user": current_user.name, "auth_user_obj": current_user}
    try:
        rsc = toolkit.get_action("resource_show")(dict(context), {"id": rsc_id})
        pkg = toolkit.get_action("package_show")(dict(context), {"id": pkg_id})
    except (toolkit.ObjectNotFound, toolkit.NotAuthorized):
        return None
    rsc["_icipe_pkg_id"] = pkg["id"]
    return rsc


def _unavailable() -> flask.Response:
    return flask.Response(
        "The download check is unavailable right now. Please try again in a "
        "minute.\n",
        status=503,
        mimetype="text/plain",
    )


def _resource_name(rsc: dict[str, Any], filename: Optional[str]) -> str:
    return rsc.get("name") or filename or rsc["id"]


def render_challenge(
    rsc: dict[str, Any], filename: Optional[str], mode: str = "download"
) -> str:
    h = toolkit.h
    # request.path is decoded and has the locale prefix removed. Quote it
    # again so an encoded ? or # in the filename stays part of the path
    # (and of the login next value); url_for puts the prefix back.
    page_url = h.url_for(quote(request.path))
    return toolkit.render(
        "icipe/download_challenge.html",
        {
            "mode": mode,
            "resource_name": _resource_name(rsc, filename),
            "resource_id": rsc["id"],
            "page_url": page_url,
            "challenge_url": h.url_for(
                "icipe_download_gate.challenge",
                id=rsc["_icipe_pkg_id"],
                resource_id=rsc["id"],
            ),
            "pass_url": h.url_for(
                "icipe_download_gate.issue_pass",
                id=rsc["_icipe_pkg_id"],
                resource_id=rsc["id"],
            ),
            "login_url": h.url_for("user.login", next=page_url),
        },
    )


# ---------------------------------------------------------------------------
# The gate (before_request hook)
# ---------------------------------------------------------------------------


def _gated_mode(endpoint: Optional[str]) -> Optional[str]:
    """"download" or "preview" for the endpoints the gate covers, else None.

    Download URLs serve the file. View pages (the preview iframe source and
    the Fullscreen link) load the file from inside, so a visitor without a
    pass gets the challenge there too, and the view loads after the solve.
    """
    endpoint = endpoint or ""
    for name, mode in (("download", "download"), ("view", "preview")):
        if endpoint == f"resource.{name}" or endpoint.endswith(
            f"_resource.{name}"
        ):
            return mode
    return None


def gate() -> Optional[flask.Response]:
    """Answer anonymous upload downloads and view pages without a pass
    with the 403 challenge page.

    Returning None hands the request to CKAN's own download view.
    """
    if not settings["enabled"]:
        return None
    mode = _gated_mode(request.endpoint)
    if mode is None:
        return None
    if request.method not in ("GET", "HEAD"):
        return None

    view_args = request.view_args or {}
    rsc = _lookup(view_args.get("id", ""), view_args.get("resource_id", ""))
    if rsc is None:
        return None  # CKAN's view answers 403 or 404, as today
    if rsc.get("url_type") != "upload":
        return None  # external link: the view redirects, as today

    # Every gated answer, exempt users included, is no-store, private: the
    # host nginx caches locale prefixed paths such as /fr/dataset/..., and
    # CKAN's download view (send_file) would otherwise mark the file public.
    _no_cache()
    if _is_exempt_user():
        return None
    try:
        if has_pass(rsc["id"]):
            return None  # the view serves the file (200 or 206) or preview
    except redis.exceptions.RedisError:
        log.error("%s Redis error while checking a pass", LOG_PREFIX)
        return _unavailable()

    body = render_challenge(rsc, view_args.get("filename"), mode)
    return flask.Response(body, status=403, mimetype="text/html")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

blueprint = Blueprint("icipe_download_gate", __name__)


def _gated_resource(pkg_id: str, rsc_id: str) -> Optional[dict[str, Any]]:
    """The resource if the endpoints may serve it, else None (404)."""
    if not settings["enabled"]:
        return None
    rsc = _lookup(pkg_id, rsc_id)
    if rsc is None or rsc.get("url_type") != "upload":
        return None
    if rsc["_icipe_pkg_id"] != rsc.get("package_id"):
        return None
    return rsc


def _not_found() -> flask.Response:
    return flask.Response("Not found\n", status=404, mimetype="text/plain")


@blueprint.route(
    "/dataset/<id>/resource/<resource_id>/download-challenge",
    methods=["GET"],
)
def challenge(id: str, resource_id: str) -> flask.Response:
    import altcha

    _no_cache()
    if request.method != "GET":  # Flask adds HEAD to GET routes
        return flask.Response(status=405, headers={"Allow": "GET"})
    rsc = _gated_resource(id, resource_id)
    if rsc is None:
        return _not_found()
    try:
        # Fail early: a solve is useless if no pass can be stored.
        get_redis().ping()
    except redis.exceptions.RedisError:
        log.error("%s Redis error while issuing a challenge", LOG_PREFIX)
        return _unavailable()

    issued = altcha.create_challenge(
        algorithm=ALGORITHM,
        cost=settings["difficulty"],
        expires_at=int(time.time()) + CHALLENGE_LIFETIME,
        data={"rid": rsc["id"]},
        hmac_secret=settings["secret"],
    )
    return flask.Response(
        json.dumps(issued.to_dict()), status=200, mimetype="application/json"
    )


def _invalid(rsc_id: str, reason: str) -> flask.Response:
    log.warning(
        "%s rejected solution, reason=%s resource=%s ip=%s",
        LOG_PREFIX,
        reason,
        rsc_id,
        _client_ip(),
    )
    return flask.Response(
        json.dumps({"error": "invalid"}), status=400, mimetype="application/json"
    )


def _verify(payload_text: str, rsc_id: str) -> tuple[Optional[str], str]:
    """Check a solution. Returns (solution id, "") or (None, reason)."""
    import altcha

    if not payload_text:
        return None, "missing"
    try:
        payload = altcha.Payload.from_base64(payload_text)
        result = altcha.verify_solution(payload, settings["secret"])
    except Exception:  # any malformed payload is just invalid
        return None, "malformed"
    if result.expired:
        return None, "expired"
    if result.invalid_signature:
        return None, "bad_signature"
    if not result.verified:
        return None, "wrong_solution"
    data = payload.challenge.parameters.data
    if not isinstance(data, dict) or data.get("rid") != rsc_id:
        return None, "other_resource"
    return payload.challenge.signature, ""


@blueprint.route(
    "/dataset/<id>/resource/<resource_id>/download-pass", methods=["POST"]
)
def issue_pass(id: str, resource_id: str) -> flask.Response:
    # Extensions are CSRF exempt by default (ckan.csrf_protection.
    # ignore_extensions), so run CKAN's CSRF check here explicitly.
    from ckan.config.middleware.flask_app import csrf

    _no_cache()
    csrf.protect()

    rsc = _gated_resource(id, resource_id)
    if rsc is None:
        return _not_found()
    rsc_id = rsc["id"]
    try:
        client = get_redis()
        client.ping()
    except redis.exceptions.RedisError:
        log.error("%s Redis error while issuing a pass", LOG_PREFIX)
        return _unavailable()

    solution_id, reason = _verify(request.form.get("altcha", ""), rsc_id)
    if solution_id is None:
        return _invalid(rsc_id, reason)

    ttl = settings["pass_ttl"]
    try:
        # Spend the solution first, so it can earn at most one pass.
        if not client.set(_used_key(solution_id), 1, nx=True, ex=USED_SOLUTION_TTL):
            return _invalid(rsc_id, "reused")
        token = _cookie_token()
        new_token = not (token and client.exists(_token_key(token)))
        if new_token:
            token = secrets.token_urlsafe(32)
        pipe = client.pipeline(transaction=True)
        if new_token:
            pipe.set(_token_key(token), 1, ex=ttl)
        pipe.set(_pass_key(token, rsc_id), 1, ex=ttl)
        pipe.execute()
    except redis.exceptions.RedisError:
        log.error("%s Redis error while issuing a pass", LOG_PREFIX)
        return _unavailable()

    log.info(
        "%s pass issued, resource=%s ip=%s ttl=%s",
        LOG_PREFIX,
        rsc_id,
        _client_ip(),
        ttl,
    )
    response = flask.Response(status=204)
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=ttl,
        path="/",
        httponly=True,
        samesite="Lax",
        secure=str(toolkit.config.get("ckan.site_url", "")).startswith("https"),
    )
    return response
