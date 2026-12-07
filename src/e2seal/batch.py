"""Stage 0 batch experiment builders (E0.1-E0.5), deterministic run keys, and runners."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from string import Template
from typing import Any, Literal

import numpy as np
import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from e2seal.bib import RegistryValidationError
from e2seal.engine import (
    ENGINE_SCHEMA_VERSION,
    EngineResult,
    EngineVersions,
    PhreeqcExecutionError,
    PhreeqcJob,
    co2_h2o_gas_pressures_atm,
    pressure_pa_to_phreeqc_atm,
    resolve_thermo_database,
    run_phreeqc_parallel,
    sha256_file,
    temp_k_to_phreeqc_c,
    volume_m3_to_phreeqc_l,
)
from e2seal.kinetics import SECONDARY_REACTANTS, KineticControls, build_kinetics
from e2seal.reagents import ReagentLibrary, ReagentSpec, aggregate_db_phase_moles
from e2seal.registry import Registry

BATCH_SCHEMA_VERSION = "2"
# Numerical control: CVODE sub-intervals per decade of elapsed time (T0.10a). Reported rows
# stay at ``output_times_s``; the extra nodes let the clamp guard see each sub-interval.
DEFAULT_INTEGRATION_STEPS_PER_DECADE = 10
# Wall-clock limit per batch run (outside the run key). Backward-Euler kinetic runs took
# 4-26 min under sweep load; the stiffest case took 3.5 h (docs/validation/t010a.md).
DEFAULT_BATCH_TIMEOUT_S = 3600.0
DEFAULT_DB_NAME = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
DEFAULT_OVERLAY_NAME = "thermoddem_hp_co2_overlay.dat"
# T0.10c trace-metal sink: Dzombak & Morel HFO surface definitions, inlined into the input
# (so the run key covers them) only when ``trace_sorption`` is on.
TRACE_SORPTION_OVERLAY_NAME = "hfo_dzombak_morel_overlay.dat"
# Sites sit only on newly precipitated secondary iron oxide. In every Stage 0 waste run that
# phase is the equilibrium secondary Hematite; Goethite never forms (docs/validation/t010c.md).
SORPTION_HOST_PHASE = "Hematite"
SORPTION_HOST_FE_PER_FORMULA = 2  # Fe2O3 stoichiometry
# Fe2O3 from IUPAC standard atomic weights (AGENTS.md Rule 1 exempted constants).
HEMATITE_MOLAR_MASS_KG_PER_MOL = 2 * 0.055845 + 3 * 0.015999
SorptionSiteBasis = Literal["hfo", "hematite"]
# T0.10g trace-metal solubility phases, allowed as equilibrium secondaries only when
# ``trace_phases`` is on. The Cr(III) phases are Thermoddem's; the V oxides come from the
# overlay below (llnl.dat, rewritten onto VO+2).
TRACE_SOLUBILITY_PHASES: tuple[str, ...] = (
    "Cr(OH)3(s)",
    "Eskolaite",
    "Shcherbinaite",
    "Karelianite",
    "V2O4",
)
TRACE_PHASES_OVERLAY_NAME = "vanadium_llnl_overlay.dat"
# Scenario fields added after T0.10c are left out of the run key at these defaults, so runs
# made before the fields existed keep their keys (T0.10g).
KEY_NEUTRAL_DEFAULTS: dict[str, Any] = {
    "trace_phases": False,
    "primary_rate_multiplier": 1.0,
    "nucleating_tolerance_mol": None,
    "carbonate_seed_mol_per_kgw": None,
}

ExperimentId = Literal["E0.1", "E0.2", "E0.3", "E0.4", "E0.5"]
RedoxMode = Literal["anoxic", "oxic"]
PrecipitationModel = Literal["kinetic", "equilibrium"]

# Numerical output schedule (s): log-spaced from 1 s to 10 Julian years (including 2 yr gate mark).
DEFAULT_STAGE0_OUTPUT_TIMES_S: tuple[float, ...] = (
    1.0,
    10.0,
    100.0,
    1000.0,
    10_000.0,
    86_400.0,
    864_000.0,
    8_640_000.0,
    31_557_600.0,
    63_115_200.0,
    157_788_000.0,
    315_576_000.0,
)

# IUPAC standard atomic weights (kg/mol) for trace elements (AGENTS.md Rule 1 exempted constants).
TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL: dict[str, float] = {
    "Cr": 0.0519961,
    "V": 0.0509415,
    "Ni": 0.0586934,
    "As": 0.0749216,
    "Se": 0.078971,
}

# Representative oxidized/neutral oxide stoichiometries released congruently with host dissolution.
_TRACE_OXIDE_FORMULA: dict[str, str] = {
    "Cr": "CrO1.5",
    "V": "VO2.5",
    "Ni": "NiO",
    "As": "AsO2.5",
    "Se": "SeO2",
}

KINETIC_SECONDARY_PHASES: tuple[str, ...] = (
    "Calcite",
    "Magnesite(Natur)",
    "Quartz(alpha)",
    "Chalcedony",
)

EQUILIBRIUM_ONLY_SECONDARY_PHASES: tuple[str, ...] = (
    "Siderite",
    "Amorphous_silica",
    "Kaolinite",
    "Beidellite(Ca)",
    "Beidellite(Na)",
    "Beidellite(Mg)",
    "Saponite(Ca)",
    "Saponite(Na)",
    "Saponite(Mg)",
    "Nontronite(Ca)",
    "Montmorillonite(HcCa)",
    "Smectite(MX80)",
    "Tobermorite(11A)",
    "Tobermorite(14A)",
    "Xonotlite",
    "Hematite",
    "Goethite",
)

_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


class BatchScenarioError(ValueError):
    """Raised when a Stage 0 scenario file is invalid or references missing assets."""


class KineticClampError(PhreeqcExecutionError):
    """A material new-phase inventory emptied while supersaturated (T0.10a)."""


# Numerical tolerances for the T0.10a clamp guard. A visible clamp losing less than this
# fraction of the initial solid volume is logged rather than fatal (Gate 0 tests a 10% gain).
CLAMP_VOLUME_TOLERANCE = 1.0e-3
# Screening threshold: an inventory of exactly zero above this SI is flagged as a possible
# hidden clamp (the endpoint SI alone does not prove supersaturation lasted the interval).
CLAMP_HIDDEN_SI = 1.0


def check_secondary_clamps(
    table: pd.DataFrame, molar_volumes_m3_per_mol: dict[str, float], initial_volume_m3: float
) -> list[str]:
    """Flag new-phase inventories that PHREEQC's CVODE clamp has emptied (T0.10a).

    Only the clamp of an over-depleted reactant (kinetics.cpp, ``M < 0``) sets an inventory to
    exactly zero, and these rate laws only precipitate at SI > 0. A *visible* clamp falls from
    > 0 to exactly 0 at SI > 0; a genuine exhaustion followed by resupersaturation in the same
    interval looks the same, so only a material loss raises ``KineticClampError``. A possible
    *hidden* clamp leaves exactly 0 at SI > ``CLAMP_HIDDEN_SI``, as when a phase nucleates and
    is emptied within one interval; it is logged for verification, since its size is unknown.
    """
    notes: list[str] = []
    times = pd.to_numeric(table["time"]).to_numpy(dtype=float)
    for name, phase in SECONDARY_REACTANTS.items():
        k_col, si_col = f"k_{name}", f"si_{phase}"
        if k_col not in table.columns or si_col not in table.columns:
            continue
        # New phases start empty, so prepend the zero inventory at t = 0.
        moles = np.concatenate(([0.0], pd.to_numeric(table[k_col]).to_numpy(dtype=float)))
        si = pd.to_numeric(table[si_col]).to_numpy(dtype=float)
        for row in np.flatnonzero((moles[1:] == 0.0) & (si > 0.0)):
            where = f"{name} = 0 at t = {times[row]:.6g} s with SI({phase}) = {si[row]:+.3g}"
            if moles[row] > 0.0:
                lost = moles[row] * molar_volumes_m3_per_mol[name] / initial_volume_m3
                note = (
                    f"Suspected CVODE clamp: {where} after {moles[row]:.6g} mol, {lost:.3g} "
                    "of the initial solid volume (docs/validation/t010a.md)"
                )
                if lost >= CLAMP_VOLUME_TOLERANCE:
                    raise KineticClampError(note)
                notes.append(note)
            elif si[row] > CLAMP_HIDDEN_SI:
                notes.append(f"Possible hidden CVODE clamp: {where} (docs/validation/t010a.md)")
    return notes


class Stage0Scenario(BaseModel):
    """Validated Stage 0 batch experiment configuration (SI units and solver controls)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1"] = "1"
    id: str
    name: str
    experiment: ExperimentId
    description: str = ""
    reagent_id: str | None = None
    temperature_k: float | str | None = None
    temp_a_k: float | str | None = None
    temp_b_k: float | str | None = None
    pressure_pa: float | str = "pore_pressure_base"
    solid_water_ratio: float = 1.0
    particle_diameter_m: float = 5.0e-5
    redox: RedoxMode = "anoxic"
    precipitation_model: PrecipitationModel = "kinetic"
    suppress_dolomite: bool = True
    output_times_s: tuple[float, ...] = DEFAULT_STAGE0_OUTPUT_TIMES_S
    tolerance_mol: float = 1.0e-8
    # T0.10g: CVODE -tol on secondary calcite and magnesite only (kinetics.NUCLEATING_SECONDARIES).
    nucleating_tolerance_mol: float | None = None
    # T0.10h: growth area of this many moles of new calcite and magnesite per kg water, so the
    # CVODE clamp cannot hold them at zero; a number or a registry ID (kin.carbonate_growth_seed).
    carbonate_seed_mol_per_kgw: float | str | None = None
    cvode_steps: int = 500
    bad_step_max: int = 5000
    integration_steps_per_decade: int = Field(default=DEFAULT_INTEGRATION_STEPS_PER_DECADE, ge=0)
    # Maximum CVODE BDF order; None selects 1 (backward Euler) when new phases are kinetic
    # (T0.10a, docs/validation/t010a.md) and PHREEQC's default 5 otherwise.
    cvode_order: int | None = Field(default=None, ge=1, le=5)
    database: str = DEFAULT_DB_NAME
    overlay: str | None = DEFAULT_OVERLAY_NAME
    # T0.10c: HFO surface complexation on secondary iron oxide (E0.2/E0.5 only).
    trace_sorption: bool = False
    # "hfo": Dzombak & Morel sites per mole of Fe (upper bound). "hematite": the same sites
    # per square metre, on hematite's own specific surface area (T0.10c sensitivity).
    sorption_site_basis: SorptionSiteBasis = "hfo"
    # T0.10g: allow Cr(III) and V oxide solubility phases (E0.2/E0.5 only).
    trace_phases: bool = False
    # T0.10g rate-calibration sensitivity: scales every primary phase's reactive area, and so
    # its dissolution rate, without touching secondary seed areas.
    primary_rate_multiplier: float = 1.0
    registry_overrides: dict[str, float] = Field(default_factory=dict)

    @field_validator("id", "name", "database")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped

    @field_validator(
        "solid_water_ratio", "particle_diameter_m", "tolerance_mol", "primary_rate_multiplier"
    )
    @classmethod
    def _positive_finite(cls, value: float) -> float:
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"must be finite and > 0, got {value}")
        return value

    @field_validator("nucleating_tolerance_mol")
    @classmethod
    def _positive_finite_or_none(cls, value: float | None) -> float | None:
        if value is not None and (not math.isfinite(value) or value <= 0.0):
            raise ValueError(f"must be finite and > 0, got {value}")
        return value

    @field_validator("cvode_steps")
    @classmethod
    def _valid_cvode_steps(cls, value: int) -> int:
        if value < 100:
            raise ValueError(f"cvode_steps must be >= 100, got {value}")
        return value

    @field_validator("bad_step_max")
    @classmethod
    def _valid_bad_step_max(cls, value: int) -> int:
        if value < 500:
            raise ValueError(f"bad_step_max must be >= 500, got {value}")
        return value

    @field_validator("output_times_s")
    @classmethod
    def _increasing_times(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        KineticControls(output_times_s=value)
        return value

    @field_validator("registry_overrides")
    @classmethod
    def _finite_overrides(cls, value: dict[str, float]) -> dict[str, float]:
        for key, val in value.items():
            if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(val):
                raise ValueError(f"registry_overrides['{key}'] must be finite numeric, got {val!r}")
        return value

    @model_validator(mode="after")
    def _check_experiment_fields(self) -> Stage0Scenario:
        if self.experiment == "E0.4":
            if self.reagent_id is None:
                self.reagent_id = "host_granitoid"
            elif self.reagent_id != "host_granitoid":
                raise ValueError("E0.4 cooling-step scenarios must use reagent_id='host_granitoid'")
        elif not self.reagent_id or not self.reagent_id.strip():
            raise ValueError(f"Experiment '{self.experiment}' requires a non-empty 'reagent_id'")

        if self.trace_sorption and self.experiment not in ("E0.2", "E0.5"):
            raise ValueError("trace_sorption applies only to E0.2/E0.5 kinetic batch runs")
        if self.sorption_site_basis != "hfo" and not self.trace_sorption:
            raise ValueError("sorption_site_basis needs trace_sorption")
        if self.trace_phases and self.experiment not in ("E0.2", "E0.5"):
            raise ValueError("trace_phases applies only to E0.2/E0.5 kinetic batch runs")
        if self.trace_phases and self.trace_sorption:
            # Both blocks define USER_PUNCH 1; T0.10g pairs trace phases against no sorption.
            raise ValueError("trace_phases and trace_sorption cannot be combined")
        if self.nucleating_tolerance_mol is not None and (
            self.experiment not in ("E0.2", "E0.5") or self.precipitation_model != "kinetic"
        ):
            raise ValueError(
                "nucleating_tolerance_mol applies only to E0.2/E0.5 kinetic-precipitation runs"
            )
        if self.carbonate_seed_mol_per_kgw is not None and (
            self.experiment not in ("E0.2", "E0.5") or self.precipitation_model != "kinetic"
        ):
            raise ValueError(
                "carbonate_seed_mol_per_kgw applies only to E0.2/E0.5 kinetic-precipitation runs"
            )
        if self.primary_rate_multiplier != 1.0 and self.experiment not in ("E0.2", "E0.5"):
            raise ValueError("primary_rate_multiplier applies only to E0.2/E0.5 kinetic runs")

        if self.experiment in ("E0.1", "E0.2", "E0.5"):
            if self.temperature_k is None:
                raise ValueError(f"Experiment '{self.experiment}' requires 'temperature_k'")
        else:
            if self.temp_a_k is None or self.temp_b_k is None:
                raise ValueError(
                    f"Experiment '{self.experiment}' requires both 'temp_a_k' and 'temp_b_k'"
                )
        return self


class RunManifest(BaseModel):
    """Serializable provenance manifest written to ``manifest.json`` per SPEC §5.5."""

    model_config = ConfigDict(extra="forbid")

    run_key: str
    batch_schema_version: str = BATCH_SCHEMA_VERSION
    scenario: dict[str, Any]
    resolved_inputs: dict[str, Any]
    used_parameter_ids: list[str]
    used_parameters: dict[str, dict[str, Any]]
    reagent_id: str
    used_reagent_ids: list[str]
    initial_solid_volume_m3_per_kgw: float
    initial_reagent_mass_kg_per_kgw: float
    initial_primary_moles: dict[str, float]
    git_commit: str
    git_dirty: bool
    engine_versions: EngineVersions
    max_ionic_strength: float
    high_ionic_strength_warning: bool
    warnings: str
    output_files: list[str]


@dataclass(frozen=True)
class PreparedBatchRun:
    """Rendered PHREEQC script plus resolved payload and deterministic run key."""

    scenario: Stage0Scenario
    reagent: ReagentSpec
    input_text: str
    run_key: str
    resolved_inputs: dict[str, Any]
    used_parameter_ids: tuple[str, ...]
    used_parameters: dict[str, dict[str, Any]]
    used_reagents: dict[str, dict[str, Any]]
    initial_solid_volume_m3_per_kgw: float
    initial_primary_moles: dict[str, float]
    database_path: Path
    overlay_path: Path | None
    database_sha256: str
    overlay_sha256: str | None
    # KINETICS steps reported as output rows (E0.2/E0.5); the others are integration nodes.
    output_steps: tuple[int, ...] | None = None


@dataclass(frozen=True)
class BatchRunResult:
    """Result of executing (or loading from cache) a Stage 0 batch experiment."""

    run_dir: Path
    manifest: RunManifest
    selected_output: pd.DataFrame
    trace_metals: pd.DataFrame | None
    from_cache: bool


def _load_template(name: str) -> Template:
    path = _TEMPLATES_DIR / name
    if not path.is_file():
        raise FileNotFoundError(f"PHREEQC batch template not found: {path}")
    return Template(path.read_text(encoding="utf-8"))


def _effective_registry(registry: Registry, overrides: dict[str, float]) -> Registry:
    if not overrides:
        return registry
    entries = {pid: registry.get(pid) for pid in registry.ids()}
    for pid, val in overrides.items():
        if pid not in entries:
            raise RegistryValidationError(
                f"Scenario registry_overrides references unknown parameter '{pid}'"
            )
        entries[pid] = entries[pid].model_copy(update={"value": float(val)})
    return Registry(entries)


def _resolve_scalar_or_ref(
    raw: float | str,
    expected_unit: str,
    registry: Registry,
    used_ids: set[str],
    field_name: str,
) -> float:
    if isinstance(raw, str):
        if raw not in registry:
            raise BatchScenarioError(
                f"Scenario field '{field_name}' references unknown registry parameter '{raw}'"
            )
        entry = registry.get(raw)
        if entry.unit != expected_unit:
            raise BatchScenarioError(
                f"Registry parameter '{raw}' for '{field_name}' must use '{expected_unit}', "
                f"got '{entry.unit}'"
            )
        used_ids.add(raw)
        return float(entry.value)
    if isinstance(raw, bool) or not math.isfinite(float(raw)):
        raise BatchScenarioError(f"Scenario field '{field_name}' must be finite numeric, got {raw}")
    return float(raw)


def _registry_param(
    registry: Registry,
    param_id: str,
    expected_unit: str,
    used_ids: set[str],
) -> float:
    if param_id not in registry:
        raise RegistryValidationError(f"Missing required registry parameter '{param_id}'")
    entry = registry.get(param_id)
    if entry.unit != expected_unit:
        raise RegistryValidationError(
            f"Parameter '{param_id}' must use SI unit '{expected_unit}', got '{entry.unit}'"
        )
    used_ids.add(param_id)
    return float(entry.value)


def _format_equilibrium_phases(
    phase_names: Sequence[str], initial_moles: dict[str, float] | None = None
) -> str:
    lines: list[str] = []
    for name in phase_names:
        moles = 0.0 if initial_moles is None else initial_moles.get(name, 0.0)
        lines.append(f"    {name} 0.0 {moles:.8g}")
    return "\n".join(lines)


def _secondary_phase_list(
    *, include_kinetic_secondaries: bool, suppress_dolomite: bool
) -> tuple[str, ...]:
    phases: list[str] = []
    if include_kinetic_secondaries:
        phases.extend(KINETIC_SECONDARY_PHASES)
    phases.extend(EQUILIBRIUM_ONLY_SECONDARY_PHASES)
    if not suppress_dolomite:
        phases.append("Dolomite")
    return tuple(phases)


_NO_DEFAULT = object()


def _render_trace_phases_block(thermo_dir: Path | None) -> tuple[str, str]:
    """Render the T0.10g V-oxide overlay plus saturation indices of every trace phase."""
    overlay_path = resolve_thermo_database(TRACE_PHASES_OVERLAY_NAME, thermo_dir=thermo_dir)
    headings = " ".join(f"si_{name}" for name in TRACE_SOLUBILITY_PHASES)
    punch = ", ".join(f'SI("{name}")' for name in TRACE_SOLUBILITY_PHASES)
    text = "\n".join(
        (
            overlay_path.read_text(encoding="utf-8").rstrip(),
            "USER_PUNCH 1",
            f"    -headings {headings}",
            f"    10 PUNCH {punch}",
        )
    )
    return text, sha256_file(overlay_path)


def _render_surface_block(
    registry: Registry, used_ids: set[str], thermo_dir: Path | None, basis: SorptionSiteBasis
) -> tuple[str, str]:
    """Render the T0.10c HFO overlay plus a SURFACE tied to secondary iron oxide."""
    overlay_path = resolve_thermo_database(TRACE_SORPTION_OVERLAY_NAME, thermo_dir=thermo_dir)
    weak = _registry_param(registry, "trace.hfo.weak_site_density", "mol/mol", used_ids)
    strong = _registry_param(registry, "trace.hfo.strong_site_density", "mol/mol", used_ids)
    area = _registry_param(registry, "trace.hfo.specific_surface_area", "m^2/kg", used_ids)
    molar_mass = _registry_param(registry, "trace.hfo.molar_mass_per_fe", "kg/mol", used_ids)
    hfo_area_per_mol_fe = area * molar_mass
    if basis == "hfo":
        host_area = SORPTION_HOST_FE_PER_FORMULA * hfo_area_per_mol_fe
    else:
        hematite_area = _registry_param(
            registry, "trace.hematite.specific_surface_area", "m^2/kg", used_ids
        )
        host_area = hematite_area * HEMATITE_MOLAR_MASS_KG_PER_MOL
    # Sites per mole of host = Dzombak & Morel sites per m^2 x host area per mole.
    per_area = host_area / hfo_area_per_mol_fe
    text = _load_template("trace_sorption.pqi").substitute(
        overlay=overlay_path.read_text(encoding="utf-8").rstrip(),
        host_phase=SORPTION_HOST_PHASE,
        weak_sites_per_mol=f"{weak * per_area:.6g}",
        strong_sites_per_mol=f"{strong * per_area:.6g}",
        area_m2_per_mol=f"{host_area:.6g}",
    )
    return text, sha256_file(overlay_path)


def _host_phases_block(reagents: ReagentLibrary, host_ratio_kg_per_kg: float) -> str:
    host = reagents.get("host_granitoid")
    moles = aggregate_db_phase_moles(host, host_ratio_kg_per_kg)
    # Seed 0 allows secondary Hematite precipitation if oversaturated without a bare constant.
    moles.setdefault("Hematite", 0.0)
    return _format_equilibrium_phases(list(moles), moles)


def _render_fluid_block(
    *,
    redox: RedoxMode,
    temp_k: float,
    pressure_pa: float,
    registry: Registry,
    reagents: ReagentLibrary,
    used_ids: set[str],
) -> str:
    nacl = _registry_param(registry, "fluid.nacl_molality", "mol/kg", used_ids)
    temp_c = temp_k_to_phreeqc_c(temp_k)
    pressure_atm = pressure_pa_to_phreeqc_atm(pressure_pa)
    if redox == "oxic":
        o2_mol = _registry_param(registry, "fluid.oxic_dissolved_o2_molality", "mol/kg", used_ids)
        tpl = _load_template("fluid_oxic.pqi")
        # PHREEQC SOLUTION O(0) takes moles of zero-valent O atoms (2 per O2 molecule).
        return tpl.substitute(
            temp_c=f"{temp_c:.4f}",
            pressure_atm=f"{pressure_atm:.6f}",
            nacl_molality=f"{nacl:.8g}",
            o_zero_molality=f"{2.0 * o2_mol:.8g}",
        )
    host_ratio = _registry_param(
        registry, "fluid.host_equilibration_solid_water_ratio", "kg/kg", used_ids
    )
    tpl = _load_template("fluid_anoxic.pqi")
    return tpl.substitute(
        temp_c=f"{temp_c:.4f}",
        pressure_atm=f"{pressure_atm:.6f}",
        nacl_molality=f"{nacl:.8g}",
        host_phases_block=_host_phases_block(reagents, host_ratio),
    )


def _reaction_formula_block(reagent: ReagentSpec, reagent_mass_kg: float) -> str:
    totals = aggregate_db_phase_moles(reagent, reagent_mass_kg)
    for trace in reagent.trace_elements:
        if trace.content.value > 0.0:
            oxide = _TRACE_OXIDE_FORMULA[trace.element]
            mol = (
                reagent_mass_kg
                * trace.content.value
                / TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL[trace.element]
            )
            totals[oxide] = totals.get(oxide, 0.0) + mol
    return "\n".join(f"    {formula} {amount:.8g}" for formula, amount in totals.items())


def _augment_kinetics_with_traces_and_cvode(
    reagent: ReagentSpec,
    reagent_mass_kg: float,
    kinetics_text: str,
    *,
    cvode_steps: int,
    bad_step_max: int,
    cvode_order: int,
) -> str:
    updated = kinetics_text
    for phase in reagent.phases:
        reactant_name = f"primary_{reagent.id}_{phase.name}"
        host_moles = reagent_mass_kg * phase.mass_fraction.value / phase.molar_mass.value
        extras: list[str] = []
        for trace in reagent.trace_elements:
            if trace.host_phase == phase.name and trace.content.value > 0.0:
                el_moles = (
                    reagent_mass_kg
                    * trace.content.value
                    / TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL[trace.element]
                )
                ratio = el_moles / host_moles
                extras.append(f"{_TRACE_OXIDE_FORMULA[trace.element]} {ratio:.8e}")
        if extras:
            full_formula = f"{phase.db_phase} 1 " + " ".join(extras)
            pattern = (
                rf"(^\s*{re.escape(reactant_name)}\r?\n\s*-formula\s+)"
                rf"{re.escape(phase.db_phase)}\s+1\b"
            )
            updated, n_subs = re.subn(
                pattern,
                rf"\g<1>{full_formula}",
                updated,
                count=1,
                flags=re.MULTILINE,
            )
            if n_subs != 1:
                raise RuntimeError(
                    f"Failed to inject congruent trace formula into kinetic reactant "
                    f"'{reactant_name}'"
                )

    return updated.replace(
        "-cvode true",
        f"-cvode true\n    -cvode_steps {cvode_steps}\n    -bad_step_max {bad_step_max}"
        f"\n    -cvode_order {cvode_order}",
        1,
    )


def _initial_solid_volume(reagent: ReagentSpec, reagent_mass_kg: float) -> float:
    return sum(
        (reagent_mass_kg * phase.mass_fraction.value / phase.molar_mass.value)
        * phase.molar_volume.value
        for phase in reagent.phases
    )


def compute_run_key(
    *,
    scenario: Stage0Scenario,
    resolved_inputs: dict[str, Any],
    used_parameters: dict[str, dict[str, Any]],
    reagent: ReagentSpec,
    used_reagents: dict[str, dict[str, Any]] | None = None,
    input_text: str,
    database_sha256: str,
    overlay_sha256: str | None,
) -> str:
    """Compute SHA-256 run key per SPEC §5.5 over resolved inputs, script, and DB hashes."""
    reagents_payload = (
        used_reagents
        if used_reagents is not None
        else {reagent.id: reagent.model_dump(mode="json")}
    )
    payload = {
        "batch_schema_version": BATCH_SCHEMA_VERSION,
        "engine_schema_version": ENGINE_SCHEMA_VERSION,
        "scenario": {
            key: value
            for key, value in scenario.model_dump(mode="json").items()
            if KEY_NEUTRAL_DEFAULTS.get(key, _NO_DEFAULT) != value
        },
        "resolved_inputs": resolved_inputs,
        "used_parameters": used_parameters,
        "used_reagents": reagents_payload,
        "database_sha256": database_sha256,
        "overlay_sha256": overlay_sha256,
        "input_text": input_text,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_stage0_scenario(path: Path) -> Stage0Scenario:
    """Load and validate a Stage 0 scenario YAML file."""
    if not path.is_file():
        raise BatchScenarioError(f"Scenario file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise BatchScenarioError(f"Invalid YAML in scenario '{path.name}': {exc}") from exc
    if raw is None:
        raise BatchScenarioError(f"Scenario file '{path.name}' is empty")
    try:
        return Stage0Scenario.model_validate(raw)
    except ValidationError as exc:
        lines = [
            f"{path.name} [{'.'.join(str(p) for p in err.get('loc', ())) or '<root>'}]: "
            f"{err['msg']}"
            for err in exc.errors()
        ]
        raise BatchScenarioError("\n".join(lines)) from exc


def build_batch_experiment(
    scenario: Stage0Scenario,
    registry: Registry,
    reagents: ReagentLibrary,
    *,
    thermo_dir: Path | None = None,
    precomputed_db_hashes: tuple[Path, Path | None, str, str | None] | None = None,
) -> PreparedBatchRun:
    """Render a deterministic PHREEQC batch input script and compute its SPEC §5.5 run key."""
    eff_reg = _effective_registry(registry, scenario.registry_overrides)
    used_ids: set[str] = set(scenario.registry_overrides)

    assert scenario.reagent_id is not None
    if scenario.reagent_id not in reagents:
        raise BatchScenarioError(f"Unknown reagent_id '{scenario.reagent_id}' in scenario")
    reagent = reagents.get(scenario.reagent_id)

    if precomputed_db_hashes is not None:
        db_path, ov_path, db_sha, ov_sha = precomputed_db_hashes
    else:
        db_path = resolve_thermo_database(scenario.database, thermo_dir=thermo_dir)
        ov_path = (
            resolve_thermo_database(scenario.overlay, thermo_dir=thermo_dir)
            if scenario.overlay is not None
            else None
        )
        db_sha = sha256_file(db_path)
        ov_sha = sha256_file(ov_path) if ov_path is not None else None

    pressure_pa = _resolve_scalar_or_ref(
        scenario.pressure_pa, "Pa", eff_reg, used_ids, "pressure_pa"
    )
    gas_vol_m3 = _registry_param(eff_reg, "fluid.batch_gas_volume_per_kg_water", "m^3/kg", used_ids)
    gas_vol_l = volume_m3_to_phreeqc_l(gas_vol_m3)
    pressure_atm = pressure_pa_to_phreeqc_atm(pressure_pa)

    primary_moles = aggregate_db_phase_moles(reagent, scenario.solid_water_ratio)
    initial_vol = _initial_solid_volume(reagent, scenario.solid_water_ratio)
    resolved_inputs: dict[str, Any] = {
        "experiment": scenario.experiment,
        "reagent_id": reagent.id,
        "pressure_pa": pressure_pa,
        "solid_water_ratio": scenario.solid_water_ratio,
        "redox": scenario.redox,
        "suppress_dolomite": scenario.suppress_dolomite,
    }
    output_steps: tuple[int, ...] | None = None

    if scenario.experiment == "E0.1":
        assert scenario.temperature_k is not None
        temp_k = _resolve_scalar_or_ref(
            scenario.temperature_k, "K", eff_reg, used_ids, "temperature_k"
        )
        resolved_inputs["temperature_k"] = temp_k
        p_co2_atm, p_h2o_atm = co2_h2o_gas_pressures_atm(temp_k, pressure_pa)
        secondaries = _secondary_phase_list(
            include_kinetic_secondaries=True,
            suppress_dolomite=scenario.suppress_dolomite,
        )
        fluid_block = _render_fluid_block(
            redox=scenario.redox,
            temp_k=temp_k,
            pressure_pa=pressure_pa,
            registry=eff_reg,
            reagents=reagents,
            used_ids=used_ids,
        )
        input_text = _load_template("batch_e01.pqi").substitute(
            fluid_block=fluid_block.rstrip(),
            temp_c=f"{temp_k_to_phreeqc_c(temp_k):.4f}",
            pressure_atm=f"{pressure_atm:.6f}",
            gas_volume_l=f"{gas_vol_l:.6g}",
            p_co2_atm=f"{p_co2_atm:.6f}",
            p_h2o_atm=f"{p_h2o_atm:.6f}",
            reaction_block=_reaction_formula_block(reagent, scenario.solid_water_ratio),
            secondary_phases_block=_format_equilibrium_phases(secondaries),
            secondary_phase_names=" ".join(secondaries),
        )
    elif scenario.experiment in ("E0.2", "E0.5"):
        assert scenario.temperature_k is not None
        temp_k = _resolve_scalar_or_ref(
            scenario.temperature_k, "K", eff_reg, used_ids, "temperature_k"
        )
        resolved_inputs["temperature_k"] = temp_k
        resolved_inputs["particle_diameter_m"] = scenario.particle_diameter_m
        resolved_inputs["precipitation_model"] = scenario.precipitation_model
        resolved_inputs["output_times_s"] = list(scenario.output_times_s)

        p_co2_atm, p_h2o_atm = co2_h2o_gas_pressures_atm(temp_k, pressure_pa)
        is_kinetic_sec = scenario.precipitation_model == "kinetic"
        secondaries = _secondary_phase_list(
            include_kinetic_secondaries=not is_kinetic_sec,
            suppress_dolomite=scenario.suppress_dolomite,
        )
        if scenario.trace_phases:
            secondaries += TRACE_SOLUBILITY_PHASES
        controls = KineticControls(
            output_times_s=scenario.output_times_s,
            tolerance_mol=scenario.tolerance_mol,
            nucleating_tolerance_mol=scenario.nucleating_tolerance_mol,
            steps_per_decade=scenario.integration_steps_per_decade,
        )
        seed = 0.0
        if scenario.carbonate_seed_mol_per_kgw is not None:
            seed = _resolve_scalar_or_ref(
                scenario.carbonate_seed_mol_per_kgw,
                "mol/kg",
                eff_reg,
                used_ids,
                "carbonate_seed_mol_per_kgw",
            )
            if seed <= 0.0:
                raise BatchScenarioError(f"carbonate_seed_mol_per_kgw must be > 0, got {seed}")
            resolved_inputs["carbonate_seed_mol_per_kgw"] = seed
        blocks = build_kinetics(
            eff_reg,
            [(reagent, scenario.solid_water_ratio)],
            scenario.particle_diameter_m,
            controls,
            kinetic_secondaries=is_kinetic_sec,
            primary_rate_multiplier=scenario.primary_rate_multiplier,
            # The batch fluid is 1 kg of water, so mol/kgw is mol in the cell.
            growth_seed_mol=seed,
        )
        used_ids.update(blocks.parameter_ids)
        output_steps = blocks.output_steps
        kinetics_block = _augment_kinetics_with_traces_and_cvode(
            reagent,
            scenario.solid_water_ratio,
            blocks.kinetics,
            cvode_steps=scenario.cvode_steps,
            bad_step_max=scenario.bad_step_max,
            # Backward Euler kept every rerun new-phase inventory clear of PHREEQC's zero
            # clamp; higher BDF orders did not (T0.10a, docs/validation/t010a.md).
            cvode_order=scenario.cvode_order or (1 if is_kinetic_sec else 5),
        )
        reactant_names = [f"primary_{reagent.id}_{phase.name}" for phase in reagent.phases]
        if is_kinetic_sec:
            reactant_names.extend(
                [
                    "secondary_calcite",
                    "secondary_magnesite",
                    "secondary_quartz",
                    "secondary_chalcedony",
                ]
            )
        fluid_block = _render_fluid_block(
            redox=scenario.redox,
            temp_k=temp_k,
            pressure_pa=pressure_pa,
            registry=eff_reg,
            reagents=reagents,
            used_ids=used_ids,
        )
        surface_block = ""
        if scenario.trace_sorption:
            surface_block, sorption_sha = _render_surface_block(
                eff_reg, used_ids, thermo_dir, scenario.sorption_site_basis
            )
            resolved_inputs["trace_sorption_overlay_sha256"] = sorption_sha
        if scenario.trace_phases:
            surface_block, phases_sha = _render_trace_phases_block(thermo_dir)
            resolved_inputs["trace_phases_overlay_sha256"] = phases_sha
        input_text = _load_template("batch_e02.pqi").substitute(
            fluid_block=fluid_block.rstrip(),
            temp_c=f"{temp_k_to_phreeqc_c(temp_k):.4f}",
            pressure_atm=f"{pressure_atm:.6f}",
            gas_volume_l=f"{gas_vol_l:.6g}",
            p_co2_atm=f"{p_co2_atm:.6f}",
            p_h2o_atm=f"{p_h2o_atm:.6f}",
            secondary_phases_block=_format_equilibrium_phases(secondaries),
            rates_block=blocks.rates.rstrip(),
            kinetics_block=kinetics_block.rstrip(),
            surface_block=surface_block,
            secondary_phase_names=" ".join(secondaries),
            kinetic_reactant_names=" ".join(reactant_names),
        )
    elif scenario.experiment == "E0.3":
        assert scenario.temp_a_k is not None and scenario.temp_b_k is not None
        temp_a_k = _resolve_scalar_or_ref(scenario.temp_a_k, "K", eff_reg, used_ids, "temp_a_k")
        temp_b_k = _resolve_scalar_or_ref(scenario.temp_b_k, "K", eff_reg, used_ids, "temp_b_k")
        resolved_inputs["temp_a_k"] = temp_a_k
        resolved_inputs["temp_b_k"] = temp_b_k
        p_co2_atm, p_h2o_atm = co2_h2o_gas_pressures_atm(temp_a_k, pressure_pa)
        secondaries = _secondary_phase_list(
            include_kinetic_secondaries=True,
            suppress_dolomite=scenario.suppress_dolomite,
        )
        fluid_block = _render_fluid_block(
            redox=scenario.redox,
            temp_k=temp_a_k,
            pressure_pa=pressure_pa,
            registry=eff_reg,
            reagents=reagents,
            used_ids=used_ids,
        )
        input_text = _load_template("batch_e03.pqi").substitute(
            fluid_block=fluid_block.rstrip(),
            pressure_atm=f"{pressure_atm:.6f}",
            temp_a_c=f"{temp_k_to_phreeqc_c(temp_a_k):.4f}",
            temp_b_c=f"{temp_k_to_phreeqc_c(temp_b_k):.4f}",
            gas_volume_l=f"{gas_vol_l:.6g}",
            p_co2_atm=f"{p_co2_atm:.6f}",
            p_h2o_atm=f"{p_h2o_atm:.6f}",
            reaction_block=_reaction_formula_block(reagent, scenario.solid_water_ratio),
            secondary_phases_block=_format_equilibrium_phases(secondaries),
            secondary_phase_names=" ".join(secondaries),
        )
    else:  # E0.4 cooling step
        assert scenario.temp_a_k is not None and scenario.temp_b_k is not None
        temp_a_k = _resolve_scalar_or_ref(scenario.temp_a_k, "K", eff_reg, used_ids, "temp_a_k")
        temp_b_k = _resolve_scalar_or_ref(scenario.temp_b_k, "K", eff_reg, used_ids, "temp_b_k")
        resolved_inputs["temp_a_k"] = temp_a_k
        resolved_inputs["temp_b_k"] = temp_b_k
        nacl = _registry_param(eff_reg, "fluid.nacl_molality", "mol/kg", used_ids)
        host_ratio = _registry_param(
            eff_reg, "fluid.host_equilibration_solid_water_ratio", "kg/kg", used_ids
        )
        secondaries = _secondary_phase_list(
            include_kinetic_secondaries=True,
            suppress_dolomite=scenario.suppress_dolomite,
        )
        input_text = _load_template("batch_e04.pqi").substitute(
            temp_b_c=f"{temp_k_to_phreeqc_c(temp_b_k):.4f}",
            temp_a_c=f"{temp_k_to_phreeqc_c(temp_a_k):.4f}",
            pressure_atm=f"{pressure_atm:.6f}",
            nacl_molality=f"{nacl:.8g}",
            host_phases_block=_host_phases_block(reagents, host_ratio),
            secondary_phases_block=_format_equilibrium_phases(secondaries),
            secondary_phase_names=" ".join(secondaries),
        )

    sorted_ids = tuple(sorted(used_ids))
    used_parameters = {pid: eff_reg.get(pid).model_dump(mode="json") for pid in sorted_ids}
    reagent_ids = {reagent.id}
    if scenario.redox == "anoxic" or scenario.experiment == "E0.4":
        reagent_ids.add("host_granitoid")
    used_reagents = {rid: reagents.get(rid).model_dump(mode="json") for rid in sorted(reagent_ids)}
    run_key = compute_run_key(
        scenario=scenario,
        resolved_inputs=resolved_inputs,
        used_parameters=used_parameters,
        reagent=reagent,
        used_reagents=used_reagents,
        input_text=input_text,
        database_sha256=db_sha,
        overlay_sha256=ov_sha,
    )
    return PreparedBatchRun(
        scenario=scenario,
        reagent=reagent,
        input_text=input_text,
        run_key=run_key,
        resolved_inputs=resolved_inputs,
        used_parameter_ids=sorted_ids,
        used_parameters=used_parameters,
        used_reagents=used_reagents,
        initial_solid_volume_m3_per_kgw=initial_vol,
        initial_primary_moles=primary_moles,
        database_path=db_path,
        overlay_path=ov_path,
        database_sha256=db_sha,
        overlay_sha256=ov_sha,
        output_steps=output_steps,
    )


def _select_output_rows(table: pd.DataFrame, prepared: PreparedBatchRun) -> pd.DataFrame:
    """Keep the requested output rows of a sub-stepped kinetic run, at the exact requested times."""
    assert prepared.output_steps is not None
    wanted = list(prepared.scenario.output_times_s)
    rows = table.set_index(pd.to_numeric(table["step"]).astype(int), drop=False)
    missing = [s for s in prepared.output_steps if s not in rows.index]
    if missing:
        raise PhreeqcExecutionError(f"Kinetic run ended before output steps {missing}")
    steps = list(prepared.output_steps)
    picked = rows.loc[steps].reset_index(drop=True)
    times = pd.to_numeric(picked["time"]).tolist()
    if not all(math.isclose(t, w, rel_tol=1e-9) for t, w in zip(times, wanted, strict=True)):
        raise PhreeqcExecutionError(f"Kinetic output times {times} differ from {wanted}")
    # PHREEQC sums the sub-interval durations; restore the exact requested times.
    picked["time"] = wanted
    # dk_X and d_X are per-step changes in k_X and X: sum them over each requested interval.
    for col in picked.columns:
        state = f"k_{col[3:]}" if col.startswith("dk_") else col[2:] if col.startswith("d_") else ""
        if state in picked.columns:
            total = pd.to_numeric(rows[col]).sort_index().cumsum().loc[steps]
            picked[col] = total.diff().fillna(total.iloc[0]).to_numpy()
    return picked


def _secondary_molar_volumes(prepared: PreparedBatchRun, table: pd.DataFrame) -> dict[str, float]:
    return {
        name: float(
            prepared.used_parameters[f"kin.{name.removeprefix('secondary_')}.molar_volume"]["value"]
        )
        for name in SECONDARY_REACTANTS
        if f"k_{name}" in table.columns
    }


def _git_state(cwd: Path | None = None) -> tuple[str, bool]:
    try:
        rev = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        if rev.returncode != 0:
            return "unknown", False
        commit = rev.stdout.strip() or "unknown"
        status = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        dirty = bool(status.stdout.strip()) if status.returncode == 0 else False
        return commit, dirty
    except OSError:
        return "unknown", False


def _extract_trace_metal_table(df: pd.DataFrame) -> pd.DataFrame:
    base_cols = [c for c in ("sim", "state", "step", "time", "temp(C)", "pH", "pe") if c in df]
    trace_cols = [
        col
        for col in df.columns
        if col.startswith(("Cr(", "V(", "Ni(", "As(", "Se(", "Cr ", "V ", "Ni ", "As ", "Se "))
        or col in ("Cr", "V", "Ni", "As", "Se")
        or col.startswith("sorbed_")
    ]
    return df[base_cols + trace_cols].copy()


def _write_batch_outputs(
    prepared: PreparedBatchRun,
    result: EngineResult,
    run_dir: Path,
    *,
    git_state: tuple[str, bool] | None = None,
) -> BatchRunResult:
    table = result.table
    if "state" in table.columns:
        react_rows = table[table["state"] == "react"].reset_index(drop=True)
        if not react_rows.empty:
            table = react_rows
    clamp_notes: list[str] = []
    if prepared.output_steps is not None:
        # Check every integration node before discarding the intermediate ones.
        clamp_notes = check_secondary_clamps(
            table,
            _secondary_molar_volumes(prepared, table),
            prepared.initial_solid_volume_m3_per_kgw,
        )
        table = _select_output_rows(table, prepared)

    ionic_vals = pd.to_numeric(table["mu"], errors="coerce") if "mu" in table.columns else None
    max_ionic = (
        float(ionic_vals.dropna().max())
        if ionic_vals is not None and not ionic_vals.dropna().empty
        else 0.0
    )

    run_dir.mkdir(parents=True, exist_ok=True)
    input_path = run_dir / "input.pqi"
    manifest_path = run_dir / "manifest.json"
    parquet_path = run_dir / "selected_output.parquet"
    csv_path = run_dir / "selected_output.csv"
    trace_parquet = run_dir / "trace_metals.parquet"
    trace_csv = run_dir / "trace_metals.csv"

    input_path.write_text(prepared.input_text, encoding="utf-8")
    table.to_parquet(parquet_path, index=False)
    table.to_csv(csv_path, index=False)

    output_files = [
        "input.pqi",
        "manifest.json",
        "selected_output.parquet",
        "selected_output.csv",
    ]
    trace_df: pd.DataFrame | None = None
    if prepared.scenario.experiment == "E0.5":
        trace_df = _extract_trace_metal_table(table)
        trace_df.to_parquet(trace_parquet, index=False)
        trace_df.to_csv(trace_csv, index=False)
        output_files.extend(["trace_metals.parquet", "trace_metals.csv"])

    git_commit, git_dirty = git_state if git_state is not None else _git_state()
    manifest = RunManifest(
        run_key=prepared.run_key,
        scenario=prepared.scenario.model_dump(mode="json"),
        resolved_inputs=prepared.resolved_inputs,
        used_parameter_ids=list(prepared.used_parameter_ids),
        used_parameters=prepared.used_parameters,
        reagent_id=prepared.reagent.id,
        used_reagent_ids=list(prepared.used_reagents),
        initial_solid_volume_m3_per_kgw=prepared.initial_solid_volume_m3_per_kgw,
        initial_reagent_mass_kg_per_kgw=prepared.scenario.solid_water_ratio,
        initial_primary_moles=prepared.initial_primary_moles,
        git_commit=git_commit,
        git_dirty=git_dirty,
        engine_versions=result.versions,
        max_ionic_strength=max_ionic,
        high_ionic_strength_warning=max_ionic > 1.0,
        warnings="\n".join([result.warnings.strip(), *clamp_notes]).strip(),
        output_files=output_files,
    )
    manifest_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")

    return BatchRunResult(
        run_dir=run_dir,
        manifest=manifest,
        selected_output=table,
        trace_metals=trace_df,
        from_cache=False,
    )


def _try_load_cached(prepared: PreparedBatchRun, run_dir: Path) -> BatchRunResult | None:
    manifest_path = run_dir / "manifest.json"
    parquet_path = run_dir / "selected_output.parquet"
    csv_path = run_dir / "selected_output.csv"
    input_path = run_dir / "input.pqi"
    trace_parquet = run_dir / "trace_metals.parquet"
    trace_csv = run_dir / "trace_metals.csv"

    needs_trace = prepared.scenario.experiment == "E0.5"
    if not (
        manifest_path.is_file()
        and parquet_path.is_file()
        and csv_path.is_file()
        and input_path.is_file()
        and (not needs_trace or (trace_parquet.is_file() and trace_csv.is_file()))
    ):
        return None
    try:
        cached_manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    except ValidationError:
        return None
    if cached_manifest.run_key != prepared.run_key:
        return None
    cached_df = pd.read_parquet(parquet_path)
    cached_trace = pd.read_parquet(trace_parquet) if needs_trace else None
    return BatchRunResult(
        run_dir=run_dir,
        manifest=cached_manifest,
        selected_output=cached_df,
        trace_metals=cached_trace,
        from_cache=True,
    )


def run_batch_scenarios(
    scenarios: Sequence[Stage0Scenario],
    registry: Registry,
    reagents: ReagentLibrary,
    *,
    results_dir: Path = Path("results"),
    thermo_dir: Path | None = None,
    force: bool = False,
    max_workers: int | None = None,
    timeout_s: float | None = DEFAULT_BATCH_TIMEOUT_S,
    show_progress: bool = True,
) -> list[BatchRunResult]:
    """Execute one or more Stage 0 batch scenarios with cache reuse, timeout, and progress bar."""
    if not scenarios:
        return []

    results: list[BatchRunResult | None] = [None] * len(scenarios)
    pending: list[tuple[int, PreparedBatchRun, Path]] = []

    for idx, scenario in enumerate(scenarios):
        prepared = build_batch_experiment(scenario, registry, reagents, thermo_dir=thermo_dir)
        run_dir = results_dir / "stage0" / scenario.id / prepared.run_key
        if not force:
            cached = _try_load_cached(prepared, run_dir)
            if cached is not None:
                results[idx] = cached
                continue
        pending.append((idx, prepared, run_dir))

    if pending:
        jobs = [
            PhreeqcJob(
                input_text=prep.input_text,
                database=prep.database_path,
                overlay=prep.overlay_path,
            )
            for _, prep, _ in pending
        ]
        raw_outcomes = run_phreeqc_parallel(
            jobs,
            max_workers=max_workers,
            timeout_s=timeout_s,
            title="Stage 0 batch",
            show_progress=show_progress,
        )
        for (idx, prep, run_dir), outcome in zip(pending, raw_outcomes, strict=True):
            if isinstance(outcome, PhreeqcExecutionError):
                raise outcome
            results[idx] = _write_batch_outputs(prep, outcome, run_dir)

    return [res for res in results if res is not None]


def run_batch_scenario(
    scenario: Stage0Scenario,
    registry: Registry,
    reagents: ReagentLibrary,
    *,
    results_dir: Path = Path("results"),
    thermo_dir: Path | None = None,
    force: bool = False,
    timeout_s: float | None = DEFAULT_BATCH_TIMEOUT_S,
) -> BatchRunResult:
    """Execute (or return cached) one Stage 0 batch experiment and write outputs."""
    return run_batch_scenarios(
        [scenario],
        registry,
        reagents,
        results_dir=results_dir,
        thermo_dir=thermo_dir,
        force=force,
        max_workers=1,
        timeout_s=timeout_s,
        show_progress=False,
    )[0]
