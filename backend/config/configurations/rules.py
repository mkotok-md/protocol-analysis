"""Fixed rules that check a configuration against itself and its protocol's pages.

Plain Python: no database, network or model calls. To add a rule, write a function that yields
(field, message) for each problem and decorate it with @rule.
"""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from .schema import Configuration, Extracted, ExtractedQuantity, Sourced
from .text import contains_quote
from .units import ALLOWED, Kind, is_allowed, to_base

Severity = Literal["error", "warning"]
Pages = Mapping[int, str]
Problems = Iterator[tuple[str, str]]
Check = Callable[[Configuration, Pages], Problems]

WAVELENGTH_NM = (300, 800)
TEMPERATURE_C = (0, 100)
MAX_DURATION_HOURS = 72
WELL_COUNTS = (6, 12, 24, 48, 96, 384, 1536)


@dataclass(frozen=True)
class RuleResult:
    """One problem. `field` is a path such as "steps[0].temperature"."""

    code: str
    field: str
    severity: Severity
    message: str


@dataclass(frozen=True)
class Rule:
    code: str
    severity: Severity
    check: Check


RULES: dict[str, Rule] = {}


def rule(code: str, severity: Severity) -> Callable[[Check], Check]:
    def register(check: Check) -> Check:
        if code in RULES:
            raise ValueError(f"Duplicate rule code: {code}")
        RULES[code] = Rule(code, severity, check)
        return check

    return register


def check_configuration(config: Configuration, pages: Pages) -> list[RuleResult]:
    """Run every rule. `pages` maps 1-based page numbers to the page's text."""
    return [
        RuleResult(rule.code, field, rule.severity, message)
        for rule in RULES.values()
        for field, message in rule.check(config, pages)
    ]


def blocks_approval(results: list[RuleResult]) -> bool:
    """Errors block approval. Warnings don't."""
    return any(result.severity == "error" for result in results)


# --- Walking the configuration ---


def _sourced(model: BaseModel, prefix: str = "") -> Iterator[tuple[str, Sourced]]:
    """Every filled-in field with its path."""
    for name in type(model).model_fields:
        value = getattr(model, name)
        path = f"{prefix}{name}"
        if isinstance(value, Sourced):
            yield path, value
        elif isinstance(value, BaseModel):
            yield from _sourced(value, f"{path}.")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                yield from _sourced(item, f"{path}[{index}].")


def _quantities(config: Configuration) -> Iterator[tuple[str, Kind, ExtractedQuantity]]:
    """Every filled-in measurement with its path and kind."""
    candidates: list[tuple[str, Kind, ExtractedQuantity | None]] = [
        ("plate.volume_per_well", "volume", config.plate.volume_per_well),
        *(
            (f"reagents[{i}].concentration", "concentration", reagent.concentration)
            for i, reagent in enumerate(config.reagents)
        ),
        *((f"steps[{i}].duration", "time", step.duration) for i, step in enumerate(config.steps)),
        *(
            (f"steps[{i}].temperature", "temperature", step.temperature)
            for i, step in enumerate(config.steps)
        ),
        ("readout.wavelength", "wavelength", config.readout.wavelength),
        ("readout.reference_wavelength", "wavelength", config.readout.reference_wavelength),
        (
            "standard_curve.top_concentration",
            "concentration",
            config.standard_curve.top_concentration,
        ),
    ]
    for path, kind, quantity in candidates:
        if quantity is not None:
            yield path, kind, quantity


def _measured(config: Configuration, kind: Kind) -> Iterator[tuple[str, ExtractedQuantity, float]]:
    """Measurements of one kind in the base unit. Skips bad units; the unit rules report those."""
    for path, quantity_kind, quantity in _quantities(config):
        if quantity_kind == kind:
            base = to_base(quantity.value, quantity.unit, kind)
            if base is not None:
                yield path, quantity, base


def _has_unit(quantity: ExtractedQuantity) -> bool:
    return quantity.unit is not None and quantity.unit.strip() != ""


def _number(value: float) -> str:
    return str(int(value)) if value == int(value) else str(value)


def _show(quantity: ExtractedQuantity) -> str:
    return f"{_number(quantity.value)} {quantity.unit or ''}".strip()


# --- Required fields ---


@rule("required.format", "error")
def _required_format(config: Configuration, pages: Pages) -> Problems:
    if config.assay.format is None:
        yield "assay.format", "The assay format is missing."


@rule("required.well_count", "error")
def _required_well_count(config: Configuration, pages: Pages) -> Problems:
    if config.plate.well_count is None:
        yield "plate.well_count", "The number of wells is missing."


@rule("required.steps", "error")
def _required_steps(config: Configuration, pages: Pages) -> Problems:
    if all(step.action is None for step in config.steps):
        yield "steps", "At least one step with an action is needed."


@rule("required.wavelength", "error")
def _required_wavelength(config: Configuration, pages: Pages) -> Problems:
    if config.readout.wavelength is None:
        yield "readout.wavelength", "The readout wavelength is missing."


# --- Units ---


@rule("unit.missing", "error")
def _unit_missing(config: Configuration, pages: Pages) -> Problems:
    for path, kind, quantity in _quantities(config):
        if not _has_unit(quantity):
            yield path, f"{_show(quantity)} has no unit. Allowed: {ALLOWED[kind]}."


@rule("unit.not_allowed", "error")
def _unit_not_allowed(config: Configuration, pages: Pages) -> Problems:
    for path, kind, quantity in _quantities(config):
        if quantity.unit and _has_unit(quantity) and not is_allowed(quantity.unit, kind):
            yield path, f'"{quantity.unit}" is not an allowed unit here. Allowed: {ALLOWED[kind]}.'


