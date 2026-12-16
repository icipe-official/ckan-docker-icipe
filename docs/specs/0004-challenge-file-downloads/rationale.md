# 0004. Challenge before uploaded file downloads: rationale

Decision record for [index.md](index.md). /develop builds from `index.md`; this file explains why.

## Context

> ⚠️ Premise note: the scope row says the API is "not protected (including resource URLs returned by `package_show` and `resource_show`)". That's true for external links only. For an uploaded file, the URL the API returns points at the portal's own `/download/` route, so fetching it is still gated. The API answers metadata as before, but it doesn't hand over the file bytes. What stays open is external link resources (their URL points off the portal) and, if it is ever enabled, DataStore. A second point: a puzzle in the browser stops clients that can't run JavaScript. It does not stop a scraper that drives a real headless browser. The goal set at design time is to stop bots and scrapers, not to identify people, so that limit is accepted.

The portal (data.icipe.org, CKAN 2.11.7) holds 328 uploaded files and 39 external links across 313 projects (production API, 2026-12-16). Most uploads are small (median 0.1 MB), but 68 are over 5 MB and the largest is 520 MB: CSV, TIF, XLSX, ZIP and shapefile parts. Bots and scrapers pull these files, which costs bandwidth and CKAN workers on a 2 core VM with 4 uWSGI workers. Spec 0001 already showed that the scrapers here rotate across thousands of IPs, so any limit counted per IP mostly hits real people who share one, such as icipe staff behind the campus NAT.

The forces are these. Real visitors, many in regions where `google.com` is blocked, must still get files quickly, including through direct links in papers and emails. Staff and their scripts use the portal logged in or with API tokens and must not notice any change. The gate must fail closed: an earlier implementation in another project switched itself off when a key was missing and only logged a warning. Production sits behind two proxies (a host nginx that caches everything outside `/dataset/` for 30 minutes and drops any `/.` path except `/.within.website/`, then the Docker nginx from spec 0001). The project prefers reusing what it runs (CKAN, Redis, the theme plugin) over new services.

Facts checked for this decision: `ckan.auth.create_user_via_web` is declared `default: false` in CKAN 2.11.7's `config_declaration.yaml`, and the generated `ckan.ini` sets it to `false`. Production answers `/user/register` with 403. CKAN's download view serves uploads with `flask.send_file`, which already answers `Range` and conditional requests. CKAN identifies API token requests through its Flask-Login `request_loader` for every route, not only `/api/`. The preview plugins (image, PDF, text, geo, gallery) load uploaded files through the same `/download/` URL inside a view iframe.

Without a decision, large files stay free for any script to pull, and the only existing tool (Anubis, spec 0001) covers filtered searches only, failing open by design.

## Options considered

### Option 1: CKAN side gate with a self hosted ALTCHA puzzle (chosen)

The icipe theme plugin hooks CKAN's download route. Logged in users and valid API tokens pass. Everyone else gets a 403 page whose ALTCHA widget (open source, MIT) solves a proof of work puzzle in the browser, posts the solution to the plugin, and gets a one hour pass for that resource, stored in Redis and referenced by a random token cookie.

**Pros**:
- CKAN, which really knows who is logged in, makes the exemption decision, so a fake header or cookie gets nothing.
- The pass is shaped exactly as decided: per resource, fixed lifetime, reusable for range, resume and HEAD.
- No third party script, keys, or privacy notice. Works where Google is blocked.
- Fail closed is in our own code: a startup check, plus 503 on Redis errors.
- Each file costs a scraper a new solve.

**Cons**:
- The most new code of the options (hook, two endpoints, template override, preview JS).
- One new Python dependency (`altcha` 2.6.0, released the day before this spec) and one vendored widget to keep current.
- Every anonymous download URL hit reaches CKAN, even when it only gets the challenge page.
- Proof of work doesn't stop a headless browser.

### Option 2: Reuse Anubis through nginx

Route `/download/` requests to Anubis (spec 0001) through a new upstream with no backup server (fail closed). Use nginx `auth_request` to a small CKAN endpoint, so logged in and token requests skip Anubis.

