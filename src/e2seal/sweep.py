"""Stage 0 scenario expansion, capped parallel sweep execution, and input-hash caching."""

from __future__ import annotations

import itertools
import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from e2seal.batch import (
    DEFAULT_BATCH_TIMEOUT_S,
    DEFAULT_DB_NAME,
    DEFAULT_INTEGRATION_STEPS_PER_DECADE,
    DEFAULT_OVERLAY_NAME,
    DEFAULT_STAGE0_OUTPUT_TIMES_S,
    BatchRunResult,
    ExperimentId,
    KineticClampError,
    PrecipitationModel,
    PreparedBatchRun,
    RedoxMode,
    SorptionSiteBasis,
    Stage0Scenario,
    _git_state,
    _try_load_cached,
    _write_batch_outputs,
    build_batch_experiment,
)
from e2seal.engine import (
    EngineResult,
    PhreeqcExecutionError,
    PhreeqcJob,
    default_worker_count,
    resolve_thermo_database,
    run_phreeqc_parallel,
    sha256_file,
)
from e2seal.kinetics import KineticControls
from e2seal.metrics import BatchMetricsResult, Stage0SummaryMetrics, compute_batch_metrics
from e2seal.reagents import ReagentLibrary
from e2seal.registry import Registry

_LOG = logging.getLogger(__name__)


class BatchSweepError(ValueError):
    """Raised when a Stage 0 sweep specification is invalid or references missing assets."""


def _ensure_no_duplicates(values: tuple[Any, ...], field_name: str) -> None:
    seen: list[tuple[bool, Any]] = []
    for val in values:
        key = (isinstance(val, bool), val)
        if key in seen:
            raise ValueError(f"Duplicate value {val!r} in '{field_name}'")
        seen.append(key)


def _check_scalar_or_ref_tuple(values: tuple[Any, ...], field_name: str) -> tuple[float | str, ...]:
    cleaned: list[float | str] = []
    for val in values:
        if isinstance(val, bool):
            raise ValueError(f"'{field_name}' cannot contain boolean values, got {val!r}")
        if isinstance(val, str):
            stripped = val.strip()
            if not stripped:
                raise ValueError(f"'{field_name}' cannot contain empty string references")
            cleaned.append(stripped)
        elif isinstance(val, (int, float)):
            num = float(val)
            if not math.isfinite(num):
                raise ValueError(f"'{field_name}' values must be finite, got {val!r}")
            cleaned.append(num)
        else:
            raise ValueError(f"Unsupported value {val!r} in '{field_name}'")
    _ensure_no_duplicates(tuple(cleaned), field_name)
    return tuple(cleaned)


