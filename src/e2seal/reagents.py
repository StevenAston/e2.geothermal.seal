"""Reagent mineralogical assemblage, surrogate, and trace-element host library."""

from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator, model_validator

from e2seal.bib import Bibliography, format_citation
from e2seal.registry import ParameterKind, RegistryValidationError, SourceRef

ReagentRole = Literal["control", "waste", "additive", "host_rock"]
TraceElementSymbol = Literal["Cr", "V", "Ni", "As", "Se"]

REQUIRED_TRACE_ELEMENTS: tuple[TraceElementSymbol, ...] = ("Cr", "V", "Ni", "As", "Se")
REQUIRED_REAGENT_IDS: tuple[str, ...] = (
    "basalt",
    "olivine",
    "bof_slag",
    "bayer_red_mud",
    "fly_ash_f",
    "fly_ash_c",
    "lime",
    "host_granitoid",
)
MASS_FRACTION_SUM_TOLERANCE: float = 0.001

_PHREEQC_SECTION_KEYWORDS: frozenset[str] = frozenset(
    {
        "CALCULATE_VALUES",
        "END",
        "EXCHANGE_MASTER_SPECIES",
        "EXCHANGE_SPECIES",
        "GAS_BINARY_PARAMETERS",
        "GAS_PHASE",
        "ISOTOPES",
        "ISOTOPE_ALPHAS",
        "ISOTOPE_RATIOS",
        "KNOBS",
        "LLNL_AQUEOUS_MODEL_PARAMETERS",
        "MEAN_GAMMAS",
        "NAMED_EXPRESSIONS",
        "PHASES",
        "PITZER",
        "PRINT",
        "RATES",
        "SELECTED_OUTPUT",
        "SIT",
        "SOLUTION_MASTER_SPECIES",
        "SOLUTION_RAW",
        "SOLUTION_SPECIES",
        "SURFACE_MASTER_SPECIES",
        "SURFACE_SPECIES",
        "TITLE",
        "USER_PRINT",
        "USER_PUNCH",
    }
)


class ReagentValidationError(RegistryValidationError):
    """Raised when a reagent YAML definition or database mapping fails validation."""


class ProvenancedValue(BaseModel):
    """Numeric value in strict SI units with explicit registry-grade provenance."""

    model_config = ConfigDict(extra="forbid")

    value: float
    unit: str
    kind: ParameterKind
    source: SourceRef | None = None
    notes: str = ""

    @field_validator("unit")
    @classmethod
    def _non_empty_unit(cls, value: str) -> str:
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
    def _check_provenance(self) -> ProvenancedValue:
        if self.kind in ("sourced", "derived") and self.source is None:
            raise ValueError(f"Value with kind='{self.kind}' requires a 'source' entry")
        if self.kind == "assumption" and not self.notes.strip():
            raise ValueError("Value with kind='assumption' requires non-empty 'notes'")
        return self


def _require_unit_and_bounds(
    pv: ProvenancedValue,
    expected_unit: str,
    *,
    field_name: str,
    allow_zero: bool = False,
    max_value: float | None = None,
) -> None:
    if pv.unit != expected_unit:
        raise ValueError(f"{field_name} must use SI unit '{expected_unit}', got '{pv.unit}'")
    if allow_zero:
        if pv.value < 0.0:
            raise ValueError(f"{field_name} must be >= 0, got {pv.value}")
    elif pv.value <= 0.0:
        raise ValueError(f"{field_name} must be > 0, got {pv.value}")
    if max_value is not None and pv.value > max_value:
        raise ValueError(f"{field_name} must be <= {max_value}, got {pv.value}")


class ReagentPhase(BaseModel):
    """Single constituent mineral or documented surrogate phase in a reagent."""

    model_config = ConfigDict(extra="forbid")

    name: str
    db_phase: str
    mass_fraction: ProvenancedValue
    molar_mass: ProvenancedValue
    molar_volume: ProvenancedValue
    is_surrogate: bool = False
    surrogate_for: str | None = None
    surrogate_rationale: str | None = None

    @field_validator("name", "db_phase")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped

    @model_validator(mode="after")
    def _check_phase_rules(self) -> ReagentPhase:
        _require_unit_and_bounds(
            self.mass_fraction, "1", field_name="mass_fraction", allow_zero=False, max_value=1.0
        )
        _require_unit_and_bounds(self.molar_mass, "kg/mol", field_name="molar_mass")
        _require_unit_and_bounds(self.molar_volume, "m^3/mol", field_name="molar_volume")
        if self.is_surrogate:
            if not self.surrogate_for or not self.surrogate_for.strip():
                raise ValueError(
                    f"Surrogate phase '{self.name}' requires a non-empty 'surrogate_for' field"
                )
            if not self.surrogate_rationale or not self.surrogate_rationale.strip():
                raise ValueError(
                    f"Surrogate phase '{self.name}' requires a non-empty "
                    "'surrogate_rationale' field"
                )
        return self


