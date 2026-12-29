import functools
import json
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command
from pytest_django import Settings

from configurations.schema import Configuration
from extraction.llm import Draft, ExtractionError, TemporaryError, Usage
from extraction.prompts import Prompt
from ground_truth import dataset, evaluation

PAGES_OF = evaluation.pages_of  # before the fixture replaces it
DRAFT = "ground_truth.evaluation.llm.draft_configuration"
IDS = [entry.id for entry in dataset.load_manifest(dataset.ROOT).protocols]


def label(protocol_id: str) -> Configuration:
    data = dataset.configuration_path(dataset.ROOT, protocol_id).read_bytes()
    return Configuration.model_validate_json(data)


@functools.cache
def real_pages(protocol_id: str) -> dict[int, str]:
    """Reading 20 PDFs takes seconds, so do it once for all tests."""
    entry = next(e for e in dataset.load_manifest(dataset.ROOT).protocols if e.id == protocol_id)
    return PAGES_OF(dataset.ROOT, entry)


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The real protocols and labels, but results go to a temporary folder."""
    for name in ("manifest.json", "pdfs", "configurations"):
        (tmp_path / name).symlink_to(dataset.ROOT / name)
    monkeypatch.setattr(dataset, "ROOT", tmp_path)
    monkeypatch.setattr(evaluation, "RETRY_WAITS", (0,))
    monkeypatch.setattr(evaluation, "pages_of", lambda _root, entry: real_pages(entry.id))
    return tmp_path


def draft(configuration: Configuration) -> Any:
    def answer(pages: dict[int, str], prompt: Prompt) -> Draft:
        return Draft(configuration, prompt.version, Usage("gpt-6-luna", 1000, 2000, 1500))

    return answer


def run(*args: str) -> str:
    out = StringIO()
    call_command("evaluate_extraction", *args, stdout=out, stderr=StringIO())
    return out.getvalue()


def test_perfect_draft_and_saved_answers_are_not_asked_for_again(root: Path) -> None:
    with patch(DRAFT, side_effect=draft(label("tnf"))) as ask:
        text = run("tnf")
        assert run("tnf") == text
        assert ask.call_count == 1
        run("tnf", "--rerun")
        assert ask.call_count == 2

    assert "| steps.order | " in text
    assert "(100%)" in text
    assert "| Invented values | 0 |" in text
    assert "1.5 s" in text
    assert "Provisional" in text
    assert not list((root / "results").glob("*.md"))


def test_all_protocols_are_reported_and_compared(root: Path) -> None:
    with patch(DRAFT, side_effect=draft(label("tnf"))) as ask:
        run()
        run("--prompt", "v2", "--compare", "v1")

    assert ask.call_count == 2 * len(IDS)
    report = (root / "results" / "gpt-6-luna-medium-v1.md").read_text()
    assert all(f"| {protocol_id} |" in report for protocol_id in IDS)
    comparison = (root / "results" / "gpt-6-luna-medium-v1-to-v2.md").read_text()
    assert "| Protocols | 20 | 20 |" in comparison


def test_no_report_when_a_protocol_has_no_draft(root: Path) -> None:
    with (
        patch(DRAFT, side_effect=ExtractionError("No credit.")) as ask,
        pytest.raises(CommandError, match="20 of 20"),
    ):
        run()

    assert ask.call_count == len(IDS)
    assert not (root / "results").exists()


def test_temporary_errors_are_retried(root: Path) -> None:
    good = draft(label("tnf"))({}, Prompt("v1", ""))
    with patch(DRAFT, side_effect=[TemporaryError("Busy."), good]) as ask:
        run("tnf")

    assert ask.call_count == 2


def test_answers_to_an_older_prompt_or_schema_are_not_reused(root: Path) -> None:
    path = root / "results" / "gpt-6-luna-medium-v1" / "tnf.json"
    with patch(DRAFT, side_effect=draft(label("tnf"))) as ask:
        run("tnf")
        path.write_text(path.read_text().replace('"request_sha256": "', '"request_sha256": "0'))
        run("tnf")
        assert ask.call_count == 2
        path.write_text(path.read_text()[:100])  # an interrupted write
        run("tnf")
        assert ask.call_count == 3


def test_reports_of_models_with_a_dot_in_the_name(root: Path, settings: Settings) -> None:
    settings.EXTRACTION_MODEL = "gpt-6.1-terra"
    with patch(DRAFT, side_effect=draft(label("tnf"))):
        run()

    assert [path.name for path in (root / "results").glob("*.md")] == ["gpt-6.1-terra-medium-v1.md"]


def test_compare_needs_every_protocol(root: Path) -> None:
    with pytest.raises(CommandError, match="--compare"):
        run("tnf", "--compare", "v1")


def test_unknown_id(root: Path) -> None:
    with pytest.raises(CommandError, match="nope"):
        run("nope")


def test_saved_answer_is_json_a_person_can_read(root: Path) -> None:
    with patch(DRAFT, side_effect=draft(label("tnf"))):
        run("tnf")

    saved = json.loads((root / "results" / "gpt-6-luna-medium-v1" / "tnf.json").read_text())
    assert saved["configuration"] == label("tnf").model_dump(mode="json")
    assert saved["output_tokens"] == 2000
