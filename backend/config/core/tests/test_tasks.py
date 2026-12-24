import pytest
from django.core.management import call_command

from core.tasks import ping


def test_ping_task_returns_pong() -> None:
    # Tests run with CELERY_TASK_ALWAYS_EAGER, so .delay() runs the task inline.
    assert ping.delay("hi").get(timeout=1) == "pong: hi"


def test_ping_celery_command_reports_answer(capsys: pytest.CaptureFixture[str]) -> None:
    call_command("ping_celery")

    assert "Worker answered: pong: hello from ping_celery" in capsys.readouterr().out
