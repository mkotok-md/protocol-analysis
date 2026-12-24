import pytest

from configurations.text import contains_quote
from configurations.units import Kind, is_allowed, to_base


@pytest.mark.parametrize(
    ("page", "quote"),
    [
        ("Read absorbance\n  at 450 nm.", "read Absorbance at 450 nm"),
        ("Add 100 \u00b5L per well", "100 \u03bcL per well"),
        ("the detec-\ntion antibody", "detection antibody"),
        ("biotinylated anti-\nProtein X", "anti-Protein X"),
        ("human IL-\n6 kit", "IL-6 kit"),
        ("detec\u00ad\ntion", "detection"),
        ("Store at 2\u20138 \u00b0C", "2-8 \u00baC"),
        ("Con\ufb01rm the plate", "Confirm the plate"),
        ("Add 0.5 mL.", "0.5 mL"),
        ("Read at 450.", "Read at 450"),
        # The line break was copied as a space, or the quote stops at the hyphen.
        ("the detec-\ntion antibody", "the detec- tion antibody"),
        ("a 96-\nwell plate", "a 96- well plate"),
        ("goat anti-\nhuman IgG", "goat anti-"),
        ("biotinylated anti-Protein X", "Protein X"),
        ("human IL\u00ad6", "IL-6"),
        ("10\u00d7 PBS", "10x PBS"),
        ("coat\u200bing buffer", "coating buffer"),
        ("Store at -20 \u00b0C", "\u221220 \u00b0C"),
        ("Store at 2-8 \u00b0C", "8 \u00b0C"),
        ("a Nunc\u2122 plate", "Nunc"),
        ("a Nunc\u2122 plate", "Nunc plate"),
        ("Tween\u00ae 20", "Tween\u00ae 20"),
    ],
)
def test_quote_is_found(page: str, quote: str) -> None:
    assert contains_quote(page, quote)


@pytest.mark.parametrize(
    ("page", "quote"),
    [
        ("Read at 450 nm", "Read at 405 nm"),
        ("Read at 450 nm", "50 nm"),
        ("Add 0.5 mL", "5 mL"),
        ("Read at 4500", "Read at 450"),
        ("Add 2.5 mL", "Add 2"),
        ("Store at 2-8 C", "28 C"),
        ("anything", " "),
        ("anything - else", "-"),
        ("an indirect ELISA", "direct ELISA"),
        ("the undiluted sample", "diluted sample"),
        ("Add 5 mL", "Add 5 m"),
        ("the antigen", "anti-"),
        ("Store at -20 \u00b0C", "20 \u00b0C"),
        ("-20 \u00b0C storage", "20 \u00b0C"),
    ],
)
def test_quote_is_not_found(page: str, quote: str) -> None:
    assert not contains_quote(page, quote)


@pytest.mark.parametrize(
    ("value", "unit", "kind", "expected"),
    [
        (2, "h", "time", 120),
        (2, "Hours", "time", 120),
        (30, "sec", "time", 0.5),
        (0.1, "mL", "volume", 100),
        (100, "\u00b5L", "volume", 100),
        (100, "\u03bc l", "volume", 100),
        (0.45, "\u00b5m", "wavelength", 450),
        (37, "\u00b0C", "temperature", 37),
        (37, "\u00baC", "temperature", 37),
        (5, "ug/ml", "concentration", 5),
        (100, "\u00b5L/well", "volume", 100),
        (100, "uL per well", "volume", 100),
        (100, "microliters", "volume", 100),
        (30, "min.", "time", 30),
        (4, "degrees Celsius", "temperature", 4),
        (450, "nanometers", "wavelength", 450),
        (450, None, "wavelength", None),
        (98, "\u00b0F", "temperature", None),
    ],
)
def test_to_base(value: float, unit: str | None, kind: Kind, expected: float | None) -> None:
    assert to_base(value, unit, kind) == expected


@pytest.mark.parametrize(
    "unit",
    [
        "\u00b5g/mL",
        "\u00b5g mL\u207b\u00b9",
        "ug per ml",
        "ng\u00b7mL\u207b\u00b9",
        "pg/ml",
        "fg/mL",
        "mg/dL",
        "ng/well",
        "mM",
        "nmol/L",
        "mol/l",
        "IU/mL",
        "% (w/v)",
        "N",
        "X",
        "\u00d7",
    ],
)
def test_allowed_concentrations(unit: str) -> None:
    assert is_allowed(unit, "concentration")


@pytest.mark.parametrize("unit", ["MM", "mg", "UG/mL", "nm", "drops", "/mL", "nm/well"])
def test_concentrations_that_are_not_allowed(unit: str) -> None:
    assert not is_allowed(unit, "concentration")
