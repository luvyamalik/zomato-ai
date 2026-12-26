# Deploy readiness

Production-readiness audit of the Zomato AI restaurant recommender after the later hardening phases. Date: 26 Dec 2026.

This review ran the Python suite, frontend lint, the Next.js production build, integration tests, source scans, live API checks, and the three-screen browser journey. Docker images were not built on this machine.

## Verdict

**Not deploy ready.**

The local demo works. Catalog search, both recommendation paths, Phase 6 fallback, tests, lint, and the production frontend build all succeed. A public or hosted deploy is still blocked: Docker packaging was not verified here, this checkout is not a git repository so CI cannot run, live Groq ranking is currently failing with HTTP 429, there is no TLS, and `POST /api/recommend` remains a public unauthenticated endpoint.

| Metric | Value |
| --- | --- |
| Python tests | 80/80 passing |
| Next.js lint | Pass |
| Next.js production build | Pass |
| Integration tests | 5/5 passing |
| Catalog | 9,492 restaurants across 92 locations |
| Direct recommendation path | Pass, catalog fallback |
| Filtered recommendation path | Pass, catalog fallback |
| Live Groq ranking during this audit | Fail, HTTP 429 |
| Docker image build | Not run, Docker is not installed |
| Public deploy ready | No |

## Passed checks

| Check | Result | Evidence |
| --- | --- | --- |
| Python unit and API tests | Pass | `python -m unittest discover -s tests -v` ran 80 tests, all OK |
| Frontend lint | Pass | `npm run lint` in `web/` completed with no ESLint errors |
| Next.js production build | Pass | `BACKEND_URL=http://127.0.0.1:8765 npm run build` generated `/`, `/preferences`, `/recommendations`, and the footer pages |
| Integration tests | Pass | Health, missing Groq key, frontend `/backend` proxy, missing catalog 503, and rate-limit 429 |
| Catalog validation | Pass | 9,492 restaurants, 92 locations, id fingerprint `ee2b6bde95fe783f1f7346c2272978489418442614a0cbe02292c1eed7f36093` |
| Live health | Pass | `GET /health` and `GET /api/health` returned `status=ok`, catalog true |
| Frontend proxy | Pass | `http://127.0.0.1:3000/backend/health` and `/backend/api/locations` reached the Python API |
| Request guards | Pass | Wrong content type 415, invalid JSON 400, missing location 400, oversized body 413, `GET /api/recommend` 404 |
| Hardcoded secrets in source | Pass | No API key literals in `app/`, `source/`, `web/app`, `web/components`, `web/lib`, or `tests/` |
| Debug writes in application code | Pass | No `debug-c41c9a` or `_agent_log` writes remain in application or test source |
| Three-screen journey | Pass | Screen 1 search, Screen 2 only from Advanced filters, Screen 3 recommendations |
| Direct path | Pass | Find restaurants went from `/` to `/recommendations` with Indiranagar Italian matches |
| Filtered path | Pass | Advanced filters then Show recommendations returned Koramangala 5th Block, North Indian, 4.0+, ₹800–₹1,500 cards |
| Refresh persistence | Pass | Reloading `/recommendations` restored the previous search and results |
| Direct URL guards | Pass | `/preferences` and `/recommendations` without a started search returned to `/` |
| Footer pages | Pass | `/about`, `/privacy`, `/terms`, and `/help` rendered |
| Phase 6 fallback | Pass | When Groq returned 429, the UI showed 15 catalog cards in rating order with catalog notes |

## Failed checks

| Check | Result | Evidence |
| --- | --- | --- |
| No localhost URLs remain | Fail | Local defaults still use `127.0.0.1` / `localhost` in `web/next.config.ts`, `.env.example`, `app/main.py`, README, CI, and Compose health checks. The current frontend build bakes `http://127.0.0.1:8765` into the `/backend` rewrite. Docker overrides this with `BACKEND_URL=http://backend:8765`, but that image build was not verified here. |
| No debug paths remain | Fail | Application code no longer writes debug logs, but `.cursor/debug-c41c9a.log` is still in the workspace. |
| No unprotected public endpoints remain | Fail | `GET /health`, `GET /api/health`, `GET /api/locations`, and `POST /api/recommend` are public. Recommend is rate-limited and validated. It has no authentication, by earlier demo design. |
| Live model ranking | Fail | During this audit every live recommend call logged `Groq request failed with status 429`. Cards still appeared through fallback. |
| Docker packaging verification | Fail | `docker` is not installed on this machine, so `docker compose up --build` was not executed. |
| CI execution | Fail | `.github/workflows/ci.yml` exists, but this workspace is not a git repository, so the workflow cannot run from this checkout. |
| TLS / public hostname | Fail | The audited runtime is HTTP on localhost. No reverse proxy or certificate was configured. |

## Journey results

