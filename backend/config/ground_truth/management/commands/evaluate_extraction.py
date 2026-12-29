from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from extraction import llm
from extraction.prompts import DEFAULT, PROMPTS, Prompt
from ground_truth import dataset, evaluation

AT_ONCE = 4


class Command(BaseCommand):
    help = (
        "Draft the ground truth protocols with the model, compare the drafts with the labels and "
        "save a Markdown report. Saved answers are reused, so only new ones cost money."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("ids", nargs="*", help="Show only these, without saving a report")
        parser.add_argument("--prompt", choices=sorted(PROMPTS), default=DEFAULT.version)
        parser.add_argument("--compare", choices=sorted(PROMPTS), help="An earlier prompt")
        parser.add_argument("--rerun", action="store_true", help="Ask again (costs money)")

    def handle(self, *args: Any, **options: Any) -> None:
        root, ids, prompt = dataset.ROOT, options["ids"], PROMPTS[options["prompt"]]
        try:
            entries = dataset.load_manifest(root).protocols
        except dataset.ManifestError as exc:
            raise CommandError(str(exc)) from exc
        if unknown := sorted(set(ids) - {entry.id for entry in entries}):
            raise CommandError(f"Not in manifest.json: {', '.join(unknown)}.")
        if ids and options["compare"]:
            raise CommandError("--compare needs all protocols. Leave out the ids.")
        entries = [entry for entry in entries if not ids or entry.id in ids]

        results = self._run(root, entries, prompt, rerun=options["rerun"])
        text = evaluation.report(results, prompt)
        if ids:
            self.stdout.write(text)
            return
        folder = evaluation.folder(root, prompt)
        # Not with_suffix: a model name can contain a dot.
        self._save(folder.with_name(f"{folder.name}.md"), text)

        if options["compare"]:
            earlier = PROMPTS[options["compare"]]
            before = self._run(root, entries, earlier, rerun=False)
            names = (earlier.version, prompt.version)
            folder = evaluation.folder(root, earlier)
            path = folder.with_name(f"{folder.name}-to-{prompt.version}.md")
            self._save(path, evaluation.comparison(before, results, names))

    def _run(
        self, root: Path, entries: list[dataset.Entry], prompt: Prompt, *, rerun: bool
    ) -> list[evaluation.Result]:
        folder = evaluation.folder(root, prompt)

        def one(entry: dataset.Entry) -> evaluation.Result | str:
            path = folder / f"{entry.id}.json"
            try:
                pages = evaluation.pages_of(root, entry)
                answer = None if rerun else evaluation.load_answer(path, entry, pages, prompt)
                answer = answer or evaluation.ask(entry, pages, prompt, path)
            except (llm.ExtractionError, dataset.ManifestError) as exc:
                return f"{entry.id}: {exc}"
            return evaluation.evaluate(root, entry, pages, answer)

        results = []
        failures = []
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for result in pool.map(one, entries):
                if isinstance(result, str):
                    failures.append(result)
                    self.stderr.write(self.style.ERROR(result))
                else:
                    results.append(result)
                    self.stderr.write(f"{result.entry.id}: drafted")
        if failures:
            # A report on the rest would look better than the model is.
            raise CommandError(
                f"{len(failures)} of {len(entries)} protocols have no draft, so there is no "
                "report. The others are saved. Run it again to retry only these."
            )
        return results

    def _save(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.stdout.write(f"Saved {path}")
