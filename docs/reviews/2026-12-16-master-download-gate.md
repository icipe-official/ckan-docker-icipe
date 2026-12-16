# Review, master (spec 0004 commit range 8be7139..HEAD), 2026-12-16

**Reviewed by**: Sonnet 5.5 (author model not stated)
**Scope**: 18 files, branch-equivalent range on master vs 8be7139
**Verdict**: Changes requested

## Summary
The change adds an ALTCHA proof of work gate in the icipe theme plugin. A Flask before_request hook gates `resource.download` and `resource.view`. Passes live in Redis and are tied to a server made cookie token. The code is careful, follows the spec closely, fails closed on bad config, and has a wide test suite. The two headline issues are production caching of responses to exempt (logged in or token) users on the locale prefixed path, and the production acceptance checks (AC-14) that were never run.

## Major
### 🟠 Exempt user responses are cacheable, and the host nginx caches `/fr/dataset/...`, `download_gate.py:343`
**Problem**: When the user is logged in or holds an API token, `gate()` returns before `_no_cache()`, so CKAN's normal cache header is used (the spec says to leave it as is). The host nginx only skips caching for `/dataset/`. Locale prefixed paths such as `/fr/dataset/<id>/resource/<rid>/download/<file>` fall in the location that has a 30 minute `proxy_cache`.
**Why it matters**: If CKAN marks such a response cacheable (for example a token request with no cookie), the host nginx may store the file bytes and serve them to the next anonymous visitor with no challenge. That would be a complete bypass for any file a script or staff member downloads under `/fr/`. I could not confirm the host config or CKAN's exact header here, so this is a risk to rule out, not a proven bug.
**Suggested fix**: Mark every response from a gated endpoint (download and view) as `no-store, private`, including exempt users, or exclude all `/<locale>/dataset/` paths from the host cache. Then run AC-14 for `/fr/` with a token first and an anonymous request second.

### 🟠 Production and several command checks of the spec were never run, `docs/specs/0004-challenge-file-downloads/verify.md`
**Problem**: Spec status is In Progress. Most command and value sourcing boxes are still unchecked, including AC-14 (both proxies, `/dataset/` and `/fr/dataset/`, twice in a row), the curl and wget forms of AC-1, Redis pause timing, and the CREATE_USER guards. Only browser checks and the Redis stop check are ticked.
**Why it matters**: The proxy caching assumption is the least certain part of the design and the only part tests cannot cover. Deploys pull master directly.
**Suggested fix**: Finish the unchecked boxes, especially AC-14, before merging or deploying.

## Minor
### 🟡 Deploy breaks if the VM `.env` has no secret, `.env.example:119`
A new required key means CKAN will not start after `git pull` on the VM or on any existing dev setup. This is intended, but `docs/local-development.md` and AGENTS.md do not mention it. Add a short deploy note: set the secret first.

### 🟡 Missing `ckan.redis.url` gives a 500, not a 503, `download_gate.py:177`
`redis.Redis.from_url(None)` raises a ValueError, which is not caught as a RedisError. Check for the URL at startup in `check_settings`.

### 🟡 Login return path breaks with an encoded `?` or `#` in the filename, `download_gate.py:286`
`h.url_for(request.path)` uses the decoded path, so `%3F` becomes a literal `?` and the `next` value is cut short. Build the path from the raw request path or quote it.

### 🟡 Puzzle cost is low against non browser solvers, `download_gate.py:39`
5000 PBKDF2 iterations is cheap for a native script, and the challenge endpoint has no rate limit. This stops clients that cannot compute, not a determined scraper. The spec accepts this, so keep the log lines under watch and be ready to raise `difficulty`.

### 🟡 Gaps in tests, `tests/test_download_gate.py`
No test for a token or logged in `/fr/` response headers (the first major), a missing Redis URL, or a tampered payload whose cost or algorithm was changed but whose signature was kept. Recheck the last point against altcha 2.6.0, whose source I could not read here.

## Nits
- ⚪ `download_gate.py:213`, `has_pass` pings Redis on every cookie less request, an extra round trip per gated hit.
- ⚪ `download_challenge.html:70`, the "try again" and "or log in" text is split across three `_()` strings, which is hard to translate later.
- ⚪ `ckan/Dockerfile.dev`, the dev image needs `bin/install_src` rerun to get the new `altcha` dependency. Say so in the dev docs.

## Strengths
- Fail closed startup checks (secret length, ttl range, public sign up guard) with errors that name the setting, run for the CLI too.
- Server owned random pass token, resource id taken from `resource_show`, single use solutions via `SET NX`, and one generic `{"error": "invalid"}` answer.
- Redis with 1 s timeouts and 503 `no-store, private` answers, and CKAN's own access check running first, so private and deleted resources keep today's answers.
- Gate hook leaves CKAN's download view (Range, send_file) untouched. The HEAD probe and the CSRF retry flag avoid reload loops.

## Test coverage
Strong: about 55 tests cover settings, the full flow (200, 206, HEAD), expiry, per resource scope, replay, cross resource solutions, CSRF, Redis down, private and deleted resources, link resources, token and session exemptions, previews, wording, and logs. Missing items are listed under Minor. The tests need Docker, so I did not run them.
