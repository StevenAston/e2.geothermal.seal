"""Bibliography loader and citation formatter for CSL-JSON references."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class RegistryValidationError(ValueError):
    """Raised when parameter registry or bibliography validation fails."""


class CslAuthor(BaseModel):
    """Author entry in CSL-JSON."""

    model_config = ConfigDict(extra="allow")

    family: str | None = None
    given: str | None = None
    literal: str | None = None


class CslDate(BaseModel):
    """Issued date entry in CSL-JSON."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    date_parts: list[list[int]] | None = Field(default=None, alias="date-parts")
    literal: str | None = None


class BibEntry(BaseModel):
    """Single bibliographic record following CSL-JSON conventions."""

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    id: str
    type: str
    title: str | None = None
    author: list[CslAuthor] | None = None
    issued: CslDate | None = None
    container_title: str | None = Field(default=None, alias="container-title")
    volume: str | None = None
    issue: str | None = None
    page: str | None = None
    publisher: str | None = None
    DOI: str | None = None
    URL: str | None = None

    @field_validator("id", "type")
    @classmethod
    def _must_be_non_empty(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped


class Bibliography:
    """Validated collection of CSL-JSON bibliography entries keyed by id."""

    def __init__(self, entries: dict[str, BibEntry]) -> None:
        self._entries = dict(entries)

    def __contains__(self, key: object) -> bool:
        return key in self._entries

    def __len__(self) -> int:
        return len(self._entries)

    def __iter__(self) -> Iterator[str]:
        return iter(self._entries)

    def get(self, key: str) -> BibEntry:
        """Return a bibliography entry by its CSL-JSON id."""
        if key not in self._entries:
            raise KeyError(f"Bibliography key '{key}' not found")
        return self._entries[key]

    def keys(self) -> list[str]:
        """Return sorted bibliography keys."""
        return sorted(self._entries)


def load_bibliography(path: Path) -> Bibliography:
    """Load and validate a CSL-JSON bibliography file."""
    if not path.is_file():
        raise RegistryValidationError(f"Bibliography file not found: {path}")

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RegistryValidationError(f"Invalid JSON in bibliography '{path}': {exc}") from exc

    if not isinstance(raw, list):
        raise RegistryValidationError(
            f"Bibliography '{path}' must contain a JSON array of CSL-JSON entries"
        )

    entries: dict[str, BibEntry] = {}
    errors: list[str] = []
    for idx, item in enumerate(raw):
        try:
            entry = BibEntry.model_validate(item)
        except ValidationError as exc:
            errors.append(f"Bibliography entry [{idx}] in '{path}': {exc}")
            continue
        if entry.id in entries:
            errors.append(f"Duplicate bibliography id '{entry.id}' in '{path}'")
            continue
        entries[entry.id] = entry

    if errors:
        raise RegistryValidationError("\n".join(errors))

    return Bibliography(entries)


def _author_label(author: CslAuthor) -> str:
    if author.family and author.family.strip():
        return author.family.strip()
    if author.literal and author.literal.strip():
        return author.literal.strip()
    if author.given and author.given.strip():
        return author.given.strip()
    return ""


def format_citation(entry: BibEntry) -> str:
    """Format a compact author-year citation string from a CSL-JSON entry."""
    year = ""
    if entry.issued is not None:
        if entry.issued.date_parts and entry.issued.date_parts[0]:
            year = str(entry.issued.date_parts[0][0])
        elif entry.issued.literal:
            year = entry.issued.literal.strip()

    names = [label for label in (_author_label(a) for a in (entry.author or [])) if label]
    if len(names) == 1:
        who = names[0]
    elif len(names) == 2:
        who = f"{names[0]} & {names[1]}"
    elif len(names) > 2:
        who = f"{names[0]} et al."
    elif entry.publisher and entry.publisher.strip():
        who = entry.publisher.strip()
    elif entry.title and entry.title.strip():
        who = entry.title.strip()
    else:
        who = entry.id

    return f"{who} ({year})" if year else who
