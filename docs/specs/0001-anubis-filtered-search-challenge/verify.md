# Verify: Anubis filtered search challenge · spec 0001 · updated 2026-12-15
_Steps derived from spec 0001 acceptance criteria. `/check verify` runs these; `/test` locks the durable ones._

Local runs use the production compose under its own project name, so your dev stack and its data stay untouched. Make a test env file from `.env` with `ANUBIS_ED25519_PRIVATE_KEY_HEX` (from `openssl rand -hex 32`), `ANUBIS_REDIRECT_DOMAINS=localhost:8443` (the port is compared too), `CKAN_SITE_URL=https://localhost:8443` and a writable `CKAN_STORAGE_HOST_PATH`, then:
`docker compose -p icipe-anubis-test --env-file <test.env> up -d --build` (below, `$D` means that `docker compose -p ... --env-file ...` prefix). On the VM use `sudo docker compose` and `https://data.icipe.org`.

Lines in the nginx log from the Anubis container IP (or `127.0.0.1`) are the internal 8081 listener, i.e. requests that reached CKAN. Production CKAN does not log each request, so use these lines, not the `ckan` log.

## UI / manual
- [x] Open `https://localhost:8443/dataset/?tags=Insects` in a browser → "Making sure you're not a bot!" for about a second, then CKAN results with no click → AC-2
- [x] Click another filter in the same browser → results straight away, no challenge → AC-2
- [ ] `$D restart anubis`, then click a filter in that browser → results, no challenge → AC-6

## Commands
- [ ] `curl -k "https://localhost:8443/dataset/?tags=Insects"` → title "Making sure you're not a bot!"; no nginx log line from the Anubis IP for it → AC-1
- [ ] `curl -k` the home page, `/dataset/`, `/dataset/?q=bees`, `/theme/`, a project page → CKAN pages, no challenge → AC-3
- [ ] `curl -k "https://localhost:8443/api/3/action/package_search?tags=x"` → CKAN JSON (its own "Invalid search parameters" 400), never the challenge → AC-3
- [ ] `$D stop anubis`; filtered `curl` → CKAN results; `$D restart nginx` and `$D exec nginx nginx -s reload` with Anubis still stopped → site still serves; `$D start anubis` → challenge back within about 30 seconds → AC-4
- [ ] With Anubis stopped, 15 quick filtered `curl` requests → about 11 × 200 then 429; nginx log lines from `127.0.0.1` → AC-4, AC-9
- [ ] `curl -k -H 'X-Forwarded-For: 203.0.113.7' "https://localhost:8443/dataset/?tags=x"` → challenge page (not a 500); nginx log line starts with `203.0.113.7` → AC-5
- [ ] `curl -k "https://localhost:8443/dataset/?tags=a&tags=b&tags=c&tags=d&tags=e"` → 400 → AC-7
- [ ] `curl -k https://localhost:8443/robots.txt` → current rules plus the five filter `Disallow` lines → AC-8 (blocked: see note below)
- [ ] Flood: 300 filtered `curl` requests in a loop while a browser that has passed clicks a filter every 2 or 3 seconds → every `curl` gets the challenge, the browser always gets results, never 429; the Anubis IP lines in the nginx log are only the browser's → AC-9
- [ ] On the VM: `sudo docker compose exec nginx nginx -v` → 1.30.x, and `sudo docker compose exec nginx nginx -t` → passes, before relying on it → AC-4
- [ ] Check for 429s on the internal listener with the status count command under Production check below. Only if any appear, change `rate=30r/m` to `rate=120r/m`, redeploy nginx, `nginx -t` passes → AC-10

## Value sourcing
- [ ] Route: `/api/` with filter words goes to CKAN; a non API URL with any of the five filter params goes to Anubis; none of them goes to CKAN → `$facet_limit_key`, `$search_backend`
- [ ] Visitor IP: change `X-Forwarded-For` between two requests and see the log's first field follow it; a pass made under one IP gets a fresh challenge from another IP → `X-Real-IP` from realip
- [ ] Signing key: a pass survives `$D restart anubis`; `docker compose config` with the key removed from the env file fails with "set ANUBIS_ED25519_PRIVATE_KEY_HEX in .env" → `ANUBIS_ED25519_PRIVATE_KEY_HEX`
- [ ] Redirect domains: after the challenge you land back on the same host; `docker compose config` without it fails with "set ANUBIS_REDIRECT_DOMAINS in .env" → `ANUBIS_REDIRECT_DOMAINS`
- [ ] Forward target: passed requests appear in the nginx log from the Anubis IP (the 8081 listener) → `TARGET=http://nginx:8081`
- [ ] Rate key: only requests on the 8081 listener ever get 429; challenge pages are always 200 → `$facet_limit_key` in the internal server
- [ ] Scheme: on the VM the pass cookie is `Secure` and the redirect after the challenge stays on `https://` → `$fwd_proto`
- [ ] Difficulty: the challenge JSON on the page shows `"difficulty":4` → `DIFFICULTY=4`
- [ ] Cookie lifetime: the `anubis-auth` cookie expires 7 days after the pass → Anubis default `168h`

