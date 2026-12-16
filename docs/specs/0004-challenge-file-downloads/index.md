# 0004. Challenge before uploaded file downloads

**Date**: 2026-12-16
**Status**: In Progress

## Summary

Visitors who are not logged in must solve a small puzzle in their browser (ALTCHA, a self hosted proof of work check: the browser does about a second of maths, usually with no click) before the portal hands them an uploaded file. Solving it gives a pass for that one file, valid for one hour, so resumed and partial downloads keep working. Logged in staff and scripts with a valid API token skip it, which is safe because nobody can sign themselves up. External links and the API itself behave exactly as today, and a missing secret stops CKAN from starting instead of quietly switching the gate off.

## Requirements

**User stories**:
- As a visitor, I want to download a project's file after a quick automatic check, so that I get the data without creating an account.
- As icipe staff or a script with an API token, I want downloads to work as today, with no check, so that my workflows don't break.
- As the portal maintainer, I want bots and scrapers that can't run the check to never receive an uploaded file, so that they stop pulling large files.
- As the portal maintainer, I want the gate to fail loudly, never quietly, so that a config mistake can't leave files unprotected without anyone noticing.

**Acceptance criteria**:
- **AC-1**: A request with no login and no valid pass to an uploaded file's download URL (`/dataset/<id>/resource/<rid>/download` and `/dataset/<id>/resource/<rid>/download/<filename>`, with or without a locale prefix such as `/fr/`, GET or HEAD) gets status 403 and the challenge page (no file bytes). The final response header is `Cache-Control: no-store, private`, with no `public` and no `max-age`. `curl -f` exits with an error, and `wget` saves no file.
- **AC-2**: In a real browser, the challenge page solves the puzzle without a click, then the file downloads from the same URL. The page then says the download has started and shows a link to try again.
- **AC-3**: A pass covers exactly one resource. With a pass for resource A, a download of resource B still gets the 403 challenge.
- **AC-4**: A pass lasts a fixed time from the solve (`ckanext.icipe.download_gate.pass_ttl`, default 3600 s), is never renewed, and can be used any number of times within that hour: repeat GETs, HEAD, and `Range` requests (answered 206) for that resource all succeed, each with the final header `Cache-Control: no-store, private`. After it expires, the next request gets the 403 challenge.
- **AC-5**: Each puzzle solution earns one pass, once. Sending the same solution again, a solution for resource A sent to resource B, or an expired, badly signed, or wrong solution, all return 400 with the same JSON body `{"error": "invalid"}` (no hint about which check failed). No pass cookie is set in any of these cases.
- **AC-6**: A logged in browser session, and a request with a valid API token in the `Authorization` header, get the file directly with no challenge (any user, not only sysadmins), as long as the user's state is `active`. Their answers from an uploaded file's download URL and view page also end with `Cache-Control: no-store, private` (200, 206 and HEAD, with or without a locale prefix), so no proxy can keep a copy and hand it to an anonymous visitor. A made up or revoked token, a fake session cookie, and the session or token of a deleted or pending user are all treated as not logged in and get the challenge. CKAN decides this, not nginx.
- **AC-7**: CKAN's normal access check runs before the gate, even for a pass holder. A resource in a private project, a deleted resource, or an unknown id answers exactly as today (403 or 404) for a visitor who isn't logged in, and never shows the challenge page or the file name. A visitor whose pass was issued before the project became private gets CKAN's 403 or 404, not the file. The challenge and pass endpoints answer 404 for such resources.
- **AC-8**: Not gated, behaving exactly as before: a resource that is an external link (its `/download/` URL still redirects to the link), every `/api/` request (including the resource URLs that `package_show` and `resource_show` return), project and resource pages themselves, and static files. (The view pages that previews load are gated, as AC-9 says.)
- **AC-9**: Previews. For a visitor who isn't logged in, every view of an uploaded file (image, PDF, text, map, gallery) is shown in an iframe that loads the view page (`/dataset/<id>/resource/<rid>/view/<view_id>`), even views that CKAN would render inline. Without a pass, that view page answers 403 with a small preview challenge ("Loading the preview…", no logo or file name), which solves the puzzle in the background with no click and then reloads into the real preview. Each view solves its own challenge: a resource page with three views runs three solves, side by side. The same happens on a view page opened directly (the Fullscreen link). Once any solve has earned the pass, a download of that resource within the hour needs no second solve. A view page loaded again after the pass expired (iframe reload, Fullscreen, page refresh) gets the challenge again and solves it by itself; an already shown preview is not watched for expiry. A view embedded on another website does not show the preview to a visitor who isn't logged in, because the browser doesn't send or keep the pass cookie inside another site's frame; it shows the "cookies are required" or error message with the login link, never the file and never a reload loop. Without JavaScript, the preview area shows a short message saying the preview needs JavaScript, or a login. Logged in users get CKAN's views unchanged, inline where CKAN renders them inline.
- **AC-10**: Fail closed. With the gate on and `ckanext.icipe.download_gate.secret` missing, empty, or shorter than 32 characters, or `pass_ttl` outside 60 to 86400, CKAN refuses to start (the web app, and also every `ckan` CLI command and the container entrypoint), with an error that names the setting. If Redis refuses the connection, or doesn't answer within 1 s, a download that needs a pass, and the challenge and pass endpoints, answer 503 (`Cache-Control: no-store, private`), never the file, and no worker waits longer than about 1 s on Redis. Logged in and token requests still get files.
- **AC-11**: Off switch. With `ckanext.icipe.download_gate.enabled = false`, every download behaves exactly as before the gate, the secret isn't required, and CKAN logs a WARNING saying the download gate is off at every startup.
- **AC-12**: The plugin logs one INFO line for every pass issued and one WARNING line for every failed, expired, reused, or mismatched solution. Each line holds the resource id and client IP, and never the solution, the pass token, or the secret. The IP is for the record only and is not trusted for any decision. The lines share a fixed prefix (`icipe download gate:`), so `docker compose logs ckan | grep -c` can count them.
- **AC-13**: The challenge page is a light standalone page (icipe logo, no site header or menus). It shows the resource name, follows spec 0002 wording (Projects, Themes, Platforms, never "CKAN") in all its text, including the no JavaScript and "cookies are required" messages, and passes the spec 0002 leak guard test. It has a "log in to skip this" link to `/user/login?next=<this download path>`. After login, it returns to the same download URL and the file downloads, also with a `/fr/` prefix and a filename with non ASCII characters. Without JavaScript, the page says the download needs JavaScript or a login. If, after a pass, a HEAD request to the same URL still gets the 403 (the browser did not keep or send the pass cookie), the page stops and says cookies are required, without reloading at all.
- **AC-14**: Production through both proxies (host nginx, then Docker nginx): an anonymous `curl` to a real upload's download URL, both `/dataset/...` and `/fr/dataset/...`, gets 403 and the challenge page, not a cached copy or nginx's own error page, twice in a row. A browser gets the file after the solve. A logged in browser gets it directly.
- **AC-15**: If `ckan.auth.create_user_via_web` or `ckan.auth.create_user_via_api` is true while the gate is on, CKAN refuses to start, with an error saying that public account creation makes the login exemption unsafe and pointing to this spec.
- **AC-16**: The gate, the challenge, and the pass all use the resource's real id from `resource_show` (`rsc['id']`), never the id text from the URL. A pass earned through one URL form works for every URL form of the same resource. The pass endpoint answers 404 when the URL's project id doesn't match the resource's project (`rsc['package_id']`, compared after resolving the project's name or id through `package_show`).
- **AC-17**: The server alone creates pass tokens. A cookie value the server never issued (made up, or expired from Redis) is ignored: a solve sent with it gets a new server created token in a new cookie, and a download sent with it gets the 403 challenge.

## Decision

**Chosen option**: Option 1: a CKAN side gate in the icipe theme plugin, with a self hosted ALTCHA puzzle and per resource passes kept in Redis.

The icipe plugin checks every uploaded file download. It lets active logged in users and valid API tokens through, and answers everyone else with a 403 challenge page, until their browser solves an ALTCHA puzzle that earns a one hour pass for that resource.

**Implementation skills**: none (an ALTCHA Agent Skill and MCP server were offered and declined)

## Rationale

Reasoning and options: see [rationale.md](rationale.md).

## Feature design

**Data model sketch**: no database table or migration. State lives in Redis (CKAN's existing Redis at `ckan.redis.url`, through the plugin's own client, see Value sourcing) and in one cookie.

| Item | Where | Key / name | Value | Lifetime |
|---|---|---|---|---|
| Token | Redis | `icipe:dlgate:tok:<token>` | `1` | `pass_ttl`, set once when the server creates the token |
| Pass | Redis | `icipe:dlgate:pass:<token>:<rsc id>` | `1` | `pass_ttl` (default 3600 s), set once with `EX`, never extended |
| Used solution | Redis | `icipe:dlgate:used:<solution id>` (the challenge's unique id or signature from the verified payload, whatever the pinned `altcha` version exposes) | `1` | challenge lifetime plus 60 s, written with `SET NX` |
| Pass cookie | browser | `icipe_dl_pass` | `<token>`: 32 random bytes, URL safe (`secrets.token_urlsafe(32)`), created by the server only | `Max-Age` = `pass_ttl` |

- One token per browser. A later solve reuses the token in the cookie only if `icipe:dlgate:tok:<token>` exists in Redis. Otherwise it creates a new token (AC-17). A token can therefore hold passes for several files, each with its own expiry. A pass can outlive its token key by up to an hour, and the pass check reads only the pass key.
- The cookie holds only the random token. Every right comes from Redis, so a forged or copied cookie value grants nothing that Redis doesn't hold.
- A challenge is valid for 10 minutes (a fixed constant, not a setting). It carries the real resource id (`rsc['id']`) in its signed data, so a solution is tied to one resource.
- Pass endpoint write order: first `SET NX` on the used solution key (if that fails, the solution was reused, so 400). Then one Redis pipeline (`MULTI`/`EXEC`) writes the token key (when new) and the pass key together, so a partial write can't leave a token without its pass. If the pipeline fails after the `SET NX`, the solution is spent and the visitor solves again (503 this time).

**State transitions** (per visitor, per resource):
```
no pass --GET download--> 403 challenge page
403 challenge page --widget fetches challenge, solves, POSTs solution--> pass (1 h) --HEAD probe of the same URL answers 2xx--> page reloads URL--> file
403 challenge page --pass issued, but HEAD probe still 403--> "cookies are required" (no reload)
pass --any GET/HEAD/Range within 1 h--> file (pass unchanged; CKAN access check still runs)
pass --1 h after the solve--> expired (Redis key gone) --> next request gets the 403 challenge again
```

**Request flow**. All new URLs are under `/dataset/` (after an optional locale prefix). The host proxy sends `/dataset/` and `/<locale>/dataset/` paths to Docker nginx uncached, passes the 403 body through, and never caches a response marked `private` or `no-store` (checked on the VM on 2026-12-16, see Build plan step 6.1).
```
GET|HEAD [/<locale>]/dataset/<id>/resource/<rid>/download[/<filename>]
  gate off (enabled = false)                        -> CKAN download view, as today
  resource_show/package_show not allowed            -> CKAN download view (answers 403/404 as today)
  url_type != "upload"                              -> CKAN download view (redirect to the external link)
  logged in or valid API token, user state active   -> CKAN download view, Cache-Control: no-store, private
  pass key in Redis for cookie token + rsc['id']    -> CKAN download view, Cache-Control: no-store, private
  Redis error or timeout (1 s)                      -> 503, Cache-Control: no-store, private
  otherwise                                         -> 403 challenge page, Cache-Control: no-store, private

GET|HEAD [/<locale>]/dataset/<id>/resource/<rid>/view/<view_id>
  same checks, in the same order                    -> CKAN view page, as today
  otherwise                                         -> 403 preview challenge (mode "preview"), Cache-Control: no-store, private
```

**API surface** (HTTP, served by the icipe plugin's blueprint, except the first row):
| Endpoint | Method | Key inputs | Key outputs | Auth | Key errors |
|---|---|---|---|---|---|
| `/dataset/<id>/resource/<rid>/download[/<filename>]` (CKAN's view, gated by a `before_request` hook) | GET, HEAD | path ids; cookie `icipe_dl_pass` (opt); `Range` (opt) | the file (200/206), or the 403 challenge page | public; an active login or token skips the gate | 403 challenge, 403/404 as today for private/unknown, 503 Redis down or slow |
| `/dataset/<id>/resource/<rid>/view/<view_id>` (CKAN's view page, gated by the same hook) | GET, HEAD | path ids; cookie `icipe_dl_pass` (opt) | the view page, or the 403 preview challenge | public; an active login or token skips the gate | 403 preview challenge, 403/404 as today for private/unknown, 503 Redis down or slow |
| `/dataset/<id>/resource/<rid>/download-challenge` | GET only (HEAD and others answer 405) | path ids | ALTCHA v2 challenge JSON, `Cache-Control: no-store, private` | public | 404 resource not visible to an anonymous visitor or not an upload, 503 Redis down or slow |
| `/dataset/<id>/resource/<rid>/download-pass` | POST | form field `altcha` (base64 solution, req); CKAN CSRF token in the `X-CSRFToken` header (req); cookie `icipe_dl_pass` (opt) | 204 + `Set-Cookie: icipe_dl_pass=<token>; Path=/; Max-Age=<pass_ttl>; HttpOnly; SameSite=Lax` (+ `Secure` when `ckan.site_url` is https); `Cache-Control: no-store, private` | public | 400 JSON `{"error": "invalid"}` for every solution failure; 400 CSRF failure (CKAN default page, the JS treats any non JSON 400 as a CSRF failure); 404 not visible, not an upload, or project id mismatch; 503 Redis down or slow |

The challenge page, in both its download and preview modes, uses the same two plugin endpoints. Logged in users never need them, but may call them harmlessly. The 503 body is short plain text.

**Gate hook** (how it attaches): the plugin implements `IMiddleware` and, in `make_middleware(app, config)`, registers `app.before_request(gate)` on the Flask app. This runs after CKAN's own `ckan_before_request` (registered earlier in `flask_app.py`), so `current_user` is loaded. The hook acts only when `request.endpoint` is `resource.download` or `resource.view`, or ends in `_resource.download` or `_resource.view` (the per type blueprint that scheming registers, today `dataset_resource.download` and `dataset_resource.view`). Download endpoints get the challenge in mode `download`, view endpoints in mode `preview`. /develop confirms the exact endpoint names in the running app with `flask routes` (or `app.url_map`) before relying on them. Order inside the hook: enabled check, endpoint match, `resource_show` and `package_show` with the visitor's own context (hand over to the view on `NotFound` or `NotAuthorized`), `url_type` check, mark the response no cache (see *Cache headers*), login exemption (`current_user.is_authenticated` and the user's `state == "active"`), pass check, then the 403. The exemption comes after the lookups (changed by the 2026-12-16 review fix, commit `1c65d76`) so that exempt answers get the same cache header as gated ones; logged in users now pay the two lookups too, which is cheap. Runner up, rejected: replacing CKAN's download view with a plugin route on the same URL, which depends on blueprint registration order and breaks silently on a CKAN upgrade.

**Cache headers**: CKAN's `ckan_after_request` rewrites `Cache-Control` on every response to `public, max-age=<ckan.cache_expires>, must-revalidate`, unless `request.environ['__no_cache__']` is set, in which case it sets `private`. So the gate, on every answer for an uploaded file's download URL or view page (403, 503, allowed downloads with a pass, and the answers to exempt logged in and token users), and both plugin endpoints, set `request.environ['__no_cache__'] = True` and set `no-store` on the response. The final header is then `no-store, private`. Exempt users are included on purpose (2026-12-16 review fix): CKAN's download view (`send_file`) would otherwise mark the file `public`, and a proxy that cached it, for example on a `/fr/dataset/` path, could serve it to the next anonymous visitor with no challenge. The host proxy check found `/fr/dataset/` uncached today, so this is defence in depth that keeps the rule true if the host config ever changes. External link resources and private or unknown resources are left as CKAN makes them. Tests assert the final header on the 403 challenge, a gated 200, a gated 206, the pass endpoint's 204, and, for a session and a token on both `/dataset/` and `/fr/dataset/`, a 200, a 206, a HEAD and a view page.

**Redis client**: the plugin builds its own client once, `redis.Redis.from_url(config["ckan.redis.url"], socket_timeout=1, socket_connect_timeout=1)`, instead of `ckan.lib.redis.connect_to_redis()`, whose pool has no timeouts (a hung Redis would block all 4 uWSGI workers). Every Redis call is wrapped to catch `redis.exceptions.RedisError` (this includes timeouts), which becomes 503. A missing or unusable `ckan.redis.url` is raised as a `RedisError` too, so it also answers 503, not 500 (review fix).

**Previews** (self solving view page, as built): the view page is the one URL every preview goes through (the resource page iframe, the Fullscreen link, and the Embed code), so the gate guards it, and the challenge solves itself there.
1. **Resource page.** The icipe override of `package/snippets/resource_view.html` checks the template helper `h.icipe_download_gate_preview(resource)` (gate on, `url_type == "upload"`, visitor not exempt). When it is true, and the snippet isn't in CKAN's view editor preview (`to_preview`), every view renders as an iframe whose `src` is the view page (`<type>_resource.view`), even views CKAN would render inline (image, PDF). Inline views would request `/download/` directly and get the gate's 403 HTML instead of the file. The Fullscreen and Embed buttons keep CKAN's markup and point at the same view page URL, and a `<noscript>` message sits above the iframe. Otherwise the snippet is CKAN's (`super()`).
2. **View page.** The gate hook covers `resource.view` / `*_resource.view` with the same checks as downloads. Without a pass it answers 403 with `icipe/download_challenge.html` in mode `preview`: a minimal body (no logo, no file name, only "Loading the preview…"), the ALTCHA widget with `auto="onload"` and `display="invisible"`, a `<noscript>` message, and the login link with `target="_top"` so it leaves the iframe.
3. **Solve.** The same page script as the download challenge (`assets/download_gate.js`, `data-mode="preview"`) POSTs the solution to `download-pass`, then reloads its own URL, which now passes the gate and renders CKAN's real view page. Inside it, the view loads `/download/` with the pass cookie (`Path=/`). The HEAD probe, the CSRF retry, and the "cookies are required" message are the download page's (see *Challenge page*). The CSRF retry flag is keyed by the page's own path, so the iframes of one resource, which share one sessionStorage, never read each other's flag.
4. **One solve per view.** All iframes on a resource page load at the same time, before any pass exists, so each runs its own solve. Each solve earns a pass for the same resource under the same token (a later solve reuses the token from the first), which is harmless.
5. **Expiry.** No watcher on an already shown preview. Whatever loads the view page next after the pass expired (iframe reload, Fullscreen, page refresh) gets the challenge and solves again by itself, so no expiry watcher is needed. (The HEAD probe in step 3 runs once, right after a pass, never later.)
6. **Embeds on other websites** are cross site frames: the browser neither sends the `SameSite=Lax` cookies (pass and CKAN session) nor keeps new ones there. The CSRF retry or the HEAD probe then stops the page on its error or "cookies are required" message, with the login link. No loop, no file.

No view page template is overridden, and the resource page carries no extra script. Logged in users get CKAN's templates unchanged. Runner up, rejected (the first design in this spec): render iframes with `data-src`, solve once per resource page with one hidden widget, then fill in every `src`, plus an override of CKAN's view page template and a HEAD check to notice expiry. It saves the extra solves, but needs JS on the resource page, a second template override, separate handling for inline views, and its own expiry detection, while a direct Fullscreen or Embed load would still need the gate on the view page anyway.

**Challenge page**: a new standalone template, `templates/icipe/download_challenge.html`, that does not extend `page.html`. It contains the icipe logo, the resource name, a one line explanation, the ALTCHA widget (`auto="onload"`, challenge URL = `download-challenge`), the CSRF token rendered with `generate_csrf()` (this also sets CKAN's session cookie on the 403 response, which flask_wtf needs), a `<noscript>` message, and the login link. Flow in the page script:
1. On the widget's verified event, POST the solution to `download-pass` with the token in `X-CSRFToken`.
2. On 204, show "loading" and send a HEAD probe: `fetch(location.href, {method: "HEAD", credentials: "same-origin", cache: "no-store"})`. The gate answers HEAD like GET, so a 2xx means the browser now sends the pass cookie: reload `location.href`. A 403 means the cookie didn't stick: show "cookies are required" and stop, with no reload. Any other status, or a network error, shows the error message. Nothing is stored, so no stale state outlives the page. (This replaced a first build that set a sessionStorage flag keyed by resource id before the reload. Preview iframes of one resource share that storage, so one frame's flag could make a sibling frame show "cookies are required" by mistake, and a leftover flag could block a later visit.) If `navigator.cookieEnabled` is `false`, the page shows "cookies are required" before solving at all.
3. On a 400 that isn't the JSON `invalid` body (CSRF expired after CKAN's 3600 s token lifetime, or the Referer check failed), reload the page once for a fresh token, guarded by the sessionStorage flag `icipe_dl_csrf:<location.pathname>` (valid for 30 s, so an old flag never blocks a later visit). Any result other than another CSRF failure clears the flag.
4. On JSON `invalid`, reset the widget and solve once more, then show a short error with the retry link.
5. When the download starts, the page shows "Your download has started" with a link to the same URL. Files that the browser opens itself (HTML, text) simply replace the page, which is acceptable.

Text goes through `_()` so later catalogs can translate it (spec 0003 is paused, so English for now).

**Value sourcing**:
| Action | Value produced or used | Source |
|---|---|---|
| Gate: is this a gated download or view page? | endpoint name and mode | `request.endpoint`: `resource.download` or `*_resource.download` gives mode `download`; `resource.view` or `*_resource.view` gives mode `preview` |
| Resource page: render views as gated iframes? | bool | template helper `h.icipe_download_gate_preview(resource)`: gate `enabled`, `resource['url_type'] == "upload"`, and the visitor is not exempt (same check as the gate) |
| Preview iframe `src`, Fullscreen and Embed URL | view page URL | `h.url_for(package['type'] ~ '_resource.view', id=package['name'], resource_id=resource['id'], view_id=resource_view['id'], qualified=true)` |
| Gate: logged in? | user identity | `current_user.is_authenticated` (CKAN's Flask-Login loaders: session cookie, or API token via `load_user_from_request` / `_get_user_for_apitoken`) and `current_user.state == "active"` |
| Gate: may an anonymous visitor see it? | allowed / 403 / 404 | `resource_show` then `package_show` called with the same context the view uses (`user = current_user.name`), catching `NotFound` and `NotAuthorized` and handing over to the view |
| Resource id used in keys and signed data | canonical id | `rsc['id']` from `resource_show`, never the `<rid>` path text |
| Project id match (pass endpoint) | match / 404 | `package_show(<id>)['id']` == `rsc['package_id']` |
| Gate: upload or link? | `url_type` | the `resource_show` result (`url_type == "upload"`) |
| Gate: has a pass? | pass key exists | cookie `icipe_dl_pass` token + `rsc['id']`, Redis `EXISTS icipe:dlgate:pass:<token>:<rsc id>` |
| Pass endpoint: reuse the token? | token or new | cookie token, only if `EXISTS icipe:dlgate:tok:<token>`; else `secrets.token_urlsafe(32)` |
| Issue a challenge | ALTCHA v2 challenge | `altcha.create_challenge(...)` with `hmac_secret` = `ckanext.icipe.download_gate.secret`, expiry = now + 10 min, signed data holding `rsc['id']`, cost from `ckanext.icipe.download_gate.difficulty` (parameter names confirmed against the pinned version before build step 3) |
| Verify a solution | verified / expired / invalid | `altcha.verify_solution(payload, hmac_secret, ...)`, then signed data `rsc id` == this resource's `rsc['id']`, then Redis `SET NX` on the solution id (fails, so it was reused) |
| Pass lifetime | seconds | `ckanext.icipe.download_gate.pass_ttl` (default 3600, allowed 60 to 86400) |
| Cookie `Secure` flag | on/off | `ckan.site_url` scheme is `https` |
| Redis connection | client | `ckan.redis.url`, plugin client with `socket_timeout=1`, `socket_connect_timeout=1` |
| Client IP in log lines | IP string (record only, not trusted) | `X-Real-IP` request header (always set by Docker nginx, which overrides any client value), else `request.remote_addr` (dev, no nginx) |
| Resource name on the page | text | `resource_show` result `name`; if empty, the `<filename>` path part; if none, `rsc['id']` |
| Login return path | path | `request.path` of the current download request, quoted again with `urllib.parse.quote` (so an encoded `?`, `#` or `%` in the filename stays part of the path, review fix), passed as `next` to `h.url_for('user.login', next=...)`. /develop checks that the theme's login form keeps the query string in its `action`, and that a locale prefix and a non ASCII filename survive the round trip |
| Did the pass cookie stick? (after the 204) | `ok` / `cookies` / `error` | HEAD of `location.href` with `credentials: "same-origin"`, `cache: "no-store"`: 2xx gives `ok` (reload), 403 gives `cookies`, any other status or a network error gives `error` |
| CSRF retry flag | sessionStorage key | `icipe_dl_csrf:` + `location.pathname`, with a timestamp, honoured for 30 s |
| CSRF token | token | `csrf_token()` (flask_wtf's `generate_csrf`) rendered into the challenge page, in both modes, sent back in `X-CSRFToken` |
| Puzzle strength | cost | `ckanext.icipe.download_gate.difficulty` (int), default `5000`, ALTCHA's recommended PBKDF2/SHA-256 cost for the pinned library. Measured 2026-12-16: a mid range phone solves it in about 2 s, which meets the target, so the default stays |
| On or off | bool | `ckanext.icipe.download_gate.enabled` (default true), read with `toolkit.asbool` |
| Account creation guard | bools | `ckan.auth.create_user_via_web` and `ckan.auth.create_user_via_api` (both CKAN default `false`; production `/user/register` answers 403, checked 2026-12-16), read with `toolkit.asbool` |

**Key invariants**:
- The gate never sends file bytes to a request without an active login, a valid API token of an active user, or a pass key in Redis for that exact resource.
- The gate never answers a private, deleted, or unknown resource with anything other than what CKAN's view answers today, pass or no pass.
- Nothing quietly disables the gate. The only off switch is `enabled = false`, which logs a WARNING at every startup. A missing or short secret, an out of range `pass_ttl`, or public account creation stops CKAN from starting. Redis errors and timeouts answer 503, never the file.
- No request waits on Redis for more than about 1 s.
- Passes are never renewed or extended by use. The pass key's TTL is set once, when the pass is created.
- A solution earns at most one pass (`SET NX` on its id, written before the pass), only for the resource in its signed data.
- Redis keys and signed data use only `rsc['id']`.
- Only the server creates tokens. The cookie holds only a random token, and rights live in Redis.
- No user supplied URL is ever used to redirect. After a pass, the page reloads its own URL. The login link's `next` is the server's own `request.path`.
- Every answer for an uploaded file's download URL or view page (403, 503, allowed 200 and 206, for anonymous visitors and exempt users alike), the challenge response, and the pass response end with `Cache-Control: no-store, private` (`__no_cache__` set, plus `no-store`).
- Never turn on `proxy_intercept_errors` for the routes that reach CKAN in Docker nginx (`nginx/setup/default.conf`), or in the host proxy for `/dataset/`. It would replace the 403 challenge page with nginx's `error.html`.
- The plugin never logs the solution payload, the pass token, or the secret.
- The host proxy keeps `/<locale>/dataset/` uncached, keeps honouring `Cache-Control` (no `proxy_ignore_headers`), and does not intercept errors (recorded in Build plan step 6.1).

**Security model**:
- Who skips the gate: any request CKAN identifies as a user whose state is `active`: a browser session, or a valid API token. This is safe only because the public can't create accounts. `ckan.auth.create_user_via_web` and `ckan.auth.create_user_via_api` are both `false` (CKAN 2.11.7's declared defaults, and the generated `ckan.ini` sets `create_user_via_web = false` explicitly), and production's `/user/register` returns 403. AC-15 turns that fact into a startup check. Adding any plugin that creates accounts (SSO, self registration, social login) needs a new decision on this exemption first.
- nginx does no identity check. A fake `Authorization` header or session cookie reaches CKAN, which treats it as not logged in.
- CSRF: the pass endpoint uses CKAN's built in CSRF protection (flask_wtf, token in the session, a 3600 s lifetime, and the https Referer check that `WTF_CSRF_SSL_STRICT` enables). The token is sent in `X-CSRFToken`. A forged cross site POST could at most give the victim a pass for a public file.
- No personal data is stored. Redis holds random tokens and resource ids. Log lines hold resource id and client IP, the same as the nginx access log.
- The secret lives only in `.env` (git ignored) on the VM and locally, never in the repo. `.env.example` gets the key name with an empty value and the command to generate it.
- Not protected, on purpose: external link resources (the API and the resource page reveal their URL, which points off the portal), and DataStore content (not enabled). See Consequences.

**Configuration required** (declared through `IConfigDeclaration` in the plugin, set through `.env` with ckanext-envvars, where `CKANEXT__X__Y` becomes `ckanext.x.y`). The startup checks are one pure function (config in, list of errors out), called from `IConfigurable.configure`, so they can be unit tested. They run for the web app, every `ckan` CLI command, the container entrypoint, and the test runner alike, which is accepted: set the secret in `.env` and `test.ini` before the checks go in.
- `CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET` → `ckanext.icipe.download_gate.secret`: HMAC key that signs challenges. Required while the gate is on, at least 32 characters. Generate with `openssl rand -hex 32`. Changing it only invalidates challenges issued in the last 10 minutes, not passes.
- `CKANEXT__ICIPE__DOWNLOAD_GATE__ENABLED` → `ckanext.icipe.download_gate.enabled`: bool, default `true`. Leave unset in production.
- `CKANEXT__ICIPE__DOWNLOAD_GATE__PASS_TTL` → `ckanext.icipe.download_gate.pass_ttl`: int seconds, default `3600`, allowed 60 to 86400. Anything else, or a value that isn't an integer, stops startup.
- `CKANEXT__ICIPE__DOWNLOAD_GATE__DIFFICULTY` → `ckanext.icipe.download_gate.difficulty`: int, default `5000` (ALTCHA's recommendation for the pinned version; a mid range phone solves it in about 2 s). Raise it only with a new phone measurement, since a phone at about 2 s is already at the target. A value that isn't a positive integer stops startup.
- Python dependency `altcha==2.6.0` (MIT, v2 API) in `ckan/src/ckanext-icipecustomization/pyproject.toml` `[project]` `dependencies` (today `[]`). Production's `ckan/Dockerfile` only runs `pip install -e` on the extension, which reads that list and never reads `requirements.txt`. Putting `altcha` in `requirements.txt` or `setup.cfg` `install_requires` would work in dev (`bin/install_src`) and fail in production with `ImportError`. `redis` is already installed with CKAN.
- Browser widget: `altcha.min.js` from the npm package `altcha` (single file bundle with the default PBKDF2/SHA worker inside), vendored into the theme's `assets/vendor/altcha/` and served through webassets (fingerprinted URL, so the host proxy's 30 minute cache never serves a stale copy). Record the version and license in a header comment when vendoring. The research could not confirm the npm version and license (npm blocked the fetch), so check them on the package page.
- `test.ini` gets a fixed test secret, so the test suite starts.

**Critical test scenarios**:
- Anonymous blocked: `curl -i` both download URL forms, a `/fr/` form, and a `HEAD` of a public upload; each gives 403, the final header `Cache-Control: no-store, private`, and the challenge HTML. `curl -f -o x` fails, and `wget` saves nothing. Verifies **AC-1**.
- Browser happy path: open a download URL in a private window, see the page solve by itself, get the file. Verifies **AC-2**.
- Pass scope: with a pass for A, `curl` B with the same cookie and get 403. Verifies **AC-3**.
- Pass reuse and expiry: with a pass, run `curl -r 0-99` (206), a HEAD, and a second full GET (all succeed, each with `no-store, private`). Set `pass_ttl` to 60 in a test, wait past it, and get 403. Verifies **AC-4**.
- Cache headers: one test asserts the final `Cache-Control` on the 403, a gated 200, a gated 206, and the pass 204. Verifies **AC-1**, **AC-4**.
- Solution abuse: POST the same solution twice (second is 400), POST A's solution to B (400), POST garbage (400). Every body is exactly `{"error": "invalid"}`, and there is no `Set-Cookie` on any 400. Verifies **AC-5**.
- Login exemption: a logged in session and `curl -H "Authorization: <valid token>"` get the file, with `Cache-Control: no-store, private` on `/dataset/` and `/fr/dataset/` (200, 206, HEAD, view page). `Authorization: made-up`, a random `ckan` session cookie, and the token of a user set to `deleted` all get 403. Verifies **AC-6**.
- Access first: anonymous requests to an upload in a private project, a deleted resource, and an unknown id give the same status as with the gate off, with no resource name in the body. The challenge and pass endpoints give 404 for them. Issue a pass, make the project private, request the file with the pass, and get CKAN's 403 or 404. Verifies **AC-7**.
- Untouched paths: an external link resource's `/download/` redirects. `package_show`, `resource_show` and `/api/3/action/status_show` are unchanged. Resource and project pages render. Verifies **AC-8**.
- Previews: an anonymous browser on a resource page with an image, a PDF and a text view sees each preview appear with no click (one solve per view; the log shows one `pass issued` line for each), then the download needs no solve. `curl -i` a view page URL with no cookie gives 403, the preview challenge, and `no-store, private`. Open the Fullscreen view link in a fresh private window, and the preview appears after a background solve. With JavaScript disabled, the message shows. Delete the pass key in Redis while the page is open, reload the preview iframe, and it solves again by itself. Put the Embed code on a page served from another origin, and the frame shows the cookies or error message with the login link, with no reload loop. Logged in, an image view renders inline as CKAN does. Verifies **AC-9**.
- Fail closed: start CKAN with the secret unset (refuses, error names the setting; `bin/ckan search-index rebuild` refuses too). Set `PASS_TTL=0` (refuses). Stop Redis, then anonymous download and both endpoints give 503 and a token download still works. Pause Redis (`docker compose pause redis`), and an anonymous download answers 503 within about 1 s. Verifies **AC-10**.
- Off switch: `ENABLED=false`, recreate the container; anonymous downloads work and the startup log has the WARNING. Verifies **AC-11**.
- Logs: after the scenarios above, `bin/compose logs ckan-dev | grep 'icipe download gate:'` shows issued and failed lines with resource id and IP, and no payloads or tokens. Verifies **AC-12**.
- Page: the challenge page shows no "CKAN", and the leak guard test passes. The login link logs in and lands on the download, for `/dataset/...` and `/fr/dataset/...`, and for a resource whose filename has non ASCII characters. With cookies blocked for the site, the page shows "cookies are required" after the HEAD probe, with no reload and no loop. Verifies **AC-13**.
- CSRF behind nginx: through the local production compose, the pass POST works from a normal browser. From a page loaded with `Referrer-Policy: no-referrer` (browser setting or extension), record what happens; the page must reload once and then show an error, never loop. Verifies **AC-13**.
- Production: after deploy, anonymous `curl -i` to `https://data.icipe.org/dataset/<id>/resource/<rid>/download/<file>` and to the `/fr/dataset/...` form each give 403 and challenge HTML, twice in a row (not cached). A browser gets the file after the solve. Verifies **AC-14**.
- Account creation guard: set `CKAN__AUTH__CREATE_USER_VIA_WEB=true` and recreate, and CKAN refuses to start with the message. Then do the same with `CKAN__AUTH__CREATE_USER_VIA_API=true`. Verifies **AC-15**.
- Canonical id: earn a pass through the download URL that uses the project's name, then download through the URL that uses the project's id (and the reverse). Both work. POST a valid solution to `download-pass` under another project's id and get 404. Verifies **AC-16**.
- Server tokens: send a solve with a made up `icipe_dl_pass` cookie; the response sets a different, new token. A download with a made up token gets 403. Verifies **AC-17**.

## Build plan

No build approach is recorded in `AGENTS.md` (`<TBD, set by /scope>`), so this follows end to end slices (Tracer Bullet): first a thin gate that blocks anonymous downloads through every layer, then the puzzle that lets people through, then previews, then production.

1. **Config and startup guards.** First add a generated secret to your local `.env`, the keys to `.env.example` (secret empty, with the `openssl rand -hex 32` comment), and a test secret to `test.ini`. Then declare the four settings (`IConfigDeclaration`), and write the startup checks as one pure function (secret length, `pass_ttl` range, `difficulty` positive int, both account creation settings) called from `IConfigurable.configure`, which raises on any error and logs the WARNING when disabled. Recreate with `bin/compose up -d ckan-dev`. Satisfies **AC-10**, **AC-11**, **AC-15**.
2. **Thin gate.** `IMiddleware` plus `before_request` hook: endpoint match, login exemption with the `active` state check, access check handover, upload only, canonical `rsc['id']`, and a minimal 403 response for everyone else (no puzzle yet) with `__no_cache__` and `no-store`. Confirm the endpoint names with `flask routes`. Satisfies **AC-1**, **AC-6**, **AC-7**, **AC-8**, **AC-16**.
3. **Puzzle and passes.** Blocker first: check PyPI for a patch release after `altcha` 2.6.0, and confirm the `create_challenge` / `verify_solution` parameter names, the cost parameter, and the solution id field in the pinned version. Then add `altcha` to `pyproject.toml` `[project]` `dependencies` and reinstall (`bin/install_src`, `bin/reload`). Add the plugin's Redis client with 1 s timeouts, and the blueprint with `download-challenge` (GET only) and `download-pass` (JSON 400, `X-CSRFToken`, project id match, `SET NX` then one pipeline). Add server created tokens, the `Path=/` cookie, the pass check in the gate, 503 on any Redis error, the cache headers on every outcome, and the log lines. Vendor `altcha.min.js` into webassets. Build the full standalone challenge page (logo, name, widget, `generate_csrf()`, noscript, login link, the HEAD probe after a pass, the CSRF retry guard, "cookies are required"). Check the theme's login form keeps `next`. Tune `difficulty` on a phone. Satisfies **AC-2**, **AC-3**, **AC-4**, **AC-5**, **AC-10**, **AC-12**, **AC-13**, **AC-16**, **AC-17**.
4. **Previews.** Extend the gate hook to the view page endpoints (mode `preview`), add the preview mode to the challenge page, and override `package/snippets/resource_view.html` so anonymous visitors see every upload's views as iframes on the view page (the `icipe_download_gate_preview` helper), plus the noscript message. Each view then solves on its own. Satisfies **AC-9**.
5. **Local check behind nginx.** Run the production compose locally (`docker compose up -d --build`, as for spec 0001). First confirm the locally built production image has the dependency: `docker compose exec ckan python3 -c "import altcha; print(altcha.__file__)"` must succeed (an `ImportError` here means `altcha` is not in `pyproject.toml` dependencies). Then run the critical scenarios through `https://localhost:8443`, including `Range` (206) through nginx, the `/fr/` forms, the CSRF Referer case, and the 403 body arriving unchanged (not nginx's `error.html`). Satisfies **AC-1** to **AC-13**, **AC-16**, **AC-17**.
6. **Deploy.** Commit and push. On the VM, one command at a time:
   1. Read the host proxy site file (`sudo cat /etc/nginx/sites-available/data.icipe.org`) and record in this spec, before going further:
      - (a) whether the location that sends `/dataset/` uncached to port 81 also matches locale prefixed paths such as `/fr/dataset/` (if not, those downloads would fall into the cached `location /`);
      - (b) any `proxy_ignore_headers`, `proxy_cache_valid` or similar on the cached locations that would let it cache a response marked `private` or `no-store`;
      - (c) any `proxy_intercept_errors` or `error_page` that would replace the 403 page.

      If (a), (b) or (c) shows a problem, fix the host file first (back it up as for spec 0001), and record the change in this spec.

      **Recorded 2026-12-16** (deploy of `1c65d76`, also in [verify.md](verify.md)): no host change needed.
      - (a) The uncached location is `location ~* "^/([a-z]{2}(_[A-Z]{2})?/)?dataset/"`, so it matches `/fr/dataset/` (and any `xx/` or `xx_YY/` locale) as well as `/dataset/`. Gated downloads never reach the cached `location /`.
      - (b) `location /` has `proxy_cache_valid 30m` but no `proxy_ignore_headers`, so nginx honours `Cache-Control: private` and `no-store` and never caches such an answer, even on a path that falls in that location.
      - (c) No `proxy_intercept_errors` and no `error_page`, so the 403 challenge page arrives unchanged.
      Keep these three facts true when you change the host file: a new `proxy_ignore_headers Cache-Control`, a narrower `/dataset/` regex, or error interception would each break the gate.
   2. `sudo -u ckan-deploy git pull --ff-only`.
   3. `CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET` is already in `/opt/ckan-docker-icipe/.env` (added and checked 2026-12-16), so there is nothing to add. Check it still exists and is long enough, without printing it: `sudo awk -F= '$1=="CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET"{print length($2)}' /opt/ckan-docker-icipe/.env` should print one number, 32 or more (64 for an `openssl rand -hex 32` value). No output means the key is missing: add a fresh `openssl rand -hex 32` before the next step, or CKAN won't start.
   4. `sudo docker compose up -d --build --no-deps ckan`, then check `sudo docker compose logs --since=5m ckan` for a clean start.
   5. Run the production scenario against `https://data.icipe.org` with a real upload, on both `/dataset/...` and `/fr/dataset/...`.

   Satisfies **AC-14**.

## Consequences

**Positive**:
- Clients that can't run JavaScript (most bulk scrapers, `curl`, `wget`) never receive an uploaded file, and each file costs a JavaScript scraper a fresh puzzle.
- People keep downloading with about a second of waiting and no image puzzles. Direct links from papers and emails still work for people, because the challenge appears at the link itself.
- Staff and token holding scripts see no change. Anonymous scripts fail with a clear 403 instead of saving an HTML page as the data file.
- No third party: no Google or Cloudflare script, no keys from an outside service, no privacy notice change, and it works in regions where `google.com` is blocked.
- Fails loudly: a missing secret or public account creation stops CKAN at startup, and a slow Redis costs a 503 within a second instead of the whole site. The only off switch logs a WARNING at every start, so it can't go unnoticed.

**Negative / tradeoffs**:
- Visitors without JavaScript, or with cookies blocked, can't download or preview uploaded files without logging in.
- Headless browser scrapers can still solve the puzzle, one file at a time.
- Anonymous resumed downloads must resume within an hour of the solve. A resume later than that needs a new solve in a browser (download managers can't do it).
- Previews embedded on other websites never show the file to a visitor who isn't logged in; they show a message and the login link.
- A resource page runs one solve per view, so a page with several views costs a visitor's device several puzzles at once (each about a second). Image and PDF views that CKAN renders inline become iframes for anonymous visitors.
- Public scripts that fetched uploaded files anonymously by URL (for example a partner's pipeline) break until they use an API token. Their owners need an account, which staff must create.
- New code in the theme plugin (a request hook on download and view pages, two endpoints, one template override plus the challenge page, page JS, vendored widget), plus one Python dependency to keep updated.
- Every anonymous request to a download URL still reaches CKAN, and the gate repeats the view's two lookups (`resource_show`, `package_show`) on every request, including each `Range` request. It's cheap per request, but a bot flood on download URLs uses CKAN workers, unlike the Anubis path, which stops at nginx. Kept on purpose, so the access check always runs first.
- The startup checks also stop `ckan` CLI commands and the container entrypoint when the secret is missing.
- External links are not protected: the API and resource pages reveal their URLs, which point off the portal. Uploaded file URLs from the API (`package_show`, `resource_show`) are still gated when fetched, because they point at `/download/`.
- **DataStore is not covered.** `datastore` and `datatablesview` are not in `CKAN__PLUGINS`. Adding either needs a new decision first on gating `datastore_search`, the dump route and the DataTables export, because each would serve whole tables around this gate.

**Neutral**:
- Production's public account creation is off (`/user/register` answers 403) and must stay off while the gate exempts logged in users (enforced by AC-15).
- `X-Real-IP` from Docker nginx becomes a value the plugin reads (for logs only). It can be forged by anything that reaches `ckan:5000` directly (the dev stack, internal services), which is why it is never used for a decision.
- If DataPusher or another service is ever enabled to fetch uploads by URL, it must send an API token, or it will get the challenge.

## Follow-up

- [ ] Before vendoring, confirm the `altcha` npm package's current version and license (the research fetch was blocked), and record both in the vendored file's header.
- [ ] One week after go live, count `icipe download gate:` issued and failed lines (`docker compose logs --since=168h ckan | grep -c ...`). If failed solves or passes from a few IPs are high, revisit a limit on issuing passes (rejected for now, see rationale).
- [ ] Ask icipe IT or partners whether any script downloads uploaded files anonymously, and give them API tokens before go live.
- [ ] Add the gate's settings, the off switch, and the Redis 503 behaviour to `docs/local-development.md` troubleshooting.
- [ ] Record in root `AGENTS.md` `## Agent skills` a `Declined:` entry for an ALTCHA Agent Skill and MCP server (for /sync), and note the new `CKANEXT__ICIPE__DOWNLOAD_GATE__*` keys in the theme's nested `AGENTS.md`.
- [ ] Before adding `datastore` or `datatablesview` to `CKAN__PLUGINS`, run /architect on gating `datastore_search`, dump and export.
- [ ] Before adding any plugin that creates user accounts (SSO, self registration), run /architect on the login exemption.