**Pros**:
- Already deployed, and the host proxy already passes `/.within.website/`.
- Bot traffic stops at nginx and Anubis, never reaching CKAN.
- Almost no Python code.

**Cons**:
- The pass is Anubis's: one cookie for the whole site, 7 days, tied to IP. It can't be per resource, and shortening it would also shorten the filtered search pass. Running a second Anubis instance would clash on the cookie name.
- Anubis answers non JavaScript clients with a 200 HTML page, so anonymous scripts save HTML as the data file.
- `auth_request` adds a CKAN round trip to every download anyway, plus nginx config in two servers.
- Spec 0001's design is fail open (the backup upstream), so downloads need their own separate routing, which is easy to get wrong in a later edit.

### Option 3: CKAN side gate with Google reCAPTCHA (through recaptcha.net)

The other project's design (a `before_request` hook, verify form, pass in Redis), with its review findings fixed: login exemption, reusable passes, fail closed.

**Pros**:
- A proven shape, and a known widget that people recognise.
- reCAPTCHA's risk scoring catches some headless browsers that proof of work doesn't.

**Cons**:
- Google keys, Google's script on every challenge, and a line in the privacy notice.
- `google.com` is blocked in some regions, so it has to load from `recaptcha.net`, and outages or blocks there block downloads (fail closed means no files).
- The v2 checkbox sometimes asks for image puzzles, which is hard on slow links and for accessibility.

### Option 4: CKAN side gate with Cloudflare Turnstile

The same as Option 3 with Turnstile as the widget.

**Pros**:
- Usually no visible puzzle, and better privacy terms than reCAPTCHA.

**Cons**:
- Still a third party script, keys and a privacy notice line. The portal doesn't use Cloudflare otherwise.
- Same fail closed exposure to an outside service outage.

## Rationale

Option 1 was chosen because the decisions made before design (a per resource pass of fixed length, exemption decided by CKAN, fail closed, no Google dependency) all point at a gate that lives in CKAN and owns its own pass. Anubis (Option 2) is the cheapest to run and already deployed, but its pass model can't be made per resource without disturbing spec 0001. Its 200 challenge page also recreates the "HTML saved as the file" problem from the other project's review. The reCAPTCHA and Turnstile options (3 and 4) give the same CKAN side shape as Option 1, but bring an outside service into a fail closed path. On this portal, with visitors in regions where Google is blocked, that turns an outside outage into "nobody can download".

ALTCHA in particular, over writing the proof of work ourselves: the protocol (signed challenge, expiry, verify) is easy to get subtly wrong. ALTCHA ships both halves, a maintained Python library and a single file widget with an auto solve mode, under MIT. The library's own security guidance asks for a registry of used solutions until they expire, which the design does with Redis `SET NX`. Redis is already part of the stack, so no new service is added.

