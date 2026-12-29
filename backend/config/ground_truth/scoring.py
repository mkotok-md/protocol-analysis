"""Compares a drafted configuration with the expected one, field by field.

Steps and reagents are paired by what they say, not by position, so one extra step doesn't make
every later one wrong.
"""

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from difflib import SequenceMatcher
from typing import Any, Literal, get_args

from configurations.schema import Configuration, Extracted, ExtractedQuantity, Reagent, Step
from configurations.text import fold_characters
from configurations.units import Kind, same_quantity

Outcome = Literal[
    "correct",  # stated, and the draft has the same value
    "close",  # text only: worded a little differently. Not counted as correct
    "wrong",  # stated, but the draft has another value
    "missed",  # stated, but null in the draft
    "invented",  # not stated, but the draft has a value
    "both_null",  # not stated, and null in the draft
]
OUTCOMES: tuple[Outcome, ...] = get_args(Outcome)

# Names and actions, where the wording can differ without being wrong.
TEXT_FIELDS = frozenset(
    {"assay.name", "assay.target", "assay.sample_type", "reagents.name", "steps.action"}
)
_KINDS: dict[str, Kind] = {
    "plate.volume_per_well": "volume",
    "reagents.concentration": "concentration",
    "steps.duration": "time",
    "steps.temperature": "temperature",
    "readout.wavelength": "wavelength",
    "readout.reference_wavelength": "wavelength",
    "standard_curve.top_concentration": "concentration",
}
FIELDS: tuple[str, ...] = tuple(
    f"{section}.{key}"
    for section, model in (
        ("assay", "Assay"),
        ("plate", "Plate"),
        ("reagents", "Reagent"),
        ("steps", "Step"),
        ("readout", "Readout"),
        ("standard_curve", "StandardCurve"),
    )
    for key in Configuration.model_json_schema()["$defs"][model]["properties"]
)
_CLOSE = 0.8
_SAME_REAGENT = 0.5
_SAME_STEP = 0.5
# Words that tell two similar names apart: IL-6 and IL-8, TNF-alpha and TNF-beta.
_DECISIVE = re.compile(r"\d|^(alpha|beta|gamma|delta|epsilon|kappa|lambda|[α-ω])$")

type Scores = dict[str, Counter[Outcome]]


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", fold_characters(text).casefold()))


def similarity(first: str, second: str) -> float:
    """From 0 to 1. Shared words count too, so "HRP streptavidin" is like "Streptavidin-HRP"."""
    first, second = _words(first), _words(second)
    if not first or not second:
        return 0.0
    one, two = set(first.split()), set(second.split())
    shared = 2 * len(one & two) / (len(one) + len(two))
    return max(shared, SequenceMatcher(None, first, second, autojunk=False).ratio())


def compare(field: str, expected: Any, actual: Any) -> Outcome:
    if expected is None:
        return "both_null" if actual is None else "invented"
    if actual is None:
        return "missed"
    if field in TEXT_FIELDS:
        if _words(expected.value) == _words(actual.value):
            return "correct"
        differing = set(_words(expected.value).split()) ^ set(_words(actual.value).split())
        if any(_DECISIVE.search(word) for word in differing):
            return "wrong"
        return "close" if similarity(expected.value, actual.value) >= _CLOSE else "wrong"
    if isinstance(expected, ExtractedQuantity):
        pair = (expected.value, expected.unit), (actual.value, actual.unit)
        return "correct" if same_quantity(*pair, _KINDS[field]) else "wrong"
    return "correct" if expected.value == actual.value else "wrong"


# --- Pairing ---


def _text(value: Extracted[str] | None) -> str:
    return value.value if value else ""


def _reagent_similarity(first: Reagent, second: Reagent) -> float:
    score = similarity(_text(first.name), _text(second.name))
    same_role = first.role and second.role and first.role.value == second.role.value
    # The role only decides between similar names, such as the same antibody used twice.
    return score + 0.1 if same_role and score >= _SAME_REAGENT else score


