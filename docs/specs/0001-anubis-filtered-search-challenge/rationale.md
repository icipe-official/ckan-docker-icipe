# 0001. Challenge filtered searches with Anubis: decision record

## Context

On 2026-12-08 and again on 2026-12-09 `data.icipe.org` stopped responding: nginx returned 504 (gateway timeout) on most pages. CKAN logs showed a steady flood of filtered searches such as `/dataset/?_res_format_limit=0&tags=Pest+ecology&res_format=SHP`. Each one is an uncached Solr search that takes about 1.4 seconds in CKAN, and CKAN had only 2 uWSGI workers (the processes that answer web requests), so the queue grew until every request timed out.

One hour of nginx logs on 2026-12-09 showed 3,405 filtered searches from 3,184 distinct IPs that never loaded the site's JavaScript or CSS, against 77 from 8 IPs that did. That is about one request per IP, with ordinary Chrome user agents: a scraper spread over a residential proxy network (a pool of thousands of household IPs). Anything keyed on the IP address, such as a per IP rate limit, fail2ban, or an IP block list, cannot work against it.

Three mitigations are live now. Nginx refuses requests with 5 or more filter values (400, commit `c5fae9b`). Nginx caps all filtered searches site wide at 30 per minute with a burst of 10 (429, commit `f5f2247`). CKAN runs 4 uWSGI workers through `EXTRA_UWSGI_OPTS=-p 4` in the VM's `.env`. These keep the site up, but the site wide cap is shared with real visitors: while the scraper runs, a real person clicking a filter often gets the error page.

Constraints: the VM has 2 CPU cores and about 5.8 GB of free RAM. There is no CDN or firewall in front of it; DNS for `icipe.org` is at Network Solutions and changes go through icipe IT. Traffic reaches the container nginx through a proxy on the VM host, so nginx sees every request as coming from the Docker gateway (`172.18.0.1`) and the real visitor IP is only in `X-Forwarded-For`. The repository's dev setup (`docker-compose.dev.yml`) has no nginx. Doing nothing leaves real users locked out of filtered search whenever the scraper is active, and the site one traffic spike away from another outage.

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

## Rationale

The log evidence decides this. The harmful traffic is one request per IP from thousands of IPs, so no IP based rule can stop it, and the only reliable difference between it and real visitors is that it never runs JavaScript (3,184 of the 3,192 IPs sending filtered searches in the sample hour). A JavaScript challenge targets that difference directly, at no cost and with no dependency on icipe IT, which rules out Option 3 for now. Option 4 cannot tell people from scrapers, which is the problem with the current state.

Limiting the challenge to filtered searches (rather than Option 2) keeps the change as small as the problem: filtered searches are the only expensive pages, and every other page stays fully open to search engines, link previews and the API. Routing by query string reuses the exact pattern already proven by the live rate limit (`$facet_limit_key` in `nginx/setup/default.conf`), so nginx and Anubis agree on what counts as a filtered search, and Anubis needs only a one rule policy (challenge everything it receives). Running Anubis as a reverse proxy in the request chain, rather than through the nginx `auth_request` mode, keeps the nginx config to one routing map and an upstream with a backup server, which also gives the fail open behaviour (AC-4).

The rate limit protects CKAN, so it must count what reaches CKAN. Left in front of Anubis, scraper hits on the challenge page (about 57 a minute in the sample hour) would use up the shared budget and real users who had passed the challenge would still get 429. Putting the limit on an internal listener that both the Anubis path and the fallback path go through means challenge pages cost nothing against the budget, and the fallback path is still protected when Anubis is down (engineer's direction in review, verified in a mock run: 60 non JavaScript filtered searches produced 60 challenge pages and zero requests on the internal listener).

Operational reality: one small Go container (Anubis is a single binary, a few tens of MB of RAM) on the existing Compose stack, pinned to `v1.28.2` and updated by hand like the other images. The real risk is a scraper upgrading to a headless browser. If the 504s return while Anubis is live, that is the signal to revisit Option 3.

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