Direct path: location Indiranagar, query `Italian dinner under 1500 with a quiet table`, Find restaurants. The app skipped Screen 2 and opened recommendations. Chips showed Indiranagar, ₹800–₹1,500, Italian, and Quiet. The first card was The Pizza Bakery, 4.8, Indiranagar, Italian. Ranking status was unranked because Groq returned 429.

Filtered path: location Koramangala 5th Block, query `dinner with friends`, Advanced filters. Screen 2 labeled budget, cuisine, and rating as catalog filters, and distance, ambience, dietary, and service as explanation notes. Selected filters were ₹800–₹1,500, North Indian, 4.0+, Quiet, and Vegetarian. Show recommendations opened Screen 3 with those chips. The first card was ECHOES Koramangala, 4.7, Koramangala 5th Block, with North Indian in the cuisine list.

## Remaining risks

| Risk | Why it still matters |
| --- | --- |
| Groq 400/429 | Model ranking is intermittent. Fallback keeps catalog cards, but AI order and AI explanations disappear. |
| Unauthenticated recommend endpoint | Anyone who can reach the API can spend Groq quota, limited only by in-memory rate limits. |
| Compose publishes `8765:8765` | A host deploy would expose the Python API directly unless that port mapping is removed or firewalled. |
| Rate limits are in-process | Limits reset on restart and are not shared across replicas. |
| Next rewrite is build-time | A frontend built with the wrong `BACKEND_URL` will keep calling that origin until rebuilt. |
| Localhost defaults | A non-Docker start that omits `BACKEND_URL` still points the frontend at `127.0.0.1`. |
| No TLS | Browser traffic and the Groq key in transit on a public host would be unprotected without a proxy. |
| Catalog first start | A fresh volume downloads a 574 MB pinned dataset. The backend health check allows a long start period, but the first deploy can take several minutes. |
| Placeholder photos | Cards use cuisine stock images, not restaurant photographs. Terms already say this. |
| Informational filters | Distance, ambience, dietary, and service do not exclude catalog rows. |
| Docs drift | `docs/architecture.md` still says the Groq key is read from `.env` only. Runtime now prefers process environment variables. |
| Local `.env` | A real key is present on this machine. It is gitignored and must stay out of images and commits. |
| Node version | This audit used portable Node `v26.15.1`. CI and the frontend Dockerfile specify Node 22. |

## Critical blockers

These stop a production claim:

1. Docker images were not built or started, so the documented host deploy path is unverified.
2. The checkout is not a git repository, so CI cannot run.
3. Live Groq ranking failed with HTTP 429 throughout this audit.
4. There is no TLS or public reverse proxy.
5. `POST /api/recommend` is still a public unauthenticated endpoint, and Compose publishes backend port 8765.
6. Localhost URLs remain in defaults and in the current frontend build.

## Exact deployment commands

Do not treat these as a ready-to-ship sign-off. They are the current documented commands.

### Local production-style run

```bash
python -m pip install -r requirements.txt
python -m app.catalog init
python -m app.catalog validate
copy .env.example .env
```

On macOS or Linux, use `cp .env.example .env`. Set `GROQ_API_KEY` in the process environment or in `.env`. Do not commit `.env`.

```bash
python -m app.serve --host 127.0.0.1 --port 8765
```

```bash
cd web
npm ci
set BACKEND_URL=http://127.0.0.1:8765
npm run build
npm run start
```

On macOS or Linux, use `export BACKEND_URL=http://127.0.0.1:8765` before `npm run build`. Open `http://localhost:3000`. Backend health is `http://127.0.0.1:8765/health`.

### Docker Compose

Docker must be installed. This audit could not run these commands.

```bash
copy .env.example .env
```

Set `GROQ_API_KEY`, then:

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend health: `http://localhost:8765/health`

Compose builds the frontend with `BACKEND_URL=http://backend:8765`, stores the catalog in the `catalog-data` volume, and starts Waitress plus the Next.js standalone server. The first backend start downloads and builds the catalog.

### Tests after a clean setup

```bash
python -m app.catalog init
python -m unittest discover -s tests -v
cd web
npm ci
npm run lint
npm run build
cd ..
python -m unittest tests.test_integration -v
```

## Readiness by use

| Use | Verdict |
| --- | --- |
| Local demo on this machine | Yes. The current Python production server and Next.js dev server completed both recommendation paths. |
| Private LAN demo | Only after setting `BACKEND_HOST`, `BACKEND_URL`, and rebuilding the frontend. Defaults stay on localhost. |
| Docker host deploy | Not verified. Packaging files exist. Docker is not installed here. |
| Public internet | No. TLS, CI, Docker verification, live ranking health, and endpoint exposure remain unresolved. |

## Notes

This verdict is based on local tests, a production frontend build, live HTTP checks, and a browser journey. It is not a penetration test. No public URL was deployed. The local `.env` key was not copied into this report.
