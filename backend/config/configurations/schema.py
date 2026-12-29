"""The configuration of an ELISA protocol (v1).

Each field holds its value, the page it came from and a short quote from that page. A field
the protocol doesn't give is null, never guessed, but its key must be there. Values are kept
as written, units included. Bad units, pages and quotes load, so that rules.py can report them.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

AssayFormat = Literal["direct", "indirect", "sandwich", "competitive"]
ReagentRole = Literal["coating", "blocking", "detection", "substrate", "stop"]


class ConfigurationModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Sourced(ConfigurationModel):
    """Where in the protocol a value comes from."""

    source_page: int  # 1-based
    source_quote: str


class Extracted[T](Sourced):
    value: T


class ExtractedQuantity(Sourced):
    """A number with its unit as written; the unit is null if the protocol gives none."""

    value: float
    unit: str | None


class Assay(ConfigurationModel):
    name: Extracted[str] | None
    format: Extracted[AssayFormat] | None
    target: Extracted[str] | None
    sample_type: Extracted[str] | None


class Plate(ConfigurationModel):
    well_count: Extracted[int] | None
    volume_per_well: ExtractedQuantity | None


class Reagent(ConfigurationModel):
    role: Extracted[ReagentRole] | None
    name: Extracted[str] | None
    concentration: ExtractedQuantity | None
    dilution: Extracted[float] | None  # 1000 means 1:1000


class Step(ConfigurationModel):
    order: Extracted[int] | None
    action: Extracted[str] | None
    duration: ExtractedQuantity | None  # null for "overnight"
    temperature: ExtractedQuantity | None  # null for "room temperature"
    wash_cycles: Extracted[int] | None


class Readout(ConfigurationModel):
    wavelength: ExtractedQuantity | None
    reference_wavelength: ExtractedQuantity | None


class StandardCurve(ConfigurationModel):
    """All fields are null if the protocol has no standard curve."""

    top_concentration: ExtractedQuantity | None
    dilution_factor: Extracted[float] | None
    number_of_points: Extracted[int] | None


class Configuration(ConfigurationModel):
    assay: Assay
    plate: Plate
    reagents: list[Reagent]
    steps: list[Step]
    readout: Readout
    standard_curve: StandardCurve
