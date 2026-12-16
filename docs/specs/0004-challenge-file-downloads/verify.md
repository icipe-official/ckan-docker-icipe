# Verify: Challenge before file downloads · spec 0004 · updated 2026-12-16
_Steps derived from spec 0004 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Set up first (dev): a public project with an uploaded file (A), a second upload (B), an external link resource, a private project with an upload, a deleted upload, and uploads with image, text and PDF views. A sysadmin token, a plain user token, and a user you can set to `deleted`.

## UI / manual
- [ ] Private window, open an upload's `/download/<file>` URL → challenge page, the widget shows "Verifying…", the file downloads with no click, then the page says "Your download has started" with a "Download again" link → AC-2
- [ ] Challenge page shows the icipe logo, the resource name, no site header or menus, no "CKAN" anywhere → AC-13
- [x] JavaScript off, open the download URL → message that the download needs JavaScript or a login → AC-13 · ✓ 2026-12-16: 403 page shows the "needs JavaScript" message and the login link
- [x] Block the pass cookie (or block cookies for the site) → after the solve, the HEAD probe gets 403 and the page says "Cookies are required" with no reload at all (the network tab shows the POST, one HEAD, no second GET) → AC-13 · ✓ 2026-12-16: download and preview pages: GET 403, one POST 204, one HEAD 403, no second GET, "Cookies are required"; Firefox with all cookies off shows it before any solve
- [x] Private window, resource page with three previews of one resource → all three appear; none shows "Cookies are required" (the iframes don't share a reload flag) → AC-9 · ✓ 2026-12-16: CKAN shows one view per page, so a same site page on `localhost:8765` framed all three views: all show the image, 3 `pass issued` lines; clicking the three view tabs on the real page solves once
- [ ] Click "Log in to skip this check" on `/fr/dataset/.../download/<non ASCII name>.csv`, log in → back on the same `/fr/` URL and the file downloads → AC-13
- [ ] Private window, resource page of an image, a text file and a PDF → each preview appears with no click; each view solves on its own (one `pass issued` log line per view); downloading that file afterwards needs no second solve → AC-9
- [ ] Private window, the image and PDF views show inside iframes (not inline) → AC-9
- [ ] Fresh private window, open a view's Fullscreen URL directly → short "Loading the preview…", then the preview → AC-9
- [x] JavaScript off, resource page with a preview → the preview area says the preview needs JavaScript or a login → AC-9 · ✓ 2026-12-16: outer preview area and the iframe both show the message
- [x] With a preview open, delete the pass (cookie or Redis key), reload the preview iframe → it solves again by itself and shows the preview → AC-9 · ✓ 2026-12-16: Redis key deleted 1.9 s and 33.7 s after the solve, and the cookie deleted: each reload ran challenge, POST 204, HEAD 200, GET 200, one `pass issued` line
- [x] Paste a view's Embed code into a page served from a different site, not just another port (CKAN on `localhost`, the page on `127.0.0.1`, for example `python3 -m http.server 8765` opened as `http://127.0.0.1:8765/`; `localhost` on another port is the same site and still gets the cookies), open it in a private window → the frame shows the cookies or error message with the login link, never the file, no reload loop → AC-9 · ✓ 2026-12-16: CSRF 400, one reload, CSRF 400, then "The check did not work" with the login link (`target=_top`); still 2 view GETs after 5 s more; no file
- [x] Logged in, resource page of an image or PDF → CKAN's normal inline view, no challenge → AC-6, AC-9 · ✓ 2026-12-16: image inline as CKAN's `<img>` (200), PDF view loads the file (200), no gate log lines
- [ ] Through the local production compose (`https://localhost:8443`), the pass POST works from a normal browser; with `Referrer-Policy: no-referrer` the page reloads once then shows an error, never loops → AC-13 · 2026-12-16: build step 5 browser check through nginx passed; the `no-referrer` case is not recorded separately, so this stays open

## Commands
- [x] `curl -i` an upload's `/download`, `/download/<file>` and `/fr/dataset/.../download/<file>` → 403, challenge HTML, final `Cache-Control: no-store, private` (no `public`, no `max-age`) → AC-1 · ✓ 2026-12-16: all three forms 403, challenge HTML, `no-store, private`
- [x] `curl -I` the same URL → 403, `Cache-Control: no-store, private` → AC-1 · ✓ 2026-12-16: 403, `no-store, private`
- [x] `curl -f -o x <download URL>` → exit code 22; `wget <download URL>` → no file saved → AC-1 · ✓ 2026-12-16: curl exit 22, wget exit 8, no file saved
- [x] `curl -i` a view page `/dataset/<id>/resource/<rid>/view/<view_id>` of an upload, no cookie → 403, preview challenge HTML, `Cache-Control: no-store, private` → AC-9 · ✓ 2026-12-16: image view 403, `data-mode="preview"`, `no-store, private`
- [x] With a pass for A, `curl` B with the same cookie → 403 → AC-3 · ✓ 2026-12-16: pass for doc.pdf, notes.txt 403
- [x] With a pass: full GET (200), `curl -r 0-99` (206, 100 bytes), HEAD (200), each `Cache-Control: no-store, private` → AC-4 · ✓ 2026-12-16: doc.pdf GET 200, Range 206 with 100 bytes, HEAD 200, all `no-store, private`
- [x] Set `CKANEXT__ICIPE__DOWNLOAD_GATE__PASS_TTL=60`, recreate, earn a pass, wait 70 s → next request 403; the pass key TTL never grows on use (`redis-cli TTL icipe:dlgate:pass:<token>:<rid>` only falls) → AC-4 · ✓ 2026-12-16: on a second `ckan run` with the setting (not a recreate): 200 at 0 s and 30 s, TTL 60 then 29, 403 at 70 s, key gone
- [x] POST the same solution twice (second 400), A's solution to B (400), garbage (400) → every body exactly `{"error": "invalid"}`, no `icipe_dl_pass` in `Set-Cookie` → AC-5 · ✓ 2026-12-16: all three 400 `{"error": "invalid"}`, no pass cookie
- [x] `curl -i -H "Authorization: <sysadmin token>"` and `<plain user token>` on `/dataset/...` and `/fr/dataset/...` → file 200 with `Cache-Control: no-store, private`; `Authorization: made-up` → 403 challenge; random `ckan` session cookie → 403 challenge → AC-6 · ✓ 2026-12-16: both tokens 200 on `/dataset/` and `/fr/dataset/`, also Range 206 and HEAD, all `no-store, private`; made up token and random session 403
- [x] Set a user to `deleted` (`user_delete`), use their token → 403 challenge → AC-6 · ✓ 2026-12-16: throwaway user, token 200 before `user_delete`, 403 challenge after
- [x] Anonymous: upload in a private project → CKAN's 403, no challenge, no resource name; deleted resource → 404; unknown id → 404; `download-challenge` for the private one → 404 → AC-7 · ✓ 2026-12-16: private 403 with no challenge (name only in CKAN's echoed URL), deleted 404, unknown 404, `download-challenge` 404
- [x] Earn a pass, make the project private, request the file with the pass → CKAN's 403, no file → AC-7 · ✓ 2026-12-16: 200 with the pass, then 403 and no file after `package_patch private=true`
- [x] External link resource `/download` → 302 to the link; `resource_show`, `package_show`, `status_show` unchanged; resource and project pages 200 → AC-8 · ✓ 2026-12-16: 302 to the link (anonymous and token); `status_show`, `package_show`, `resource_show`, project and resource pages 200
- [x] Start with `CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET` unset, `short`, `PASS_TTL=0`, `PASS_TTL=abc`, `DIFFICULTY=0` (`docker compose -f docker-compose.dev.yml exec -e ... ckan-dev ckan user list`) → each refuses with an error naming the setting → AC-10 · ✓ 2026-12-16: all five refuse naming the setting; a valid run lists users
- [x] `bin/compose stop redis` → anonymous download, `download-challenge`, and a `download-pass` POST with a valid CSRF token → 503, `no-store, private`; token download → 200 → AC-10 · ✓ 2026-12-16: all 503 with `no-store, private` (also the view page, and the preview iframe shows the unavailable message); token download 200
- [x] `bin/compose pause redis` → anonymous download answers 503 in about 1 s (`curl -w %{time_total}`) → AC-10 · ✓ 2026-12-16: 503 in 1.02 s and 1.04 s, `no-store, private`; 403 again after unpause
- [x] `CKANEXT__ICIPE__DOWNLOAD_GATE__ENABLED=false`, recreate → anonymous download gets the file; startup log has the `icipe download gate: the download gate is OFF` WARNING → AC-11 · ✓ 2026-12-16: on a second `ckan run` with the setting: file 200, OFF WARNING in its log
- [x] After the steps above, `bin/compose logs ckan-dev | grep 'icipe download gate:'` → INFO `pass issued` and WARNING `rejected solution, reason=...` lines with resource id and IP; no payloads, tokens or secret → AC-12 · ✓ 2026-12-16: `pass issued` and `reason=reused`, `other_resource`, `malformed` lines with resource and IP; no tokens, payloads or secret
- [x] `CKAN__AUTH__CREATE_USER_VIA_WEB=true`, then `CKAN__AUTH__CREATE_USER_VIA_API=true` → CKAN refuses to start with the account creation message pointing at spec 0004 → AC-15 · ✓ 2026-12-16: each refuses with the account creation message naming spec 0004
- [x] Earn a pass via the URL with the project name, download via the URL with the project id (and the reverse) → 200 both; POST a valid solution to `download-pass` under another project's id → 404 → AC-16 · ✓ 2026-12-16: name then id 200, id then name 200, pass POST under `kenya-vl-hospitals` 404
- [x] `curl --cookie icipe_dl_pass=<43 made up chars>` download → 403; solve with that cookie → response sets a different token → AC-17 · ✓ 2026-12-16: 403; solve with it set a different token
- [x] Production, after deploy: anonymous `curl -i` to a real upload on `https://data.icipe.org/dataset/...` and `/fr/dataset/...`, twice each → 403 and challenge HTML every time, not nginx's error page or a cached copy; a browser gets the file after the solve; a logged in browser gets it directly → AC-14 · ✓ 2026-12-16: `/dataset/` and `/fr/dataset/` each gave 403 challenge with `Cache-Control: no-store, private`, twice each (not cached); `curl -f` exits 22; `status_show` 200; a private window browser got the file after the solve on both forms; a logged in browser got it directly