def pair_reagents(
    expected: Sequence[Reagent], actual: Sequence[Reagent]
) -> list[tuple[Reagent | None, Reagent | None]]:
    """Most similar first."""
    ranked = sorted(
        (
            (_reagent_similarity(a, b), i, j)
            for i, a in enumerate(expected)
            for j, b in enumerate(actual)
        ),
        key=lambda item: (-item[0], item[1], item[2]),
    )
    partner: dict[int, int] = {}
    for score, i, j in ranked:
        if score >= _SAME_REAGENT and i not in partner and j not in partner.values():
            partner[i] = j
    pairs: list[tuple[Reagent | None, Reagent | None]] = [
        (reagent, actual[partner[i]] if i in partner else None)
        for i, reagent in enumerate(expected)
    ]
    used = set(partner.values())
    return pairs + [(None, reagent) for j, reagent in enumerate(actual) if j not in used]


def _step_similarity(first: Step, second: Step) -> float:
    score = similarity(_text(first.action), _text(second.action))
    if first.action and second.action and first.action.source_page == second.action.source_page:
        quotes = similarity(first.action.source_quote, second.action.source_quote)
        score = max(score, quotes)
    # Numbers are left out on purpose: pairing by them would hide wrong ones.
    return score


def pair_steps(
    expected: Sequence[Step], actual: Sequence[Step]
) -> list[tuple[Step | None, Step | None]]:
    """The best pairing that keeps both lists in order.

    Similarity counts from the threshold up and is squared, so one exact match beats two vague ones.
    """
    rows, columns = len(expected), len(actual)
    likeness = [
        [max(0.0, _step_similarity(a, b) - _SAME_STEP) ** 2 for b in actual] for a in expected
    ]
    best = [[0.0] * (columns + 1) for _ in range(rows + 1)]
    for i in reversed(range(rows)):
        for j in reversed(range(columns)):
            best[i][j] = max(best[i + 1][j], best[i][j + 1])
            if likeness[i][j] > 0:
                best[i][j] = max(best[i][j], likeness[i][j] + best[i + 1][j + 1])
    pairs: list[tuple[Step | None, Step | None]] = []
    i = j = 0
    while i < rows and j < columns:
        if likeness[i][j] > 0 and best[i][j] == likeness[i][j] + best[i + 1][j + 1]:
            pairs.append((expected[i], actual[j]))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            pairs.append((expected[i], None))
            i += 1
        else:
            pairs.append((None, actual[j]))
            j += 1
    pairs += [(step, None) for step in expected[i:]]
    return pairs + [(None, step) for step in actual[j:]]


# --- Scores ---


def _positions(steps: Sequence[Step]) -> list[Step]:
    """Steps whose order is their own number if it is their place in the list, and 0 if not.

    A draft with an extra step numbers the rest differently from the label, which isn't wrong.
    """
    result = []
    for index, step in enumerate(steps, start=1):
        order = step.order
        if order is not None:
            order = order.model_copy(update={"value": int(order.value == index)})
        result.append(step.model_copy(update={"order": order}))
    return result


def score(expected: Configuration, actual: Configuration) -> Scores:
    scores: Scores = {field: Counter() for field in FIELDS}

    def add(section: str, first: Any, second: Any) -> None:
        for key in type(first or second).model_fields:
            field = f"{section}.{key}"
            values = getattr(first, key, None), getattr(second, key, None)
            scores[field][compare(field, *values)] += 1

    for section in ("assay", "plate", "readout", "standard_curve"):
        add(section, getattr(expected, section), getattr(actual, section))
    for reagents in pair_reagents(expected.reagents, actual.reagents):
        add("reagents", *reagents)
    for steps in pair_steps(_positions(expected.steps), _positions(actual.steps)):
        add("steps", *steps)
    return scores


def total(scores: Iterable[Scores]) -> Scores:
    result: Scores = {field: Counter() for field in FIELDS}
    for one in scores:
        for field, counts in one.items():
            result[field].update(counts)
    return result


def stated(counts: Counter[Outcome]) -> int:
    """How many values the protocols give for this field."""
    return counts["correct"] + counts["close"] + counts["wrong"] + counts["missed"]


def summed(scores: Scores, fields: Iterable[str]) -> Counter[Outcome]:
    result: Counter[Outcome] = Counter()
    for field in fields:
        result.update(scores[field])
    return result
