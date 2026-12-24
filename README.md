# Protocol to Config

A small app that turns a public assay protocol PDF into a validated configuration that a reviewer approves: extract, check by rules, trace each field to its source page, keep a human in the loop. Public protocols only (for example from protocols.io), never client data.

Local first: everything runs on your machine and in GitHub Actions. AWS services are emulated by LocalStack.

## Stack

| Part | Tech | Folder |
| --- | --- | --- |
| API | Django 6, Django Ninja, Python 3.14, uv | `backend/` |
| Background jobs | Celery with a Redis broker | `backend/` |
| Database | PostgreSQL 18 | Docker |
| Cache and broker | Redis 8 | Docker |
| AWS emulation | LocalStack (S3) | Docker |
| UI | Vue 3, TypeScript, Vite, Tailwind CSS v4 | `frontend/` |

## Quick start (Docker)

Needs Docker Desktop.

```bash
cp .env.example .env
# Set DJANGO_SECRET_KEY, and LOCALSTACK_AUTH_TOKEN if you need S3
docker compose up -d --build
```

| Service | URL |
| --- | --- |
| Web app | http://localhost:5173 |
| API | http://localhost:8000/api/ |
| API docs (OpenAPI) | http://localhost:8000/api/docs |
| Health | http://localhost:8000/api/health |
| PostgreSQL | `localhost:5433` (user and password from `.env`) |
| Redis | `localhost:6379` |
| LocalStack | http://localhost:4566 |

The web app uploads protocol PDFs, lists them with their status and shows their text by page. It also shows the health of the database and Redis.

Check that Celery works end to end (web app → Redis → worker):

```bash
docker compose exec backend python config/manage.py ping_celery
```

Load a made-up sample protocol (needs LocalStack and the worker):

```bash
docker compose exec backend python config/manage.py seed_protocols
```

After changing `pyproject.toml` or `package.json`, rebuild with `docker compose up -d --build`. Code changes reload on their own in `backend` and `frontend`, since both app folders are mounted into the containers. The Celery worker does not reload: run `docker compose restart worker` after changing task code.

### LocalStack

LocalStack needs an auth token, even on the free Hobby plan (non-commercial use only). Create one at https://app.localstack.cloud/workspace/auth-tokens and put it in `.env` as `LOCALSTACK_AUTH_TOKEN`. Without it the `localstack` container exits; everything else still runs, but uploading a protocol fails with "File storage is unavailable".

## Protocol uploads

| Endpoint | Purpose |
| --- | --- |
| `POST /api/protocols` | Multipart upload: `file`, `source_url` (the public page it came from), optional `title` |
| `GET /api/protocols` | Paginated list with status |
| `GET /api/protocols/{id}` | One protocol with its text by page |

A file that is too large, not a PDF, damaged or password-protected is rejected at upload. Otherwise the PDF goes to S3 and a Celery task extracts its text: the status moves from `uploaded` to `extracting`, then `extracted` or `failed`. A PDF without text, such as a scan, ends as `failed` with the reason in `error`.

These endpoints are public until the app has a login, so don't expose the app beyond your machine.

## Local development without Docker

Postgres and Redis can still run in Docker (`docker compose up -d postgres redis`), or skip them: without `POSTGRES_HOST` Django uses SQLite, and without `REDIS_URL` it uses an in-memory cache.

Backend (reads the repo-root `.env`; uncomment the "outside Docker" block there so the web process and the worker share Redis):

```bash
cd backend
uv sync
uv run config/manage.py migrate
uv run config/manage.py runserver
# In a second terminal:
cd backend/config && uv run celery -A config worker --loglevel=info
```

That block also points S3 at LocalStack. Without `AWS_ENDPOINT_URL`, boto3 talks to real AWS with whatever credentials your machine has.

Frontend (proxies `/api` to http://localhost:8000):

```bash
cd frontend
npm install
npm run dev
```

## Checks

```bash
cd backend
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest

cd frontend
npm run build   # vue-tsc type check, then the production build
```

GitHub Actions runs all of these on every pull request and on pushes to `main` (`.github/workflows/ci.yml`).

## Configuration

All settings come from environment variables. `.env.example` lists them, with the ones Compose sets for you commented out.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Required unless `DJANGO_DEBUG=1` |
| `DJANGO_DEBUG` | `1` for local development. Off by default |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database. Without `POSTGRES_HOST`, SQLite is used |
| `REDIS_URL` | Cache. Health reports Redis as down without it |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | Celery. Default to in-memory, which only works in one process |
| `LOCALSTACK_AUTH_TOKEN` | LocalStack |
| `AWS_ENDPOINT_URL`, `AWS_DEFAULT_REGION`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | S3 access, read by boto3. Compose points them at LocalStack |
| `PROTOCOLS_S3_BUCKET` | Bucket for protocol PDFs, created on first upload. Default `protocols` |
| `PROTOCOL_MAX_UPLOAD_MB` | Largest PDF accepted. Default 20 |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | LLM extraction (from PTCL-6) |

## Working with Claude Code

`CLAUDE.md` describes the project for Claude Code. Sessions start in plan mode, hooks run Ruff, MyPy and Pytest on agent changes, and a `reviewer` subagent checks each change against its Jira ticket. MCP servers for GitHub, Jira, Confluence and read-only PostgreSQL are set up in `docs/mcp.md`.
