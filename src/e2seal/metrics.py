"""Stage 0 batch geochemical metrics (SPEC §7.3, §7.4)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict

from e2seal.batch import BatchRunResult, ExperimentId, RunManifest
from e2seal.bib import RegistryValidationError
from e2seal.engine import phreeqc_c_to_temp_k
from e2seal.reagents import ReagentLibrary, ReagentSpec
from e2seal.registry import Registry

# IUPAC standard molar mass of CO2 (kg/mol); exempted physical constant (AGENTS.md Rule 1).
CO2_MOLAR_MASS_KG_PER_MOL: float = 0.0440095

# Gate 0 evaluation time horizon: 2 Julian years (2 * 365.25 * 86400 s).
GATE0_EVALUATION_TIME_S: float = 63_115_200.0

CARBONATE_C_STOICHIOMETRY: dict[str, float] = {
    "Calcite": 1.0,
    "Magnesite(Natur)": 1.0,
    "Siderite": 1.0,
    "Dolomite": 2.0,
}

CARBONATE_DB_PHASES: tuple[str, ...] = (
    "Calcite",
    "Magnesite(Natur)",
    "Siderite",
    "Dolomite",
)

SILICA_DB_PHASES: tuple[str, ...] = (
    "Quartz(alpha)",
    "Chalcedony",
    "Amorphous_silica",
)

KINETIC_SECONDARY_TO_DB_PHASE: dict[str, str] = {
    "secondary_calcite": "Calcite",
    "secondary_magnesite": "Magnesite(Natur)",
    "secondary_quartz": "Quartz(alpha)",
    "secondary_chalcedony": "Chalcedony",
}

_DB_PHASE_TO_KINETIC_COL: dict[str, str] = {
    db_phase: f"k_{kin_name}" for kin_name, db_phase in KINETIC_SECONDARY_TO_DB_PHASE.items()
}

SECONDARY_PHASE_MOLAR_VOLUME_IDS: dict[str, str] = {
    "Calcite": "kin.calcite.molar_volume",
    "Magnesite(Natur)": "kin.magnesite.molar_volume",
    "Quartz(alpha)": "kin.quartz.molar_volume",
    "Chalcedony": "kin.chalcedony.molar_volume",
    "Siderite": "sec.siderite.molar_volume",
    "Dolomite": "sec.dolomite.molar_volume",
    "Kaolinite": "sec.kaolinite.molar_volume",
    "Amorphous_silica": "sec.amorphous_silica.molar_volume",
    "Hematite": "sec.hematite.molar_volume",
    "Goethite": "sec.goethite.molar_volume",
    "Beidellite(Ca)": "sec.beidellite_ca.molar_volume",
    "Beidellite(Na)": "sec.beidellite_na.molar_volume",
    "Beidellite(Mg)": "sec.beidellite_mg.molar_volume",
    "Saponite(Ca)": "sec.saponite_ca.molar_volume",
    "Saponite(Na)": "sec.saponite_na.molar_volume",
    "Saponite(Mg)": "sec.saponite_mg.molar_volume",
    "Nontronite(Ca)": "sec.nontronite_ca.molar_volume",
    "Montmorillonite(HcCa)": "sec.montmorillonite_hcca.molar_volume",
    "Smectite(MX80)": "sec.smectite_mx80.molar_volume",
    "Tobermorite(11A)": "sec.tobermorite_11a.molar_volume",
    "Tobermorite(14A)": "sec.tobermorite_14a.molar_volume",
    "Xonotlite": "sec.xonotlite.molar_volume",
    # T0.10g trace solubility phases (present only when ``trace_phases`` is on).
    "Cr(OH)3(s)": "sec.cr_hydroxide.molar_volume",
    "Eskolaite": "sec.eskolaite.molar_volume",
    "Shcherbinaite": "sec.shcherbinaite.molar_volume",
    "Karelianite": "sec.karelianite.molar_volume",
    "V2O4": "sec.vanadium_dioxide.molar_volume",
}

_TRACE_COLUMN_SPEC: tuple[tuple[str, str, str], ...] = (
    ("Cr(mol/kgw)", "cr_mol_per_kgw", "Cr"),
    ("Cr(3)(mol/kgw)", "cr3_mol_per_kgw", "Cr(3)"),
    ("Cr(6)(mol/kgw)", "cr6_mol_per_kgw", "Cr(6)"),
    ("V(mol/kgw)", "v_mol_per_kgw", "V"),
    ("V(4)(mol/kgw)", "v4_mol_per_kgw", "V(4)"),
    ("V(5)(mol/kgw)", "v5_mol_per_kgw", "V(5)"),
    ("Ni(mol/kgw)", "ni_mol_per_kgw", "Ni"),
    ("As(mol/kgw)", "as_mol_per_kgw", "As"),
    ("As(3)(mol/kgw)", "as3_mol_per_kgw", "As(3)"),
    ("As(5)(mol/kgw)", "as5_mol_per_kgw", "As(5)"),
    ("Se(mol/kgw)", "se_mol_per_kgw", "Se"),
    ("Se(4)(mol/kgw)", "se4_mol_per_kgw", "Se(4)"),
    ("Se(6)(mol/kgw)", "se6_mol_per_kgw", "Se(6)"),
)

_MAX_TRACE_LABELS: tuple[tuple[str, str], ...] = (
    ("Cr", "cr_mol_per_kgw"),
    ("V", "v_mol_per_kgw"),
    ("Ni", "ni_mol_per_kgw"),
    ("As", "as_mol_per_kgw"),
    ("Se", "se_mol_per_kgw"),
    ("Cr(6)", "cr6_mol_per_kgw"),
    ("V(5)", "v5_mol_per_kgw"),
    ("As(3)", "as3_mol_per_kgw"),
    ("As(5)", "as5_mol_per_kgw"),
    ("Se(6)", "se6_mol_per_kgw"),
)


class Stage0SummaryMetrics(BaseModel):
    """Headline Stage 0 metrics for a single batch run (SPEC §7.3, §7.4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_key: str
    scenario_id: str
    experiment: ExperimentId
    reagent_id: str
    final_time_s: float
    final_temperature_k: float
    final_pH: float
    final_pe: float
    max_ionic_strength_mol_per_kgw: float
    high_ionic_strength_warning: bool
    initial_solid_volume_m3_per_kgw: float
    final_solid_volume_m3_per_kgw: float | None
    final_solid_volume_ratio: float | None
    final_delta_solid_volume_frac: float | None
    delta_solid_volume_frac_at_2yr: float | None
    final_co2_mineralised_mol_per_kg_reagent: float | None
    final_co2_mineralised_t_per_t: float | None
    precipitated_carbonate_volume_m3_per_kgw: float
    precipitated_silica_volume_m3_per_kgw: float
    final_trace_mol_per_kgw: dict[str, float]
    max_trace_mol_per_kgw: dict[str, float]
    used_parameter_ids: tuple[str, ...]


@dataclass(frozen=True)
class BatchMetricsResult:
    """Summary, time-series metrics, and phase-amount tables for a Stage 0 run."""

    summary: Stage0SummaryMetrics
    time_series: pd.DataFrame
    phase_amounts: pd.DataFrame


def _lookup_secondary_vm(registry: Registry, db_phase: str, used_ids: set[str]) -> float:
    param_id = SECONDARY_PHASE_MOLAR_VOLUME_IDS[db_phase]
    if param_id not in registry:
        raise RegistryValidationError(
            f"Missing registry molar volume '{param_id}' for secondary phase '{db_phase}'"
        )
    entry = registry.get(param_id)
    if entry.unit != "m^3/mol" or entry.value <= 0.0:
        raise RegistryValidationError(
            f"Parameter '{param_id}' requires a positive value in m^3/mol"
        )
    used_ids.add(param_id)
    return float(entry.value)


def _finite_nonneg(value: Any) -> float:
    if value is None or pd.isna(value):
        return 0.0
    num = float(value)
    return max(0.0, num) if math.isfinite(num) else 0.0


def _optional_float(row: pd.Series, col: str, default: float) -> float:
    if col not in row.index:
        return default
    val = row[col]
    if val is None or pd.isna(val):
        return default
    num = float(val)
    return num if math.isfinite(num) else default


def _interpolate_at_time(
    times: Sequence[float],
    values: Sequence[float],
    target_s: float,
) -> float | None:
    pairs = sorted(
        (t, v) for t, v in zip(times, values, strict=True) if math.isfinite(t) and math.isfinite(v)
    )
    if not pairs or target_s < pairs[0][0] or target_s > pairs[-1][0]:
        return None
    for idx, (t_curr, v_curr) in enumerate(pairs):
        if t_curr == target_s:
            return v_curr
        if t_curr > target_s:
            t_prev, v_prev = pairs[idx - 1]
            if t_curr == t_prev:
                return v_curr
            frac = (target_s - t_prev) / (t_curr - t_prev)
            return v_prev + frac * (v_curr - v_prev)
    return None  # pragma: no cover - reachable only on non-finite edge cases


def _initial_reagent_state(
    reagent: ReagentSpec, reagent_mass_kg: float
) -> tuple[list[tuple[str, str, float, float]], float, float]:
    """Return per-phase ``(name, db_phase, v_molar, c_stoich)``, total V0 (m^3), and C0 (mol)."""
    specs: list[tuple[str, str, float, float]] = []
    v0_total = 0.0
    c0_total = 0.0
    for phase in reagent.phases:
        moles_0 = reagent_mass_kg * phase.mass_fraction.value / phase.molar_mass.value
        v_m = float(phase.molar_volume.value)
        c_stoich = CARBONATE_C_STOICHIOMETRY.get(phase.db_phase, 0.0)
        v0_total += moles_0 * v_m
        c0_total += moles_0 * c_stoich
        specs.append((phase.name, phase.db_phase, v_m, c_stoich))
    return specs, v0_total, c0_total


def _unpack_run(
    run: BatchRunResult | tuple[RunManifest, pd.DataFrame],
) -> tuple[RunManifest, pd.DataFrame]:
    if isinstance(run, BatchRunResult):
        return run.manifest, run.selected_output
    return run


def compute_batch_metrics(
    run: BatchRunResult | tuple[RunManifest, pd.DataFrame],
    registry: Registry,
    reagents: ReagentLibrary,
) -> BatchMetricsResult:
    """Compute Stage 0 metrics (SPEC §7.3, §7.4) from a batch run output table and manifest."""
    manifest, table = _unpack_run(run)
    if table.empty:
        raise ValueError("Cannot compute Stage 0 metrics from an empty selected_output table")

    reagent_mass_kg = float(manifest.initial_reagent_mass_kg_per_kgw)
    if not math.isfinite(reagent_mass_kg) or reagent_mass_kg <= 0.0:
        raise ValueError(f"initial_reagent_mass_kg_per_kgw must be > 0, got {reagent_mass_kg}")

    if manifest.reagent_id not in reagents:
        raise KeyError(f"Reagent '{manifest.reagent_id}' not found in reagent library")
    reagent = reagents.get(manifest.reagent_id)

    phase_specs, v0_m3, c0_mol = _initial_reagent_state(reagent, reagent_mass_kg)
    if v0_m3 <= 0.0:
        raise ValueError(f"Computed initial solid volume must be > 0, got {v0_m3}")

    experiment: ExperimentId = manifest.scenario["experiment"]
    is_separated_step = experiment in ("E0.3", "E0.4")

    used_param_ids: set[str] = set(manifest.used_parameter_ids)
    active_secondaries: list[tuple[str, float, str | None]] = []
    for db_phase in SECONDARY_PHASE_MOLAR_VOLUME_IDS:
        kin_col = _DB_PHASE_TO_KINETIC_COL.get(db_phase)
        has_eq = db_phase in table.columns
        has_kin = kin_col is not None and kin_col in table.columns
        if has_eq or has_kin:
            vm = _lookup_secondary_vm(registry, db_phase, used_param_ids)
            active_secondaries.append((db_phase, vm, kin_col if has_kin else None))

    ts_rows: list[dict[str, Any]] = []
    phase_rows: list[dict[str, Any]] = []

    for _, row in table.iterrows():
        time_s = _optional_float(row, "time", 0.0)
        temp_c = _optional_float(row, "temp(C)", float("nan"))
        temp_k = phreeqc_c_to_temp_k(temp_c) if math.isfinite(temp_c) else float("nan")
        ph_val = _optional_float(row, "pH", float("nan"))
        pe_val = _optional_float(row, "pe", float("nan"))
        ionic_strength = _optional_float(row, "mu", 0.0)
        water_mass_kg = _optional_float(row, "mass_H2O", 1.0)
        if not math.isfinite(water_mass_kg) or water_mass_kg <= 0.0:
            raise ValueError(f"mass_H2O must be > 0 kg, got {water_mass_kg}")

        phase_record: dict[str, Any] = {"time_s": time_s}

        v_prim = 0.0
        c_prim = 0.0
        for p_name, _db_phase, v_m, c_stoich in phase_specs:
            prim_col = f"k_primary_{reagent.id}_{p_name}"
            moles = _finite_nonneg(row[prim_col]) if prim_col in table.columns else 0.0
            vol = moles * v_m
            v_prim += vol
            c_prim += moles * c_stoich
            phase_record[f"primary_{p_name}_mol"] = moles
            phase_record[f"primary_{p_name}_m3"] = vol

        v_sec = 0.0
        c_sec = 0.0
        v_carb_sec = 0.0
        v_silica_sec = 0.0
        for db_phase, vm, kin_col in active_secondaries:
            eq_moles = _finite_nonneg(row[db_phase]) if db_phase in table.columns else 0.0
            kin_moles = _finite_nonneg(row[kin_col]) if kin_col is not None else 0.0
            total_moles = eq_moles + kin_moles
            vol = total_moles * vm
            v_sec += vol
            c_sec += total_moles * CARBONATE_C_STOICHIOMETRY.get(db_phase, 0.0)
            if db_phase in CARBONATE_DB_PHASES:
                v_carb_sec += vol
            if db_phase in SILICA_DB_PHASES:
                v_silica_sec += vol
            phase_record[f"secondary_{db_phase}_mol"] = total_moles
            phase_record[f"secondary_{db_phase}_m3"] = vol

        if is_separated_step:
            total_solid_vol = float("nan")
            delta_solid_vol = float("nan")
            solid_vol_ratio = float("nan")
            delta_solid_frac = float("nan")
            co2_mol_kg = float("nan")
            co2_t_t = float("nan")
        else:
            total_solid_vol = v_prim + v_sec
            delta_solid_vol = total_solid_vol - v0_m3
            solid_vol_ratio = total_solid_vol / v0_m3
            delta_solid_frac = delta_solid_vol / v0_m3
            delta_c_mol = (c_prim + c_sec) - c0_mol
            co2_mol_kg = delta_c_mol / reagent_mass_kg
            co2_t_t = co2_mol_kg * CO2_MOLAR_MASS_KG_PER_MOL

        ts_record: dict[str, Any] = {
            "time_s": time_s,
            "temperature_k": temp_k,
            "pH": ph_val,
            "pe": pe_val,
            "ionic_strength_mol_per_kgw": ionic_strength,
            "water_mass_kg": water_mass_kg,
            "initial_solid_volume_m3": v0_m3,
            "solid_volume_m3": total_solid_vol,
            "delta_solid_volume_m3": delta_solid_vol,
            "solid_volume_ratio": solid_vol_ratio,
            "delta_solid_volume_frac": delta_solid_frac,
            "co2_mineralised_mol_per_kg_reagent": co2_mol_kg,
            "co2_mineralised_t_per_t": co2_t_t,
            "precipitated_carbonate_volume_m3_per_kgw": v_carb_sec / water_mass_kg,
            "precipitated_silica_volume_m3_per_kgw": v_silica_sec / water_mass_kg,
        }
        for raw_col, out_col, _label in _TRACE_COLUMN_SPEC:
            ts_record[out_col] = _finite_nonneg(row[raw_col]) if raw_col in table.columns else 0.0

        ts_rows.append(ts_record)
        phase_rows.append(phase_record)

    ts_df = pd.DataFrame(ts_rows)
    phase_df = pd.DataFrame(phase_rows)

    last_ts = ts_rows[-1]
    max_ionic = float(ts_df["ionic_strength_mol_per_kgw"].max())

    delta_2yr: float | None = None
    if experiment in ("E0.2", "E0.5"):
        delta_2yr = _interpolate_at_time(
            ts_df["time_s"].tolist(),
            ts_df["delta_solid_volume_frac"].tolist(),
            GATE0_EVALUATION_TIME_S,
        )

    final_trace = {
        label: float(last_ts[out_col])
        for _raw, out_col, label in _TRACE_COLUMN_SPEC
        if label in ("Cr", "V", "Ni", "As", "Se")
    }
    max_trace = {label: float(ts_df[out_col].max()) for label, out_col in _MAX_TRACE_LABELS}

    summary = Stage0SummaryMetrics(
        run_key=manifest.run_key,
        scenario_id=str(manifest.scenario["id"]),
        experiment=experiment,
        reagent_id=manifest.reagent_id,
        final_time_s=float(last_ts["time_s"]),
        final_temperature_k=float(last_ts["temperature_k"]),
        final_pH=float(last_ts["pH"]),
        final_pe=float(last_ts["pe"]),
        max_ionic_strength_mol_per_kgw=max_ionic,
        high_ionic_strength_warning=max_ionic > 1.0,
        initial_solid_volume_m3_per_kgw=v0_m3,
        final_solid_volume_m3_per_kgw=(
            None if is_separated_step else float(last_ts["solid_volume_m3"])
        ),
        final_solid_volume_ratio=(
            None if is_separated_step else float(last_ts["solid_volume_ratio"])
        ),
        final_delta_solid_volume_frac=(
            None if is_separated_step else float(last_ts["delta_solid_volume_frac"])
        ),
        delta_solid_volume_frac_at_2yr=delta_2yr,
        final_co2_mineralised_mol_per_kg_reagent=(
            None if is_separated_step else float(last_ts["co2_mineralised_mol_per_kg_reagent"])
        ),
        final_co2_mineralised_t_per_t=(
            None if is_separated_step else float(last_ts["co2_mineralised_t_per_t"])
        ),
        precipitated_carbonate_volume_m3_per_kgw=float(
            last_ts["precipitated_carbonate_volume_m3_per_kgw"]
        ),
        precipitated_silica_volume_m3_per_kgw=float(
            last_ts["precipitated_silica_volume_m3_per_kgw"]
        ),
        final_trace_mol_per_kgw=final_trace,
        max_trace_mol_per_kgw=max_trace,
        used_parameter_ids=tuple(sorted(used_param_ids)),
    )
    return BatchMetricsResult(summary=summary, time_series=ts_df, phase_amounts=phase_df)


def write_batch_metrics(run_dir: Path, metrics: BatchMetricsResult) -> dict[str, Path]:
    """Persist Stage 0 metrics tables and summary JSON inside a run directory."""
    run_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "timeseries_parquet": run_dir / "metrics_timeseries.parquet",
        "timeseries_csv": run_dir / "metrics_timeseries.csv",
        "phase_amounts_parquet": run_dir / "phase_amounts.parquet",
        "phase_amounts_csv": run_dir / "phase_amounts.csv",
        "summary_json": run_dir / "metrics_summary.json",
    }
    metrics.time_series.to_parquet(paths["timeseries_parquet"], index=False)
    metrics.time_series.to_csv(paths["timeseries_csv"], index=False)
    metrics.phase_amounts.to_parquet(paths["phase_amounts_parquet"], index=False)
    metrics.phase_amounts.to_csv(paths["phase_amounts_csv"], index=False)
    paths["summary_json"].write_text(
        metrics.summary.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    return paths
