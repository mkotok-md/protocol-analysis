"""Drafts the ground truth protocols, saves the answers and reports how good they are."""

import hashlib
import json
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from django.conf import settings
from pydantic import BaseModel, ConfigDict, ValidationError

from configurations.rules import check_configuration
from configurations.schema import Configuration
from extraction import llm
from extraction.parsing import PARSERS, STEP_ORDER, add_parsed
from extraction.prompts import Prompt

from . import dataset, scoring

RETRY_WAITS = (5, 15, 45)


class Answer(BaseModel):
    """One saved draft, so that scoring again costs nothing."""

    model_config = ConfigDict(extra="forbid")

    model: str
    prompt_version: str
    pdf_sha256: str
    request_sha256: str  # the instructions and schema that were sent
    input_tokens: int
    output_tokens: int
    duration_ms: int
    configuration: Configuration


@dataclass(frozen=True)
class Result:
    entry: dataset.Entry
    answer: Answer
    scores: scoring.Scores
    parsed: scoring.Scores  # plain parsing on its own, for the fields it can read
    rejected: bool  # the rules found an error
    excused: bool  # every such error is a known exception of the protocol itself


def folder(root: Path, prompt: Prompt) -> Path:
    name = f"{settings.EXTRACTION_MODEL}-{settings.EXTRACTION_REASONING_EFFORT}-{prompt.version}"
    return root / "results" / name


def pages_of(root: Path, entry: dataset.Entry) -> dict[int, str]:
    pages, problems = dataset.check_pdf(root, entry)
    if pages is None or problems:
        raise dataset.ManifestError(f"{entry.id}: {problems[0].message}")
    return pages


def _request_sha256(prompt: Prompt) -> str:
    request = json.dumps([prompt.instructions, llm.schema_for(prompt)], sort_keys=True)
    return hashlib.sha256(request.encode()).hexdigest()


def load_answer(
    path: Path, entry: dataset.Entry, pages: dict[int, str], prompt: Prompt
) -> Answer | None:
    """The saved answer, unless the PDF, prompt or schema has changed since."""
    try:
        answer = Answer.model_validate_json(path.read_bytes())
    except FileNotFoundError, ValidationError:
        return None
    if (answer.pdf_sha256, answer.request_sha256) != (entry.sha256, _request_sha256(prompt)):
        return None
    # Parse again, since the parsers may have changed.
    values = answer.configuration.model_dump(mode="json")
    add_parsed(values, pages, prompt.parsed_fields)
    return answer.model_copy(update={"configuration": Configuration.model_validate(values)})


