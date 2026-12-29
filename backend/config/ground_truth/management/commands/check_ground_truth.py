from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from configurations.rules import RuleResult, blocks_approval
from ground_truth import dataset


class Command(BaseCommand):
    help = (
        "Check the ground truth files. Without ids, unfinished protocols are only summarised. "
        "With ids, every problem in them is shown."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("ids", nargs="*", help="Protocols to check. Default: all")

    def handle(self, *args: Any, **options: Any) -> None:
        root, ids = dataset.ROOT, options["ids"]
        try:
            manifest = dataset.load_manifest(root)
        except dataset.ManifestError as exc:
            raise CommandError(str(exc)) from exc
        entries = [entry for entry in manifest.protocols if not ids or entry.id in ids]
        if unknown := sorted(set(ids) - {entry.id for entry in entries}):
            raise CommandError(f"Not in manifest.json: {', '.join(unknown)}.")

        failed = False
        done = 0
        if not ids and (unlisted := dataset.check_files(root, manifest)):
            failed = True
            self._show("Files", "", unlisted)

        for entry in entries:
            pages, problems = dataset.check_pdf(root, entry)
            labels = dataset.check_labels(root, entry, pages)
            if entry.done or ids:
                problems += labels
                status = "done" if entry.done else "not marked as done"
                if entry.done and blocks_approval(problems):
                    status = "marked as done, but has errors"
                elif entry.done:
                    done += 1
            elif any(result.code == "file.missing" for result in labels):
                problems += labels
                status = "not started"
            elif dataset.is_blank(root, entry.id):
                status = "not started"
            else:
                errors = sum(result.severity == "error" for result in labels)
                status = f"in progress, {errors} error{'' if errors == 1 else 's'} left"
            failed = failed or blocks_approval(problems)
            self._show(entry.id, status, problems)

        if not ids:
            self.stdout.write(f"\n{done} of {dataset.TARGET} done.")
        if failed:
            raise CommandError("The ground truth has errors.")

    def _show(self, name: str, status: str, problems: list[RuleResult]) -> None:
        self.stdout.write(f"{name}: {status}" if status else f"{name}:")
        for problem in problems:
            style = self.style.ERROR if problem.severity == "error" else self.style.WARNING
            line = f"  {problem.severity} {problem.field}: {problem.message} [{problem.code}]"
            self.stdout.write(style(line))
