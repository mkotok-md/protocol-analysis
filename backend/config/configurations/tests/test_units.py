"""Comparing quantities. Allowed units and conversion are in test_text_and_units.py."""

import pytest

from configurations.units import Kind, same_quantity


@pytest.mark.parametrize(
    ("first", "second", "kind", "same"),
    [
        ((1, "h"), (60, "min"), "time", True),
        ((1, "µg/mL"), (1000, "ng/ml"), "concentration", True),
        ((1, "ng/mL"), (1, "µg/L"), "concentration", True),
        ((1, "nM"), (1000, "pM"), "concentration", True),
        ((1, "mol/L"), (1, "M"), "concentration", True),
        ((1, "U/mL"), (1000, "mU/mL"), "concentration", True),
        ((1, "µg/mL"), (1, "µg/well"), "concentration", False),
        ((1, "µg/mL"), (1, "ng/mL"), "concentration", False),
        ((5, "% (w/v)"), (5, "%"), "concentration", True),
        ((450, "nm"), (450, None), "wavelength", False),
        ((3, "drops"), (3, "drops"), "volume", True),
        ((3, "drops"), (3, "mL"), "volume", False),
    ],
)
def test_same_quantity(
    first: tuple[float, str | None], second: tuple[float, str | None], kind: Kind, same: bool
) -> None:
    assert same_quantity(first, second, kind) is same
