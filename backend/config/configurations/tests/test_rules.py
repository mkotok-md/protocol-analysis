import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from configurations.rules import RULES, RuleResult, blocks_approval, check_configuration
from configurations.schema import Configuration
from protocols.management.commands.seed_protocols import build_sample_pdf
from protocols.pdf import extract_pages

Data = dict[str, Any]
Changes = dict[str, Any]


def value(number: Any, **extra: Any) -> Data:
    """A field whose source is always valid."""
    return {"value": number, **extra, "source_page": 1, "source_quote": "Sample"}


def quantity(number: float, unit: str | None) -> Data:
    return value(number, unit=unit)


def apply(data: Data, changes: Changes) -> Data:
    """Set fields by path, such as "steps[0].order"."""
    for path, new in changes.items():
        *parents, last = [int(k) if k.isdigit() else k for k in re.findall(r"\w+", path)]
        target: Any = data
        for key in parents:
            target = target[key]
        target[last] = new
    return data


def check(data: Data, pages: dict[int, str]) -> list[RuleResult]:
    return check_configuration(Configuration.model_validate_json(json.dumps(data)), pages)


NO_SANDWICH_ANTIBODIES: list[Changes] = [
    {"reagents": []},
    {"reagents[0].role": None},
    {"reagents[2].role": value("blocking")},
]

EMPTY_STEP = dict.fromkeys(("order", "action", "duration", "temperature", "wash_cycles"))

CURVE = "standard_curve"
NO_CURVE = {
    f"{CURVE}.top_concentration": None,
    f"{CURVE}.dilution_factor": None,
    f"{CURVE}.number_of_points": None,
}

# (rule code, changes to the clean sample, field with the problem, severity)
FAILING: list[tuple[str, Changes, str, str]] = [
    ("required.format", {"assay.format": None}, "assay.format", "error"),
    ("required.well_count", {"plate.well_count": None}, "plate.well_count", "error"),
    ("required.steps", {"steps": []}, "steps", "error"),
    ("required.steps", {"steps": [EMPTY_STEP]}, "steps", "error"),
    ("required.wavelength", {"readout.wavelength": None}, "readout.wavelength", "error"),
    *(
        ("unit.missing", {path: quantity(5, unit)}, path, "error")
        for unit in (None, " ")
        for path in (
            "plate.volume_per_well",
            "reagents[0].concentration",
            "steps[1].duration",
            "steps[1].temperature",
            "readout.wavelength",
            "readout.reference_wavelength",
            f"{CURVE}.top_concentration",
        )
    ),
    *(
        ("unit.not_allowed", {path: quantity(number, unit)}, path, "error")
        for path, number, unit in (
            ("plate.volume_per_well", 100, "drops"),
            ("reagents[0].concentration", 2, "mg"),
            ("steps[1].duration", 60, "nm"),
            ("steps[1].temperature", 77, "°F"),
            ("readout.wavelength", 450, "mm"),
            (f"{CURVE}.top_concentration", 1000, "pg"),
        )
    ),
    *(
        ("range.wavelength", {path: quantity(number, unit)}, path, "error")
        for path in ("readout.wavelength", "readout.reference_wavelength")
        for number, unit in ((299.9, "nm"), (800.1, "nm"), (0.9, "µm"))
    ),
    *(
        ("range.temperature", {path: quantity(number, "°C")}, path, "error")
        for path in ("steps[0].temperature", "steps[4].temperature")
        for number in (-0.1, 100.1)
    ),
    *(
        ("range.positive", {path: new}, path, "error")
        for path, new in (
            ("plate.volume_per_well", quantity(0, "uL")),
            ("plate.well_count", value(0)),
            ("reagents[0].concentration", quantity(-1, "ug/mL")),
            ("reagents[0].dilution", value(0)),
            ("steps[1].duration", quantity(0, "min")),
            ("steps[1].order", value(0)),
            ("steps[1].wash_cycles", value(-1)),
            (f"{CURVE}.top_concentration", quantity(0, "pg/mL")),
            (f"{CURVE}.number_of_points", value(0)),
        )
    ),
    *(
        (
            "range.dilution_factor",
            {f"{CURVE}.dilution_factor": value(n)},
            f"{CURVE}.dilution_factor",
            "error",
        )
        for n in (1, 0.5, -2)
    ),
    ("range.well_count", {"plate.well_count": value(95)}, "plate.well_count", "warning"),
    ("range.duration", {"steps[1].duration": quantity(4, "days")}, "steps[1].duration", "warning"),
    *(
        ("combination.sandwich_antibodies", changes, "reagents", "error")
        for changes in NO_SANDWICH_ANTIBODIES
    ),
    ("combination.step_order", {"steps[3].order": value(2)}, "steps[3].order", "error"),
    *(
        (
            "combination.reference_wavelength",
            {"readout.reference_wavelength": quantity(number, unit)},
            "readout.reference_wavelength",
            "warning",
        )
        for number, unit in ((450, "nm"), (0.45, "µm"))
    ),
    *(("combination.standard_curve", {path: None}, CURVE, "warning") for path in NO_CURVE),
    *(
        ("source.page", {path: number}, path.removesuffix(".source_page"), "error")
        for path in ("assay.name.source_page", "steps[2].duration.source_page")
        for number in (0, 4)
    ),
    *(
        ("source.quote", {f"{path}.source_quote": quote}, path, "error")
        for path in ("assay.name", "reagents[1].concentration", "readout.wavelength")
        for quote in ("", "not in the protocol")
    ),
    ("source.quote", {"assay.name.source_page": 2}, "assay.name", "error"),
]

