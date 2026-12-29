"""Plain parsing of the few fields that follow a fixed pattern. No model and no database."""

import copy
import re
from collections.abc import Callable
from typing import Any

# A field with its source, as in the configuration's JSON.
type Sourced = dict[str, Any]
type Pages = dict[int, str]

_NM = r"(?<![\d.,])(\d{3})\s*nm\b"
_WAVELENGTH = re.compile(_NM, re.IGNORECASE)
# What comes before the wavelength that is read, rather than one in a list of equipment.
_READING = re.compile(r"\b(read|measure|absorbance|optical density|OD|determine)", re.IGNORECASE)
_REFERENCE = re.compile(r"\b(reference|correct|subtract|background|differential)", re.IGNORECASE)
_WELLS = re.compile(r"(?<![\d.,])(6|12|24|48|96|384|1536)[\s-]*wells?\b", re.IGNORECASE)
_NEARBY = 80


def _sourced(value: float, unit: str | None, page: int, quote: str) -> Sourced:
    source = {"source_page": page, "source_quote": quote}
    return {"value": value, **({"unit": unit} if unit else {}), **source}


def _wavelengths(pages: Pages, *, reference: bool) -> Sourced | None:
    fallback = None
    for number, text in sorted(pages.items()):
        for match in _WAVELENGTH.finditer(text):
            before = text[max(0, match.start() - _NEARBY) : match.start()]
            found = _sourced(int(match[1]), "nm", number, match[0])
            if reference:
                if _REFERENCE.search(before):
                    return found
            elif _READING.search(before):
                return found
            else:
                fallback = fallback or found
    return fallback


def _wavelength(pages: Pages) -> Sourced | None:
    return _wavelengths(pages, reference=False)


def _reference_wavelength(pages: Pages) -> Sourced | None:
    found = _wavelengths(pages, reference=True)
    main = _wavelength(pages)
    return None if found and main and found["value"] == main["value"] else found


def _well_count(pages: Pages) -> Sourced | None:
    for number, text in sorted(pages.items()):
        if match := _WELLS.search(text):
            return _sourced(int(match[1]), None, number, match[0])
    return None


PARSERS: dict[str, Callable[[Pages], Sourced | None]] = {
    "plate.well_count": _well_count,
    "readout.wavelength": _wavelength,
    "readout.reference_wavelength": _reference_wavelength,
}
# Numbered from the list, so it needs the steps but not the text.
STEP_ORDER = "steps.order"
PARSEABLE = frozenset(PARSERS) | {STEP_ORDER}


def _step_order(index: int, step: dict[str, Any]) -> Sourced | None:
    source = step.get("action") or next((value for value in step.values() if value), None)
    if source is None:
        return None
    return _sourced(index, None, source["source_page"], source["source_quote"])


def add_parsed(answer: dict[str, Any], pages: Pages, fields: frozenset[str]) -> None:
    """Fill the fields the model wasn't asked for into its answer."""
    for name in sorted(fields):
        section, key = name.split(".")
        if name == STEP_ORDER:
            for index, step in enumerate(answer[section], start=1):
                step[key] = _step_order(index, step)
        else:
            answer.setdefault(section, {})[key] = PARSERS[name](pages)


def without_fields(schema: dict[str, Any], fields: frozenset[str]) -> dict[str, Any]:
    """The JSON schema without these fields, and without sections that end up empty."""
    schema = copy.deepcopy(schema)
    for name in fields:
        section, key = name.split(".")
        target = schema["properties"][section]
        reference = target.get("$ref") or target["items"]["$ref"]
        definition = schema["$defs"][reference.rsplit("/", 1)[-1]]
        del definition["properties"][key]
        definition["required"].remove(key)
        if not definition["properties"]:
            del schema["properties"][section]
            schema["required"].remove(section)
    return schema
