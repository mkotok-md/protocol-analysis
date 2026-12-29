from typing import Any

import pytest

from configurations.schema import Configuration
from configurations.text import contains_quote
from extraction.parsing import PARSEABLE, PARSERS, add_parsed, without_fields


@pytest.mark.parametrize(
    ("field", "text", "expected"),
    [
        ("plate.well_count", "Coat a 96-well plate", 96),
        ("plate.well_count", "Use 384 wells", 384),
        ("plate.well_count", "Wash the wells 3 times", None),
        ("readout.wavelength", "Read at 450 nm", 450),
        ("readout.wavelength", "Filters: 620 nm.\nMeasure the absorbance at 405nm", 405),
        ("readout.wavelength", "A 200 nm filter", 200),
        ("readout.wavelength", "Read the plate", None),
        ("readout.reference_wavelength", "Read at 450 nm with 620 nm as reference", None),
        ("readout.reference_wavelength", "Read at 450 nm, reference wavelength 620 nm", 620),
        ("readout.reference_wavelength", "Read at 450 nm", None),
    ],
)
def test_parsers(field: str, text: str, expected: int | None) -> None:
    found = PARSERS[field]({1: "Introduction", 2: text})

    assert (found and found["value"]) == expected
    if found:
        assert found["source_page"] == 2
        assert contains_quote(text, found["source_quote"])


def test_removing_a_whole_section_and_filling_it_in(answer: dict[str, Any]) -> None:
    fields = frozenset({"readout.wavelength", "readout.reference_wavelength"})

    schema = without_fields(Configuration.model_json_schema(), fields)
    del answer["readout"]
    add_parsed(answer, {1: "Read at 450 nm"}, fields)

    assert "readout" not in schema["properties"]
    assert "readout" not in schema["required"]
    readout = Configuration.model_validate(answer).readout
    assert readout.wavelength is not None and readout.wavelength.value == 450
    assert readout.reference_wavelength is None


def test_every_parseable_field_can_be_removed() -> None:
    before = Configuration.model_json_schema()

    without_fields(before, PARSEABLE)

    assert before == Configuration.model_json_schema()  # the original isn't changed


def test_a_step_without_any_source_gets_no_number() -> None:
    answer: dict[str, Any] = {"steps": [{"action": None, "duration": None}]}

    add_parsed(answer, {}, frozenset({"steps.order"}))

    assert answer["steps"][0]["order"] is None
