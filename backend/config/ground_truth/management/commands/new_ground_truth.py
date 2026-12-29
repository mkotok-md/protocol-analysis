from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from pydantic import ValidationError

from ground_truth import dataset
from protocols.pdf import PdfError, extract_pages

DETAILS = ("title", "authors", "url", "license")


class Command(BaseCommand):
    help = (
        "Add a protocol to the ground truth: a manifest entry, a blank configuration and the "
        "PDF's text by page. Save the PDF as ground_truth/pdfs/<id>.pdf first. For a protocol "
        "that is already listed, only missing files are created. Nothing is overwritten."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("id", help="Short name, such as tnf-kit")
        for name in DETAILS:
            parser.add_argument(f"--{name}", help="Required for a new protocol")

    def handle(self, *args: Any, **options: Any) -> None:
        root, protocol_id = dataset.ROOT, options["id"]
        try:
            manifest = dataset.load_manifest(root)
        except dataset.ManifestError as exc:
            raise CommandError(str(exc)) from exc

        listed = any(entry.id == protocol_id for entry in manifest.protocols)
        if not listed and (missing := [name for name in DETAILS if not options[name]]):
            raise CommandError(f"A new protocol needs --{', --'.join(missing)}.")

        try:
            data = dataset.pdf_path(root, protocol_id).read_bytes()
            pages = extract_pages(data)
        except FileNotFoundError as exc:
            raise CommandError(f"Save the PDF as pdfs/{protocol_id}.pdf first.") from exc
        except PdfError as exc:
            raise CommandError(str(exc)) from exc

        if not listed:
            try:
                entry = dataset.Entry(
                    id=protocol_id,
                    title=options["title"],
                    authors=options["authors"],
                    source_url=options["url"],
                    license=options["license"],
                    sha256=dataset.sha256(data),
                )
            except ValidationError as exc:
                details = "; ".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors())
                raise CommandError(details) from exc
            manifest.protocols.append(entry)
            manifest.protocols.sort(key=lambda entry: entry.id)
            dataset.save_manifest(root, manifest)
            self.stdout.write(f"Added {protocol_id} to manifest.json.")

        text = "\n".join(
            f"===== Page {number} =====\n{page}" for number, page in enumerate(pages, start=1)
        )
        for path, content in (
            (dataset.configuration_path(root, protocol_id), dataset.BLANK),
            (dataset.text_path(root, protocol_id), text),
        ):
            if not path.exists():
                path.parent.mkdir(exist_ok=True)
                path.write_text(content, encoding="utf-8")
                self.stdout.write(f"Created {path.relative_to(root)}.")