class Stage0SweepSpec(BaseModel):
    """Validated Cartesian sweep definition over Stage 0 batch parameters (SPEC §5.5, §7.2)."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1"] = "1"
    id: str
    name: str
    experiment: ExperimentId
    description: str = ""
    reagent_ids: tuple[str, ...] = ()
    temperatures_k: tuple[float | str, ...] = ()
    temp_a_k_list: tuple[float | str, ...] = ()
    temp_b_k_list: tuple[float | str, ...] = ()
    pressures_pa: tuple[float | str, ...] = ("pore_pressure_base",)
    solid_water_ratios: tuple[float, ...] = (1.0,)
    particle_diameters_m: tuple[float, ...] = (5.0e-5,)
    redox_modes: tuple[RedoxMode, ...] = ("anoxic",)
    precipitation_models: tuple[PrecipitationModel, ...] = ("kinetic",)
    suppress_dolomite_options: tuple[bool, ...] = (True,)
    trace_sorption_options: tuple[bool, ...] = (False,)
    sorption_site_basis: SorptionSiteBasis = "hfo"
    trace_phases_options: tuple[bool, ...] = (False,)
    primary_rate_multipliers: tuple[float, ...] = (1.0,)
    output_times_s: tuple[float, ...] = DEFAULT_STAGE0_OUTPUT_TIMES_S
    tolerance_mol: float = 1.0e-8
    nucleating_tolerance_mol: float | None = None
    # T0.10h growth seed axis (E0.2/E0.5 kinetic only); None leaves the calcite clamp unseeded.
    carbonate_seeds_mol_per_kgw: tuple[float | str | None, ...] = (None,)
    cvode_steps: int = 500
    bad_step_max: int = 5000
    integration_steps_per_decade: int = Field(default=DEFAULT_INTEGRATION_STEPS_PER_DECADE, ge=0)
    cvode_order: int | None = Field(default=None, ge=1, le=5)
    database: str = DEFAULT_DB_NAME
    overlay: str | None = DEFAULT_OVERLAY_NAME
    registry_overrides: dict[str, float] = Field(default_factory=dict)

    @field_validator("id", "name", "database")
    @classmethod
    def _non_empty_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must be a non-empty string")
        return stripped

    @field_validator("reagent_ids")
    @classmethod
    def _valid_reagent_ids(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        cleaned = tuple(v.strip() for v in value)
        if any(not v for v in cleaned):
            raise ValueError("reagent_ids cannot contain empty strings")
        _ensure_no_duplicates(cleaned, "reagent_ids")
        return cleaned

    @field_validator("temperatures_k", "temp_a_k_list", "temp_b_k_list", mode="before")
    @classmethod
    def _valid_temp_axes(cls, value: Any, info: Any) -> tuple[float | str, ...]:
        if value is None:
            return ()
        return _check_scalar_or_ref_tuple(tuple(value), info.field_name)

    @field_validator("pressures_pa", mode="before")
    @classmethod
    def _valid_pressures(cls, value: Any) -> tuple[float | str, ...]:
        items = _check_scalar_or_ref_tuple(tuple(value), "pressures_pa")
        if not items:
            raise ValueError("pressures_pa must not be empty")
        return items

    @field_validator("solid_water_ratios", "particle_diameters_m", "primary_rate_multipliers")
    @classmethod
    def _valid_positive_tuples(cls, value: tuple[float, ...], info: Any) -> tuple[float, ...]:
        if not value:
            raise ValueError(f"{info.field_name} must not be empty")
        cleaned: list[float] = []
        for item in value:
            if isinstance(item, bool) or not math.isfinite(item) or item <= 0.0:
                raise ValueError(f"{info.field_name} entries must be finite and > 0, got {item!r}")
            cleaned.append(float(item))
        _ensure_no_duplicates(tuple(cleaned), info.field_name)
        return tuple(cleaned)

    @field_validator(
        "redox_modes",
        "precipitation_models",
        "suppress_dolomite_options",
        "trace_sorption_options",
        "trace_phases_options",
    )
    @classmethod
    def _non_empty_unique_options(cls, value: tuple[Any, ...], info: Any) -> tuple[Any, ...]:
        if not value:
            raise ValueError(f"{info.field_name} must not be empty")
        _ensure_no_duplicates(value, info.field_name)
        return value

    @field_validator("carbonate_seeds_mol_per_kgw")
    @classmethod
    def _valid_seeds(cls, value: tuple[float | str | None, ...]) -> tuple[float | str | None, ...]:
        if not value:
            raise ValueError("carbonate_seeds_mol_per_kgw must not be empty")
        for item in value:
            if isinstance(item, float) and (not math.isfinite(item) or item <= 0.0):
                raise ValueError(f"carbonate_seeds_mol_per_kgw entries must be > 0, got {item!r}")
        _ensure_no_duplicates(value, "carbonate_seeds_mol_per_kgw")
        return value

    @field_validator("tolerance_mol")
    @classmethod
    def _positive_tolerance(cls, value: float) -> float:
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"tolerance_mol must be finite and > 0, got {value}")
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
    def _check_experiment_axes(self) -> Stage0SweepSpec:
        if self.experiment == "E0.4":
            if not self.reagent_ids:
                self.reagent_ids = ("host_granitoid",)
            elif self.reagent_ids != ("host_granitoid",):
                raise ValueError("E0.4 sweeps must use only reagent_id 'host_granitoid'")
            if len(self.solid_water_ratios) != 1 or len(self.redox_modes) != 1:
                raise ValueError(
                    "E0.4 cooling sweeps require single-valued solid_water_ratios and redox_modes"
                )
        elif not self.reagent_ids:
            raise ValueError(
                f"Sweep '{self.id}' ({self.experiment}) requires non-empty reagent_ids"
            )

        if self.experiment in ("E0.1", "E0.2", "E0.5"):
            if not self.temperatures_k:
                raise ValueError(
                    f"Sweep '{self.id}' ({self.experiment}) requires non-empty temperatures_k"
                )
            if self.temp_a_k_list or self.temp_b_k_list:
                raise ValueError(
                    f"Sweep '{self.id}' ({self.experiment}) must not specify temp_a_k_list or "
                    "temp_b_k_list"
                )
        else:
            if not self.temp_a_k_list or not self.temp_b_k_list:
                raise ValueError(
                    f"Sweep '{self.id}' ({self.experiment}) requires non-empty temp_a_k_list "
                    "and temp_b_k_list"
                )
            if self.temperatures_k:
                raise ValueError(
                    f"Sweep '{self.id}' ({self.experiment}) must not specify temperatures_k"
                )

        if self.experiment in ("E0.1", "E0.3", "E0.4") and (
            len(self.particle_diameters_m) != 1 or len(self.precipitation_models) != 1
        ):
            raise ValueError(
                f"Non-kinetic sweep '{self.id}' ({self.experiment}) requires single-valued "
                "particle_diameters_m and precipitation_models"
            )
        if "equilibrium" in self.precipitation_models and len(self.carbonate_seeds_mol_per_kgw) > 1:
            # The seed applies to kinetic cases only, so equilibrium cases would repeat per seed.
            raise ValueError(
                f"Sweep '{self.id}' mixes equilibrium precipitation with several carbonate seeds"
            )
        return self


class SweepFailureRecord(BaseModel):
    """Details recorded when an individual sweep case fails under ``allow_failures=True``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_index: int
    scenario_id: str
    run_key: str
    error_type: str
    message: str


