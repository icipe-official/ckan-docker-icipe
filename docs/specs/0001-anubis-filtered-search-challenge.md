# 0001. Challenge filtered searches with Anubis

**Date**: 2026-12-09
**Status**: Accepted

## Summary

Scrapers keep taking the portal down by requesting thousands of filtered project searches (for example `/dataset/?tags=X&res_format=CSV`), each from a different IP. We will put Anubis (a small open source container that makes a browser solve a quick JavaScript puzzle before it gets the page) in front of filtered searches only. Real browsers pass in about a second and are not asked again for 7 days; scrapers that do not run JavaScript only ever see the challenge page and never reach CKAN. The rate limit moves behind Anubis, so it counts only searches that really reach CKAN, and everything else on the site (home, project pages, plain keyword search, the API) is routed exactly as today.

## Context

On 2026-12-08 and again on 2026-12-09 `data.icipe.org` stopped responding: nginx returned 504 (gateway timeout) on most pages. CKAN logs showed a steady flood of filtered searches such as `/dataset/?_res_format_limit=0&tags=Pest+ecology&res_format=SHP`. Each one is an uncached Solr search that takes about 1.4 seconds in CKAN, and CKAN had only 2 uWSGI workers (the processes that answer web requests), so the queue grew until every request timed out.

One hour of nginx logs on 2026-12-09 showed 3,405 filtered searches from 3,184 distinct IPs that never loaded the site's JavaScript or CSS, against 77 from 8 IPs that did. That is about one request per IP, with ordinary Chrome user agents: a scraper spread over a residential proxy network (a pool of thousands of household IPs). Anything keyed on the IP address, such as a per IP rate limit, fail2ban, or an IP block list, cannot work against it.

Three mitigations are live now. Nginx refuses requests with 5 or more filter values (400, commit `c5fae9b`). Nginx caps all filtered searches site wide at 30 per minute with a burst of 10 (429, commit `f5f2247`). CKAN runs 4 uWSGI workers through `EXTRA_UWSGI_OPTS=-p 4` in the VM's `.env`. These keep the site up, but the site wide cap is shared with real visitors: while the scraper runs, a real person clicking a filter often gets the error page.

Constraints: the VM has 2 CPU cores and about 5.8 GB of free RAM. There is no CDN or firewall in front of it; DNS for `icipe.org` is at Network Solutions and changes go through icipe IT. Traffic reaches the container nginx through a proxy on the VM host, so nginx sees every request as coming from the Docker gateway (`172.18.0.1`) and the real visitor IP is only in `X-Forwarded-For`. The repository's dev setup (`docker-compose.dev.yml`) has no nginx. Doing nothing leaves real users locked out of filtered search whenever the scraper is active, and the site one traffic spike away from another outage.

## Requirements

**User stories**:
- As a visitor, I want filtered project searches to work even while scrapers are active, so that I can find projects by tag, format, license or theme.
- As the portal maintainer, I want scraper traffic stopped before it reaches CKAN, so that the site stays up without me restarting containers.
- As the portal maintainer, I want an instant way to turn the challenge off, so that a problem with it never takes the site down.

**Acceptance criteria**:
- **AC-1**: A filtered search (any URL whose query string has `tags`, `res_format`, `license_id`, `organization` or `groups`) from a client that does not run JavaScript, such as `curl`, receives the Anubis challenge page, and no matching request appears in the CKAN log.
- **AC-2**: The same filtered search in a real browser shows the challenge briefly, solves it without any click, and then shows the CKAN results. Further filtered searches from that browser go straight to results, with no challenge, for 7 days while its IP stays the same.
- **AC-3**: Requests with none of those filter parameters (home `/`, `/dataset/`, `/dataset/?q=...`, project and resource pages, `/theme/...`, `/group/...`, static files), and every request under `/api/` whatever its parameters, never pass through Anubis and behave exactly as before.
- **AC-4**: When the Anubis container is stopped, filtered searches are served by CKAN through the rate limited path instead of failing, and nginx still starts, restarts and reloads normally while Anubis is stopped.
- **AC-5**: Anubis receives the real visitor IP, taken from `X-Forwarded-For`, in `X-Real-IP`, and the nginx access log shows public visitor IPs in its first field instead of `172.18.0.1`.
- **AC-6**: A browser that passed the challenge is not challenged again after the Anubis container restarts.
- **AC-7**: Requests with 5 or more filter values still get the 400 response, before Anubis is involved.
- **AC-8**: `/robots.txt` keeps its current rules and also tells crawlers not to fetch filtered search URLs.
- **AC-9**: The filtered search rate limit counts only requests that reach CKAN (passed through Anubis, or the fallback path). Challenge pages served by Anubis are never rate limited, so while many non JavaScript clients are being served the challenge, a browser that has solved it still gets results, not 429.
- **AC-10**: Once AC-1 to AC-9 are confirmed on the VM, the limit on CKAN bound filtered searches is raised from 30 to 120 per minute.