Some choices in the conversation changed the starting leanings. The pass grew from about 120 s to a fixed 1 hour: the gate only checks at the start of a request, so renewal on use would never help a single long GET, and one hour covers a slow 520 MB download plus a resume. A pass for one resource only lets a scraper download again a file it already has. No rate limit was added, because the scrapers rotate IPs (spec 0001) and a per IP limit would mostly hit the campus NAT. The log lines (AC-12) make it possible to add one later from evidence. The secret check, together with the startup guard on `create_user_via_web` (added during writing, so that switching on self signup can't silently turn the login exemption into an open door), keeps every config path loud.

### How the other project's review findings are handled

| Finding | Here |
|---|---|
| 1. API routes around the gate | Uploaded file URLs from the API still go through the gated `/download/`. External links are out of scope and stated in Consequences. DataStore needs a new decision before it is enabled. |
| 2. Scripts and token users get a 302 to captcha HTML; only sysadmins are exempt | Any logged in user or valid token skips the gate (AC-6). Everyone else gets a 403, not a 302 (AC-1). |
| 3. Single use passes break resume, range, HEAD | The pass is reusable for 1 hour per resource (AC-4). Solutions, not passes, are single use (AC-5). |
| 4. Per IP rate limit hits shared NAT | No limit. Logs let you add one later (AC-12). |
| 5. Missing keys turn the gate off | CKAN refuses to start (AC-10). The only off switch logs a WARNING (AC-11). |
| 6. DataStore and DataTables gates inactive | Not covered. Enabling those plugins requires a new decision (Consequences, Follow-up). |
| Minor: pass spent when the download fails | The pass is not spent by use. |
| Minor: google.com blocked; privacy notice | No Google, no third party. |
| Kept from that design | Passes in Redis with only an id in the cookie; an atomic Redis operation against double spending (`SET NX` on the solution); CSRF on the POST; no redirect taken from user input (the page reloads its own URL; login uses the server's `request.path`). |
| Not copied | `proxy_set_header X-Forwarded-For $remote_addr` (Docker nginx already recovers the real IP, spec 0001). |

### Other calls made while writing (pick, why, runner up)

- **Hook point**: `IMiddleware` registering `app.before_request`, because it leaves CKAN's download view (and its `Range` handling and download signal) untouched. Runner up: re registering the download URL in a plugin blueprint, which depends on registration order.
- **Pass binding**: per resource, not per IP. A one hour pass for one file isn't worth sharing across a scraper's IP pool, and IP binding would break visitors whose IP changes mid download. Runner up: bind to `X-Real-IP`.
- **Challenge lifetime**: 10 minutes, a constant. The page solves within seconds, and ALTCHA's guidance is 20 minutes to 1 hour for slower interactive use. A shorter lifetime keeps the used solution registry small. Runner up: 20 minutes.
- **Widget delivery**: vendored and served through webassets (fingerprinted URL), because the host proxy caches static paths for 30 minutes and a CDN would add a third party. Runner up: the `public/` folder with a version in the file name.
- **Endpoints under `/dataset/`**: the host proxy is understood not to cache `/dataset/` (an assumption that deploy step 6 checks, including `/fr/dataset/`), and the paths avoid `/.`, which the host proxy drops. Runner up: a top level path with `no-store` headers.
- **CSRF**: keep CKAN's default protection on the pass POST, with the token in the `X-CSRFToken` header and one page reload when it has expired. Runner up: exempt the blueprint, since a forged POST could only give the victim a pass.
- **Cookie path**: `Path=/`, not `/dataset/`, because production serves locale prefixed URLs (`/fr/dataset/...` answers 200), and the cookie holds no rights by itself. Runner up: `Path=/dataset/` plus one cookie per locale, which is fragile.

### Preview design changed during the build (2026-12-16)

The first design solved once per resource page: iframes rendered with `data-src`, one hidden widget, then every `src` filled in, plus an override of CKAN's view page template and a HEAD check to notice an expired pass. The build found a simpler shape and the spec now records it: the gate covers the view page itself, which answers a visitor without a pass with a small self solving challenge and then reloads into the preview. Why:
- The view page is the one URL behind every preview (the resource page iframe, Fullscreen, Embed), so one rule covers all three.
- CKAN renders some views (image, PDF) inline, not in an iframe. Inline, they fetch `/download/` straight away and would get the 403 HTML. Forcing them into a view page iframe for anonymous visitors puts them behind the same rule.
- No script on the resource page, no second template override, and no expiry detection: loading the view page again solves again.

The cost, accepted: one solve per view instead of one per page, so a resource page with several views runs several puzzles at once. A side finding: embeds on other websites can't work for anonymous visitors at all (the browser withholds `SameSite=Lax` cookies in cross site frames), not "only with an existing pass" as first written.

### Cookie check changed during the build (2026-12-16)

The first build noticed a pass cookie that didn't stick with a sessionStorage flag, `icipe_dl_reloaded:<rsc id>`, set before the reload: if the page came back with the flag set, it said "cookies are required". Two problems showed up. The preview iframes of one resource share one sessionStorage, so one frame's flag made its siblings stop with a false "cookies are required". And a flag left behind could block a later visit.

The page now asks the server instead: after the 204 it sends a HEAD to its own URL. The gate answers HEAD exactly like GET (AC-1), so a 403 there proves the browser isn't sending the cookie, before any reload. Nothing is stored. The cost is one extra small request per solve; on a download URL it is a HEAD, so no file bytes move. Runner up: keep the flag but key it by the page path. That fixes the sibling frames, but still infers the cookie problem from a second page load rather than checking it, and still leaves state behind. The CSRF retry keeps a flag (it has to survive its own reload), now keyed by the page path for the same sibling reason.

### Cross check (2026-12-16)

A read only review by a second model (Sonnet), checked against CKAN 2.11.7 source, found gaps that were all fixed in `index.md` at the engineer's direction:
- CKAN's `ckan_after_request` forcing `Cache-Control: public` unless `__no_cache__` is set
- `connect_to_redis()` having no timeouts (a hung Redis would block every worker)
- `create_user_via_api` as a second way to create accounts
- the canonical resource id
- startup checks also running for the CLI
- Fullscreen and Embed previews
- reload and CSRF retry loops
- tokens created only by the server
- settings ranges and the error body
- deleted users' sessions and tokens
- the cookie path under locale prefixes

The engineer widened the host proxy check (locale prefixed `/dataset/` routing, caching of `private` or `no-store` responses, error interception) into deploy step 6. One finding was left as it is on purpose: the gate repeats the view's `resource_show` and `package_show` on every request. Skipping them for pass holders would weaken the rule that CKAN's access check always runs first, and the cost is small.

The code review of 2026-12-16 ([docs/reviews/2026-12-16-master-download-gate.md](../../reviews/2026-12-16-master-download-gate.md)) found that answers to exempt users (logged in or token) kept CKAN's `public` cache header, which a proxy caching `/fr/dataset/` could have served to anonymous visitors. Two fixes were possible: mark every gated upload answer `no-store, private`, exempt users included, or rely on the host proxy never caching locale paths. The first was chosen (commit `1c65d76`), because it holds whatever the host config does; the deploy check then showed the host proxy does not cache `/fr/dataset/` either, so both layers now protect it. The cost is that logged in downloads are never cached by a proxy and pay the two lookups, which is small. The same fix made a missing Redis URL a 503 and quoted the login return path.

## References

**Project sources** (in this repo):
- Spec 0001 (`docs/specs/0001-anubis-filtered-search-challenge/`): Anubis setup, the fail open backup upstream, real IP recovery, host proxy rules, IP rotating scrapers
- Spec 0002 (`docs/specs/0002-portal-wording-icipe-terms/`): wording rules and the leak guard test the challenge page must pass
- `AGENTS.md`: envvars naming, plugin install rule, `.env` recreate rule, production storage and deploy rules
- `nginx/setup/default.conf`: routing for `/dataset/` and `proxy_intercept_errors` left off
- CKAN 2.11.7 source in the dev image: `ckan/views/resource.py` (`download`, `flask.send_file`), `ckan/config/config_declaration.yaml` (`create_user_via_web` default false), `ckan/config/middleware/flask_app.py` (`request_loader` for API tokens), `ckan/views/user.py` and `ckan/lib/helpers.py` (`next` / `came_from` checked by `url_is_local`)
- Production API, read only, 2026-12-16: resource counts and sizes, `/user/register` 403, `status_show` plugin list
- The other project's reCAPTCHA download gate and its review (shared at design time, not in this repo)

**Practices & standards**:
- Fail closed for security controls
- Use a random reference in the cookie, keep state on the server (no rights carried in the cookie)
- Single use tokens enforced with an atomic set if absent
- No open redirects: never redirect to a URL from user input
- HTTP 403 for refused content, so clients don't treat a challenge page as success

**Links** (checked on the web during design, 2026-12-16):
- ALTCHA Python library on PyPI (`altcha` 2.6.0, MIT, v2 API): https://pypi.org/project/altcha/
- ALTCHA Python library README (create, solve, verify; v1 names kept as `_v1`): https://github.com/altcha-org/altcha-lib-py/blob/main/README.md
- ALTCHA widget integration (`challenge`, `auto`, `display`, single file bundle): https://altcha.org/docs/integration/widget/
- ALTCHA security recommendations (registry of used solutions, expiry guidance): https://altcha.org/docs/integration/security-recommendations/
- ALTCHA proof of work settings (PBKDF2 cost guidance): https://altcha.org/docs/integration/proof-of-work-captcha/