class SweepManifest(BaseModel):
    """Provenance and summary metadata written to ``sweep_manifest.json`` per SPEC §5.5."""

    model_config = ConfigDict(extra="forbid")

    sweep_id: str
    sweep_name: str
    experiment: ExperimentId
    sweep_spec: dict[str, Any]
    total_scenarios: int
    succeeded_count: int
    failed_count: int
    cached_count: int
    executed_count: int
    effective_workers: int
    run_keys: list[str]
    used_parameter_ids: list[str]
    failures: list[SweepFailureRecord]
    git_commit: str
    git_dirty: bool
    output_files: list[str]


@dataclass(frozen=True)
class SweepRunResult:
    """Outputs produced by executing or loading a Stage 0 sweep."""

    sweep_dir: Path
    manifest: SweepManifest
    runs: tuple[BatchRunResult, ...]
    metrics: tuple[BatchMetricsResult, ...]
    summary_table: pd.DataFrame


def _precompute_db_hashes(
    database: str,
    overlay: str | None,
    thermo_dir: Path | None,
) -> tuple[Path, Path | None, str, str | None]:
    db_path = resolve_thermo_database(database, thermo_dir=thermo_dir)
    ov_path = (
        resolve_thermo_database(overlay, thermo_dir=thermo_dir) if overlay is not None else None
    )
    db_sha = sha256_file(db_path)
    ov_sha = sha256_file(ov_path) if ov_path is not None else None
    return db_path, ov_path, db_sha, ov_sha


