import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import configurations
from configurations.schema import Configuration, Step
from ground_truth.scoring import FIELDS, OUTCOMES, Outcome, pair_steps, score, stated, summed

SAMPLE = Path(configurations.__file__).parent / "tests" / "data" / "sample_elisa.json"
type Edit = Callable[[dict[str, Any]], None]


def outcomes(edit: Edit, field: str, *, label: Edit | None = None) -> dict[Outcome, int]:
    """How `field` scores when the draft is the label with an edit."""
    expected, actual = json.loads(SAMPLE.read_text()), json.loads(SAMPLE.read_text())
    if label:
        label(expected)
        label(actual)
    edit(actual)
    counts = score(Configuration.model_validate(expected), Configuration.model_validate(actual))
    return {outcome: counts[field][outcome] for outcome in OUTCOMES if counts[field][outcome]}


def test_a_label_agrees_fully_with_itself() -> None:
    config = Configuration.model_validate_json(SAMPLE.read_bytes())

    total = summed(score(config, config), FIELDS)

    assert stated(total) == total["correct"] > 0
    assert total["invented"] == 0


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [(450, "nm", "correct"), (0.45, "µm", "correct"), (405, "nm", "wrong"), (450, None, "wrong")],
)
def test_quantities_are_compared_by_amount(value: float, unit: str | None, expected: str) -> None:
    def edit(draft: dict[str, Any]) -> None:
        draft["readout"]["wavelength"] |= {"value": value, "unit": unit}

    assert outcomes(edit, "readout.wavelength") == {expected: 1}


def test_missed_invented_and_null_in_both() -> None:
    def clear(draft: dict[str, Any]) -> None:
        draft["readout"]["wavelength"] = None

    def restore(draft: dict[str, Any]) -> None:
        draft["readout"]["wavelength"] = {
            "value": 450,
            "unit": "nm",
            "source_page": 1,
            "source_quote": "450 nm",
        }

    assert outcomes(clear, "readout.wavelength") == {"missed": 1}
    assert outcomes(restore, "readout.wavelength", label=clear) == {"invented": 1}
    assert outcomes(lambda _: None, "readout.wavelength", label=clear) == {"both_null": 1}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("human TNF-alpha", "correct"),
        ("Human TNF alpha!", "correct"),
        ("human TNF-alpha protein", "close"),
        ("mouse insulin", "wrong"),
    ],
)
def test_text_is_compared_by_its_words(text: str, expected: str) -> None:
    def label(config: dict[str, Any]) -> None:
        config["assay"]["target"]["value"] = "Human TNF-alpha"

    def edit(draft: dict[str, Any]) -> None:
        draft["assay"]["target"]["value"] = text

    assert outcomes(edit, "assay.target", label=label) == {expected: 1}


def test_an_extra_step_does_not_make_the_later_ones_wrong() -> None:
    count = len(json.loads(SAMPLE.read_text())["steps"])

    def edit(draft: dict[str, Any]) -> None:
        source = {"source_page": 1, "source_quote": "zzz"}
        extra = dict.fromkeys(draft["steps"][0]) | {"action": {"value": "Qqqq vvvv", **source}}
        extra["order"] = {"value": 1, **source}
        for step in draft["steps"]:
            step["order"]["value"] += 1
        draft["steps"].insert(0, extra)

    assert outcomes(edit, "steps.action") == {"correct": count, "invented": 1}
    assert outcomes(edit, "steps.order") == {"correct": count, "invented": 1}


def step(action: str) -> Step:
    source = {"source_page": 1, "source_quote": action}
    empty = dict.fromkeys(Step.model_fields)
    return Step.model_validate(empty | {"action": {"value": action, **source}})


def test_an_exact_match_beats_two_vague_ones() -> None:
    sample = step("Add 100 µL of sample and incubate")
    detection = step("Add 100 µL of detection antibody and incubate")
    enzyme = step("Add 100 µL of streptavidin-HRP and incubate")

    pairs = pair_steps([sample, detection], [detection, enzyme])

    assert (detection, detection) in pairs


@pytest.mark.parametrize(
    ("label_text", "draft_text"),
    [
        ("Human IL-6 protein", "Human IL-8 protein"),
        ("anti TNF alpha antibody", "anti TNF beta antibody"),
    ],
)
def test_another_analyte_is_wrong_not_close(label_text: str, draft_text: str) -> None:
    def named(text: str) -> Edit:
        def edit(config: dict[str, Any]) -> None:
            config["assay"]["target"]["value"] = text

        return edit

    assert outcomes(named(draft_text), "assay.target", label=named(label_text)) == {"wrong": 1}


def test_a_skipped_step_is_missed_once() -> None:
    count = len(json.loads(SAMPLE.read_text())["steps"])

    result = outcomes(lambda draft: draft["steps"].pop(0) and None, "steps.action")

    assert result == {"correct": count - 1, "missed": 1}


def test_reagents_are_paired_by_name_not_position() -> None:
    names = outcomes(lambda draft: draft["reagents"].reverse(), "reagents.name")

    assert set(names) == {"correct"}