## Deploy record (build step 6, 2026-12-16)
- VM pulled `1c65d76`; `CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET` was already in `.env` (length 64); `ckan` rebuilt and started cleanly.
- Host proxy check (step 6.1), no host change needed:
  - (a) the `/dataset/` location `~* "^/([a-z]{2}(_[A-Z]{2})?/)?dataset/"` also matches `/fr/dataset/` and is uncached.
  - (b) `location /` has `proxy_cache_valid 30m` but no `proxy_ignore_headers`, so a `private` or `no-store` answer is never cached.
  - (c) no `proxy_intercept_errors` and no `error_page`, so the 403 page arrives unchanged.

## Value sourcing
- [x] Endpoint match: a non download endpoint under `/dataset/` (resource page) is never gated; both `resource.download` and `dataset_resource.download` are → value: endpoint name · ✓ 2026-12-16: resource page 200; `/download` and `/download/<file>` gated
- [ ] Login: a session and a token of an `active` user skip; `deleted` or `pending` users do not → value: user identity and state
- [x] Access check: uses the visitor's own context, so a private resource answers as CKAN does → value: allowed / 403 / 404 · ✓ 2026-12-16: private 403, deleted 404
- [x] Canonical id: Redis keys and challenge data hold `rsc['id']` even when the URL uses the project name → value: resource id · ✓ 2026-12-16: pass via id URL opens the name URL and back; challenge `data.rid` is the resource id
- [x] Project match: `download-pass` under the wrong project id → 404 → value: project id match · ✓ 2026-12-16: 404
- [x] Upload or link: link resources are never gated → value: `url_type` · ✓ 2026-12-16: link 302, no challenge
- [x] Pass check: only `icipe:dlgate:pass:<token>:<rid>` decides → value: pass key exists · ✓ 2026-12-16: key expiry turns 200 into 403
- [x] Token reuse: a cookie token is reused only if `icipe:dlgate:tok:<token>` exists; otherwise a new one → value: token · ✓ 2026-12-16: made up token replaced
- [x] Challenge: signed with the secret, expires in 10 minutes, `data.rid` = this resource, `cost` = difficulty → value: ALTCHA challenge · ✓ 2026-12-16: signed, `expiresAt` now + 600, `data.rid` this resource, `cost` 5000
- [ ] Verify: expired, bad signature, wrong solution, other resource and reused all give the same 400 → value: verified or not
- [x] Pass lifetime: cookie `Max-Age` and Redis TTL equal `pass_ttl` → value: seconds · ✓ 2026-12-16: `Max-Age=3600`, Redis TTL 3590 just after
- [ ] Cookie `Secure`: present when `ckan.site_url` is https (local production compose, production), absent on `http://localhost:5000` → value: on/off
- [x] Redis client: 1 s timeouts (paused Redis answers in about 1 s) → value: client · ✓ 2026-12-16: paused Redis 503 in about 1.0 s
- [ ] Log IP: behind nginx it is the `X-Real-IP` value; on dev it is `request.remote_addr` → value: IP string
- [x] Resource name: a resource with an empty name shows the filename from the URL, else its id → value: text · ✓ 2026-12-16: empty name shows `secretplan.csv`
- [x] Login return path: keeps the locale prefix and a non ASCII filename → value: path · ✓ 2026-12-16: `/fr/` `next` keeps `caf%C3%A9.csv`, `a%3Fb.csv`, `a%23b.csv` whole
- [x] CSRF token: a POST without `X-CSRFToken` gets CKAN's HTML 400, not the JSON one → value: token · ✓ 2026-12-16: HTML 400
- [x] Difficulty: a mid range phone solves in about 2 s or less at the chosen value → value: cost · ✓ 2026-12-16: about 2 s at difficulty 5000, default kept
- [x] On/off: unset means on → value: bool · ✓ 2026-12-16: dev `.env` has no ENABLED key and the gate is on
- [x] Account creation guard: both settings checked → value: bools · ✓ 2026-12-16: web and api each refuse

## Acceptance-criteria coverage
- AC-1 … curl forms, HEAD, curl -f, wget · AC-2 … private window download · AC-3 … pass for A on B · AC-4 … repeat, Range, HEAD, expiry · AC-5 … reuse, cross resource, garbage · AC-6 … tokens, session, fake creds, deleted user · AC-7 … private, deleted, unknown, pass then private · AC-8 … link redirect, API, pages · AC-9 … previews, Fullscreen, no JS, re solve, logged in inline, view page 403, embed message · AC-10 … startup refusals, Redis stopped and paused · AC-11 … off switch · AC-12 … log lines · AC-13 … page content, no JS, cookies, login round trip, CSRF behind nginx · AC-14 … production sweep · AC-15 … account creation guard · AC-16 … URL forms, project mismatch · AC-17 … made up token