def load_stage0_sweep(path: Path) -> Stage0SweepSpec:
    """Load and validate a Stage 0 sweep YAML file."""
    if not path.is_file():
        raise BatchSweepError(f"Sweep file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise BatchSweepError(f"Invalid YAML in sweep '{path.name}': {exc}") from exc
    if raw is None:
        raise BatchSweepError(f"Sweep file '{path.name}' is empty")
    try:
        return Stage0SweepSpec.model_validate(raw)
    except ValidationError as exc:
        lines = [
            f"{path.name} [{'.'.join(str(p) for p in err.get('loc', ())) or '<root>'}]: "
            f"{err['msg']}"
            for err in exc.errors()
        ]
        raise BatchSweepError("\n".join(lines)) from exc


def expand_stage0_sweep(sweep: Stage0SweepSpec) -> list[Stage0Scenario]:
    """Deterministically expand a sweep grid into individual Stage 0 scenario configs."""
    scenarios: list[Stage0Scenario] = []
    if sweep.experiment in ("E0.1", "E0.2", "E0.5"):
        grid = itertools.product(
            sweep.reagent_ids,
            sweep.temperatures_k,
            sweep.pressures_pa,
            sweep.solid_water_ratios,
            sweep.particle_diameters_m,
            sweep.redox_modes,
            sweep.precipitation_models,
            sweep.suppress_dolomite_options,
            sweep.trace_sorption_options,
            sweep.trace_phases_options,
            sweep.primary_rate_multipliers,
            sweep.carbonate_seeds_mol_per_kgw,
        )
        for idx, (
            rid,
            temp_k,
            press_pa,
            ratio,
            diam_m,
            redox,
            pmodel,
            supp_dol,
            sorption,
            phases,
            rate_mult,
            seed,
        ) in enumerate(grid):
            scenarios.append(
                Stage0Scenario(
                    schema_version=sweep.schema_version,
                    id=f"{sweep.id}_{idx:04d}_{rid}",
                    name=f"{sweep.name} [{idx}: {rid}, T={temp_k}, P={press_pa}, {redox}]",
                    experiment=sweep.experiment,
                    description=sweep.description,
                    reagent_id=rid,
                    temperature_k=temp_k,
                    pressure_pa=press_pa,
                    solid_water_ratio=ratio,
                    particle_diameter_m=diam_m,
                    redox=redox,
                    precipitation_model=pmodel,
                    suppress_dolomite=supp_dol,
                    trace_sorption=sorption,
                    sorption_site_basis=sweep.sorption_site_basis,
                    trace_phases=phases,
                    primary_rate_multiplier=rate_mult,
                    output_times_s=sweep.output_times_s,
                    tolerance_mol=sweep.tolerance_mol,
                    nucleating_tolerance_mol=sweep.nucleating_tolerance_mol,
                    # T0.10e: the growth seed acts only on kinetic new phases.
                    carbonate_seed_mol_per_kgw=seed if pmodel == "kinetic" else None,
                    cvode_steps=sweep.cvode_steps,
                    bad_step_max=sweep.bad_step_max,
                    integration_steps_per_decade=sweep.integration_steps_per_decade,
                    cvode_order=sweep.cvode_order,
                    database=sweep.database,
                    overlay=sweep.overlay,
                    registry_overrides=sweep.registry_overrides,
                )
            )
    else:
        if sweep.carbonate_seeds_mol_per_kgw != (None,):
            raise BatchSweepError("carbonate_seeds_mol_per_kgw applies only to E0.2/E0.5 sweeps")
        grid = itertools.product(
            sweep.reagent_ids,
            sweep.temp_a_k_list,
            sweep.temp_b_k_list,
            sweep.pressures_pa,
            sweep.solid_water_ratios,
            sweep.redox_modes,
            sweep.suppress_dolomite_options,
        )
        for idx, (rid, ta_k, tb_k, press_pa, ratio, redox, supp_dol) in enumerate(grid):
            scenarios.append(
                Stage0Scenario(
                    schema_version=sweep.schema_version,
                    id=f"{sweep.id}_{idx:04d}_{rid}",
                    name=f"{sweep.name} [{idx}: {rid}, T_A={ta_k}, T_B={tb_k}, P={press_pa}]",
                    experiment=sweep.experiment,
                    description=sweep.description,
                    reagent_id=rid,
                    temp_a_k=ta_k,
                    temp_b_k=tb_k,
                    pressure_pa=press_pa,
                    solid_water_ratio=ratio,
                    particle_diameter_m=sweep.particle_diameters_m[0],
                    redox=redox,
                    precipitation_model=sweep.precipitation_models[0],
                    suppress_dolomite=supp_dol,
                    output_times_s=sweep.output_times_s,
                    tolerance_mol=sweep.tolerance_mol,
                    nucleating_tolerance_mol=sweep.nucleating_tolerance_mol,
                    cvode_steps=sweep.cvode_steps,
                    bad_step_max=sweep.bad_step_max,
                    integration_steps_per_decade=sweep.integration_steps_per_decade,
                    cvode_order=sweep.cvode_order,
                    database=sweep.database,
                    overlay=sweep.overlay,
                    registry_overrides=sweep.registry_overrides,
                )
            )
    return scenarios


def validate_stage0_sweep(
    sweep: Stage0SweepSpec,
    registry: Registry,
    reagents: ReagentLibrary,
    *,
    thermo_dir: Path | None = None,
) -> list[PreparedBatchRun]:
    """Expand and prepare every sweep scenario (hashing database files once per sweep)."""
    db_hashes = _precompute_db_hashes(sweep.database, sweep.overlay, thermo_dir)
    scenarios = expand_stage0_sweep(sweep)
    return [
        build_batch_experiment(scen, registry, reagents, precomputed_db_hashes=db_hashes)
        for scen in scenarios
    ]


def _flatten_summary_row(
    idx: int,
    run: BatchRunResult,
    summary: Stage0SummaryMetrics,
) -> dict[str, Any]:
    resolved = run.manifest.resolved_inputs
    row: dict[str, Any] = {
        "scenario_index": idx,
        "scenario_id": summary.scenario_id,
        "run_key": summary.run_key,
        "experiment": summary.experiment,
        "reagent_id": summary.reagent_id,
        "temperature_k": resolved.get("temperature_k"),
        "temp_a_k": resolved.get("temp_a_k"),
        "temp_b_k": resolved.get("temp_b_k"),
        "pressure_pa": resolved.get("pressure_pa"),
        "solid_water_ratio": resolved.get("solid_water_ratio"),
        "particle_diameter_m": resolved.get("particle_diameter_m"),
        "redox": resolved.get("redox"),
        "precipitation_model": resolved.get("precipitation_model"),
        "suppress_dolomite": resolved.get("suppress_dolomite"),
        "from_cache": run.from_cache,
        "final_time_s": summary.final_time_s,
        "final_temperature_k": summary.final_temperature_k,
        "final_pH": summary.final_pH,
        "final_pe": summary.final_pe,
        "max_ionic_strength_mol_per_kgw": summary.max_ionic_strength_mol_per_kgw,
        "high_ionic_strength_warning": summary.high_ionic_strength_warning,
        "initial_solid_volume_m3_per_kgw": summary.initial_solid_volume_m3_per_kgw,
        "final_solid_volume_m3_per_kgw": summary.final_solid_volume_m3_per_kgw,
        "final_solid_volume_ratio": summary.final_solid_volume_ratio,
        "final_delta_solid_volume_frac": summary.final_delta_solid_volume_frac,
        "delta_solid_volume_frac_at_2yr": summary.delta_solid_volume_frac_at_2yr,
        "final_co2_mineralised_mol_per_kg_reagent": (
            summary.final_co2_mineralised_mol_per_kg_reagent
        ),
        "final_co2_mineralised_t_per_t": summary.final_co2_mineralised_t_per_t,
        "precipitated_carbonate_volume_m3_per_kgw": (
            summary.precipitated_carbonate_volume_m3_per_kgw
        ),
        "precipitated_silica_volume_m3_per_kgw": summary.precipitated_silica_volume_m3_per_kgw,
    }
    for el, val in summary.final_trace_mol_per_kgw.items():
        row[f"final_{el.lower()}_mol_per_kgw"] = val
    for sp, val in summary.max_trace_mol_per_kgw.items():
        clean = sp.lower().replace("(", "").replace(")", "")
        row[f"max_{clean}_mol_per_kgw"] = val
    return row


def _expected_cost_key(prep: PreparedBatchRun) -> tuple[float, float, bool]:
    """Sort key putting the cases expected to run longest first (longest-processing-time order).

    ponytail: static heuristic from the T0.10c timings, where hotter, finer and oxic cases were
    the stiffest. Replace with measured wall times if run manifests start recording them.
    """
    inputs = prep.resolved_inputs
    temperature = float(inputs.get("temperature_k") or 0.0)
    diameter = float(inputs.get("particle_diameter_m") or 0.0)
    return (-temperature, diameter, prep.scenario.redox != "oxic")


@dataclass
class _SweepState:
    sweep: Stage0SweepSpec
    reagents: ReagentLibrary
    prepared: list[PreparedBatchRun]
    run_slots: list[BatchRunResult | None]
    cached_count: int = 0
    executed_count: int = 0


def run_stage0_sweep(
    sweep: Stage0SweepSpec,
    registry: Registry,
    reagents: ReagentLibrary,
    **kwargs: Any,
) -> SweepRunResult:
    """Execute one Stage 0 sweep; see :func:`run_stage0_sweeps`."""
    return run_stage0_sweeps([(sweep, reagents)], registry, **kwargs)[0]


def dry_run_stage0_sweeps(
    sweeps: Sequence[tuple[Stage0SweepSpec, ReagentLibrary]],
    registry: Registry,
    *,
    results_dir: Path = Path("results"),
    thermo_dir: Path | None = None,
) -> list[tuple[Stage0SweepSpec, list[PreparedBatchRun], list[PreparedBatchRun]]]:
    """Split each sweep's cases into cache hits and misses without running PHREEQC."""
    out = []
    for sweep, reagents in sweeps:
        hits, misses = [], []
        for prep in validate_stage0_sweep(sweep, registry, reagents, thermo_dir=thermo_dir):
            run_dir = results_dir / "stage0" / prep.scenario.id / prep.run_key
            (hits if _try_load_cached(prep, run_dir) is not None else misses).append(prep)
        out.append((sweep, hits, misses))
    return out


def run_stage0_sweeps(
    sweeps: Sequence[tuple[Stage0SweepSpec, ReagentLibrary]],
    registry: Registry,
    *,
    results_dir: Path = Path("results"),
    thermo_dir: Path | None = None,
    force: bool = False,
    max_workers: int | None = None,
    timeout_s: float | None = DEFAULT_BATCH_TIMEOUT_S,
    allow_failures: bool = False,
    show_progress: bool = True,
) -> list[SweepRunResult]:
    """Execute Stage 0 sweeps through one capped worker queue, with caching and summaries.

    Uncached cases from every sweep share one queue under the global worker cap (AGENTS.md
    Rule 6), longest expected first, so no slot idles at one sweep's tail while another sweep's
    cases wait. Each sweep keeps its own case order, cache, manifest and summary.
    """
    effective_workers = default_worker_count() if max_workers is None else max(1, int(max_workers))
    sweep_ids = [sweep.id for sweep, _ in sweeps]
    if len(set(sweep_ids)) != len(sweep_ids):
        raise BatchSweepError(f"Duplicate sweep ids in one run: {sweep_ids}")
    git_state = _git_state()
    states: list[_SweepState] = []
    pending: list[tuple[int, int, PreparedBatchRun, Path]] = []

    for sweep_idx, (sweep, reagents) in enumerate(sweeps):
        prepared_list = validate_stage0_sweep(sweep, registry, reagents, thermo_dir=thermo_dir)
        state = _SweepState(sweep, reagents, prepared_list, [None] * len(prepared_list))
        states.append(state)
        for idx, prep in enumerate(prepared_list):
            run_dir = results_dir / "stage0" / prep.scenario.id / prep.run_key
            if not force:
                cached = _try_load_cached(prep, run_dir)
                if cached is not None:
                    state.run_slots[idx] = cached
                    state.cached_count += 1
                    continue
            pending.append((sweep_idx, idx, prep, run_dir))
            state.executed_count += 1

    pending.sort(key=lambda entry: _expected_cost_key(entry[2]))
    outcomes: list[EngineResult | PhreeqcExecutionError] = []
    rejected: dict[int, KineticClampError] = {}
    if pending:

        def save_completed(job_index: int, result: EngineResult) -> None:
            sweep_idx, scenario_index, prepared, run_dir = pending[job_index]
            try:
                states[sweep_idx].run_slots[scenario_index] = _write_batch_outputs(
                    prepared, result, run_dir, git_state=git_state
                )
            except KineticClampError as exc:  # recorded as this case's failure below
                rejected[job_index] = exc

        def log_completed(
            job_index: int, outcome: EngineResult | PhreeqcExecutionError, elapsed_s: float
        ) -> None:
            _, _, prepared, _ = pending[job_index]
            failure = rejected.get(job_index) or (
                outcome if isinstance(outcome, PhreeqcExecutionError) else None
            )
            status = "ok" if failure is None else f"FAILED {type(failure).__name__}: {failure}"
            _LOG.info(
                "%s %s %.0f s %s", prepared.scenario.id, prepared.run_key[:12], elapsed_s, status
            )

        def log_progress(job_index: int, sim_time_s: float, step_no: int) -> None:
            prepared = pending[job_index][2]
            _LOG.info(
                "%s progress: kinetic step %d, simulated day %.4g",
                prepared.scenario.id,
                step_no,
                sim_time_s / 86400.0,
            )

        jobs = [
            PhreeqcJob(
                input_text=prep.input_text,
                database=prep.database_path,
                overlay=prep.overlay_path,
            )
            for _, _, prep, _ in pending
        ]
        _LOG.info(
            "Queue: %d cases from %d sweep(s), %d workers",
            len(jobs),
            len(states),
            effective_workers,
        )
        outcomes = run_phreeqc_parallel(
            jobs,
            max_workers=effective_workers,
            timeout_s=timeout_s,
            title="Sweep " + ", ".join(state.sweep.id for state in states),
            show_progress=show_progress,
            on_success=save_completed,
            on_complete=log_completed,
            on_progress=log_progress,
        )

    errors: list[list[tuple[int, PhreeqcExecutionError]]] = [[] for _ in states]
    for job_index, ((sweep_idx, idx, _, _), outcome) in enumerate(
        zip(pending, outcomes, strict=True)
    ):
        outcome = rejected.get(job_index, outcome)
        if isinstance(outcome, PhreeqcExecutionError):
            errors[sweep_idx].append((idx, outcome))

    results: list[SweepRunResult] = []
    for state, sweep_errors in zip(states, errors, strict=True):
        sweep_errors.sort(key=lambda item: item[0])
        if sweep_errors and not allow_failures:
            continue  # as when run alone: a failing sweep raises without a manifest
        failures = [
            SweepFailureRecord(
                scenario_index=idx,
                scenario_id=state.prepared[idx].scenario.id,
                run_key=state.prepared[idx].run_key,
                error_type=type(exc).__name__,
                message=str(exc),
            )
            for idx, exc in sweep_errors
        ]
        results.append(
            _finalise_sweep(state, failures, registry, results_dir, effective_workers, git_state)
        )
    if not allow_failures:
        # Every clean sweep is finalised first; then the first failure in sweep and case order.
        for sweep_errors in errors:
            if sweep_errors:
                raise sweep_errors[0][1]
    return results


def _finalise_sweep(
    state: _SweepState,
    failures: list[SweepFailureRecord],
    registry: Registry,
    results_dir: Path,
    effective_workers: int,
    git_state: tuple[str, bool],
) -> SweepRunResult:
    """Write one sweep's summary table and manifest from its completed runs."""
    sweep, reagents = state.sweep, state.reagents
    prepared_list, run_slots = state.prepared, state.run_slots
    cached_count, executed_count = state.cached_count, state.executed_count
    runs_list: list[BatchRunResult] = []
    metrics_list: list[BatchMetricsResult] = []
    summary_rows: list[dict[str, Any]] = []
    used_param_ids: set[str] = set()

    for idx, run_res in enumerate(run_slots):
        if run_res is None:
            continue
        metrics_res = compute_batch_metrics(run_res, registry, reagents)
        runs_list.append(run_res)
        metrics_list.append(metrics_res)
        used_param_ids.update(metrics_res.summary.used_parameter_ids)
        summary_rows.append(_flatten_summary_row(idx, run_res, metrics_res.summary))

    summary_df = pd.DataFrame(summary_rows)
    sweep_dir = results_dir / "stage0" / "sweeps" / sweep.id
    sweep_dir.mkdir(parents=True, exist_ok=True)
    summary_parquet = sweep_dir / "sweep_summary.parquet"
    summary_csv = sweep_dir / "sweep_summary.csv"
    manifest_path = sweep_dir / "sweep_manifest.json"
    summary_df.to_parquet(summary_parquet, index=False)
    summary_df.to_csv(summary_csv, index=False)

    git_commit, git_dirty = git_state
    manifest = SweepManifest(
        sweep_id=sweep.id,
        sweep_name=sweep.name,
        experiment=sweep.experiment,
        sweep_spec=sweep.model_dump(mode="json"),
        total_scenarios=len(prepared_list),
        succeeded_count=len(runs_list),
        failed_count=len(failures),
        cached_count=cached_count,
        executed_count=executed_count,
        effective_workers=effective_workers,
        run_keys=[prep.run_key for prep in prepared_list],
        used_parameter_ids=sorted(used_param_ids),
        failures=failures,
        git_commit=git_commit,
        git_dirty=git_dirty,
        output_files=[
            "sweep_summary.parquet",
            "sweep_summary.csv",
            "sweep_manifest.json",
        ],
    )
    manifest_path.write_text(manifest.model_dump_json(indent=2) + "\n", encoding="utf-8")

    return SweepRunResult(
        sweep_dir=sweep_dir,
        manifest=manifest,
        runs=tuple(runs_list),
        metrics=tuple(metrics_list),
        summary_table=summary_df,
    )
