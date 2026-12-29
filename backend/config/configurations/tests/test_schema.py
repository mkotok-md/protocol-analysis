import json
from typing import Any

import pytest
from pydantic import ValidationError

from configurations.schema import Configuration

Data = dict[str, Any]

EMPTY: Data = {
    "assay": {"name": None, "format": None, "target": None, "sample_type": None},
    "plate": {"well_count": None, "volume_per_well": None},
    "reagents": [],
    "steps": [],
    "readout": {"wavelength": None, "reference_wavelength": None},
    "standard_curve": {
        "top_concentration": None,
        "dilution_factor": None,
        "number_of_points": None,
    },
}


def load(data: Data) -> Configuration:
    return Configuration.model_validate_json(json.dumps(data))


def test_full_configuration_round_trips(sample: Data) -> None:
    config = load(sample)

    assert config.plate.volume_per_well is not None
    assert config.plate.volume_per_well.unit == "uL"
    assert json.loads(config.model_dump_json()) == sample


def test_missing_values_are_null() -> None:
    assert json.loads(load(EMPTY).model_dump_json()) == EMPTY


def test_missing_key_is_rejected(sample: Data) -> None:
    del sample["readout"]["reference_wavelength"]
    with pytest.raises(ValidationError, match="reference_wavelength"):
        load(sample)


def test_unknown_key_is_rejected(sample: Data) -> None:
    sample["readout"]["wavelenght"] = None
    with pytest.raises(ValidationError, match="wavelenght"):
        load(sample)


@pytest.mark.parametrize("key", ["value", "source_page", "source_quote"])
def test_every_value_needs_a_page_and_quote(sample: Data, key: str) -> None:
    del sample["assay"]["target"][key]
    with pytest.raises(ValidationError, match=key):
        load(sample)


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("plate", "well_count", "96"),
        ("plate", "well_count", 96.5),
        ("readout", "wavelength", True),
        ("assay", "format", "blot"),
    ],
)
def test_wrong_types_are_rejected(sample: Data, section: str, field: str, value: object) -> None:
    sample[section][field]["value"] = value
    with pytest.raises(ValidationError, match=field):
        load(sample)


def test_json_schema_requires_every_key_and_allows_no_others() -> None:
    schema = Configuration.model_json_schema()
    for definition in [schema, *schema["$defs"].values()]:
        assert definition["additionalProperties"] is False
        assert set(definition["required"]) == set(definition["properties"])
