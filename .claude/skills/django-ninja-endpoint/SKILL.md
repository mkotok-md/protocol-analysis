---
name: django-ninja-endpoint
description: Use when adding, changing or removing Django Ninja API endpoints, routers or schemas in backend/. Covers file layout, schema and router conventions, auth, errors and tests for this project.
---

# Django Ninja endpoints

The backend is Django 6 + django-ninja, managed with uv, in `backend/`. The Django project package is `backend/config/config/`; `manage.py` is in `backend/config/`.

## Layout

- One `NinjaAPI` instance lives in `backend/config/config/api.py` (auth defaults to `django_auth`) and is mounted in `config/urls.py` as `path("api/", api.urls)`. `core` is the app for system endpoints such as `/api/health`; use it as the reference.
- Each Django app owns its endpoints:
  - `<app>/api.py`: a `Router` with that app's endpoints
  - `<app>/schemas.py`: Ninja `Schema` / `ModelSchema` classes
  - register it in `config/api.py`: `api.add_router("/<resource>/", "<app>.api.router", tags=["<Resource>"])`
- New apps go in `backend/config/` (next to `manage.py`) and must be added to `INSTALLED_APPS`.

## Conventions

- **Schemas, not dicts.** Every endpoint declares a `response=` schema. Use separate `XxxIn` (create/update input), `XxxPatch` (all fields optional) and `XxxOut` schemas. Prefer `ModelSchema` with an explicit `fields` list; never `fields = "__all__"`.
- **REST shape.** Plural nouns, trailing slashes: `GET /items/`, `POST /items/` (201), `GET /items/{id}/`, `PATCH /items/{id}/`, `DELETE /items/{id}/` (204). Set status codes with `response={201: ItemOut}` and return `Status(201, obj)` (`from ninja import Status`); returning a `(status, body)` tuple is deprecated.
- **Lookups.** Use `get_object_or_404` from `django.shortcuts`. Never let `DoesNotExist` reach the client.
- **Errors.** Raise `ninja.errors.HttpError(status, "message")` for expected failures. Validation is left to Ninja/Pydantic (422).
- **Lists.** Paginate list endpoints with `@paginate` from `ninja.pagination` and use `select_related` / `prefetch_related` to avoid N+1 queries.
- **Auth.** Endpoints are authenticated by default (set `auth=` on the `NinjaAPI`). Mark public endpoints explicitly with `auth=None`. Check object ownership in the handler, not only in the query string.
- **Thin handlers.** Keep handlers short; move non-trivial logic to `<app>/services.py`.
- **Types.** Type-annotate every path, query and body parameter so Ninja documents it.

## Example

```python
# items/api.py
from django.shortcuts import get_object_or_404
from ninja import Router, Status
from ninja.pagination import paginate

from .models import Item
from .schemas import ItemIn, ItemOut

router = Router()

@router.get("/", response=list[ItemOut])
@paginate
def list_items(request):
    return Item.objects.all()

@router.post("/", response={201: ItemOut})
def create_item(request, payload: ItemIn):
    return Status(201, Item.objects.create(**payload.dict()))

@router.get("/{item_id}/", response=ItemOut)
def get_item(request, item_id: int):
    return get_object_or_404(Item, id=item_id)
```

## Tests

Write tests with `ninja.testing.TestClient(router)` in `<app>/tests/test_api.py`. Cover the happy path, 404, 422 (bad payload) and auth (401/403) for every new endpoint.

## Checklist before finishing

1. Run migrations if models changed: `cd backend && uv run config/manage.py makemigrations && uv run config/manage.py migrate`
2. Run the tests and linters: `cd backend && uv run pytest && uv run ruff check . && uv run mypy .`
3. Run `uv run config/manage.py check`
4. Confirm the endpoint shows up correctly in the OpenAPI docs at http://localhost:8000/api/docs
