# Zomato AI restaurant recommendations

Catalog-backed restaurant recommendations with an optional Groq ranking step. The Next.js screen talks to the Python API. Restaurant names, locations, cuisines, ratings, and costs always come from the local SQLite catalog.

## Project layout

| Path | Contents |
| --- | --- |
| `app/` | Catalog, preferences, JSON API, and local servers |
| `source/` | Filter, prompt, Groq call, ranking, and fallback |
| `web/` | Next.js screens |
| `tests/` | Python tests |
| `scripts/` | Catalog initialization |
| `docs/` | Architecture, problem statement, design references, and readiness notes |
| `streamlit_main.py` | Streamlit Cloud main file and JSON routes |
| `streamlit_app.py` | Streamlit status and recommendation page |

A clean checkout does not include `.env`, `data/restaurants.db`, `web/node_modules`, or `web/.next`. The steps below rebuild those from source.

## Requirements

- Python 3.13
- Node.js 22
- Network access on first catalog build, to download the pinned Hugging Face dataset

## Setup from a clean checkout

```bash
python -m pip install -r requirements.txt
python -m app.catalog init
copy .env.example .env
```

On macOS or Linux, use `cp .env.example .env`. Set `GROQ_API_KEY` in `.env` if you want model ranking. The API still returns catalog matches when the key is missing.

Install and build the frontend:

```bash
cd web
npm ci
npm run build
```

Set `BACKEND_URL` before the frontend build. Next.js writes the `/backend` rewrite at build time.

## Run locally

Development servers:

```bash
python -m app.main
```

```bash
cd web
npm run dev
```

Production-style local servers:

```bash
python -m app.serve
```

```bash
cd web
npm run start
```

`python -m app.main` and `python -m app.serve` initialize the catalog if it is missing, then start the API. Open `http://localhost:3000`. Backend health is `http://127.0.0.1:8765/health`.

## Environment variables

Process environment variables override `.env`. `.env` is a local fallback for Groq settings only.

| Variable | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | empty | Groq API key. Ranking falls back to catalog order when it is missing. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` in `.env.example` | Groq model name. |
| `GROQ_TIMEOUT_SECONDS` | `30` | Groq request timeout. |
| `GROQ_ENV_FILE` | project `.env` | Optional path to the local Groq fallback file. |
| `BACKEND_URL` | `http://127.0.0.1:8765` | Backend origin used by the Next.js rewrite. Docker uses `http://backend:8765`. |
| `BACKEND_HOST` | `127.0.0.1` | Python bind host. Use `0.0.0.0` in containers. |
| `BACKEND_PORT` | `8765` | Python bind port. |
| `CATALOG_DATA_DIR` | `./data` | Directory for `restaurants.db` and `bands.json`. Docker uses `/data`. |
| `LOG_LEVEL` | `INFO` | Python log level. |
| `SERVER_THREADS` | `8` | Waitress worker threads. |
| `SERVER_CHANNEL_TIMEOUT` | request/Groq timeout + 10 | Waitress channel timeout in seconds. |
| `RECOMMEND_RATE_LIMIT` | `30` | Per-client recommend requests per window. |
| `RECOMMEND_GLOBAL_RATE_LIMIT` | `60` | Global recommend requests per window. |
| `RECOMMEND_RATE_WINDOW` | `60` | Rate-limit window in seconds. |
| `RECOMMEND_MAX_BODY_BYTES` | `8192` | Maximum JSON recommend body size. |
| `REQUEST_TIMEOUT_SECONDS` | `15` | Incoming request timeout. |

Do not commit `.env` or a real API key.

## Catalog initialization

The generated catalog is gitignored. Build it from the pinned dataset:

```bash
python -m app.catalog init
python -m app.catalog validate
```

`init` reuses a valid catalog. If the database is missing or fails validation, it downloads the pinned source, writes `restaurants.db` and `bands.json`, and checks for 9,492 restaurants, 92 locations, and stable restaurant ids.

Force a rebuild with:

```bash
python -m app.catalog init --rebuild
```

## Deployment