# --- Ranges ---


@rule("range.wavelength", "error")
def _range_wavelength(config: Configuration, pages: Pages) -> Problems:
    low, high = WAVELENGTH_NM
    for path, quantity, nanometres in _measured(config, "wavelength"):
        if not low <= nanometres <= high:
            yield path, f"{_show(quantity)} is outside {low}–{high} nm."


@rule("range.temperature", "error")
def _range_temperature(config: Configuration, pages: Pages) -> Problems:
    low, high = TEMPERATURE_C
    for path, quantity, celsius in _measured(config, "temperature"):
        if not low <= celsius <= high:
            yield path, f"{_show(quantity)} is outside {low}–{high} °C."


@rule("range.positive", "error")
def _range_positive(config: Configuration, pages: Pages) -> Problems:
    kinds: tuple[Kind, ...] = ("volume", "time", "concentration")
    for kind in kinds:
        for path, quantity, _ in _measured(config, kind):
            if quantity.value <= 0:
                yield path, f"{_show(quantity)} must be more than 0."

    counts: list[tuple[str, Extracted[int] | Extracted[float] | None]] = [
        ("plate.well_count", config.plate.well_count),
        *((f"reagents[{i}].dilution", r.dilution) for i, r in enumerate(config.reagents)),
        *((f"steps[{i}].order", s.order) for i, s in enumerate(config.steps)),
        ("standard_curve.number_of_points", config.standard_curve.number_of_points),
    ]
    for path, count in counts:
        if count is not None and count.value <= 0:
            yield path, f"{_number(count.value)} must be more than 0."

    for index, step in enumerate(config.steps):
        if step.wash_cycles is not None and step.wash_cycles.value < 0:
            yield f"steps[{index}].wash_cycles", f"{step.wash_cycles.value} can't be negative."


@rule("range.dilution_factor", "error")
def _range_dilution_factor(config: Configuration, pages: Pages) -> Problems:
    factor = config.standard_curve.dilution_factor
    if factor is not None and factor.value <= 1:
        yield (
            "standard_curve.dilution_factor",
            f"{_number(factor.value)} must be more than 1, such as 2 for 2-fold dilutions.",
        )


@rule("range.well_count", "warning")
def _range_well_count(config: Configuration, pages: Pages) -> Problems:
    wells = config.plate.well_count
    # Zero or less is an error from range.positive.
    if wells is not None and wells.value > 0 and wells.value not in WELL_COUNTS:
        sizes = ", ".join(map(str, WELL_COUNTS))
        yield "plate.well_count", f"{wells.value} is not a standard plate size ({sizes})."


@rule("range.duration", "warning")
def _range_duration(config: Configuration, pages: Pages) -> Problems:
    for path, quantity, minutes in _measured(config, "time"):
        if minutes > MAX_DURATION_HOURS * 60:
            yield path, f"{_show(quantity)} is longer than {MAX_DURATION_HOURS} hours."


# --- Combinations ---


@rule("combination.sandwich_antibodies", "error")
def _sandwich_antibodies(config: Configuration, pages: Pages) -> Problems:
    if config.assay.format is None or config.assay.format.value != "sandwich":
        return
    roles = {reagent.role.value for reagent in config.reagents if reagent.role is not None}
    missing = [role for role in ("coating", "detection") if role not in roles]
    if missing:
        yield (
            "reagents",
            "A sandwich assay needs a coating and a detection antibody. "
            f"Missing: {' and '.join(missing)}.",
        )


@rule("combination.step_order", "error")
def _step_order(config: Configuration, pages: Pages) -> Problems:
    seen: set[int] = set()
    for index, step in enumerate(config.steps):
        if step.order is None:
            continue
        if step.order.value in seen:
            yield f"steps[{index}].order", f"Another step is already number {step.order.value}."
        seen.add(step.order.value)


@rule("combination.reference_wavelength", "warning")
def _reference_wavelength(config: Configuration, pages: Pages) -> Problems:
    wavelengths = {path: nm for path, _, nm in _measured(config, "wavelength")}
    reference = wavelengths.get("readout.reference_wavelength")
    if reference is not None and reference == wavelengths.get("readout.wavelength"):
        yield (
            "readout.reference_wavelength",
            "The reference wavelength is the same as the readout wavelength.",
        )


@rule("combination.standard_curve", "warning")
def _standard_curve(config: Configuration, pages: Pages) -> Problems:
    curve = config.standard_curve
    names = {
        "top concentration": curve.top_concentration,
        "dilution factor": curve.dilution_factor,
        "number of points": curve.number_of_points,
    }
    missing = [name for name, value in names.items() if value is None]
    if 0 < len(missing) < len(names):
        yield "standard_curve", f"The standard curve is incomplete. Missing: {', '.join(missing)}."


# --- Source ---


@rule("source.page", "error")
def _source_page(config: Configuration, pages: Pages) -> Problems:
    for path, field in _sourced(config):
        if field.source_page not in pages:
            yield path, f"The protocol has no page {field.source_page}."


@rule("source.quote", "error")
def _source_quote(config: Configuration, pages: Pages) -> Problems:
    for path, field in _sourced(config):
        text = pages.get(field.source_page)
        if text is None:
            continue  # source.page reports this
        if not field.source_quote.strip():
            yield path, "The source quote is empty."
        elif not contains_quote(text, field.source_quote):
            yield path, f'"{field.source_quote}" is not on page {field.source_page}.'
