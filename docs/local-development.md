# Local development: icipe CKAN

How to run the icipe CKAN portal on a laptop with `docker-compose.dev.yml`, and what to run after you change something.

Run all commands from the repository root. `bin/compose` is shorthand for `docker compose -f docker-compose.dev.yml`.

## A. First-time setup

| # | Step | Command |
|---|---|---|
| 1 | Check Docker works (Compose v2 is required) | `docker --version && docker compose version && docker run --rm hello-world` |
| 2 | Create `.env` from the template | `bin/init` |
| 3 | Replace the `CHANGE_ME` secrets | see the snippet below |
| 4 | Build the images | `bin/compose build` |
| 5 | Install the local extension (**required on CKAN 2.11**) | `bin/install_src` |
| 6 | Start the services | `bin/compose up -d` |
| 7 | Check health (allow 2–5 minutes on first start) | `bin/compose ps` (all services `healthy`) |

Generate the secrets with:

```bash
sed -i "s|^CKAN___BEAKER__SESSION__SECRET=.*|CKAN___BEAKER__SESSION__SECRET=$(openssl rand -hex 32)|" .env
JWT=$(openssl rand -hex 32)
sed -i "s|^CKAN___API_TOKEN__JWT__ENCODE__SECRET=.*|CKAN___API_TOKEN__JWT__ENCODE__SECRET=string:$JWT|" .env
sed -i "s|^CKAN___API_TOKEN__JWT__DECODE__SECRET=.*|CKAN___API_TOKEN__JWT__DECODE__SECRET=string:$JWT|" .env
sed -i "s|^CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET=.*|CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET=$(openssl rand -hex 32)|" .env
```

The encode and decode secrets must match.

The download gate secret is required ([spec 0004](specs/0004-challenge-file-downloads/index.md)): CKAN refuses to start without it, and so does every `bin/ckan` command. If your `.env` predates the gate, add the `CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET=` line from `.env.example` first, then run the `sed` line above. The other gate settings (`__ENABLED`, `__PASS_TTL`, `__DIFFICULTY`) are optional; `.env.example` explains each one.

Site: <http://localhost:5000>. Login: `ckan_admin` / `test1234`

To check from the command line:

```bash
curl -s http://localhost:5000/api/action/status_show
```

The response should list `icipecustomization` under `extensions` and show `"site_title": "icipe Data Portal"`.

> [!NOTE]
> The CKAN 2.11 dev image does not install extensions from `ckan/src` when the container starts. If you skip `bin/install_src`, `ckan-dev` stays `unhealthy` and the log shows `PluginNotFoundException: Plugin 'icipecustomization' not found`.

## B. Daily use

```bash
bin/compose up -d            # start everything
bin/compose ps               # status
bin/compose logs -f ckan-dev # follow CKAN logs (Ctrl+C exits; containers keep running)
bin/compose down             # stop everything (data is kept)
```

The containers use `restart: unless-stopped`, so they come back after a reboot unless you stopped them.

## C. After a change: what to run

| What you changed | What to run |
|---|---|
| Templates (`.html` in the extension's `templates/`) | Nothing. Refresh the browser (debug mode is on). |
| Static files (CSS, JS, images in `public/` or `assets/`) | Hard refresh (`Ctrl+Shift+R`). If the change doesn't show, run `bin/reload`. |
| Python code (`plugin.py`, helpers, views) | `bin/reload` |
| Scheming schemas (`ckan/schemas/*.yaml`) | `bin/reload` |
| `.env` values | `bin/compose up -d ckan-dev` (recreates the container; `bin/restart` does **not** re-read `.env`) |
| Extension requirements, or a new extension in `ckan/src/` | `bin/install_src`, then `bin/compose up -d ckan-dev` |
| `ckan/Dockerfile.dev` (e.g. a new `pip install ckanext-…`) | `bin/compose build ckan-dev && bin/compose up -d ckan-dev` |
| A new plugin in `CKAN__PLUGINS` | Install it first (Dockerfile or `ckan/src`), then `bin/compose up -d ckan-dev` |
| After `git pull` | `bin/compose build && bin/install_src && bin/compose up -d` |

If CKAN doesn't come back up, read the log: `bin/compose logs --tail=60 ckan-dev`.

## D. Useful commands

```bash
bin/shell                          # bash inside the CKAN container
bin/ckan search-index rebuild      # rebuild Solr when datasets are missing from search
bin/ckan sysadmin add <username>   # make a user a sysadmin
bin/ckan user add <name> email=<e> # create a user
bin/ckan db upgrade                # apply DB migrations after an upgrade
```

## E. Resetting

| Goal | Command | What you lose |
|---|---|---|
| Restart CKAN only | `bin/restart` | nothing |
| Stop everything | `bin/compose down` | nothing |
| Start completely fresh | `bin/compose down -v`, then steps A.4–A.7 | all local datasets, users, uploads, and the installed extension |
| Restore `.env` to the template | `bin/reset` | your `.env` edits, including secrets |

`down -v` deletes the `site_packages` volume, which is where the extension is installed. Run `bin/install_src` again afterwards.

## F. Troubleshooting

| Symptom | Fix |
|---|---|
| `ckan-dev` is `unhealthy` with `PluginNotFoundException: 'icipecustomization'` | `bin/compose stop ckan-dev && bin/install_src && bin/compose up -d ckan-dev` |
| `PluginNotFoundException` for another plugin | It is in `CKAN__PLUGINS` but not installed. Add it to `ckan/Dockerfile.dev` and rebuild, or remove it from `.env`. |
| Datasets exist but are missing from search | `bin/ckan search-index rebuild` |
| Port 5000 already in use | Change `CKAN_PORT_HOST` and `CKAN_SITE_URL` in `.env`, then `bin/compose up -d` |
| A `.env` change has no effect | Use `bin/compose up -d ckan-dev`, not `bin/restart` |
| CKAN will not start, log shows `Download gate configuration is invalid` | Set `CKANEXT__ICIPE__DOWNLOAD_GATE__SECRET` in `.env` (`openssl rand -hex 32`), then `bin/compose up -d ckan-dev`. The message names any other bad setting. |
| File downloads answer 503 when you are not logged in | The download gate cannot reach Redis. Check `bin/compose ps redis` and `CKAN_REDIS_URL` in `.env`. |
| Site title shows "CKAN" | Use `CKAN__SITE_TITLE` (two underscores). Three underscores (`CKAN___`) sets a key without the `ckan.` prefix, which CKAN ignores. |

## Notes

- `.env` is git-ignored. Never commit it.
- Envvars naming: `CKAN__X__Y` becomes `ckan.x.y`; `CKAN___X__Y` becomes `x.y`. Use three underscores only for keys that really have no `ckan.` prefix, such as `beaker.session.secret` and `api_token.jwt.*`. `CKANEXT__X__Y` becomes `ckanext.x.y` (the download gate settings use this).
- `clone_db.sh` copies the production Azure database into a new database on the same Azure server. It does not load data into this local setup.