Docker Compose builds both services, initializes the catalog into the `catalog-data` volume, and starts the production servers.

```bash
copy .env.example .env
```

Set `GROQ_API_KEY`, then:

```bash
docker compose up --build
```

- Frontend: `http://localhost:3000`
- Backend health: `http://localhost:8765/health`

The first backend start can take several minutes while the catalog is downloaded and built. Later starts reuse the volume.

Without Docker, install dependencies, run `python -m app.catalog init`, build the frontend with the deployed `BACKEND_URL`, then start `python -m app.serve` and the Next.js standalone server.

## Streamlit backend

Streamlit Community Cloud hosts the Python recommendation service. The Cloud main file starts the Streamlit page first, then serves the JSON routes the Next.js screens call.

Local run from the repository root:

```bash
python -m pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml
streamlit run streamlit_main.py
```

On macOS or Linux, use `cp .streamlit/secrets.toml.example .streamlit/secrets.toml`. Set `GROQ_API_KEY` in that file or in the process environment. Do not commit `.streamlit/secrets.toml`.

- Streamlit page: `http://localhost:8501`
- Health: `http://localhost:8501/health`
- Locations: `http://localhost:8501/api/locations`
- Recommend: `POST http://localhost:8501/api/recommend`

Cloud deploy from [luvyamalik/zomato-ai](https://github.com/luvyamalik/zomato-ai):

1. Sign in at [share.streamlit.io](https://share.streamlit.io) with the GitHub account `luvyamalik`.
2. Create or update the app from repository `luvyamalik/zomato-ai`, branch `master`, and main file `streamlit_main.py`.
3. In Advanced settings, choose Python 3.13. Python 3.12 also runs this service.
4. Paste `.streamlit/secrets.toml.example` into the Secrets box and set `GROQ_API_KEY`.
5. Save, then reboot the app if it is still showing the old entrypoint.
6. After the app is live, set the Vercel `BACKEND_URL` to `https://zomato-ai-cursor.streamlit.app` and rebuild the frontend.

The first Streamlit start downloads and builds the catalog. That can take several minutes. Community Cloud storage is ephemeral, so a reboot builds it again. The JSON routes send `Access-Control-Allow-Origin: *` so the Vercel frontend can call them.

## Vercel frontend

The Vercel project root is `web/`.

1. Import [luvyamalik/zomato-ai](https://github.com/luvyamalik/zomato-ai).
2. Set the root directory to `web`.
3. Set `BACKEND_URL` to the Streamlit origin, with no trailing slash: `https://zomato-ai-cursor.streamlit.app`.
4. Deploy. Next.js writes the `/backend/:path*` rewrite from `BACKEND_URL` at build time.

The screens call `/backend/api/locations` and `/backend/api/recommend`. They do not receive `GROQ_API_KEY`.

## Tests

Initialize the catalog first, then:

```bash
python -m unittest discover -s tests -v
cd web
npm run lint
npm run build
python -m unittest tests.test_integration.FrontendBackendIntegrationTests -v
```

CI runs the same Python tests, frontend lint, production build, and frontend-backend integration checks.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `/health` returns 503 | Run `python -m app.catalog init` and confirm `CATALOG_DATA_DIR` points at that directory. |
| Catalog init fails | Confirm network access to Hugging Face and that the process can write to `CATALOG_DATA_DIR`. |
| Frontend cannot reach the API | Rebuild the frontend after setting `BACKEND_URL`. The rewrite is fixed at build time. |
| Recommendations have no AI explanations | `GROQ_API_KEY` is missing or Groq returned an error. Catalog cards still appear in rating order. |
| `429` from `/api/recommend` | The client or global rate limit was reached. Wait for `Retry-After`, or raise the limit in a private demo. |
| Port 8765 or 3000 is already in use | Stop the old process, or set `BACKEND_PORT` / the Next.js port and rebuild the frontend if the backend URL changed. |
| Docker frontend starts before the catalog is ready | The backend health check allows a long first start. Wait for `docker compose ps` to show the backend as healthy. |
