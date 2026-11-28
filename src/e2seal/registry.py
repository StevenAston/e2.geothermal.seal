"""Parameter registry loader, validator, and provenance table renderer."""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from e2seal.bib import Bibliography, RegistryValidationError, format_citation, load_bibliography

ParameterKind = Literal["sourced", "derived", "assumption"]


class SourceRef(BaseModel):
    """Reference linking a registry entry to a CSL-JSON bibliography record."""

    model_config = ConfigDict(extra="forbid")

    key: str
    locator: str

    @field_validator("key", "locator")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped


class ParameterEntry(BaseModel):
    """Single validated physical, chemical, rock, reagent, or site parameter (SI units)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    value: float
    unit: str
    kind: ParameterKind
    source: SourceRef | None = None
    notes: str = ""

    @field_validator("id", "unit")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped

    @field_validator("value", mode="before")
    @classmethod
    def _reject_bool(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("must be numeric, not boolean")
        return value

    @field_validator("value")
    @classmethod
    def _reject_non_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("must be finite (not NaN or Inf)")
        return value

    @model_validator(mode="after")
    def _check_provenance_rules(self) -> ParameterEntry:
        if self.kind in ("sourced", "derived") and self.source is None:
            raise ValueError(
                f"Parameter '{self.id}' has kind='{self.kind}' and requires a 'source' entry"
            )
        if self.kind == "assumption" and not self.notes.strip():
            raise ValueError(
                f"Parameter '{self.id}' has kind='assumption' and requires non-empty 'notes'"
            )
        return self


class RegistryFile(BaseModel):
    """Schema of a single YAML registry file under data/registry/."""

    model_config = ConfigDict(extra="forbid")

    parameters: list[ParameterEntry]


class Registry:
    """Validated collection of SI parameters indexed by id."""

    def __init__(self, entries: dict[str, ParameterEntry]) -> None:
        self._entries = dict(entries)

    def __contains__(self, param_id: object) -> bool:
        return param_id in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[str]:
        return iter(self._entries)

    def get(self, param_id: str) -> ParameterEntry:
        """Return full metadata for a parameter id."""
        if param_id not in self._entries:
            raise KeyError(f"Parameter '{param_id}' not found in registry")
        return self._entries[param_id]

    def value(self, param_id: str) -> float:
        """Return the SI numeric value for a parameter id."""
        return self.get(param_id).value

    def ids(self) -> list[str]:
        """Return sorted list of registered parameter ids."""
        return sorted(self._entries)


def _format_pydantic_error(yaml_path: Path, raw_data: Any, exc: ValidationError) -> str:
    lines: list[str] = []
    params = raw_data.get("parameters") if isinstance(raw_data, dict) else None
    for err in exc.errors():
        loc = err.get("loc", ())
        param_label = ""
        if len(loc) >= 2 and loc[0] == "parameters" and isinstance(loc[1], int):
            idx = loc[1]
            if isinstance(params, list) and idx < len(params) and isinstance(params[idx], dict):
                pid = params[idx].get("id")
                if pid:
                    param_label = f" (parameter '{pid}')"
        loc_str = ".".join(str(part) for part in loc) or "<root>"
        lines.append(f"{yaml_path.name}{param_label} [{loc_str}]: {err['msg']}")
    return "\n".join(lines)


def load_and_validate(registry_dir: Path, bib_path: Path) -> tuple[Registry, Bibliography]:
    """Load and cross-validate all registry YAML files against the bibliography."""
    bib = load_bibliography(bib_path)

    if not registry_dir.is_dir():
        raise RegistryValidationError(f"Registry directory not found: {registry_dir}")

    yaml_files = sorted(
        p for p in registry_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
    )
    if not yaml_files:
        raise RegistryValidationError(f"No YAML registry files found in: {registry_dir}")

    entries: dict[str, ParameterEntry] = {}
    errors: list[str] = []

    for yaml_path in yaml_files:
        try:
            raw_data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"Invalid YAML in '{yaml_path.name}': {exc}")
            continue

        if raw_data is None:
            errors.append(f"Registry file '{yaml_path.name}' is empty")
            continue

        try:
            parsed = RegistryFile.model_validate(raw_data)
        except ValidationError as exc:
            errors.append(_format_pydantic_error(yaml_path, raw_data, exc))
            continue

        for entry in parsed.parameters:
            if entry.id in entries:
                errors.append(f"Duplicate parameter id '{entry.id}' in '{yaml_path.name}'")
                continue
            if entry.source is not None and entry.source.key not in bib:
                errors.append(
                    f"Parameter '{entry.id}' in '{yaml_path.name}' references missing "
                    f"bibliography key '{entry.source.key}'"
                )
                continue
            entries[entry.id] = entry

    if errors:
        raise RegistryValidationError("\n".join(errors))

    return Registry(entries), bib


def _escape_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_provenance_table(
    registry: Registry,
    bib: Bibliography,
    param_ids: Iterable[str] | None = None,
) -> str:
    """Render a deterministic Markdown provenance table for parameters."""
    selected_ids = sorted(set(param_ids)) if param_ids is not None else registry.ids()
    lines = [
        "| Parameter ID | Value (SI) | Unit | Kind | Source | Notes |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for param_id in selected_ids:
        entry = registry.get(param_id)
        if entry.source is not None:
            citation = format_citation(bib.get(entry.source.key))
            source_text = f"{citation}, {entry.source.locator}"
        else:
            source_text = "—"
        notes_text = _escape_md(entry.notes) if entry.notes.strip() else "—"
        lines.append(
            f"| `{entry.id}` | {entry.value:g} | {entry.unit} | {entry.kind} | "
            f"{_escape_md(source_text)} | {notes_text} |"
        )
    return "\n".join(lines)