## Options considered

### Option 1: Anubis in front of filtered searches only (nginx routes by query string)

A pinned Anubis container joins the Compose stack. Nginx sends requests whose query string contains a filter parameter to Anubis, which challenges them and forwards passed requests to CKAN. All other requests go from nginx to CKAN as today.

**Pros**:
- Stops exactly the traffic that causes outages: 98% of filtered searches came from clients that never run JavaScript.
- No change for the API, project pages, search engines on normal pages, or link previews.
- Free, lives in this repository, needs nothing from icipe IT or a budget.
- Can be switched off instantly by stopping one container.

**Cons**:
- One more container to keep updated (Anubis releases often).
- Visitors with JavaScript disabled cannot use filtered search.
- If the scraper moves to a headless browser (a real browser run by a script), it will solve the challenge and this stops helping.

### Option 2: Anubis in front of the whole site

Same container, but every HTML page goes through it.

**Pros**:
- Covers any future scraper pattern, not just filtered search.

**Cons**:
- Search engines, link previews and simple tools (scripts, accessibility checkers) get the challenge on project pages, which hurts discovery of the research data the portal exists to share.
- Challenges far more real visitors for no measured gain: normal pages are cheap and were never the problem.

### Option 3: Azure Front Door with WAF bot rules

Move `data.icipe.org` behind Azure Front Door (Microsoft's edge proxy) and use its web application firewall rules to detect bots.

**Pros**:
- Managed, stops traffic before it reaches the VM, and can also catch headless browsers in the Premium tier.

**Cons**:
- Needs a DNS change by icipe IT and a monthly Azure fee; the bot rules need the more expensive Premium tier.
- Weeks of coordination for a problem that is measured as non JavaScript clients, which a free challenge already stops.

### Option 4: Keep tightening nginx (lower filter count, stricter rate limit)

Block 3 or more filter values and lower the site wide cap.

**Pros**:
- No new component.

**Cons**:
- Blocks real users more than scrapers: the cap is shared, and scrapers already send 1 to 4 filter values.
- Does not tell a person from a scraper, so it can only ever trade availability for protection.

## Decision

**Chosen option**: Option 1: Anubis in front of filtered searches only.

Run a pinned Anubis container that challenges every request nginx routes to it, route only non API requests with filter parameters there, and move the rate limit to an internal nginx listener that sits between Anubis (or the fallback path) and CKAN, so only searches that reach CKAN are counted.

## Rationale

The log evidence decides this. The harmful traffic is one request per IP from thousands of IPs, so no IP based rule can stop it, and the only reliable difference between it and real visitors is that it never runs JavaScript (3,184 of the 3,192 IPs sending filtered searches in the sample hour). A JavaScript challenge targets that difference directly, at no cost and with no dependency on icipe IT, which rules out Option 3 for now. Option 4 cannot tell people from scrapers, which is the problem with the current state.

Limiting the challenge to filtered searches (rather than Option 2) keeps the change as small as the problem: filtered searches are the only expensive pages, and every other page stays fully open to search engines, link previews and the API. Routing by query string reuses the exact pattern already proven by the live rate limit (`$facet_limit_key` in `nginx/setup/default.conf`), so nginx and Anubis agree on what counts as a filtered search, and Anubis needs only a one rule policy (challenge everything it receives). Running Anubis as a reverse proxy in the request chain, rather than through the nginx `auth_request` mode, keeps the nginx config to one routing map and an upstream with a backup server, which also gives the fail open behaviour (AC-4).

The rate limit protects CKAN, so it must count what reaches CKAN. Left in front of Anubis, scraper hits on the challenge page (about 57 a minute in the sample hour) would use up the shared budget and real users who had passed the challenge would still get 429. Putting the limit on an internal listener that both the Anubis path and the fallback path go through means challenge pages cost nothing against the budget, and the fallback path is still protected when Anubis is down (engineer's direction in review, verified in a mock run: 60 non JavaScript filtered searches produced 60 challenge pages and zero requests on the internal listener).

Operational reality: one small Go container (Anubis is a single binary, a few tens of MB of RAM) on the existing Compose stack, pinned to `v1.28.2` and updated by hand like the other images. The real risk is a scraper upgrading to a headless browser. If the 504s return while Anubis is live, that is the signal to revisit Option 3.

## Feature design

**Data model sketch**: no data or schema change. The only state is the Anubis pass, a signed cookie (JWT, a token signed with a private key) stored in the visitor's browser and valid for 7 days. It is tied to the visitor's IP through the `X-Real-IP` header (the Anubis default `-jwt-restriction-header X-Real-IP`).

**Request flow**:
```
visitor -> host proxy -> nginx :80/:443 (public server)
   /api/...                         -> ckan:5000                              (always, any params)
   no filter params                 -> ckan:5000                              (unchanged)
   5+ filter values                 -> 400                                    (unchanged)
   filter params                    -> anubis:8923
        no valid pass               -> challenge page from Anubis             (never rate limited)
        valid pass                  -> nginx:8081 (internal, rate limited) -> ckan:5000
        anubis unavailable          -> 127.0.0.1:8081 (same internal listener, rate limited) -> ckan:5000
   /.within.website/...             -> anubis:8923                            (Anubis's own scripts and API)
internal listener nginx :8081: over the limit -> 429 error page (passed back to the visitor through Anubis)
```

**Interface surface** (configuration, no application endpoints). All in `nginx/setup/default.conf` unless stated:
| Piece | What it must contain |
|---|---|
| nginx base image (`nginx/Dockerfile`) | `FROM nginx:1.30-alpine` instead of the floating `nginx:stable-alpine` (1.30.8 is the version the mock runs used). The `resolve` parameter on upstream `server` lines needs open source nginx 1.27.3 or later |
| Resolver | `resolver 127.0.0.11 valid=10s ipv6=off;` (Docker's internal DNS) at http level, so upstream names are looked up while running and a stopped Anubis never stops nginx from starting |
| Upstreams | `upstream ckan_backend { zone ckan_backend 64k; server ckan:5000 resolve; }` and `upstream anubis_backend { zone anubis_backend 64k; server anubis:8923 resolve; server 127.0.0.1:8081 backup; }` |
| Routing map | `map $facet_limit_key $search_backend { facet anubis_backend; default ckan_backend; }` reusing the existing `$facet_limit_key` map |
| Proto map | `map $http_x_forwarded_proto $fwd_proto { "" $scheme; default $http_x_forwarded_proto; }` so a direct local test still sends the right scheme |
| Rate zone | the existing `limit_req_zone $facet_limit_key zone=facets:1m rate=30r/m;` stays at http level; `120r/m` only at AC-10 |
| Public server, real IP | `set_real_ip_from 172.16.0.0/12;` `real_ip_header X-Forwarded-For;` `real_ip_recursive on;` so `$remote_addr` becomes the visitor IP |
| Public server, headers | `proxy_set_header Host $http_host;` `X-Real-IP $remote_addr;` `X-Forwarded-For $http_x_forwarded_for;` (passed through unchanged, so the visitor IP is not doubled) `X-Forwarded-Proto $fwd_proto;` |
| Public `location /` | remove `limit_req` and `limit_req_status` from here; `proxy_connect_timeout 2s;` `proxy_pass http://$search_backend;` (no trailing slash, the full original URI is passed as today); keep the existing, inactive `proxy_cache_*` lines untouched |
| Public `location /api/` | `proxy_pass http://ckan_backend;` (never Anubis, never rate limited, as today) |
| Public `location /.within.website/` | `proxy_connect_timeout 2s;` `proxy_pass http://anubis_backend;` (no rate limit) |
| Internal server | `listen 8081;` `allow 127.0.0.1; allow 172.16.0.0/12; deny all;` `limit_req zone=facets burst=10 nodelay;` `limit_req_status 429;` the same `error_page` list and `location = /error.html` as the public server; `location / { proxy_set_header Host $http_host; X-Real-IP $http_x_real_ip; X-Forwarded-For $http_x_forwarded_for; X-Forwarded-Proto $http_x_forwarded_proto; proxy_pass http://ckan_backend; }`. Port 8081 is never published in `docker-compose.yml` |
| Anubis service (`docker-compose.yml`) | image `ghcr.io/techarohq/anubis:v1.28.2`; networks `ckannet`; `restart: unless-stopped`; no published ports; healthcheck `test: ["CMD", "/ko-app/anubis", "-healthcheck"]`; volume `./anubis/botPolicy.yaml:/data/botPolicy.yaml:ro`; `environment:` `BIND: ":8923"`, `TARGET: "http://nginx:8081"`, `DIFFICULTY: "4"`, `POLICY_FNAME: "/data/botPolicy.yaml"`, `ED25519_PRIVATE_KEY_HEX: "${ANUBIS_ED25519_PRIVATE_KEY_HEX:?set ANUBIS_ED25519_PRIVATE_KEY_HEX in .env}"`, `REDIRECT_DOMAINS: "${ANUBIS_REDIRECT_DOMAINS:?set ANUBIS_REDIRECT_DOMAINS in .env}"` |
| Service dependencies | no `depends_on` between `nginx` and `anubis` in either direction (each finds the other by name at request time; this also avoids a startup loop) |
| Policy (`anubis/botPolicy.yaml`) | one rule: `name: challenge-everything`, `path_regex: .*`, `action: CHALLENGE` |
| robots.txt | new `ckan/src/ckanext-icipecustomization/ckanext/icipecustomization/public/robots.txt`: the rules served today (`User-agent: *`, `Crawl-delay: 10`, `Disallow: /admin/`, `/login/`, `/search/`, taken from the built image's file, not from memory) plus `Disallow: /*?*tags=`, `/*?*res_format=`, `/*?*license_id=`, `/*?*organization=`, `/*?*groups=` |

**Value sourcing**:
| Action | Value produced or used | Source |
|---|---|---|
| Route a request | Anubis or CKAN | `/api/` location first; otherwise `$facet_limit_key` (existing map on `$args`) -> `$search_backend` map |
| Bind the pass to a visitor | visitor IP in `X-Real-IP` | `$remote_addr` after the realip module reads `X-Forwarded-For` from the host proxy (trusted range `172.16.0.0/12`) |
| Sign the pass cookie | Ed25519 private key | `.env` `ANUBIS_ED25519_PRIVATE_KEY_HEX` (64 hex characters, generated once with `openssl rand -hex 32`), passed as `ED25519_PRIVATE_KEY_HEX`; Compose refuses to start Anubis if it is empty |
| Redirect back after the challenge | allowed host | `.env` `ANUBIS_REDIRECT_DOMAINS` (`data.icipe.org` on the VM, `localhost` locally), passed as `REDIRECT_DOMAINS`; also required |
| Forward a passed request | backend URL | `TARGET=http://nginx:8081`, the internal rate limited listener |
| Count against the rate limit | key `facet` | `$facet_limit_key`, evaluated only in the internal server |
| Scheme seen by Anubis and CKAN | `https` | host proxy's `X-Forwarded-Proto`, else `$scheme` (`$fwd_proto`) |
| Challenge strength | difficulty | `DIFFICULTY=4` (the Anubis default) |
| Pass lifetime and cookie flags | 7 days, `Secure`, `SameSite=None` | Anubis defaults (`COOKIE_EXPIRATION_TIME=168h`, `COOKIE_SECURE=true`), not overridden; the site is HTTPS, and the local test uses `https://localhost:8443` |

**Key invariants**:
- Every request nginx sends to Anubis carries `X-Real-IP`. Anubis v1.28.2 answers 500 to any request without it (checked locally).
- Only non `/api/` requests with `$facet_limit_key = facet`, and `/.within.website/`, reach Anubis.
- The only `limit_req` for filtered searches is in the internal server. Nothing in the public server rate limits them, so challenge pages are never counted.
- Both ways into CKAN for a filtered search (after Anubis, and the fallback) pass through the internal listener.
- The 5+ filter `if ($heavy_facets) { return 400; }` stays at public server level, so it runs before any proxying.
- Nginx never needs Anubis to be running to start, restart or reload (`resolve` on every upstream server name).
- Never enable `proxy_cache` on a route that can reach Anubis: it would cache challenge pages and serve them to everyone.
- The Anubis image is pinned to an exact version tag, never `latest`, and the nginx base image is pinned to `nginx:1.30-alpine`, never a floating tag such as `stable-alpine`. Nginx must be 1.27.3 or later for `resolve`.

**Security model**:
- Anubis is reachable only on the internal `ckannet` network; no port is published to the host. The internal listener (8081) is not published either, and allows only `127.0.0.1` and the Docker range.
- The signing key is a secret: it lives only in the VM's `.env` (git ignored) and the local `.env`, never in the repository. `.env.example` gets the key name with an empty value and the command to generate it. Note: `ckan` loads the whole `.env` through `env_file`, so the key is also visible inside the CKAN container; that is harmless and matches how other secrets are handled.
- `REDIRECT_DOMAINS` is set so the challenge cannot be used as an open redirect to other sites.
- Trusting `X-Forwarded-For` is safe because only the host proxy can reach nginx (it listens on `127.0.0.1`), and `real_ip_recursive` takes the right most untrusted address, which the host proxy appended, so a client cannot spoof its IP by sending its own header.
- No personal data is stored. The pass cookie holds a signature and the visitor IP; it is set by the portal itself.

**Configuration required**:
- `ANUBIS_ED25519_PRIVATE_KEY_HEX`: signing key for pass cookies, so passes survive restarts (AC-6). Generate with `openssl rand -hex 32`.
- `ANUBIS_REDIRECT_DOMAINS`: hosts Anubis may redirect back to after a pass (`data.icipe.org` on the VM, `localhost` for the local test).

**Observability**:
- Success signal: on the VM, the response count command used on 2026-12-09 (`docker compose logs --since=10m nginx | grep -oE '" (200|400|429|504) ' | sort | uniq -c`) shows no 504s, and `docker compose logs --since=10m ckan | grep -c 'GET /dataset/?'` drops to a handful.
- Requests on the internal listener are the ones that reached CKAN: their log lines have the `Go-http-client` user agent (from Anubis) or come from `127.0.0.1` (fallback).
- Anubis logs to stdout (`docker compose logs anubis`); its Prometheus metrics stay on the internal default `:9090` and are not exposed.
- Note that scrapers now get a 200 challenge page, so a 200 in the public log no longer means CKAN answered.

**Known limitations (accepted)**:
- Only the five filter parameters route to Anubis. CKAN also turns other unknown query parameters (and `q=tags:X` style searches) into filters, and nginx matches parameter names without decoding them, so a scraper that crafts such URLs would skip both the challenge and the rate limit and reach CKAN directly, protected only by the 4 workers. Today's scraper only follows the filter links on the page; if CKAN logs show searches with other parameters, widen the map.
- A visitor whose IP changes (mobile networks, VPNs) is challenged again, because the pass is tied to the IP. Kept on purpose: it stops one solved pass being shared across a scraper's whole IP pool.
- HEAD requests with filter parameters get the challenge too; CKAN's search forms use GET, so no POST carries these parameters.
- Errors from Anubis itself (for example a 500) reach the visitor as Anubis sends them, because `proxy_intercept_errors` stays off.
- `/.within.website/` is not rate limited. Its requests are cheap and never touch CKAN.
- For about 10 seconds after nginx starts, before it has looked up Anubis, filtered searches take the fallback path (rate limited, no challenge).

**Critical test scenarios**:
- Happy path: open `https://localhost:8443/dataset/?tags=Insects` in a browser on the local production compose, see the challenge, then results; reload and get results with no challenge. Verifies **AC-2**.
- Scraper path: `curl -k "https://localhost:8443/dataset/?tags=Insects"` returns the page titled "Making sure you're not a bot!", and the `ckan` log shows no matching request. Verifies **AC-1**.
- Untouched paths: `curl` the home page, `/dataset/`, `/dataset/?q=bees`, a project page, `/api/3/action/status_show` and `/api/3/action/package_search?tags=x`; all return CKAN content, with no challenge. Verifies **AC-3**.
- Kill switch: `docker compose stop anubis`; the filtered `curl` returns CKAN results; then `docker compose restart nginx` while Anubis is still stopped, and the site still serves pages. Start Anubis again and the challenge returns within about 30 seconds. Verifies **AC-4**.
- Real IP: send a filtered request with `X-Forwarded-For: 203.0.113.7`; the nginx log line starts with `203.0.113.7` and Anubis does not answer 500. Verifies **AC-5**.
- Restart: pass in a browser, `docker compose restart anubis`, reload a filtered search, and see no challenge. Verifies **AC-6**.
- Heavy filters: a URL with 5 `tags=` values returns 400. Verifies **AC-7**.
- robots: after rebuilding the `ckan` image, `curl /robots.txt` shows the old rules plus the five filter `Disallow` lines, proving the theme's file wins over CKAN's own. Verifies **AC-8**.
- Flood: run `for i in $(seq 200); do curl -sk -o /dev/null "https://localhost:8443/dataset/?tags=x"; done` in one terminal while a browser that has already passed keeps clicking filters; every `curl` gets the challenge page, the browser always gets results and never 429, and the internal listener log shows only the browser's requests. Verifies **AC-9**.
- Fallback limit: with Anubis stopped, 15 quick filtered `curl` requests give about 11 results then 429s. Verifies **AC-4**, **AC-9**.

## Build plan

No build approach is recorded in `AGENTS.md`, so this follows end to end slices (Tracer Bullet): first one thin working path through every layer, tested locally, then the rest.

1. Add `anubis/botPolicy.yaml` with the single challenge rule, and the `anubis` service to `docker-compose.yml` exactly as in the interface table, satisfies **AC-1**, **AC-6**
2. Add `ANUBIS_ED25519_PRIVATE_KEY_HEX` and `ANUBIS_REDIRECT_DOMAINS` to `.env.example` with a comment and the key generation command, satisfies **AC-6**
3. Pin `nginx/Dockerfile` to `FROM nginx:1.30-alpine`. In `nginx/setup/default.conf`: add the resolver, upstreams, routing and proto maps, real IP directives and headers; add `location /api/` and `location /.within.website/`; switch `location /` to `$search_backend` and remove its `limit_req`; add the internal `listen 8081` server carrying the rate limit, satisfies **AC-1**, **AC-3**, **AC-4**, **AC-5**, **AC-7**, **AC-9**
4. Bring up the production compose locally (`docker compose up -d --build`, with `ANUBIS_REDIRECT_DOMAINS=localhost` and a generated key in the local `.env`) and run every critical test scenario except robots, satisfies **AC-1** to **AC-7**, **AC-9**
5. Add `public/robots.txt` to the theme extension, rebuild the `ckan` image locally, and run the robots scenario, satisfies **AC-8**
6. Commit and push; on the VM, one command at a time: `sudo -u ckan-deploy git pull --ff-only`, add the two `ANUBIS_` keys to `.env`, `sudo docker compose up -d anubis`, `sudo docker compose build --pull nginx` (so a stale cached base image is never reused), `sudo docker compose up -d --no-deps nginx`, then `sudo docker compose exec nginx nginx -v` (must report 1.30.x) and `sudo docker compose exec nginx nginx -t` (must pass) before relying on it, then `sudo docker compose up -d --build --no-deps ckan`; then repeat the scraper, untouched paths, real IP and flood checks against `https://data.icipe.org`, satisfies **AC-1** to **AC-9**
7. After the checks pass on the VM, change the rate to `120r/m`, commit, pull on the VM and rebuild nginx, satisfies **AC-10**

## Consequences

**Positive**:
- The scraper flood stops at a cheap challenge page instead of a 1.4 second Solr search, so CKAN keeps free workers and the outages end.
- Real visitors get filtered search back, with a one second check once a week, and are no longer competing with scrapers for the rate limit.
- A clear kill switch: `sudo docker compose stop anubis` removes the challenge without a redeploy, and CKAN stays rate limited meanwhile.

**Negative / tradeoffs**:
- Visitors with JavaScript disabled, and scripts that page through filtered search results, can no longer use filtered search (plain search, project pages and the API still work).
- One more image to update. Anubis releases often, and updating means changing the pinned tag and testing locally.
- The nginx config grows a second, internal server block and a resolver; a maintainer has to understand that filtered searches pass through nginx twice.
- Will not stop a scraper that runs a headless browser, or one that crafts URLs with other parameters (see Known limitations).

**Neutral**:
- The nginx access log's first field becomes the real visitor IP instead of `172.18.0.1`. The last field (`X-Forwarded-For`) is unchanged, so the log commands used on 2026-12-09 still work.
- CKAN now receives `X-Forwarded-For` exactly as the host proxy sent it, instead of with `172.18.0.1` appended.

## Migration plan

**Strategy**: two small deployments; the 5+ filter block and a rate limit stay in place throughout.
**Phases**:
1. Deploy Anubis, the nginx routing with the internal rate limited listener, and robots.txt (Build plan step 6), keeping 30 per minute.
2. After the VM checks pass, raise the limit to 120 per minute (Build plan step 7).

**Rollback**: immediate, `sudo docker compose stop anubis` (filtered searches fall back to CKAN through the rate limited listener; nginx keeps running and may be restarted safely). Full, revert the commit, pull on the VM, and `sudo docker compose up -d --build --no-deps nginx`.
**Risks**: the `resolve` parameter on upstream `server` lines exists only in open source nginx 1.27.3 and later; an older base image (for example a stale cached `nginx:stable-alpine` on the VM, which `docker compose build` would reuse) refuses the config and takes the whole site down (mitigation: `FROM nginx:1.30-alpine`, `build --pull` on the VM, and `nginx -v` plus `nginx -t` checked before relying on it); a mistake in `default.conf` stops nginx from starting (mitigation: `nginx -t` passes in the local test before pushing); missing `X-Real-IP` makes Anubis answer 500 (covered by the real IP scenario); a missing signing key now stops Compose from starting Anubis, with a clear message, instead of silently resetting passes.

## Follow-up

- [ ] During the local test, note what Anubis logs for a challenge issued and a challenge passed at the default `INFO` level, and record the useful log lines in `docs/local-development.md` troubleshooting.
- [ ] Stop condition: if the 504 and 429 counts are unchanged one week after go live, the scraper is getting past the challenge. Remove Anubis and raise Option 3 (Front Door) with icipe IT.
- [ ] If CKAN logs start showing expensive searches with parameters other than the five filters, widen the routing map (see Known limitations).
- [ ] Check for a new Anubis release when updating the other images, bump the pinned tag (consider pinning the image digest too) after a local test, and confirm the VM can still pull from `ghcr.io`.
- [ ] `docs/local-development.md` should describe how to run the production compose locally for nginx changes.

## References

**Project sources**:
- `AGENTS.md`: production compose vs `bin/compose`, `.env` through `.env.example`, keep `master` deployable
- `nginx/setup/default.conf`: the `$heavy_facets` block and the `$facet_limit_key` rate limit this design reuses
- nginx and CKAN logs from the VM on 2026-12-09 (the JavaScript loading analysis in Context)
- Anubis `v1.28.2` container, `--help` output and a local run with a one rule policy on 2026-12-09: environment variable names, the 168h cookie default, the `X-Real-IP` requirement, the `-healthcheck` command
- Mock runs of this design on 2026-12-09 (nginx 1.30.8, Anubis `v1.28.2`, a stub in place of CKAN): `nginx -t` passed; plain searches and `/api/` with filter words went straight to the stub; filtered searches got the challenge; 60 non JavaScript filtered searches produced 60 challenge pages and nothing on the internal listener; host, visitor IP and scheme reached the stub correctly; with `resolve`, nginx started while Anubis was stopped, fell back, and switched back to Anubis about 30 seconds after it returned; without `resolve`, nginx failed to serve when Anubis was stopped at startup; the fallback path was limited (burst, then 429)
- Read only cross check of the first draft by a second model, 2026-12-09 (kill switch, `/api/` routing, env wiring, header and timeout gaps)

**Practices & standards**:
- Proof of work challenge for non JavaScript clients
- Fail open for a protective layer in front of a working service
- Rate limit at the point of the protected resource, not in front of a cheaper filter
- Pin container images to exact versions

**Links**:
- Anubis releases: https://github.com/TecharoHQ/anubis/releases/latest
- Anubis policy file format: https://raw.githubusercontent.com/TecharoHQ/anubis/main/docs/docs/admin/policies.mdx
- nginx `auth_request` module (the alternative mode not chosen): https://nginx.org/docs/http/ngx_http_auth_request_module.html
