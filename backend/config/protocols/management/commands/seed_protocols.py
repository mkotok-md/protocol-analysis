from typing import Any

import pymupdf
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError

from protocols.models import Protocol
from protocols.services import create_protocol
from protocols.storage import StorageError

SOURCE_URL = "https://example.com/protocols/sample-sandwich-elisa"
TITLE = "Sample sandwich ELISA (made up)"
PAGES = [
    """Sample sandwich ELISA (made up, for development only)

Target: Protein X. Sample type: serum. Plate: 96 wells, 100 uL per well.

Reagents
- Coating antibody: anti-Protein X, 2 ug/mL
- Blocking buffer: 1% BSA in PBS
- Detection antibody: biotinylated anti-Protein X, 0.5 ug/mL
- Substrate: TMB
- Stop solution: 1 M sulfuric acid""",
    """Steps
1. Coat the plate overnight at 4 C. Wash 3 times.
2. Block for 60 minutes at 25 C. Wash 3 times.
3. Add samples and standards for 120 minutes at 25 C. Wash 3 times.
4. Add detection antibody for 60 minutes at 25 C. Wash 3 times.
5. Add substrate for 15 minutes at 25 C, then add stop solution.""",
    """Readout
Read absorbance at 450 nm, with 620 nm as the reference wavelength.

Standard curve
Top concentration 1000 pg/mL, 2-fold dilutions, 8 points.""",
]


def build_sample_pdf() -> bytes:
    with pymupdf.open() as document:
        for text in PAGES:
            document.new_page().insert_text((72, 72), text)
        data: bytes = document.tobytes()
    return data


class Command(BaseCommand):
    help = "Load a made-up sample protocol. Safe to run more than once."

    def handle(self, *args: Any, **options: Any) -> None:
        samples = Protocol.objects.filter(source_url=SOURCE_URL)
        if samples.exclude(status=Protocol.Status.FAILED).exists():
            self.stdout.write("The sample protocol is already loaded.")
            return
        file = SimpleUploadedFile("sample-elisa.pdf", build_sample_pdf(), "application/pdf")
        try:
            protocol = create_protocol(file, SOURCE_URL, TITLE)
        except StorageError as exc:
            raise CommandError(f"S3 is unavailable. Is LocalStack running? {exc}") from exc
        if protocol.status == Protocol.Status.FAILED:
            raise CommandError(protocol.error)
        self.stdout.write(self.style.SUCCESS(f"Loaded sample protocol {protocol.pk}."))
