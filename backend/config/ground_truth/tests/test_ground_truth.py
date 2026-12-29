import json
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import CommandError, call_command

from configurations.schema import Configuration
from configurations.tests.conftest import SAMPLE
from ground_truth import dataset
from protocols.management.commands.seed_protocols import build_sample_pdf

DETAILS = {
    "title": "Sample",
    "authors": "A. Author",
    "url": "https://example.com/sample",
    "license": "CC BY",
}
WELLS = {"rule": "required.well_count", "field": "plate.well_count", "reason": "Not stated"}

Change = Callable[[dict[str, Any]], None]


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty ground truth folder that the commands use instead of the real one."""
    for folder in ("pdfs", "configurations"):
        (tmp_path / folder).mkdir()
    dataset.save_manifest(tmp_path, dataset.Manifest(protocols=[]))
    monkeypatch.setattr(dataset, "ROOT", tmp_path)
    return tmp_path


@pytest.fixture
def labelled(root: Path) -> Path:
    """One finished protocol without problems."""
    add(root)
    dataset.configuration_path(root, "sample").write_text(SAMPLE.read_text())
    change_entry(root, done=True)
    return root


def add(root: Path, protocol_id: str = "sample", **details: str) -> str:
    dataset.pdf_path(root, protocol_id).write_bytes(build_sample_pdf())
    return run("new_ground_truth", protocol_id, **{**DETAILS, **details})


def run(command: str, *args: str, **options: str) -> str:
    out = StringIO()
    call_command(command, *args, stdout=out, no_color=True, **options)
    return out.getvalue()


def check_fails(*ids: str) -> str:
    out = StringIO()
    with pytest.raises(CommandError):
        call_command("check_ground_truth", *ids, stdout=out, no_color=True)
    return out.getvalue()


def change_entry(root: Path, **changes: Any) -> None:
    path = dataset.manifest_path(root)
    manifest = json.loads(path.read_text())
    manifest["protocols"][0].update(changes)
    path.write_text(json.dumps(manifest))


def change_labels(root: Path, change: Change) -> None:
    path = dataset.configuration_path(root, "sample")
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


# --- The real files ---


def test_committed_ground_truth_is_valid() -> None:
    # Not through run(), so that pytest shows the problems when this fails in CI.
    call_command("check_ground_truth", no_color=True)


# --- new_ground_truth ---


def test_new_creates_an_entry_a_blank_configuration_and_the_text(root: Path) -> None:
    add(root)

    [entry] = dataset.load_manifest(root).protocols
    assert (entry.id, entry.license, entry.done) == ("sample", "CC BY", False)
    config = Configuration.model_validate_json(
        dataset.configuration_path(root, "sample").read_bytes()
    )
    assert '"value"' not in config.model_dump_json()
    text = dataset.text_path(root, "sample").read_text()
    assert "===== Page 3 =====\nReadout" in text


def test_new_never_overwrites(labelled: Path) -> None:
    dataset.text_path(labelled, "sample").unlink()
    files = [
        dataset.manifest_path(labelled),
        dataset.configuration_path(labelled, "sample"),
        dataset.pdf_path(labelled, "sample"),
    ]
    before = [path.read_bytes() for path in files]

    out = run("new_ground_truth", "sample", title="Another title")

    assert out == "Created text/sample.txt.\n"
    assert [path.read_bytes() for path in files] == before


@pytest.mark.parametrize(
    ("protocol_id", "details", "message"),
    [
        ("sample", {"license": ""}, "needs --license"),
        ("sample", {"url": "example.com"}, "source_url"),
        ("Bad Name", {}, "id"),
    ],
)
def test_new_rejects_bad_details(
    root: Path, protocol_id: str, details: dict[str, str], message: str
) -> None:
    with pytest.raises(CommandError, match=message):
        add(root, protocol_id, **details)
    assert dataset.load_manifest(root).protocols == []
    assert list((root / "configurations").iterdir()) == []


def test_new_needs_a_readable_pdf(root: Path) -> None:
    with pytest.raises(CommandError, match="Save the PDF"):
        run("new_ground_truth", "sample", **DETAILS)
    dataset.pdf_path(root, "sample").write_bytes(b"not a pdf")
    with pytest.raises(CommandError, match="damaged"):
        run("new_ground_truth", "sample", **DETAILS)


# --- check_ground_truth ---


def test_check_passes_a_correct_file(labelled: Path) -> None:
    assert run("check_ground_truth") == "sample: done\n\n1 of 20 done.\n"


def test_check_only_summarises_unfinished_files(root: Path) -> None:
    add(root)
    assert "sample: not started\n\n0 of 20 done." in run("check_ground_truth")

    dataset.configuration_path(root, "sample").write_text(SAMPLE.read_text())
    change_labels(root, lambda data: data["assay"].update(format=None))
    assert "sample: in progress, 1 error left" in run("check_ground_truth")
    assert "[required.format]" in check_fails("sample")


def _quote_from_another_page(data: dict[str, Any]) -> None:
    data["readout"]["wavelength"]["source_page"] = 1


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda data: data.pop("plate"), "error plate: Field required [schema]"),
        (lambda data: data["plate"].update(wells=96), "error plate.wells: "),
        (
            lambda data: data["plate"]["well_count"].update(value="96"),
            "error plate.well_count.value: ",
        ),
        (lambda data: data["assay"].update(format=None), "[required.format]"),
        (_quote_from_another_page, "error readout.wavelength: "),
        (
            lambda data: data["steps"].append(dict.fromkeys(data["steps"][0])),
            "[label.empty]",
        ),
        (lambda data: data["steps"][1].update(action=None), "steps[1].action: "),
        (lambda data: data["steps"][1].update(order=None), "steps[1].order: "),
        (lambda data: data["steps"][1]["order"].update(value=9), "steps[1].order: "),
        (lambda data: data["reagents"][0].update(name=None), "reagents[0].name: "),
        (lambda data: data["assay"]["target"].update(value=" "), "[label.blank_text]"),
    ],
)
def test_check_reports_wrong_labels(labelled: Path, change: Change, expected: str) -> None:
    change_labels(labelled, change)
    assert expected in check_fails()


def test_check_reports_broken_json(labelled: Path) -> None:
    dataset.configuration_path(labelled, "sample").write_text("{")
    assert "error file: Invalid JSON" in check_fails()


def test_check_reports_a_key_written_twice(labelled: Path) -> None:
    path = dataset.configuration_path(labelled, "sample")
    path.write_text(path.read_text().replace('"well_count":', '"well_count": null, "well_count":'))
    assert "error plate.well_count: This is written twice" in check_fails()

    path = dataset.manifest_path(labelled)
    path.write_text(path.read_text().replace('"done":', '"done": false, "done":'))
    with pytest.raises(CommandError, match=r"written twice: protocols\[0\]\.done"):
        run("check_ground_truth")


def test_check_reports_a_missing_configuration_even_if_unfinished(labelled: Path) -> None:
    change_entry(labelled, done=False)
    dataset.configuration_path(labelled, "sample").unlink()
    assert "[file.missing]" in check_fails()


def test_a_done_file_with_errors_is_not_counted(labelled: Path) -> None:
    change_labels(labelled, lambda data: data["assay"].update(format=None))
    out = check_fails()
    assert "sample: marked as done, but has errors" in out
    assert "0 of 20 done." in out


def test_check_reports_missing_files(labelled: Path) -> None:
    dataset.configuration_path(labelled, "sample").unlink()
    dataset.pdf_path(labelled, "sample").unlink()
    out = check_fails()
    assert "[file.missing]" in out
    assert "[pdf.missing]" in out


def test_check_without_a_pdf_still_checks_the_values(labelled: Path) -> None:
    dataset.pdf_path(labelled, "sample").unlink()
    change_labels(labelled, lambda data: data["assay"].update(format=None))
    out = check_fails()
    assert "[required.format]" in out
    assert "[source." not in out


def test_check_reports_a_changed_pdf_even_if_unfinished(labelled: Path) -> None:
    change_entry(labelled, done=False, sha256="0" * 64)
    assert "[pdf.changed]" in check_fails()


def test_check_reports_unlisted_files(labelled: Path) -> None:
    (labelled / "configurations" / "smaple.json").write_text(dataset.BLANK)
    assert "configurations/smaple.json: Not in manifest.json." in check_fails()


def test_warnings_are_shown_but_do_not_fail(labelled: Path) -> None:
    change_labels(labelled, lambda data: data["standard_curve"].update(dilution_factor=None))
    assert "warning standard_curve: " in run("check_ground_truth")


def test_an_exception_accepts_one_rule_on_one_field(labelled: Path) -> None:
    change_labels(labelled, lambda data: data["plate"].update(well_count=None))
    change_entry(labelled, exceptions=[{**WELLS, "field": "assay.format"}])
    assert "[required.well_count]" in check_fails()

    change_entry(labelled, exceptions=[WELLS])
    assert "sample: done" in run("check_ground_truth")


def test_an_unnamed_reagent_can_have_an_exception(labelled: Path) -> None:
    change_labels(labelled, lambda data: data["reagents"][0].update(name=None))
    exception = {"rule": "label.name", "field": "reagents[0].name", "reason": "Not stated"}
    change_entry(labelled, exceptions=[exception])
    assert "sample: done" in run("check_ground_truth")


@pytest.mark.parametrize("rule", ["source.quote", "source.page", "label.empty", "schema", "typo"])
def test_only_rules_a_protocol_can_break_can_have_an_exception(labelled: Path, rule: str) -> None:
    change_entry(labelled, exceptions=[{**WELLS, "rule": rule}])
    with pytest.raises(CommandError, match="can have an exception"):
        run("check_ground_truth")


def test_an_exception_that_is_not_needed_is_reported(labelled: Path) -> None:
    change_entry(labelled, exceptions=[WELLS])
    assert "[exception.unused]" in check_fails()


@pytest.mark.parametrize(
    "change",
    [
        {"license": " "},
        {"source_url": ""},
        {"licence": "CC BY"},
        {"exceptions": [{**WELLS, "reason": ""}]},
    ],
)
def test_check_rejects_a_bad_manifest(labelled: Path, change: dict[str, Any]) -> None:
    change_entry(labelled, **change)
    with pytest.raises(CommandError, match="manifest.json is not valid"):
        run("check_ground_truth")


def test_check_rejects_repeated_and_unknown_ids(labelled: Path) -> None:
    with pytest.raises(CommandError, match="Not in manifest.json: other"):
        run("check_ground_truth", "other")
    path = dataset.manifest_path(labelled)
    manifest = json.loads(path.read_text())
    manifest["protocols"] *= 2
    path.write_text(json.dumps(manifest))
    with pytest.raises(CommandError, match="lists an id twice: sample"):
        run("check_ground_truth")
