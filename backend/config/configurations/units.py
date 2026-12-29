"""Units a configuration may use, and conversion to one base unit per kind."""

import math
import re
from typing import Literal

from .text import fold_characters

Kind = Literal["volume", "time", "temperature", "wavelength", "concentration"]

# Lower-case spelling -> size in the base unit (µL, minutes, °C, nm).
_FACTORS: dict[Kind, dict[str, float]] = {
    "volume": {
        "nl": 0.001,
        **dict.fromkeys(("ul", "microliter", "microliters", "microlitre", "microlitres"), 1),
        **dict.fromkeys(("ml", "milliliter", "milliliters", "millilitre", "millilitres"), 1000),
        "l": 1_000_000,
    },
    "time": {
        **dict.fromkeys(("s", "sec", "secs", "second", "seconds"), 1 / 60),
        **dict.fromkeys(("min", "mins", "minute", "minutes"), 1),
        **dict.fromkeys(("h", "hr", "hrs", "hour", "hours"), 60),
        **dict.fromkeys(("d", "day", "days"), 24 * 60),
    },
    "temperature": dict.fromkeys(("°c", "c", "degc", "degreesc", "degreescelsius", "celsius"), 1),
    "wavelength": {
        **dict.fromkeys(("nm", "nanometer", "nanometers", "nanometre", "nanometres"), 1),
        "um": 1000,
    },
}

_MASS_FACTORS = {"fg": 1e-15, "pg": 1e-12, "ng": 1e-9, "ug": 1e-6, "mg": 1e-3, "g": 1.0}
_MASSES = tuple(_MASS_FACTORS)
_MOLAR_FACTORS = {"pM": 1e-12, "nM": 1e-9, "uM": 1e-6, "mM": 1e-3, "M": 1.0}
_AMOUNT_FACTORS = {
    "pmol": (1e-12, "mol"),
    "nmol": (1e-9, "mol"),
    "umol": (1e-6, "mol"),
    "mmol": (1e-3, "mol"),
    "mol": (1.0, "mol"),
    "U": (1.0, "U"),
    "mU": (1e-3, "U"),
    "IU": (1.0, "IU"),
    "mIU": (1e-3, "IU"),
    "uIU": (1e-6, "IU"),
}
_VOLUME_FACTORS = {"uL": 1e-6, "mL": 1e-3, "dL": 0.1, "L": 1.0}  # in litres
# Case matters here: mM is not MM. No rule compares concentrations, so no conversion.
_CONCENTRATIONS = frozenset(
    {f"{mass}/{per}" for mass in _MASSES for per in ("uL", "mL", "dL", "L", "well")}
    | {f"{amount}/mL" for amount in ("U", "mU", "IU", "mIU", "uIU")}
    | {f"{amount}/L" for amount in ("pmol", "nmol", "umol", "mmol", "mol")}
    | {"pM", "nM", "uM", "mM", "M", "N"}
    | {"%", "%w/v", "%v/v", "%(w/v)", "%(v/v)"}
    | {"x", "X"}
)
_UNIT_CHARACTERS = str.maketrans({"\u03bc": "u", "\u00b7": None, "\u22c5": None})  # mu, dots
# "per mL" and "mL-1" are ways to write "/mL".
_PER = re.compile(r"(?<=[a-z])(?:per|/)(ul|ml|dl|l|well)$|(?<=[a-z])(ul|ml|dl|l)-1$", re.IGNORECASE)

ALLOWED: dict[Kind, str] = {
    "volume": "nL, µL, mL, L (per well or not)",
    "time": "s, min, h, days",
    "temperature": "°C",
    "wavelength": "nm, µm",
    "concentration": "mass per volume or well (such as µg/mL), U/mL, IU/mL, M or mol/L, N, %, x",
}


def _per(match: re.Match[str]) -> str:
    unit = (match[1] or match[2]).lower()
    return "/well" if unit == "well" else f"/{unit[:-1]}L"


def _spelling(unit: str, kind: Kind) -> str:
    """One spelling per unit: "μg mL⁻¹" and "ug/ml" both become "ug/mL"."""
    spelling = "".join(fold_characters(unit).split()).translate(_UNIT_CHARACTERS).removesuffix(".")
    spelling = _PER.sub(_per, spelling)
    if kind == "concentration":
        return spelling
    if kind == "volume":
        spelling = spelling.removesuffix("/well")  # "100 µL/well" is a volume per well
    return spelling.casefold()


def is_allowed(unit: str, kind: Kind) -> bool:
    allowed = _CONCENTRATIONS if kind == "concentration" else _FACTORS[kind]
    return _spelling(unit, kind) in allowed


def _concentration(value: float, unit: str) -> tuple[float, str]:
    """Mass, moles or activity per volume in a base unit. Other units only match themselves."""
    spelling = _spelling(unit, "concentration")
    if spelling.startswith("%"):
        return value, "%"
    if spelling in _MOLAR_FACTORS:
        return value * _MOLAR_FACTORS[spelling], "mol/L"
    mass, _, per = spelling.partition("/")
    if mass in _AMOUNT_FACTORS:
        factor, base = _AMOUNT_FACTORS[mass]
        return value * factor, f"{base}/{per}"
    if mass in _MASS_FACTORS and (per == "well" or per in _VOLUME_FACTORS):
        if per == "well":
            return value * _MASS_FACTORS[mass], "g/well"
        return value * _MASS_FACTORS[mass] / _VOLUME_FACTORS[per], "g/L"
    return value, "x" if spelling == "X" else spelling


def same_quantity(
    first: tuple[float, str | None], second: tuple[float, str | None], kind: Kind
) -> bool:
    """Whether two quantities are equal, whatever their units: 1 h and 60 min are."""
    (value, unit), (other, other_unit) = first, second
    if unit is None or other_unit is None:
        return unit == other_unit and math.isclose(value, other)
    if not (is_allowed(unit, kind) and is_allowed(other_unit, kind)):
        same_spelling = _spelling(unit, kind) == _spelling(other_unit, kind)
        return same_spelling and math.isclose(value, other)
    if kind == "concentration":
        (value, unit), (other, other_unit) = (
            _concentration(value, unit),
            _concentration(other, other_unit),
        )
        return unit == other_unit and math.isclose(value, other)
    return to_base(value, unit, kind) == to_base(other, other_unit, kind)


def to_base(value: float, unit: str | None, kind: Kind) -> float | None:
    """The value in µL, minutes, °C or nm. None if the unit is missing or not allowed."""
    if unit is None or not is_allowed(unit, kind):
        return None
    if kind == "concentration":
        return value
    # Rounding hides float noise, so 0.8 µm is exactly 800 nm.
    return round(value * _FACTORS[kind][_spelling(unit, kind)], 6)