def ask(entry: dataset.Entry, pages: dict[int, str], prompt: Prompt, path: Path) -> Answer:
    """Draft one protocol and save the answer. Raises llm.ExtractionError."""
    for wait in (*RETRY_WAITS, None):
        try:
            draft = llm.draft_configuration(pages, prompt)
            break
        except llm.TemporaryError:
            if wait is None:
                raise
            time.sleep(wait)
    answer = Answer(
        configuration=draft.configuration,
        prompt_version=draft.prompt_version,
        pdf_sha256=entry.sha256,
        request_sha256=_request_sha256(prompt),
        **asdict(draft.usage),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(answer.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return answer


def evaluate(root: Path, entry: dataset.Entry, pages: dict[int, str], answer: Answer) -> Result:
    data = dataset.configuration_path(root, entry.id).read_bytes()
    expected = Configuration.model_validate_json(data)
    errors = {
        (problem.code, problem.field)
        for problem in check_configuration(answer.configuration, pages)
        if problem.severity == "error"
    }
    accepted = {(exception.rule, exception.field) for exception in entry.exceptions}
    return Result(
        entry=entry,
        answer=answer,
        scores=scoring.score(expected, answer.configuration),
        parsed=scoring.score(expected, _parsed(expected, pages)),
        rejected=bool(errors),
        excused=bool(errors) and errors <= accepted,
    )


def _parsed(expected: Configuration, pages: dict[int, str]) -> Configuration:
    """The expected values, except for what plain parsing reads itself."""
    values = expected.model_dump(mode="json")
    for name, parse in PARSERS.items():
        section, key = name.split(".")
        values[section][key] = parse(pages)
    return Configuration.model_validate(values)


# --- Report ---


def _share(part: int, whole: int) -> str:
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "–"


def _row(*cells: object) -> str:
    return f"| {' | '.join(str(cell) for cell in cells)} |"


def _table(*header: str) -> list[str]:
    return [_row(*header), _row("---", *["---:"] * (len(header) - 1))]


# Step order is right in almost any numbered list, so it would only pad the totals.
NUMBERS = tuple(
    field for field in scoring.FIELDS if field not in scoring.TEXT_FIELDS and field != STEP_ORDER
)
TEXTS = tuple(field for field in scoring.FIELDS if field in scoring.TEXT_FIELDS)


def _counts(results: list[Result], fields: tuple[str, ...]) -> Counter[scoring.Outcome]:
    return scoring.summed(scoring.total(result.scores for result in results), fields)


def summary(results: list[Result]) -> dict[str, str]:
    """The figures that describe a whole run."""
    numbers, texts = _counts(results, NUMBERS), _counts(results, TEXTS)
    size = len(results)
    answers = [result.answer for result in results]
    rejected = sum(result.rejected for result in results)
    excused = sum(result.excused for result in results)
    return {
        "Protocols": str(size),
        "Values and choices correct": _share(numbers["correct"], scoring.stated(numbers)),
        "Names and actions correct": _share(texts["correct"], scoring.stated(texts)),
        "… or worded slightly differently": _share(
            texts["correct"] + texts["close"], scoring.stated(texts)
        ),
        "Invented values": str(numbers["invented"] + texts["invented"]),
        "Drafts rejected by the rules": _share(rejected, size),
        "… only for something the protocol leaves out": str(excused),
        "Average time": f"{sum(a.duration_ms for a in answers) / size / 1000:.1f} s",
        "Average input tokens": f"{sum(a.input_tokens for a in answers) / size:,.0f}",
        "Average output tokens": f"{sum(a.output_tokens for a in answers) / size:,.0f}",
    }


def notice(results: list[Result]) -> str:
    done = sum(result.entry.done for result in results)
    if done == len(results):
        return f"Compared with {done} labels, each checked by a person."
    return (
        "> **Provisional: compared with unchecked AI-assisted labels.** A person has checked "
        f"{done} of these {len(results)}. Until they all are, the figures show how far this model "
        "agrees with other AI models, not how accurate it is."
    )


def report(results: list[Result], prompt: Prompt) -> str:
    models = ", ".join(sorted({result.answer.model for result in results}))
    lines = [
        f"# Evaluation: {models}, prompt {prompt.version}",
        "",
        f"Reasoning effort: {settings.EXTRACTION_REASONING_EFFORT}. "
        "Written by `evaluate_extraction`; don't edit it.",
        "",
        notice(results),
        "",
        *_table("", "Result"),
        *(_row(name, value) for name, value in summary(results).items()),
        "",
        "## By protocol",
        "",
        *_table(
            "Protocol",
            "Values",
            "Names and actions",
            "Invented",
            "Rules",
            "Time",
            "Tokens in",
            "out",
        ),
    ]
    for result in results:
        numbers, texts = _counts([result], NUMBERS), _counts([result], TEXTS)
        rules = "rejected" if result.rejected else "passed"
        lines.append(
            _row(
                result.entry.id,
                _share(numbers["correct"], scoring.stated(numbers)),
                _share(texts["correct"], scoring.stated(texts)),
                numbers["invented"] + texts["invented"],
                f"{rules} (known gap)" if result.excused else rules,
                f"{result.answer.duration_ms / 1000:.1f} s",
                f"{result.answer.input_tokens:,}",
                f"{result.answer.output_tokens:,}",
            )
        )
    lines += [
        "",
        "## By field",
        "",
        *_table("Field", "Correct", "Close", "Wrong", "Missed", "Invented", "Null in both"),
    ]
    scores = scoring.total(result.scores for result in results)
    for field in scoring.FIELDS:
        counts = scores[field]
        name = f"{field} (parsed)" if field in prompt.parsed_fields else field
        close = counts["close"] if field in scoring.TEXT_FIELDS else "–"
        lines.append(
            _row(
                name,
                _share(counts["correct"], scoring.stated(counts)),
                close,
                counts["wrong"],
                counts["missed"],
                counts["invented"],
                counts["both_null"],
            )
        )
    lines += [
        "",
        "## Plain parsing",
        "",
        "The same fields read with regular expressions. Right means correct, or null in both.",
        "",
        *_table(
            "Field", "Model right" if not prompt.parsed_fields else "Draft right", "Parsing right"
        ),
    ]
    parsed = scoring.total(result.parsed for result in results)
    lines += [
        _row(field, _right(scores[field], len(results)), _right(parsed[field], len(results)))
        for field in PARSERS
    ]
    lines += [
        "",
        "## How it is scored",
        "",
        "- The totals leave out step order, which is right in almost any numbered list.",
        "- **Correct** is out of the values the labels give. A value that is null in both isn't "
        "counted, so easy blanks don't raise the score.",
        "- Quantities are equal if they are the same amount: 1 h is 60 min.",
        "- Names and actions must have the same words. **Close** ones are at least 80% alike, "
        "and don't differ in a number or a Greek letter.",
        "- Steps and reagents are paired by what they say, not by position. Everything in one "
        "without a partner is missed or invented.",
        "- Step order is correct if the steps are numbered 1, 2, 3 and so on.",
        "- Quotes and pages aren't scored here. The rules check that each quote is on its page.",
        "",
    ]
    return "\n".join(lines)


def _right(counts: Counter[scoring.Outcome], size: int) -> str:
    return _share(counts["correct"] + counts["both_null"], size)


def comparison(before: list[Result], after: list[Result], names: tuple[str, str]) -> str:
    """Two runs over the same protocols, side by side."""
    first, second = summary(before), summary(after)
    old, new = (scoring.total(result.scores for result in results) for results in (before, after))
    lines = [
        f"# Before and after: prompt {names[0]} and prompt {names[1]}",
        "",
        f"Model: {after[0].answer.model}. "
        f"Reasoning effort: {settings.EXTRACTION_REASONING_EFFORT}. "
        "Written by `evaluate_extraction --compare`; don't edit it.",
        "",
        notice(after),
        "",
        *_table("", *(f"Prompt {name}" for name in names)),
        *(_row(name, first[name], second[name]) for name in first),
        "",
        "## Correct by field",
        "",
        *_table("Field", *(f"Prompt {name}" for name in names)),
    ]
    for field in scoring.FIELDS:
        cells = (_share(s[field]["correct"], scoring.stated(s[field])) for s in (old, new))
        lines.append(_row(field, *cells))
    return "\n".join([*lines, ""])
