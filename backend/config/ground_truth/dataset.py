"""The ground truth files: expected configurations, written by hand from public protocols.

manifest.json lists the protocols. Each has pdfs/<id>.pdf and configurations/<id>.json.
Nothing here suggests values: they must not come from a model or from code (see GUIDE.md).
"""

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)

from configurations.rules import RULES, RuleResult, Severity, check_configuration
from configurations.schema import Configuration, Extracted
from protocols.pdf import PdfError, extract_pages

ROOT = Path(__file__).resolve().parent
TARGET = 20
UNNAMED = "label.name"

BLANK = """\
{
  "assay": { "name": null, "format": null, "target": null, "sample_type": null },
  "plate": { "well_count": null, "volume_per_well": null },
  "reagents": [
    { "role": null, "name": null, "concentration": null, "dilution": null }
  ],
  "steps": [
    { "order": null, "action": null, "duration": null, "temperature": null, "wash_cycles": null }
  ],
  "readout": { "wavelength": null, "reference_wavelength": null },
  "standard_curve": { "top_concentration": null, "dilution_factor": null, "number_of_points": null }
}
"""

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class ManifestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class RuleException(ManifestModel):
    """A rule the protocol itself breaks, so the correct values break it too."""

    rule: Text
    field: Text
    reason: Text

    @field_validator("rule")
    @classmethod
    def _can_be_accepted(cls, rule: str) -> str:
        # A quote or page is never right when its rule fails, whatever the protocol says.
        if rule != UNNAMED and (rule not in RULES or rule.startswith("source.")):
            raise ValueError(f'"{rule}" is not a rule that can have an exception')
        return rule


class Entry(ManifestModel):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
    title: Text
    authors: Text
    source_url: Annotated[str, StringConstraints(pattern=r"^https?://\S+$")]
    license: Text
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    done: bool = False
    exceptions: list[RuleException] = Field(default_factory=list)


class Manifest(ManifestModel):
    protocols: list[Entry]


class ManifestError(Exception):
    """manifest.json is missing or can't be read."""


# --- Files ---


def manifest_path(root: Path) -> Path:
    return root / "manifest.json"


def pdf_path(root: Path, protocol_id: str) -> Path:
    return root / "pdfs" / f"{protocol_id}.pdf"


def configuration_path(root: Path, protocol_id: str) -> Path:
    return root / "configurations" / f"{protocol_id}.json"


def text_path(root: Path, protocol_id: str) -> Path:
    return root / "text" / f"{protocol_id}.txt"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_manifest(root: Path) -> Manifest:
    try:
        data = manifest_path(root).read_bytes()
        manifest = Manifest.model_validate_json(data)
    except FileNotFoundError as exc:
        raise ManifestError("manifest.json is missing.") from exc
    except ValidationError as exc:
        details = "; ".join(f"{field}: {message}" for field, message in _errors(exc))
        raise ManifestError(f"manifest.json is not valid. {details}") from exc
    if keys := _repeated_keys(data):
        raise ManifestError(f"manifest.json has something written twice: {', '.join(keys)}.")
    ids = [entry.id for entry in manifest.protocols]
    repeated = sorted({protocol_id for protocol_id in ids if ids.count(protocol_id) > 1})
    if repeated:
        raise ManifestError(f"manifest.json lists an id twice: {', '.join(repeated)}.")
    return manifest


def save_manifest(root: Path, manifest: Manifest) -> None:
    text = manifest.model_dump_json(indent=2, ensure_ascii=False)
    manifest_path(root).write_text(text + "\n", encoding="utf-8")


def is_blank(root: Path, protocol_id: str) -> bool:
    """Whether labelling hasn't started: nothing is filled in yet."""
    try:
        data = configuration_path(root, protocol_id).read_bytes()
        config = Configuration.model_validate_json(data)
    except FileNotFoundError, ValidationError:
        return False
    return config == Configuration.model_validate_json(BLANK)


# --- Checks ---


def _path(location: Iterable[int | str]) -> str:
    """("steps", 0, "order") becomes "steps[0].order"."""
    path = ""
    for part in location:
        path += f"[{part}]" if isinstance(part, int) else f".{part}"
    return path.removeprefix(".") or "file"


def _errors(exc: ValidationError) -> list[tuple[str, str]]:
    return [(_path(error["loc"]), error["msg"]) for error in exc.errors()]


class _Object(list[tuple[str, Any]]):
    """A JSON object as key and value pairs, so that repeated keys survive parsing."""


