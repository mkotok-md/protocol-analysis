# Protocol Analysis

Monorepo with a Vue frontend and a Django API backend.

## Stack

- `frontend/`: Vue 3 + TypeScript + Vite 8 + Tailwind CSS v4 (via `@tailwindcss/vite`, no tailwind.config). Node 24.
- `backend/`: Django 6 + django-ninja, Python 3.14, managed with uv. The Django project package is `backend/config/config/`; `manage.py` is in `backend/config/`.
- Celery with a Redis broker; the app is `backend/config/config/celery.py`, tasks live in each app's `tasks.py`.
- `docker-compose.yml`: postgres (18), redis (8), localstack (S3; needs `LOCALSTACK_AUTH_TOKEN`), backend, worker (Celery), frontend.
- Django apps live in `backend/config/` next to `manage.py`. `core` holds system endpoints (`GET /api/health`) and the sample `ping` task. `protocols` holds PDF upload (`/api/protocols`, public for now), S3 storage and text extraction by page (PyMuPDF, in Celery).
- `backend/config/configurations/` is plain Python, not a Django app: the configuration models (`schema.py`) and the rules that check them (`rules.py`). Keep Django, database and model calls out of it. Every rule needs a passing and a failing case in `tests/test_rules.py`.
- `extraction` drafts configurations with OpenAI (`gpt-6-luna`; GPT-5 mini, named in PTCL-6, was shut down): `llm.py` makes the call, `prompts.py` holds versioned prompts (never edit a used version, never use text from the ground truth protocols), `parsing.py` reads simple fields without the model.
- `ground_truth` holds the expected configurations of 20 public protocols and the commands that check them and evaluate extraction (`evaluate_extraction`). The current values are unchecked AI drafts, written at the owner's request. **Never write, suggest or correct values in `ground_truth/configurations/`**, since they measure the model; report problems and leave the fix to a person. `GUIDE.md` has the labelling rules.

## Commands

Full stack (from repo root):
- `cp .env.example .env` once, then `docker compose up -d --build` / `docker compose down`
- `docker compose exec backend python config/manage.py ping_celery` checks Celery end to end
- `docker compose exec backend python config/manage.py seed_protocols` loads a made-up sample protocol (needs LocalStack)
- Frontend: http://localhost:5173 (proxies `/api` to the backend), backend: http://localhost:8000 (OpenAPI docs at `/api/docs`), Postgres on host port 5433, Redis on 6379, LocalStack on 4566.

Frontend (in `frontend/`):
- `npm run dev`, `npm test`, `npm run build` (type-checks with vue-tsc)

Backend (in `backend/`):
- `uv sync`, `uv add <pkg>` (never pip install)
- `uv run config/manage.py runserver | migrate | makemigrations | check`
- `uv run config/manage.py check_ground_truth [id]` checks the ground truth files
- `uv run config/manage.py evaluate_extraction [id]` scores drafts against the ground truth. It calls OpenAI and costs money unless the answers are saved
- Celery worker: `cd config && uv run celery -A config worker --loglevel=info`
- Checks: `uv run ruff check .`, `uv run ruff format .`, `uv run mypy .` (strict, django-stubs), `uv run pytest` (pytest-django). Hooks run them for you and send failures back to fix: after every edit of a backend `.py` file, Ruff and MyPy check that file (`.claude/hooks/py-file-checks.sh`); when you finish, Ruff, MyPy and Pytest run on all of backend/ if it has uncommitted changes or commits not on main (`.claude/hooks/backend-checks.sh`).

## Configuration

All settings come from env vars, listed in `.env.example` and the README. Django reads the repo-root `.env` for local runs; Compose passes them to containers. `DJANGO_SECRET_KEY` is required unless `DJANGO_DEBUG=1`. Without `POSTGRES_HOST` it uses SQLite; without `CELERY_BROKER_URL`, an in-memory broker. Tests and MyPy use `config.settings_test`, which needs no `.env` and runs Celery tasks inline; S3 is mocked with moto. Never commit `.env` or real keys.

## MCP servers

`.mcp.json` defines `github`, `atlassian` (Jira and Confluence) and `postgres` (read-only, through the `mcp_readonly` role). Setup and the env vars they need are in `docs/mcp.md`. Use `postgres` to inspect data; it can't write, so change data through Django.

## Workflow

- Plan first. Sessions start in plan mode (`.claude/settings.json`); propose a plan and wait for approval before writing code.
- For any Django Ninja endpoint work, follow the `django-ninja-endpoint` skill.
- Work is tracked in Jira project `PTCL`. Name branches `PTCL-<n>-<short-topic>` and start PR titles with the key.
- After making changes, run the `reviewer` subagent and address its blockers before reporting the work as done. Give it the ticket key and the ticket's acceptance criteria (fetch them with the Atlassian MCP server, or copy them from the PR body).
- Keep frontend and backend changes in their own folders; don't add tooling at the repo root unless it's shared.
