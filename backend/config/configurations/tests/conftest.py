import json
from pathlib import Path
from typing import Any

import pytest

from protocols.management.commands.seed_protocols import PAGES

SAMPLE = Path(__file__).parent / "data" / "sample_elisa.json"


@pytest.fixture
def sample() -> dict[str, Any]:
    """A hand-written configuration of the made-up sample protocol, free of problems."""
    data: dict[str, Any] = json.loads(SAMPLE.read_text())
    return data


@pytest.fixture
def pages() -> dict[int, str]:
    return dict(enumerate(PAGES, start=1))
