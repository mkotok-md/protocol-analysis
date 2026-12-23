# Protocol Analysis

Monorepo with a Vue frontend and a Django API backend.

## Stack

- `frontend/`: Vue 3 + TypeScript + Vite 8 + Tailwind CSS v4 (via `@tailwindcss/vite`, no tailwind.config). Node 24.
- `backend/`: Django 6 + django-ninja, Python 3.14, managed with uv. The Django project package is `backend/config/config/`; `manage.py` is in `backend/config/`.
- `docker-compose.yml`: postgres (18), redis (8), backend, frontend.

## Commands

Full stack (from repo root):
- `docker compose up -d` / `docker compose down`
- Frontend: http://localhost:5173, backend: http://localhost:8000, Postgres on host port 5433, Redis on 6379.

Frontend (in `frontend/`):
- `npm run dev`, `npm run build` (type-checks with vue-tsc)

Backend (in `backend/`):
- `uv sync`, `uv add <pkg>` (never pip install)
- `uv run config/manage.py runserver | migrate | makemigrations | check`
- Checks: `uv run ruff check .`, `uv run ruff format .`, `uv run mypy .` (strict, django-stubs), `uv run pytest` (pytest-django). A Stop hook (`.claude/hooks/backend-checks.sh`) runs all of them whenever backend/ has changes, and sends failures back to fix.

## Configuration

Django reads env vars: `POSTGRES_HOST` (switches from SQLite to Postgres), `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `REDIS_URL` (enables the Redis cache), `DJANGO_ALLOWED_HOSTS`. Without them it runs on SQLite, so a plain local run works.

## Workflow

- Plan first. Sessions start in plan mode (`.claude/settings.json`); propose a plan and wait for approval before writing code.
- For any Django Ninja endpoint work, follow the `django-ninja-endpoint` skill.
- After making changes, run the `reviewer` subagent and address its blockers before reporting the work as done.
- Keep frontend and backend changes in their own folders; don't add tooling at the repo root unless it's shared.
