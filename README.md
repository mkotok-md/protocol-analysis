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

## Configuration schema and rules

`backend/config/configurations/` defines what a protocol becomes (`schema.py`, ELISA only) and the fixed rules that check it (`rules.py`). Each field keeps its source, and measurements keep the unit as written:

```json
"wavelength": { "value": 450, "unit": "nm", "source_page": 3, "source_quote": "absorbance at 450 nm" }
```

A field the protocol doesn't give is `null`, never guessed, but its key must be there. "Overnight" and "room temperature" have no number, so that duration or temperature is `null` and the step's action keeps the wording. See `configurations/tests/data/sample_elisa.json` for a full example.

`check_configuration(config, pages)` returns a list of problems, each with a rule code, field, severity and message. Errors block approval; warnings don't.

| Rule | Reports | Severity |
| --- | --- | --- |
| `required.format`, `required.well_count`, `required.steps`, `required.wavelength` | A required field is missing, or no step has an action | error |
| `unit.missing`, `unit.not_allowed` | A measurement has no unit, or one that isn't on the list in `units.py` | error |
| `range.wavelength`, `range.temperature` | Outside 300–800 nm or 0–100 °C | error |
| `range.positive` | A quantity or count is zero or less, or wash cycles are negative | error |
| `range.dilution_factor` | The standard curve's dilution factor is 1 or less | error |
| `range.well_count`, `range.duration` | Not a standard plate size, or longer than 72 hours | warning |
| `combination.sandwich_antibodies` | A sandwich assay without both a coating and a detection reagent | error |
| `combination.step_order` | Two steps share a number | error |
| `combination.reference_wavelength` | Same as the readout wavelength | warning |
| `combination.standard_curve` | The standard curve is only partly filled in | warning |
| `source.page`, `source.quote` | The cited page doesn't exist, or the quote isn't on it | error |

The rules check that a quote is on its page, not that it supports the value: 450 with a quote that says 405 nm passes. That stays the reviewer's call.

## Drafting with AI

| Endpoint | Purpose |
| --- | --- |
| `POST /api/protocols/{id}/drafts` | Start a draft. 409 if the text isn't ready or a draft is already being made |
| `GET /api/protocols/{id}/drafts/latest` | `latest`: the newest draft with its status and rule problems. `last_successful`: the newest one that worked. Either can be `null` |

A Celery task sends the protocol's text, with page numbers, to OpenAI in one prompt. Structured Outputs makes the answer fit the configuration schema, and `check_configuration` runs on every draft. Each run saves the model, prompt version, tokens and time. Timeouts, rate limits and outages are retried three times. After that, or if trying again can't help, the run ends as `failed` with a reason.

It needs `OPENAI_API_KEY` in `.env` and credit on the OpenAI account. Upload public protocols only: their text is sent to OpenAI. In the app, open a protocol and click **Draft with AI**, then click a value to see its source. Drafts are read-only for now. `docs/demo.md` walks through it.

Prompts are in `extraction/prompts.py`. Don't edit a version that has been used; add a new one. Tests replay recorded answers from `extraction/tests/cassettes/`, without the key or account details; `test_recorded.py` says how to record again.

## Ground truth

`backend/config/ground_truth/` holds 20 public protocols and their expected configurations, for measuring extraction. **The current values are drafts written by AI that no person has checked yet**, so every protocol is `done: false`. `GUIDE.md` there explains how to label.

```bash
cd backend
uv run config/manage.py check_ground_truth        # all files, with progress
uv run config/manage.py check_ground_truth tnf    # every problem in one protocol
```

It checks each file against the schema, the rules and the text of its PDF. A protocol marked `done` in `manifest.json` must have no errors, or CI fails. The PDFs are from protocols.io under CC BY 4.0; `manifest.json` has their authors and sources.

### Evaluation

```bash
cd backend
uv run config/manage.py evaluate_extraction tnf                        # one protocol, on screen
uv run config/manage.py evaluate_extraction                            # all 20, saves a report
uv run config/manage.py evaluate_extraction --prompt v2 --compare v1   # before and after
```

Reports and raw answers go to `ground_truth/results/`. Saved answers are reused, so scoring again is free; `--rerun` asks the model again. Until every protocol is `done`, reports are marked provisional. `ground_truth/EVALUATION.md` explains the scoring and which fields need the model.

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
npm test        # quote highlighting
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
| `OPENAI_API_KEY` | Drafting configurations. Without it, drafts fail with a clear message |
| `EXTRACTION_MODEL`, `EXTRACTION_REASONING_EFFORT` | OpenAI model and its effort. Default `gpt-6-luna` and `medium` |
| `ANTHROPIC_API_KEY` | Not used yet |

## Working with Claude Code

`CLAUDE.md` describes the project for Claude Code. Sessions start in plan mode, hooks run Ruff, MyPy and Pytest on agent changes, and a `reviewer` subagent checks each change against its Jira ticket. MCP servers for GitHub, Jira, Confluence and read-only PostgreSQL are set up in `docs/mcp.md`.