def _repeated_keys(data: bytes) -> list[str]:
    """Paths written twice in one object. Parsers keep the last one and drop the rest."""
    repeated: list[str] = []

    def walk(node: Any, path: tuple[int | str, ...]) -> None:
        if isinstance(node, _Object):
            keys = [key for key, _ in node]
            repeated.extend(
                _path((*path, key)) for key in dict.fromkeys(keys) if keys.count(key) > 1
            )
            for key, value in node:
                walk(value, (*path, key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, (*path, index))

    walk(json.loads(data, object_pairs_hook=_Object), ())
    return repeated


def _problem(code: str, field: str, message: str, severity: Severity = "error") -> RuleResult:
    return RuleResult(code, field, severity, message)


def check_files(root: Path, manifest: Manifest) -> list[RuleResult]:
    """Files that belong to no protocol, such as one with a typo in its name."""
    ids = {entry.id for entry in manifest.protocols}
    return [
        _problem("file.unlisted", f"{path.parent.name}/{path.name}", "Not in manifest.json.")
        for folder, suffix in (("configurations", ".json"), ("pdfs", ".pdf"))
        for path in sorted((root / folder).glob("*"))
        if not path.name.startswith(".") and (path.suffix != suffix or path.stem not in ids)
    ]


def check_pdf(root: Path, entry: Entry) -> tuple[dict[int, str] | None, list[RuleResult]]:
    """The PDF's pages, or None if it can't be read, and what is wrong with it."""
    try:
        data = pdf_path(root, entry.id).read_bytes()
    except FileNotFoundError:
        return None, [_problem("pdf.missing", "pdf", f"pdfs/{entry.id}.pdf is missing.")]
    problems = []
    if (actual := sha256(data)) != entry.sha256:
        message = (
            "The PDF is not the one that was labelled. If you replaced it on purpose, check the "
            f"values again and set sha256 to {actual}."
        )
        problems.append(_problem("pdf.changed", "sha256", message))
    try:
        return dict(enumerate(extract_pages(data), start=1)), problems
    except PdfError as exc:
        return None, [*problems, _problem("pdf.unreadable", "pdf", str(exc))]


def _unfinished(config: Configuration) -> list[RuleResult]:
    """What GUIDE.md asks of a hand-written file beyond the rules for any configuration."""
    problems = []
    empty = "Nothing is filled in. Remove it."
    for index, reagent in enumerate(config.reagents):
        path = f"reagents[{index}]"
        if all(value is None for _, value in reagent):
            problems.append(_problem("label.empty", path, empty))
        elif reagent.name is None:
            problems.append(_problem(UNNAMED, f"{path}.name", "The reagent has no name."))
    for index, step in enumerate(config.steps):
        path = f"steps[{index}]"
        if all(value is None for _, value in step):
            problems.append(_problem("label.empty", path, empty))
            continue
        if step.action is None:
            problems.append(_problem("label.action", f"{path}.action", "The step has no action."))
        if step.order is None or step.order.value != index + 1:
            message = f"Number the steps 1, 2, 3… in order. This one is {index + 1}."
            problems.append(_problem("label.order", f"{path}.order", message))

    texts: list[tuple[str, Extracted[str] | None]] = [
        ("assay.name", config.assay.name),
        ("assay.target", config.assay.target),
        ("assay.sample_type", config.assay.sample_type),
        *((f"reagents[{i}].name", reagent.name) for i, reagent in enumerate(config.reagents)),
        *((f"steps[{i}].action", step.action) for i, step in enumerate(config.steps)),
    ]
    problems += [
        _problem("label.blank_text", path, "The value is blank. Use null if it isn't stated.")
        for path, text in texts
        if text is not None and not text.value.strip()
    ]
    return problems


def check_labels(root: Path, entry: Entry, pages: dict[int, str] | None) -> list[RuleResult]:
    """Check the hand-written values. Without pages, sources aren't checked."""
    try:
        data = configuration_path(root, entry.id).read_bytes()
    except FileNotFoundError:
        message = f"configurations/{entry.id}.json is missing."
        return [_problem("file.missing", "file", message)]
    try:
        config = Configuration.model_validate_json(data)
    except ValidationError as exc:
        return [_problem("schema", field, message) for field, message in _errors(exc)]

    if keys := _repeated_keys(data):
        message = "This is written twice. Keep one."
        return [_problem("schema", key, message) for key in keys]

    results = check_configuration(config, pages or {})
    if pages is None:
        results = [result for result in results if not result.code.startswith("source.")]
    results += _unfinished(config)

    found = {(result.code, result.field) for result in results}
    accepted = {(exception.rule, exception.field) for exception in entry.exceptions}
    unused = [
        _problem("exception.unused", field, f"The exception for {rule} isn't needed. Remove it.")
        for rule, field in sorted(accepted - found)
    ]
    return [result for result in results if (result.code, result.field) not in accepted] + unused