class TraceElementHost(BaseModel):
    """Trace-element mass content in a reagent assigned to a congruent host phase."""

    model_config = ConfigDict(extra="forbid")

    element: TraceElementSymbol
    host_phase: str
    content: ProvenancedValue

    @field_validator("host_phase")
    @classmethod
    def _non_empty_host(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped

    @model_validator(mode="after")
    def _check_trace_rules(self) -> TraceElementHost:
        _require_unit_and_bounds(
            self.content, "kg/kg", field_name="content", allow_zero=True, max_value=1.0
        )
        return self


class ReagentSpec(BaseModel):
    """Validated mineralogical and trace-element specification for one reagent."""

    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    role: ReagentRole
    density: ProvenancedValue
    phases: list[ReagentPhase]
    trace_elements: list[TraceElementHost]
    notes: str = ""

    @field_validator("id", "name")
    @classmethod
    def _non_empty_id(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped

    @model_validator(mode="after")
    def _check_reagent_rules(self) -> ReagentSpec:
        _require_unit_and_bounds(self.density, "kg/m^3", field_name="density")
        if not self.phases:
            raise ValueError(f"Reagent '{self.id}' must define at least one phase")

        seen_phases: set[str] = set()
        for phase in self.phases:
            if phase.name in seen_phases:
                raise ValueError(f"Duplicate phase name '{phase.name}' in reagent '{self.id}'")
            seen_phases.add(phase.name)

        mass_sum = sum(phase.mass_fraction.value for phase in self.phases)
        if abs(mass_sum - 1.0) > MASS_FRACTION_SUM_TOLERANCE:
            raise ValueError(
                f"Reagent '{self.id}' mass fractions sum to {mass_sum:.6f}, "
                f"expected 1.0 ± {MASS_FRACTION_SUM_TOLERANCE}"
            )

        seen_elements: list[TraceElementSymbol] = []
        for entry in self.trace_elements:
            if entry.element in seen_elements:
                raise ValueError(
                    f"Duplicate trace element '{entry.element}' in reagent '{self.id}'"
                )
            if entry.host_phase not in seen_phases:
                raise ValueError(
                    f"Trace element '{entry.element}' in reagent '{self.id}' references "
                    f"unknown host_phase '{entry.host_phase}'"
                )
            seen_elements.append(entry.element)

        missing_elements = [el for el in REQUIRED_TRACE_ELEMENTS if el not in seen_elements]
        if missing_elements:
            raise ValueError(
                f"Reagent '{self.id}' is missing trace elements: {', '.join(missing_elements)}"
            )

        return self


def _extract_phase_names(text: str) -> set[str]:
    names: set[str] = set()
    in_phases = False
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        first_token = stripped.split(maxsplit=1)[0].split("#", 1)[0].upper()
        if not raw_line.startswith((" ", "\t")) and first_token in _PHREEQC_SECTION_KEYWORDS:
            in_phases = first_token == "PHASES"
            continue
        if in_phases and not raw_line.startswith((" ", "\t")) and "=" not in stripped:
            names.add(stripped.split()[0])
    return names


def load_database_phase_names(
    database_path: Path,
    overlay_path: Path | None = None,
) -> set[str]:
    """Return every phase name declared in a PHREEQC database and optional overlay."""
    if not database_path.is_file():
        raise ReagentValidationError(f"Thermodynamic database file not found: {database_path}")
    names = _extract_phase_names(database_path.read_text(encoding="latin-1", errors="replace"))
    if overlay_path is not None:
        if not overlay_path.is_file():
            raise ReagentValidationError(f"Database overlay file not found: {overlay_path}")
        names |= _extract_phase_names(overlay_path.read_text(encoding="latin-1", errors="replace"))
    return names


class ReagentLibrary:
    """Validated collection of reagents indexed by id."""

    def __init__(self, reagents: dict[str, ReagentSpec]) -> None:
        self._reagents = dict(reagents)

    def __contains__(self, reagent_id: object) -> bool:
        return reagent_id in self._reagents

    def __len__(self) -> int:
        return len(self._reagents)

    def __iter__(self) -> Iterator[str]:
        return iter(self._reagents)

    def get(self, reagent_id: str) -> ReagentSpec:
        """Return validated reagent specification by id."""
        if reagent_id not in self._reagents:
            raise KeyError(f"Reagent '{reagent_id}' not found in library")
        return self._reagents[reagent_id]

    def ids(self) -> list[str]:
        """Return sorted list of reagent ids."""
        return sorted(self._reagents)


def _iter_provenanced_values(reagent: ReagentSpec) -> Iterator[tuple[str, ProvenancedValue]]:
    yield f"{reagent.id}.density", reagent.density
    for phase in reagent.phases:
        yield f"{reagent.id}.phases.{phase.name}.mass_fraction", phase.mass_fraction
        yield f"{reagent.id}.phases.{phase.name}.molar_mass", phase.molar_mass
        yield f"{reagent.id}.phases.{phase.name}.molar_volume", phase.molar_volume
    for trace in reagent.trace_elements:
        yield f"{reagent.id}.trace_elements.{trace.element}.content", trace.content


def _format_reagent_pydantic_error(yaml_path: Path, exc: ValidationError) -> str:
    lines: list[str] = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", ())) or "<root>"
        lines.append(f"{yaml_path.name} [{loc}]: {err['msg']}")
    return "\n".join(lines)


def load_and_validate_reagents(
    reagents_dir: Path,
    bib: Bibliography,
    database_path: Path,
    overlay_path: Path | None = None,
    *,
    require_all_spec_reagents: bool = False,
) -> ReagentLibrary:
    """Load and validate all reagent YAML specs against bibliography and database phases."""
    if not reagents_dir.is_dir():
        raise ReagentValidationError(f"Reagents directory not found: {reagents_dir}")

    yaml_files = sorted(
        p for p in reagents_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
    )
    if not yaml_files:
        raise ReagentValidationError(f"No YAML reagent files found in: {reagents_dir}")

    db_phases = load_database_phase_names(database_path, overlay_path)
    reagents: dict[str, ReagentSpec] = {}
    errors: list[str] = []

    for yaml_path in yaml_files:
        try:
            raw_data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            errors.append(f"Invalid YAML in '{yaml_path.name}': {exc}")
            continue

        if raw_data is None:
            errors.append(f"Reagent file '{yaml_path.name}' is empty")
            continue

        try:
            spec = ReagentSpec.model_validate(raw_data)
        except ValidationError as exc:
            errors.append(_format_reagent_pydantic_error(yaml_path, exc))
            continue

        if spec.id != yaml_path.stem:
            errors.append(
                f"Reagent id '{spec.id}' in '{yaml_path.name}' must match filename stem "
                f"'{yaml_path.stem}'"
            )
            continue

        if spec.id in reagents:
            errors.append(f"Duplicate reagent id '{spec.id}' in '{yaml_path.name}'")
            continue

        for phase in spec.phases:
            if phase.db_phase not in db_phases:
                errors.append(
                    f"Reagent '{spec.id}' phase '{phase.name}' maps to db_phase "
                    f"'{phase.db_phase}', which is absent from '{database_path.name}'"
                )

        for field_id, pval in _iter_provenanced_values(spec):
            if pval.source is not None and pval.source.key not in bib:
                errors.append(
                    f"Reagent field '{field_id}' references missing bibliography key "
                    f"'{pval.source.key}'"
                )

        reagents[spec.id] = spec

    if require_all_spec_reagents:
        missing = [rid for rid in REQUIRED_REAGENT_IDS if rid not in reagents]
        if missing:
            errors.append(f"Missing required SPEC §6.4 reagents: {', '.join(missing)}")

    if errors:
        raise ReagentValidationError("\n".join(errors))

    return ReagentLibrary(reagents)


def aggregate_db_phase_moles(
    reagent: ReagentSpec, reagent_mass_kg: float = 1.0
) -> dict[str, float]:
    """Compute moles of each unique PHREEQC database phase for a given reagent mass (kg)."""
    if reagent_mass_kg < 0.0 or not math.isfinite(reagent_mass_kg):
        raise ValueError(f"reagent_mass_kg must be finite and >= 0, got {reagent_mass_kg}")
    totals: dict[str, float] = {}
    for phase in reagent.phases:
        moles = reagent_mass_kg * phase.mass_fraction.value / phase.molar_mass.value
        totals[phase.db_phase] = totals.get(phase.db_phase, 0.0) + moles
    return totals


def _escape_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_reagent_provenance_table(
    library: ReagentLibrary,
    bib: Bibliography,
    reagent_ids: list[str] | None = None,
) -> str:
    """Render a deterministic Markdown provenance table across selected reagents."""
    selected = sorted(set(reagent_ids)) if reagent_ids is not None else library.ids()
    lines = [
        "| Field ID | Value (SI) | Unit | Kind | Source | Notes |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for rid in selected:
        reagent = library.get(rid)
        for field_id, pval in _iter_provenanced_values(reagent):
            if pval.source is not None:
                citation = format_citation(bib.get(pval.source.key))
                source_text = f"{citation}, {pval.source.locator}"
            else:
                source_text = "—"
            notes_text = _escape_md(pval.notes) if pval.notes.strip() else "—"
            lines.append(
                f"| `{field_id}` | {pval.value:g} | {pval.unit} | {pval.kind} | "
                f"{_escape_md(source_text)} | {notes_text} |"
            )
    return "\n".join(lines)