## Acceptance-criteria coverage
- AC-1 curl challenge · AC-2 browser steps · AC-3 untouched paths and API · AC-4 kill switch, fallback limit, `nginx -v`/`-t` · AC-5 real IP · AC-6 restart · AC-7 heavy filters · AC-8 robots (blocked) · AC-9 flood, fallback limit · AC-10 stay at 30, raise to 120 only on internal 429s

## Local run, 2026-12-09
All steps passed locally except AC-8 (not built) and AC-10 (after the VM). The browser steps were run with a script that solves the proof of work the same way the Anubis page does, not with a real browser, so do the three UI steps once by hand. 2026-12-09: the first real browser run failed with "Redirect domain not allowed", because Anubis compares host and port and the test had `ANUBIS_REDIRECT_DOMAINS=localhost`. With `localhost:8443` the browser got the challenge, then the CKAN search page.

AC-8 is blocked on the spec: production's robots.txt (85 bytes: `Crawl-delay: 10`, `Disallow: /admin/`, `/login/`, `/search/`) is not in the repo or the CKAN image, which serves CKAN's own template. It is probably served by the host proxy on the VM. Also, CKAN 2.11 serves `/robots.txt` from a route that renders `home/robots.txt`, so a theme `public/robots.txt` would be ignored; a `templates/home/robots.txt` override would be needed.

Useful Anubis log lines at `INFO`: `"msg":"new challenge issued"` (a challenge page was served) and `"msg":"challenge accepted"` (a pass was granted).

## VM deploy, 2026-12-09
nginx 1.30.8 in the built image, `nginx -t` passed (in a one off container the entrypoint that makes the self signed certificate is skipped, so create one first). From outside, filtered searches got the challenge, plain pages and `/api/` went straight to CKAN. The first real browser test failed: "Anubis could not load its JavaScript", because the host proxy drops every path containing `/.` (`return 444`, seen as a connection reset). Anubis was stopped (fallback worked: 200s then 429s), a `^~ /.within.website/` exception was added to the host proxy (see index.md, Migration plan), Anubis was started again, and the browser got the challenge, then results, then no challenge on the next filter.


## Production check, 2026-12-10
About 24 hours after go live, on the VM (`--since 24h`):
- Anubis: 47,641 `"new challenge issued"`, 3,450 `"challenge accepted"`.
- Filtered searches passed through to CKAN (8081 listener lines from Docker IPs): 15 in total, 11 × 200 and 4 × 499. No 429s, so the 30r/m limit is nowhere near reached.
- About 1,100 deep-filter requests (5+ facet params) got 400 on the public listener before reaching Anubis. They came from rotating public IPs, many of them mobile `172.56.x`/`172.59.x`/`172.252.x` ranges, with varied Chrome versions and a fake `/dataportal/dataset/` referer.
- 3,450 passes but only 15 forwarded requests: scrapers solve the proof of work, then send their next request from a different IP, and the pass is tied to `X-Real-IP`, so they get a fresh challenge.

Commands (from `/opt/ckan-docker-icipe`):
- `sudo docker compose logs --since 24h anubis | grep -oE '"msg":"(new challenge issued|challenge accepted)"' | sort | uniq -c`
- `sudo docker compose logs --no-log-prefix --since 24h nginx | awk '$1 ~ /^172\.(1[6-9]|2[0-9]|3[01])\./ && $7 ~ /^\/dataset\/\?/ {print $9}' | sort | uniq -c`

To pick out 8081 listener lines, match Docker's `172.16.0.0/12` (`172.16.` to `172.31.`), not every `172.*` address: many public visitor IPs also start with 172 and land in the public listener's lines.

## Production check, 2026-12-15
Last 24 hours on the VM (`--since 24h`):
- Anubis: 31,272 `"new challenge issued"`, 10,924 `"challenge accepted"`. Passes tripled since 2026-12-10 while challenges fell, so scrapers now solve more often, but they still rotate IPs and the pass does not follow them.
- Filtered searches passed through to CKAN: 60 in total, 35 × 200 and 25 × 499, all from `172.18.0.5` (Anubis). No 429s, so `30r/m` stays (AC-10). No `127.0.0.1` lines, so Anubis was up all day and the fallback was never used.
- The 499s (client closed before CKAN answered) are probably slow faceted searches meeting short scraper timeouts. Harmless at this volume; the log format has no `$request_time`, so it is not confirmed.

Commands are the same as above, except the nginx one also counts fallback lines and shows the source IP, so an Anubis outage shows up as `127.0.0.1` lines instead of looking like a quiet day:
- `sudo docker compose logs --no-log-prefix --since 24h nginx | awk '($1 ~ /^172\.(1[6-9]|2[0-9]|3[01])\./ || $1 == "127.0.0.1") && $7 ~ /^\/dataset\/\?/ {print $1, $9}' | sort | uniq -c`

Quick live check from anywhere: `curl -s "https://data.icipe.org/dataset/?tags=Insects" | grep -o "<title>[^<]*"` prints "Making sure you're not a bot!" while Anubis is up.
