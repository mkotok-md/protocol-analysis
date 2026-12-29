"""Settings for pytest and mypy: no .env or secrets needed, Celery runs tasks inline."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-secret")
os.environ["CELERY_TASK_ALWAYS_EAGER"] = "1"
os.environ["CELERY_BROKER_URL"] = "memory://"
os.environ["CELERY_RESULT_BACKEND"] = "cache+memory://"
# S3 is mocked with moto. Never let a test reach LocalStack or a real AWS account.
os.environ["AWS_ACCESS_KEY_ID"] = "test"
os.environ["AWS_SECRET_ACCESS_KEY"] = "test"
os.environ["AWS_DEFAULT_REGION"] = "eu-central-1"
os.environ["PROTOCOLS_S3_BUCKET"] = "protocols-test"
# Recorded responses are replayed. Never let a test spend money on a real key.
os.environ["OPENAI_API_KEY"] = "test"
os.environ["EXTRACTION_MODEL"] = "gpt-6-luna"
os.environ["EXTRACTION_REASONING_EFFORT"] = "medium"

from .settings import *  # noqa: E402, F403

# After the import, because settings.py may load these from the repo-root .env.
for _name in ("AWS_ENDPOINT_URL", "AWS_ENDPOINT_URL_S3", "AWS_PROFILE"):
    os.environ.pop(_name, None)
