"""Units a configuration may use, and conversion to one base unit per kind."""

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

_MASSES = ("fg", "pg", "ng", "ug", "mg", "g")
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


def to_base(value: float, unit: str | None, kind: Kind) -> float | None:
    """The value in µL, minutes, °C or nm. None if the unit is missing or not allowed."""
    if unit is None or not is_allowed(unit, kind):
        return None
    if kind == "concentration":
        return value
    # Rounding hides float noise, so 0.8 µm is exactly 800 nm.
    return round(value * _FACTORS[kind][_spelling(unit, kind)], 6)
