from typing import Any

from celery.exceptions import TimeoutError as CeleryTimeoutError
from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.tasks import ping


class Command(BaseCommand):
    help = "Send the sample ping task to Celery and wait for a worker to answer."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--timeout", type=float, default=10.0, help="Seconds to wait.")

    def handle(self, *args: Any, **options: Any) -> None:
        result = ping.delay("hello from ping_celery")
        self.stdout.write(f"Queued task {result.id}, waiting for a worker...")
        try:
            answer = result.get(timeout=options["timeout"])
        except CeleryTimeoutError as exc:
            raise CommandError(
                f"No answer within {options['timeout']}s. Is the worker running?"
            ) from exc
        self.stdout.write(self.style.SUCCESS(f"Worker answered: {answer}"))