# (rule code, changes that stay within the rule). The unchanged sample passes every rule too.
PASSING: list[tuple[str, Changes]] = [
    ("required.format", {"assay.format": value("direct")}),
    ("required.well_count", {"plate.well_count": value(384)}),
    ("required.steps", {"steps[1].action": None}),
    ("required.wavelength", {"readout.reference_wavelength": None}),
    ("unit.missing", {"plate.volume_per_well": None}),
    ("unit.not_allowed", {"steps[1].duration": quantity(1, "hour")}),
    ("range.wavelength", {"readout.wavelength": quantity(300, "nm")}),
    ("range.wavelength", {"readout.wavelength": quantity(0.8, "µm")}),
    ("range.temperature", {"steps[0].temperature": quantity(0, "°C")}),
    ("range.temperature", {"steps[0].temperature": quantity(100, "°C")}),
    ("range.positive", {"steps[0].wash_cycles": value(0)}),
    ("range.positive", {"reagents[0].dilution": value(1000)}),
    ("range.dilution_factor", {f"{CURVE}.dilution_factor": value(1.5)}),
    ("range.well_count", {"plate.well_count": value(1536)}),
    ("range.duration", {"steps[1].duration": quantity(72, "h")}),
    ("combination.sandwich_antibodies", {"assay.format": value("direct"), "reagents": []}),
    ("combination.step_order", {"steps[1].order": None, "steps[2].order": None}),
    ("combination.reference_wavelength", {"readout.reference_wavelength": quantity(451, "nm")}),
    ("combination.standard_curve", NO_CURVE),
    ("source.page", {"assay.name.source_page": 3, "assay.name.source_quote": "Readout"}),
    ("source.quote", {"assay.name.source_quote": "SAMPLE  sandwich\nELISA"}),
]


@pytest.mark.parametrize(("code", "changes", "field", "severity"), FAILING)
def test_rule_reports_exactly_one_problem(
    sample: Data, pages: dict[int, str], code: str, changes: Changes, field: str, severity: str
) -> None:
    results = check(apply(sample, changes), pages)

    assert [(r.code, r.field, r.severity) for r in results] == [(code, field, severity)]
    assert results[0].message
    assert blocks_approval(results) is (severity == "error")


@pytest.mark.parametrize(("code", "changes"), PASSING)
def test_rule_passes(sample: Data, pages: dict[int, str], code: str, changes: Changes) -> None:
    assert code not in {result.code for result in check(apply(sample, changes), pages)}


def test_every_rule_has_a_passing_and_a_failing_case() -> None:
    assert {case[0] for case in FAILING} == set(RULES)
    assert {case[0] for case in PASSING} == set(RULES)


def test_empty_configuration_reports_only_what_is_required() -> None:
    from .test_schema import EMPTY

    assert [result.code for result in check(EMPTY, {})] == [
        "required.format",
        "required.well_count",
        "required.steps",
        "required.wavelength",
    ]


def test_quote_for_another_format_is_caught(sample: Data) -> None:
    sample["assay"]["format"] = {
        "value": "direct",
        "source_page": 1,
        "source_quote": "direct ELISA",
    }
    [result] = check_configuration(
        Configuration.model_validate(sample | {"steps": [], "reagents": []}),
        {1: "Sample indirect ELISA"},
    )[-1:]
    assert result.code == "source.quote"


def test_message_names_the_value_and_the_limit(sample: Data, pages: dict[int, str]) -> None:
    [result] = check(apply(sample, {"readout.wavelength": quantity(0.9, "µm")}), pages)
    assert result.message == "0.9 µm is outside 300–800 nm."


def test_sample_has_no_problems_against_its_real_pdf_text(sample: Data) -> None:
    pages = dict(enumerate(extract_pages(build_sample_pdf()), start=1))
    assert check(sample, pages) == []


def test_rules_need_no_framework_database_or_model_client() -> None:
    code = "import configurations.rules, sys; print(*{m.split('.')[0] for m in sys.modules})"
    root = Path(__file__).parents[2]
    output = subprocess.run(
        [sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    banned = {"django", "ninja", "celery", "psycopg", "boto3", "openai", "anthropic", "pymupdf"}
    assert "configurations" in output.split()
    assert banned.isdisjoint(output.split())
