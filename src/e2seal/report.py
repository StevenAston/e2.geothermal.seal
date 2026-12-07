"""Stage 0 evaluation, figure generation, manifest traceability, and Markdown reporting."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import matplotlib
import pandas as pd
from pydantic import BaseModel, ConfigDict

from e2seal.batch import RunManifest
from e2seal.engine import resolve_thermo_database
from e2seal.metrics import GATE0_EVALUATION_TIME_S, compute_batch_metrics
from e2seal.reagents import (
    ReagentLibrary,
    load_and_validate_reagents,
    render_reagent_provenance_table,
)
from e2seal.registry import Registry, load_and_validate, render_provenance_table
from e2seal.sweep import SweepManifest, _flatten_summary_row

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

SWEEP_IDS: tuple[str, ...] = (
    "e01_equilibrium_grid",
    "e02_kinetic_grid",
    "e03_thermal_step_grid",
    "e04_cooling_step_grid",
)
# Rate-calibration sweeps read when present (T0.10g/T0.10h), for Gate 0 at calibrated rates.
CALIBRATION_SWEEP_IDS: tuple[str, ...] = (
    "e02_rate_calibration",
    "e02_seed_bof_slag",
    "e02_seed_fly_ash_c",
    "e02_rate_basalt_fit_fly_ash_c",
    "e02_rate_basalt_fit_fly_ash_c_eq",
)
# Sweep coordinates: olivine 14 d calibration (T0.10g) and the seeded basalt 60 d fit (T0.10h).
CALIBRATED_RATE_MULTIPLIERS: tuple[float, ...] = (0.027, 0.0111)
SEED_PARAMETER_ID = "kin.carbonate_growth_seed"
# Text of the T0.10a clamp notes appended to manifest warnings (batch.check_secondary_clamps).
CLAMP_NOTE_MARKER = "CVODE clamp"

# Exact SI/CODATA coordinate offsets and time unit definitions (AGENTS.md Rule 1).
ZERO_CELSIUS_OFFSET_K: float = 273.15
SECONDS_PER_DAY: float = 86_400.0
SECONDS_PER_JULIAN_YEAR: float = 365.25 * 86_400.0
PA_PER_MPA: float = 1.0e6
M_TO_MICROMETRE: float = 1.0e6
M3_TO_CM3: float = 1.0e6
LITRES_PER_M3: float = 1.0e3

# Gate 0 proposed evaluation criteria from SPEC §7.4 (agents must not alter SPEC thresholds).
GATE0_MIN_DELTA_SOLID_VOLUME_FRAC: float = 0.10
GATE0_TEMP_MIN_K: float = 423.15  # 150 °C
GATE0_TEMP_MAX_K: float = 495.15  # 222 °C upper bound (covers derived temp_b_initial = 494.65 K)

WASTE_REAGENT_ORDER: tuple[str, ...] = ("bof_slag", "fly_ash_c", "fly_ash_f", "bayer_red_mud")
CONTROL_REAGENT_ORDER: tuple[str, ...] = ("basalt", "olivine")
REAGENT_LABELS: dict[str, str] = {
    "basalt": "Basalt",
    "olivine": "Olivine",
    "bof_slag": "BOF slag",
    "bayer_red_mud": "Red mud",
    "fly_ash_f": "Class F ash",
    "fly_ash_c": "Class C ash",
    "lime": "Lime",
    "host_granitoid": "Granitoid",
}
REAGENT_COLOURS: dict[str, str] = {
    "bof_slag": "#0b6e8c",
    "fly_ash_c": "#d96b27",
    "fly_ash_f": "#7d5ba6",
    "bayer_red_mud": "#a83333",
    "lime": "#5a8f29",
    "basalt": "#4c566a",
    "olivine": "#2e8b57",
    "host_granitoid": "#8c6d46",
}
REDOX_STYLES: dict[str, tuple[str, str]] = {
    "anoxic": ("#196d85", "o"),
    "oxic": ("#b54e28", "^"),
}
SVGRENDER_PARAMS: dict[str, Any] = {"svg.hashsalt": "e2seal-stage0", "svg.fonttype": "none"}


class WasteGate0Summary(BaseModel):
    """Per-waste Gate 0 result over paired E0.2 cases (SPEC §7.4, PROPOSED thresholds)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reagent_id: str
    role: str
    passed: bool
    passed_at_2yr: bool
    window_case_count: int
    evaluated_case_count: int
    not_evaluable_case_count: int
    not_evaluated_case_count: int
    passing_case_count: int
    passing_case_count_at_2yr: int
    best_min_gain: float | None = None
    best_min_gain_at_2yr: float | None = None
    best_kinetic_gain: float | None = None
    best_equilibrium_gain: float | None = None
    best_temperature_k: float | None = None
    best_redox: str | None = None
    best_particle_diameter_m: float | None = None
    best_kinetic_scenario_id: str | None = None
    best_kinetic_run_key: str | None = None
    best_kinetic_manifest_path: str | None = None
    best_equilibrium_scenario_id: str | None = None
    best_equilibrium_run_key: str | None = None


class ControlSanitySummary(BaseModel):
    """Non-gating Stage 0 comparison summary for control and additive reagents."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reagent_id: str
    role: str
    e01_max_co2_t_per_t: float | None = None
    e02_kinetic_run_count: int
    e02_best_co2_t_per_t_10yr: float | None = None
    e02_best_min_gain: float | None = None
    e02_not_evaluable_case_count: int
    e02_high_ionic_strength_runs: int
    e03_positive_count: int
    e03_max_carbonate_m3_per_kgw: float | None = None


class Gate0Evaluation(BaseModel):
    """Overall Stage 0 Gate 0 verdict and supporting per-reagent metrics (SPEC §7.4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: bool
    verdict: str
    passed_at_2yr: bool
    pore_pressure_base_pa: float
    temp_min_k: float
    temp_max_k: float
    min_gain_threshold: float
    horizon_s: float
    qualifying_waste_reagents: tuple[str, ...]
    waste_summaries: tuple[WasteGate0Summary, ...]
    control_summaries: tuple[ControlSanitySummary, ...]


@dataclass(frozen=True)
class Stage0ReportResult:
    """Outputs generated by ``render_stage0``."""

    report_path: Path
    figures_dir: Path
    figure_paths: dict[str, tuple[Path, Path]]
    manifests_json_path: Path
    run_index_path: Path
    csv_paths: dict[str, Path]
    gate0: Gate0Evaluation


def _finite_float_or_none(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    num = float(value)
    return num if math.isfinite(num) else None


def _str_or_none(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    return text if text else None


def _effective_2yr_gain(row: pd.Series) -> float | None:
    """Return net solid-volume gain achieved within the 2-year Gate 0 window (peak by 2 yr)."""
    peak = _finite_float_or_none(row.get("peak_gain_by_2yr"))
    at_2yr = _finite_float_or_none(row.get("delta_solid_volume_frac_at_2yr"))
    if peak is not None and at_2yr is not None:
        return max(peak, at_2yr)
    return peak if peak is not None else at_2yr


def clamp_note_count(warnings: str) -> int:
    """Count T0.10a clamp notes ("Suspected/Possible hidden CVODE clamp") in manifest warnings."""
    return sum(CLAMP_NOTE_MARKER in line for line in warnings.splitlines())


def _case_key(row: pd.Series) -> tuple[Any, ...]:
    """SPEC §7.4 pairing key: reagent, temperature, pressure, particle size, redox, multiplier."""
    multiplier = _finite_float_or_none(row.get("primary_rate_multiplier"))
    return (
        row["reagent_id"],
        round(float(row["temperature_k"]), 3),
        round(float(row["pressure_pa"])),
        round(float(row["particle_diameter_m"]) * M_TO_MICROMETRE, 3),
        row["redox"],
        round(1.0 if multiplier is None else multiplier, 6),
    )


def _kinetic_arm(rows: pd.DataFrame, seed_mol_per_kgw: float | None) -> pd.Series | None:
    """Pick the kinetic arm: the registry growth seed first, then an unseeded run (T0.10h)."""
    if rows.empty:
        return None
    seeds = pd.to_numeric(
        rows.get("carbonate_seed_mol_per_kgw", pd.Series(index=rows.index, dtype=float)),
        errors="coerce",
    )
    if seed_mol_per_kgw is not None:
        at_seed = rows.loc[(seeds - seed_mol_per_kgw).abs() <= 1e-9 * seed_mol_per_kgw]
        if not at_seed.empty:
            return at_seed.iloc[0]
    unseeded = rows.loc[seeds.isna() | (seeds == 0.0)]
    return unseeded.iloc[0] if not unseeded.empty else None


def pair_e02_cases(e02: pd.DataFrame, seed_mol_per_kgw: float | None = None) -> pd.DataFrame:
    """Pair each E0.2 case's kinetic and equilibrium arms and apply the SPEC §7.4 minimum.

    ``status`` is ``evaluated``; ``not evaluable`` when an arm carries clamp notes (T0.10a); or
    ``not evaluated`` when an arm is missing (a failed or timed-out run). ``min_gain`` uses each
    arm's gain within 2 years (peak by 2 yr), as the T0.10g/T0.10h gate tables did;
    ``min_gain_at_2yr`` uses the values at 2 years, reported beside it.
    """
    columns = [
        "reagent_id",
        "temperature_k",
        "pressure_pa",
        "particle_diameter_m",
        "redox",
        "primary_rate_multiplier",
        "kinetic_seed_mol_per_kgw",
        "kinetic_gain",
        "equilibrium_gain",
        "kinetic_gain_at_2yr",
        "equilibrium_gain_at_2yr",
        "min_gain",
        "min_gain_at_2yr",
        "clamp_notes",
        "status",
        "kinetic_scenario_id",
        "kinetic_run_key",
        "kinetic_manifest_path",
        "equilibrium_scenario_id",
        "equilibrium_run_key",
    ]
    if e02.empty or "precipitation_model" not in e02.columns:
        return pd.DataFrame(columns=columns)
    keyed = e02.assign(_key=[_case_key(row) for _, row in e02.iterrows()])
    out: list[dict[str, Any]] = []
    for _, rows in keyed.groupby("_key", sort=True):
        kin = _kinetic_arm(rows.loc[rows["precipitation_model"] == "kinetic"], seed_mol_per_kgw)
        eq_rows = rows.loc[rows["precipitation_model"] == "equilibrium"]
        eq = eq_rows.iloc[0] if not eq_rows.empty else None
        if kin is None and eq is None:
            continue  # only kinetic runs at other seeds (T0.10h sensitivity)
        ref = kin if kin is not None else eq
        assert ref is not None
        arms = [arm for arm in (kin, eq) if arm is not None]
        notes = sum(int(_finite_float_or_none(arm.get("clamp_notes")) or 0) for arm in arms)
        k_gain = _effective_2yr_gain(kin) if kin is not None else None
        e_gain = _effective_2yr_gain(eq) if eq is not None else None
        k_at = (
            _finite_float_or_none(kin.get("delta_solid_volume_frac_at_2yr"))
            if kin is not None
            else None
        )
        e_at = (
            _finite_float_or_none(eq.get("delta_solid_volume_frac_at_2yr"))
            if eq is not None
            else None
        )
        if kin is None or eq is None or k_gain is None or e_gain is None:
            status = "not evaluated"
        elif notes:
            status = "not evaluable"
        else:
            status = "evaluated"
        evaluated = status == "evaluated"
        multiplier = _finite_float_or_none(ref.get("primary_rate_multiplier"))
        out.append(
            {
                "reagent_id": ref["reagent_id"],
                "temperature_k": float(ref["temperature_k"]),
                "pressure_pa": float(ref["pressure_pa"]),
                "particle_diameter_m": float(ref["particle_diameter_m"]),
                "redox": ref["redox"],
                "primary_rate_multiplier": 1.0 if multiplier is None else multiplier,
                "kinetic_seed_mol_per_kgw": (
                    _finite_float_or_none(kin.get("carbonate_seed_mol_per_kgw"))
                    if kin is not None
                    else None
                ),
                "kinetic_gain": k_gain,
                "equilibrium_gain": e_gain,
                "kinetic_gain_at_2yr": k_at,
                "equilibrium_gain_at_2yr": e_at,
                "min_gain": min(k_gain, e_gain) if evaluated else None,  # type: ignore[type-var]
                "min_gain_at_2yr": (
                    min(k_at, e_at) if evaluated and k_at is not None and e_at is not None else None
                ),
                "clamp_notes": notes,
                "status": status,
                "kinetic_scenario_id": _str_or_none(kin.get("scenario_id"))
                if kin is not None
                else None,
                "kinetic_run_key": _str_or_none(kin.get("run_key")) if kin is not None else None,
                "kinetic_manifest_path": (
                    _str_or_none(kin.get("manifest_path")) if kin is not None else None
                ),
                "equilibrium_scenario_id": (
                    _str_or_none(eq.get("scenario_id")) if eq is not None else None
                ),
                "equilibrium_run_key": _str_or_none(eq.get("run_key")) if eq is not None else None,
            }
        )
    return pd.DataFrame(out, columns=columns)


def _in_gate_window(pairs: pd.DataFrame, base_pressure_pa: float) -> pd.Series:
    temps = pd.to_numeric(pairs["temperature_k"], errors="coerce")
    press = pd.to_numeric(pairs["pressure_pa"], errors="coerce")
    return (
        (temps >= GATE0_TEMP_MIN_K - 1e-6)
        & (temps <= GATE0_TEMP_MAX_K + 1e-6)
        & ((press - base_pressure_pa).abs() <= max(1.0, base_pressure_pa * 1e-6))
    )


def _passes(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce") >= GATE0_MIN_DELTA_SOLID_VOLUME_FRAC


def evaluate_gate0(
    e01: pd.DataFrame,
    e02: pd.DataFrame,
    e03: pd.DataFrame,
    registry: Registry,
    reagents: ReagentLibrary,
) -> Gate0Evaluation:
    """Evaluate SPEC §7.4 Gate 0: min(kinetic, equilibrium) 2-year gain ≥ 10% per E0.2 case.

    E0.3 is reported, not gated (SPEC §7.4); it feeds only the control summaries here.
    """
    base_pressure_pa = float(registry.value("pore_pressure_base"))
    seed = (
        _finite_float_or_none(registry.value(SEED_PARAMETER_ID))
        if SEED_PARAMETER_ID in registry
        else None
    )
    pairs = pair_e02_cases(e02, seed)
    window = pairs.loc[_in_gate_window(pairs, base_pressure_pa)] if not pairs.empty else pairs

    waste_ids = [
        rid
        for rid in list(WASTE_REAGENT_ORDER)
        + [r for r in reagents.ids() if r not in WASTE_REAGENT_ORDER]
        if rid in reagents and reagents.get(rid).role == "waste"
    ]
    non_waste_ids = [
        rid
        for rid in list(CONTROL_REAGENT_ORDER)
        + ["lime"]
        + [r for r in reagents.ids() if r not in (*CONTROL_REAGENT_ORDER, "lime")]
        if rid in reagents and reagents.get(rid).role in ("control", "additive")
    ]

    waste_summaries: list[WasteGate0Summary] = []
    for rid in waste_ids:
        sub = window.loc[window["reagent_id"] == rid] if not window.empty else window
        evaluated = sub.loc[sub["status"] == "evaluated"] if not sub.empty else sub
        passing = int(_passes(evaluated["min_gain"]).sum()) if not evaluated.empty else 0
        passing_at = int(_passes(evaluated["min_gain_at_2yr"]).sum()) if not evaluated.empty else 0
        best = (
            evaluated.loc[pd.to_numeric(evaluated["min_gain"]).idxmax()]
            if not evaluated.empty
            else None
        )

        def _best(field: str, best: pd.Series | None = best) -> Any:
            return None if best is None else best[field]

        waste_summaries.append(
            WasteGate0Summary(
                reagent_id=rid,
                role=reagents.get(rid).role,
                passed=passing > 0,
                passed_at_2yr=passing_at > 0,
                window_case_count=len(sub),
                evaluated_case_count=len(evaluated),
                not_evaluable_case_count=int((sub["status"] == "not evaluable").sum())
                if not sub.empty
                else 0,
                not_evaluated_case_count=int((sub["status"] == "not evaluated").sum())
                if not sub.empty
                else 0,
                passing_case_count=passing,
                passing_case_count_at_2yr=passing_at,
                best_min_gain=_finite_float_or_none(_best("min_gain")),
                best_min_gain_at_2yr=_finite_float_or_none(_best("min_gain_at_2yr")),
                best_kinetic_gain=_finite_float_or_none(_best("kinetic_gain")),
                best_equilibrium_gain=_finite_float_or_none(_best("equilibrium_gain")),
                best_temperature_k=_finite_float_or_none(_best("temperature_k")),
                best_redox=_str_or_none(_best("redox")),
                best_particle_diameter_m=_finite_float_or_none(_best("particle_diameter_m")),
                best_kinetic_scenario_id=_str_or_none(_best("kinetic_scenario_id")),
                best_kinetic_run_key=_str_or_none(_best("kinetic_run_key")),
                best_kinetic_manifest_path=_str_or_none(_best("kinetic_manifest_path")),
                best_equilibrium_scenario_id=_str_or_none(_best("equilibrium_scenario_id")),
                best_equilibrium_run_key=_str_or_none(_best("equilibrium_run_key")),
            )
        )

    control_summaries: list[ControlSanitySummary] = []
    for rid in non_waste_ids:
        e01_max: float | None = None
        if not e01.empty and {"reagent_id", "final_co2_mineralised_t_per_t"} <= set(e01.columns):
            e01_sub = pd.to_numeric(
                e01.loc[e01["reagent_id"] == rid, "final_co2_mineralised_t_per_t"],
                errors="coerce",
            ).dropna()
            if not e01_sub.empty:
                e01_max = float(e01_sub.max())

        e02_kin = (
            e02.loc[(e02["reagent_id"] == rid) & (e02["precipitation_model"] == "kinetic")]
            if not e02.empty and {"reagent_id", "precipitation_model"} <= set(e02.columns)
            else pd.DataFrame()
        )
        best_co2_10yr: float | None = None
        high_i_count = 0
        if not e02_kin.empty:
            if "final_co2_mineralised_t_per_t" in e02_kin.columns:
                co2_vals = pd.to_numeric(e02_kin["final_co2_mineralised_t_per_t"], errors="coerce")
                if co2_vals.notna().any():
                    best_co2_10yr = float(co2_vals.max())
            if "high_ionic_strength_warning" in e02_kin.columns:
                high_i_count = int(e02_kin["high_ionic_strength_warning"].fillna(False).sum())
        own = pairs.loc[pairs["reagent_id"] == rid] if not pairs.empty else pairs
        own_eval = own.loc[own["status"] == "evaluated"] if not own.empty else own
        best_min = float(pd.to_numeric(own_eval["min_gain"]).max()) if not own_eval.empty else None

        e03_pos = 0
        e03_max_carb: float | None = None
        if not e03.empty and {"reagent_id", "precipitated_carbonate_volume_m3_per_kgw"} <= set(
            e03.columns
        ):
            e03_vals = pd.to_numeric(
                e03.loc[e03["reagent_id"] == rid, "precipitated_carbonate_volume_m3_per_kgw"],
                errors="coerce",
            ).dropna()
            if not e03_vals.empty:
                e03_pos = int((e03_vals > 0.0).sum())
                e03_max_carb = float(e03_vals.max())

        control_summaries.append(
            ControlSanitySummary(
                reagent_id=rid,
                role=reagents.get(rid).role,
                e01_max_co2_t_per_t=e01_max,
                e02_kinetic_run_count=len(e02_kin),
                e02_best_co2_t_per_t_10yr=best_co2_10yr,
                e02_best_min_gain=best_min,
                e02_not_evaluable_case_count=(
                    int((own["status"] != "evaluated").sum()) if not own.empty else 0
                ),
                e02_high_ionic_strength_runs=high_i_count,
                e03_positive_count=e03_pos,
                e03_max_carbonate_m3_per_kgw=e03_max_carb,
            )
        )

    qualifying = tuple(w.reagent_id for w in waste_summaries if w.passed)
    passed = bool(qualifying)
    return Gate0Evaluation(
        passed=passed,
        verdict="PASS" if passed else "FAIL",
        passed_at_2yr=any(w.passed_at_2yr for w in waste_summaries),
        pore_pressure_base_pa=base_pressure_pa,
        temp_min_k=GATE0_TEMP_MIN_K,
        temp_max_k=GATE0_TEMP_MAX_K,
        min_gain_threshold=GATE0_MIN_DELTA_SOLID_VOLUME_FRAC,
        horizon_s=GATE0_EVALUATION_TIME_S,
        qualifying_waste_reagents=qualifying,
        waste_summaries=tuple(waste_summaries),
        control_summaries=tuple(control_summaries),
    )


def calibrated_gate_pairs(
    e02_calibration: pd.DataFrame, registry: Registry, reagents: ReagentLibrary
) -> pd.DataFrame:
    """Gate 0 pairs at the calibrated rate multipliers from the T0.10g/T0.10h sweeps."""
    seed = (
        _finite_float_or_none(registry.value(SEED_PARAMETER_ID))
        if SEED_PARAMETER_ID in registry
        else None
    )
    pairs = pair_e02_cases(e02_calibration, seed)
    if pairs.empty:
        return pairs
    keep = (
        pairs["primary_rate_multiplier"].apply(
            lambda m: any(math.isclose(m, c, rel_tol=1e-9) for c in CALIBRATED_RATE_MULTIPLIERS)
        )
        & pairs["reagent_id"].apply(lambda r: r in reagents and reagents.get(r).role == "waste")
        & _in_gate_window(pairs, float(registry.value("pore_pressure_base")))
    )
    return pairs.loc[keep].sort_values(
        ["reagent_id", "primary_rate_multiplier", "temperature_k"], ascending=[True, False, True]
    )


def _read_sweep(results: Path, sweep_id: str) -> tuple[SweepManifest, pd.DataFrame]:
    sweep_dir = results / "stage0" / "sweeps" / sweep_id
    manifest = SweepManifest.model_validate_json(
        (sweep_dir / "sweep_manifest.json").read_text(encoding="utf-8")
    )
    table = pd.read_parquet(sweep_dir / "sweep_summary.parquet")
    successful = set(table["run_key"]) if "run_key" in table.columns else set()
    failed = {row.run_key for row in manifest.failures}
    if (
        manifest.sweep_id != sweep_id
        or len(table) != manifest.succeeded_count
        or len(failed) != manifest.failed_count
        or successful & failed
        or successful | failed != set(manifest.run_keys)
        or len(successful) + len(failed) != manifest.total_scenarios
    ):
        raise ValueError(f"Sweep summary and manifest disagree for {sweep_id}")
    return manifest, table


def _save_figure(figure: Figure, figures: Path, stem: str) -> tuple[Path, Path]:
    png_path = figures / f"{stem}.png"
    svg_path = figures / f"{stem}.svg"
    figure.savefig(png_path, dpi=180)
    figure.savefig(svg_path, metadata={"Date": None})
    plt.close(figure)
    return png_path, svg_path


def _trace_record(
    figure_id: str,
    png_path: Path,
    svg_path: Path,
    reports_dir: Path,
    sweeps: tuple[str, ...],
    rows_list: list[pd.DataFrame],
) -> dict[str, Any]:
    pairs: dict[str, str] = {}
    for df in rows_list:
        if df.empty or "run_key" not in df.columns:
            continue
        has_mp = "manifest_path" in df.columns
        for _, row in df.iterrows():
            key = _str_or_none(row.get("run_key"))
            mp = _str_or_none(row.get("manifest_path")) if has_mp else None
            if key is not None and mp is not None:
                pairs[key] = mp
    sorted_keys = sorted(pairs)
    return {
        "figure_id": figure_id,
        "png_path": png_path.relative_to(reports_dir).as_posix(),
        "svg_path": svg_path.relative_to(reports_dir).as_posix(),
        "sweeps": list(sweeps),
        "run_count": len(sorted_keys),
        "run_keys": sorted_keys,
        "manifest_paths": [pairs[k] for k in sorted_keys],
    }


def _plot_carbonation(
    equilibrium: pd.DataFrame,
    kinetic: pd.DataFrame,
    figures: Path,
    base_pressure_pa: float,
) -> tuple[Path, Path, list[pd.DataFrame]]:
    fig, axes = plt.subplots(2, 1, figsize=(11, 9), layout="constrained")
    used_rows: list[pd.DataFrame] = []

    if not equilibrium.empty:
        press_vals = pd.to_numeric(equilibrium["pressure_pa"], errors="coerce")
        ratio_vals = pd.to_numeric(equilibrium["solid_water_ratio"], errors="coerce")
        eq_slice = equilibrium.loc[
            ((press_vals - base_pressure_pa).abs() <= max(1.0, base_pressure_pa * 1e-6))
            & ((ratio_vals - 1.0).abs() <= 1e-6)
        ].sort_values("temperature_k")
        if eq_slice.empty:
            eq_slice = equilibrium.sort_values("temperature_k")
        used_rows.append(eq_slice)
        for rid, rows in eq_slice.groupby("reagent_id", sort=False):
            axes[0].plot(
                rows["temperature_k"] - ZERO_CELSIUS_OFFSET_K,
                rows["final_co2_mineralised_t_per_t"],
                marker="o",
                color=REAGENT_COLOURS.get(str(rid)),
                label=REAGENT_LABELS.get(str(rid), str(rid)),
            )
    axes[0].set(
        title=(
            f"E0.1 equilibrium CO₂ uptake at {base_pressure_pa / PA_PER_MPA:g} MPa "
            "and 1 kg solids per kg water"
        ),
        xlabel="Temperature (°C)",
        ylabel="Net mineralised CO₂ (t/t reagent)",
        ylim=(-0.04, 0.72),
    )
    axes[0].legend(ncols=4, fontsize=9, loc="upper center")

    ordered_reagents = [
        rid
        for rid in (
            "bof_slag",
            "fly_ash_c",
            "fly_ash_f",
            "bayer_red_mud",
            "lime",
            "basalt",
            "olivine",
        )
        if not kinetic.empty and rid in set(kinetic["reagent_id"])
    ]
    if not kinetic.empty and ordered_reagents:
        press_k = pd.to_numeric(kinetic["pressure_pa"], errors="coerce")
        temp_k = pd.to_numeric(kinetic["temperature_k"], errors="coerce")
        kin_window = kinetic.loc[
            (temp_k >= GATE0_TEMP_MIN_K - 1e-6)
            & (temp_k <= GATE0_TEMP_MAX_K + 1e-6)
            & ((press_k - base_pressure_pa).abs() <= max(1.0, base_pressure_pa * 1e-6))
        ].copy()
        if kin_window.empty:
            kin_window = kinetic.copy()
        used_rows.append(kin_window)
        for mode, colour, marker, offset in (
            ("kinetic", "#196d85", "o", -0.14),
            ("equilibrium", "#b54e28", "^", 0.14),
        ):
            for i, rid in enumerate(ordered_reagents):
                rows = kin_window.loc[
                    (kin_window["reagent_id"] == rid) & (kin_window["precipitation_model"] == mode)
                ]
                gains = [_effective_2yr_gain(row) for _, row in rows.iterrows()]
                vals = [100.0 * g for g in gains if g is not None]
                if vals:
                    axes[1].scatter(
                        [i + offset] * len(vals),
                        vals,
                        color=colour,
                        marker=marker,
                        alpha=0.65,
                        s=28,
                        label=mode if i == 0 else None,
                    )
    axes[1].axhline(
        100.0 * GATE0_MIN_DELTA_SOLID_VOLUME_FRAC,
        ls="--",
        color="#373737",
        lw=1.2,
        label="Proposed Gate 0 threshold (+10%)",
    )
    axes[1].axhline(0.0, ls=":", color="#888888", lw=0.9)
    axes[1].set_xticks(
        range(len(ordered_reagents)), [REAGENT_LABELS.get(rid, rid) for rid in ordered_reagents]
    )
    axes[1].set(
        title=(
            "E0.2 peak net solid-volume change within 2 years at 150–221.5 °C "
            f"and {base_pressure_pa / PA_PER_MPA:g} MPa"
        ),
        ylabel="Net solid-volume change (%)",
    )
    axes[1].legend(ncols=3, fontsize=9)
    for axis in axes:
        axis.grid(axis="y", alpha=0.25)

    png_path, svg_path = _save_figure(fig, figures, "stage0-carbonation")
    return png_path, svg_path, used_rows


def _plot_kinetics_timeseries(
    kinetic: pd.DataFrame,
    ts_by_run_key: dict[str, pd.DataFrame],
    gate0: Gate0Evaluation,
    figures: Path,
) -> tuple[Path, Path, list[pd.DataFrame]]:
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2), layout="constrained")
    used_rows: list[pd.DataFrame] = []
    two_yr_days = GATE0_EVALUATION_TIME_S / SECONDS_PER_DAY

    if not kinetic.empty:
        # Panel A: kinetic trajectories at 150 °C (423.15 K), anoxic, 10 µm (or fallback slice).
        target_t = 423.15
        if (kinetic["temperature_k"] == target_t).any():
            panel_a_df = kinetic.loc[
                (kinetic["temperature_k"] == target_t)
                & (kinetic["precipitation_model"] == "kinetic")
                & (kinetic["redox"] == "anoxic")
                & (kinetic["particle_diameter_m"] == 1.0e-5)
            ]
        else:
            panel_a_df = kinetic.loc[kinetic["precipitation_model"] == "kinetic"]
        if panel_a_df.empty:
            panel_a_df = kinetic
        plotted_rids: set[str] = set()
        plotted_a_rows: list[pd.Series] = []
        for rid in (
            "bof_slag",
            "fly_ash_c",
            "fly_ash_f",
            "bayer_red_mud",
            "lime",
            "olivine",
            "basalt",
        ):
            sub = panel_a_df.loc[panel_a_df["reagent_id"] == rid]
            if sub.empty:
                continue
            row_a = sub.iloc[0]
            rk = str(row_a["run_key"])
            ts = ts_by_run_key.get(rk)
            if ts is None or ts.empty:
                continue
            axes[0].plot(
                ts["time_s"] / SECONDS_PER_DAY,
                100.0 * ts["delta_solid_volume_frac"],
                marker=".",
                lw=1.8,
                color=REAGENT_COLOURS.get(rid),
                label=REAGENT_LABELS.get(rid, rid),
            )
            plotted_rids.add(rid)
            plotted_a_rows.append(row_a)
        if plotted_a_rows:
            used_rows.append(pd.DataFrame(plotted_a_rows))

        axes[0].axvline(
            two_yr_days, ls="--", color="#373737", lw=1.1, label="2-year Gate 0 horizon"
        )
        axes[0].axhline(
            100.0 * GATE0_MIN_DELTA_SOLID_VOLUME_FRAC,
            ls=":",
            color="#373737",
            lw=1.1,
            label="+10% threshold",
        )
        axes[0].set(
            title="E0.2 kinetic solid-volume evolution (150 °C, anoxic, 10 µm)",
            xlabel="Reaction time (days)",
            ylabel="Net solid-volume change (%)",
            xscale="log",
        )
        if plotted_rids:
            axes[0].legend(fontsize=8, loc="lower center", bbox_to_anchor=(0.56, 0.14), ncols=2)

        # Panel B: Temperature & particle-diameter sensitivity for leading waste reagent.
        lead_waste = next(
            (w.reagent_id for w in gate0.waste_summaries if w.passed),
            gate0.waste_summaries[0].reagent_id if gate0.waste_summaries else None,
        )
        if lead_waste is None and not kinetic.empty:
            lead_waste = str(kinetic.iloc[0]["reagent_id"])

        panel_b_df = pd.DataFrame()
        if lead_waste is not None:
            panel_b_df = kinetic.loc[
                (kinetic["reagent_id"] == lead_waste)
                & (kinetic["precipitation_model"] == "kinetic")
                & (kinetic["redox"] == "anoxic")
                & (kinetic["temperature_k"] >= GATE0_TEMP_MIN_K - 1e-6)
            ].sort_values(["temperature_k", "particle_diameter_m"])
            if panel_b_df.empty:
                panel_b_df = kinetic.loc[
                    (kinetic["reagent_id"] == lead_waste)
                    & (kinetic["precipitation_model"] == "kinetic")
                ]

        temps = sorted(panel_b_df["temperature_k"].unique()) if not panel_b_df.empty else []
        diams = sorted(panel_b_df["particle_diameter_m"].unique()) if not panel_b_df.empty else []
        temp_colours = {
            t: c for t, c in zip(temps, ("#196d85", "#d96b27", "#7d5ba6", "#2e8b57"), strict=False)
        }
        diam_ls = {1.0e-5: "-", 5.0e-5: "--", 2.0e-4: ":"}
        has_b_lines = False
        plotted_b_rows: list[pd.Series] = []
        for _, row in panel_b_df.iterrows():
            t_k = float(row["temperature_k"])
            d_m = float(row["particle_diameter_m"])
            if d_m not in (1.0e-5, 2.0e-4) and len(diams) > 2:
                continue
            rk = str(row["run_key"])
            ts = ts_by_run_key.get(rk)
            if ts is None or ts.empty:
                continue
            axes[1].plot(
                ts["time_s"] / SECONDS_PER_DAY,
                100.0 * ts["delta_solid_volume_frac"],
                lw=1.7,
                ls=diam_ls.get(d_m, "-."),
                color=temp_colours.get(t_k, "#196d85"),
                label=f"{t_k - ZERO_CELSIUS_OFFSET_K:g} °C, {d_m * M_TO_MICROMETRE:g} µm",
            )
            plotted_b_rows.append(row)
            has_b_lines = True
        if plotted_b_rows:
            used_rows.append(pd.DataFrame(plotted_b_rows))
        axes[1].axvline(two_yr_days, ls="--", color="#373737", lw=1.1)
        axes[1].axhline(100.0 * GATE0_MIN_DELTA_SOLID_VOLUME_FRAC, ls=":", color="#373737", lw=1.1)
        lead_title = REAGENT_LABELS.get(lead_waste or "", lead_waste or "Lead reagent")
        axes[1].set(
            title=f"{lead_title}: temperature & particle-size effect (anoxic kinetic)",
            xlabel="Reaction time (days)",
            ylabel="Net solid-volume change (%)",
            xscale="log",
        )
        if has_b_lines:
            axes[1].legend(fontsize=8, ncols=2, loc="best")

    for axis in axes:
        axis.grid(True, which="major", alpha=0.25)

    png_path, svg_path = _save_figure(fig, figures, "stage0-kinetics-timeseries")
    return png_path, svg_path, used_rows


def _plot_thermal(
    heating: pd.DataFrame,
    cooling: pd.DataFrame,
    figures: Path,
) -> tuple[Path, Path, list[pd.DataFrame]]:
    fig, axes = plt.subplots(2, 1, figsize=(10.5, 8.2), layout="constrained")
    used_rows: list[pd.DataFrame] = []

    if not heating.empty:
        used_rows.append(heating)
        labels = {rid: i for i, rid in enumerate(heating["reagent_id"].unique())}
        ta_median = float(heating["temp_a_k"].median())
        for temp, rows in heating.groupby("temp_a_k"):
            axes[0].scatter(
                rows["reagent_id"].map(labels) + (float(temp) - ta_median) / 90.0,
                M3_TO_CM3 * rows["precipitated_carbonate_volume_m3_per_kgw"],
                label=f"$T_A$ = {float(temp) - ZERO_CELSIUS_OFFSET_K:g} °C",
                alpha=0.82,
            )
        axes[0].set_xticks(list(labels.values()), [REAGENT_LABELS.get(rid, rid) for rid in labels])
    axes[0].set(
        title="E0.3 retrograde carbonate precipitation on heating separated donor brine",
        ylabel="Precipitated carbonate (cm³/kg water)",
    )

    if not cooling.empty:
        used_rows.append(cooling)
        for temp, rows in cooling.groupby("temp_b_k"):
            ordered = rows.sort_values("temp_a_k")
            axes[1].plot(
                ordered["temp_a_k"] - ZERO_CELSIUS_OFFSET_K,
                M3_TO_CM3 * ordered["precipitated_silica_volume_m3_per_kgw"],
                marker="o",
                label=f"$T_B$ = {float(temp) - ZERO_CELSIUS_OFFSET_K:g} °C",
            )
    axes[1].set(
        title="E0.4 silica precipitation on cooling host-equilibrated zone B fluid",
        xlabel="Final zone A temperature $T_A$ (°C)",
        ylabel="Precipitated silica (cm³/kg water)",
        ylim=(0.065, 0.142),
    )
    for axis in axes:
        handles, _ = axis.get_legend_handles_labels()
        if handles:
            axis.legend(ncols=3, fontsize=9, loc="upper right" if axis is axes[1] else "upper left")
        axis.grid(axis="y", alpha=0.25)

    png_path, svg_path = _save_figure(fig, figures, "stage0-thermal-steps")
    return png_path, svg_path, used_rows


def _plot_trace(
    kinetic: pd.DataFrame,
    figures: Path,
) -> tuple[Path, Path, list[pd.DataFrame]]:
    elements = ("Cr", "V", "Ni", "As", "Se")
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.2), layout="constrained")
    used_rows: list[pd.DataFrame] = []

    for axis, waste in zip(axes.flat, WASTE_REAGENT_ORDER, strict=True):
        has_points = False
        for redox, (colour, marker) in REDOX_STYLES.items():
            if kinetic.empty:
                rows = pd.DataFrame()
            else:
                rows = kinetic.loc[
                    (kinetic["reagent_id"] == waste)
                    & (kinetic["redox"] == redox)
                    & (kinetic["precipitation_model"] == "kinetic")
                ]
            if not rows.empty:
                used_rows.append(rows)
            offset = -0.13 if redox == "anoxic" else 0.13
            added_redox_label = False
            for i, element in enumerate(elements):
                col = f"max_{element.lower()}_mol_per_kgw"
                if rows.empty or col not in rows.columns:
                    continue
                values = pd.to_numeric(rows[col], errors="coerce").dropna()
                positive = values[values > 0.0]
                if not positive.empty:
                    axis.scatter(
                        [i + offset] * len(positive),
                        positive,
                        c=colour,
                        marker=marker,
                        alpha=0.70,
                        s=26,
                        label=redox if not added_redox_label else None,
                    )
                    added_redox_label = True
                    has_points = True
        axis.set_xticks(range(len(elements)), elements)
        if has_points:
            axis.set(
                title=REAGENT_LABELS.get(waste, waste),
                yscale="log",
                ylabel="Peak aqueous (mol/kg water)",
            )
            handles, labels = axis.get_legend_handles_labels()
            dedup = dict(zip(labels, handles, strict=True))
            if dedup:
                axis.legend(dedup.values(), dedup.keys(), fontsize=9)
        else:
            axis.set(
                title=f"{REAGENT_LABELS.get(waste, waste)} (no positive E0.5 values)",
                ylabel="Peak aqueous (mol/kg water)",
            )
        axis.grid(axis="y", alpha=0.25)

    png_path, svg_path = _save_figure(fig, figures, "stage0-trace-metals")
    return png_path, svg_path, used_rows


def _fmt_pct(frac: float | None, decimals: int = 2) -> str:
    return f"{100.0 * frac:+.{decimals}f}%" if frac is not None else "—"


def _fmt_temp_c_k(temp_k: float | None) -> str:
    if temp_k is None:
        return "—"
    return f"{temp_k - ZERO_CELSIUS_OFFSET_K:.1f} °C ({temp_k:.2f} K)"


def _fmt_sci(val: float | None, unit: str = "") -> str:
    if val is None:
        return "—"
    suffix = f" {unit}" if unit else ""
    return f"{val:.3e}{suffix}"


def _fmt_kg_water_per_litre(volume_m3_per_kgw: float | None) -> str:
    """Water needed to fill one litre of pore with the E0.3 deposit (SPEC §7.4)."""
    if volume_m3_per_kgw is None or volume_m3_per_kgw <= 0.0:
        return "no deposit"
    return f"{1.0 / (volume_m3_per_kgw * LITRES_PER_M3):,.0f}"


def _fmt_multiplier(value: float) -> str:
    return f"{value:g}"


def _pair_status_text(row: pd.Series) -> str:
    if row["status"] == "evaluated":
        return "**pass**" if row["min_gain"] >= GATE0_MIN_DELTA_SOLID_VOLUME_FRAC else "fail"
    if row["status"] == "not evaluable":
        return f"not evaluable ({int(row['clamp_notes'])} clamp notes)"
    return "not evaluated (arm missing)"


VALIDATION_FINDINGS: tuple[str, ...] = (
    "- **T0.10a, CVODE clamp** ([t010a.md](../docs/validation/t010a.md)). The olivine uptake "
    "collapse in the first report (`e02_kinetic_grid_0072`, 0.588 t/t at 100 days to 0.0584 t/t "
    "at 1 year) was numerical: PHREEQC's CVODE clamp emptied 12.04 mol of growing magnesite "
    "while it was still supersaturated (SI +8.44). 54 of 161 cached kinetic runs were flagged. "
    "The fix integrates new kinetic phases by backward Euler with 10 output sub-intervals per "
    "decade, and rejects any run whose clamp loses at least 10⁻³ of the initial solid volume; "
    "smaller clamp notes are logged in the manifest. This report marks every `E0.2` case with "
    "a clamp note not evaluable.",
    "- **T0.10b, sensitivity and plausibility** ([t010b.md](../docs/validation/t010b.md)). "
    "Thirty-two nucleation perturbations moved 2-year uptake by at most 0.00233 t/t. At 204 °C "
    "every volume gain stayed within 0.011 percentage points, but at 150 °C a 100-fold prefactor "
    "moved it by up to 9.59 points (olivine; BOF slag 4.51) as silica phases swapped. "
    "Uncalibrated rates overpredict laboratory uptake: "
    "basalt 0.278 t/t at 60 days against 7.5–7.6 wt% measured (more than three times higher), "
    "olivine 0.573 t/t at 14 days against 0.256–0.264 t/t (about 2.2 times). The multiplier-1 "
    "grid in §2.1 is therefore an uncalibrated prediction biased towards early uptake. These "
    "runs predate the growth seed and are quoted, not recomputed.",
    "- **T0.10c, trace-metal sinks** ([t010c.md](../docs/validation/t010c.md)). Sorption on "
    "newly formed hematite, at hydrous-ferric-oxide site density (an upper bound on capacity), "
    "cut BOF slag's median peak As to 0.096–0.114 of the no-sink value and V to 0.48–0.57, and "
    "left its oxic Cr(VI) at 0.875 and Se unchanged. Red mud's V and Ni fell about 30- to "
    "50-fold, on hematite that is recrystallised primary goethite; the fly ashes formed almost "
    "no hematite. Sorption moved 2-year volume gain by at most 0.89 points. Without a sink, "
    "oxic BOF slag reached 1.41–6.03 mmol/kgw Cr(VI) (73–314 mg/kgw) in 11 of 12 cases, while "
    "anoxic placement kept it below 2 × 10⁻¹⁶ mol/kgw, so BOF slag needs oxygen-free placement. "
    "Sorbed As, Ni and Se are upper bounds; sorbed Cr and V are not. The main-grid trace values "
    "in §6 include no sinks.",
    "- **T0.10d, former timeouts** ([t010d.md](../docs/validation/t010d.md)). The seven "
    "`E0.2` cases that exceeded the first 2,700 s limit all completed with the corrected "
    "solver and needed no case-specific solver settings.",
    "- **T0.10g, Cr and V phases and rate calibration** "
    "([t010g.md](../docs/validation/t010g.md)). In the three BOF slag cases run (150 °C; 10, 50 "
    "and 200 µm), allowing eskolaite holds dissolved Cr near 6 × 10⁻⁶ mg/kgw against no-phase "
    "peaks of 272–1,084 mg/kgw, and V₂O₄ caps V at 0.05 mg/kgw by 2 years after an early "
    "oxidised transient of 440–487 mg/kgw. With these equilibrium phases the dissolved values "
    "are lower bounds; without them they are upper bounds. The 204 °C pair was not evaluated "
    "and the full trace-phase sweep was not launched. Fitting the "
    "primary dissolution rates to olivine uptake at 14 days gives a rate multiplier of 0.027, "
    "adopted as the calibration.",
    "- **T0.10h, growth seed and basalt refit** ([t010h.md](../docs/validation/t010h.md)). A "
    "growth-area floor of 10⁻⁶ mol/kgw on new calcite and magnesite (`kin.carbonate_growth_seed`, "
    "an assumption) stops the clamp holding them at zero. Across 10⁻¹⁰ to 10⁻⁶ mol/kgw it moved "
    "2-year gain by at most 0.027 percentage points and uptake by at most 0.00054 t/t, so it is "
    "a numerical device. Every kinetic main-grid case (§2.1) carries it; §2.2 marks the "
    "calibrated arms that do not. Refitted with the seed, basalt "
    "gives a multiplier of 0.0111, 2.5 times below olivine's 0.0273. The rocks disagree, so the "
    "calibration stays 0.027; §2.2 shows 0.0111 as a sensitivity.",
)


def _build_stage0_markdown(
    *,
    manifests_by_id: dict[str, SweepManifest],
    e01: pd.DataFrame,
    e02: pd.DataFrame,
    e03: pd.DataFrame,
    e04: pd.DataFrame,
    gate0: Gate0Evaluation,
    pairs: pd.DataFrame,
    calibrated: pd.DataFrame,
    run_index: pd.DataFrame,
    absent_cases: int,
    registry: Registry,
    bib: Any,
    reagents: ReagentLibrary,
    parameter_ids: set[str],
    reagent_ids: set[str],
) -> str:
    """Render the full Stage 0 assessment and Gate 0 decision document in Canadian English."""
    window_txt = (
        f"{gate0.temp_min_k - ZERO_CELSIUS_OFFSET_K:.0f}–"
        f"{gate0.temp_max_k - ZERO_CELSIUS_OFFSET_K:.0f} °C and "
        f"{gate0.pore_pressure_base_pa / PA_PER_MPA:g} MPa"
    )
    lines: list[str] = []
    lines.append("# Stage 0 Batch Geochemistry and Gate 0 Evaluation")
    lines.append("")
    lines.append(
        "This report evaluates Stage 0 batch geochemical experiments (`E0.1`–`E0.5`) defined in "
        "[SPEC.md §7](../SPEC.md#7-stage-0--batch-geochemistry) using "
        "`PHREEQC_ThermoddemV1.10_15Dec2020.dat` paired with `thermoddem_hp_co2_overlay.dat` "
        "([ADR 0002](../docs/adr/0002-thermodynamic-database.md)). "
        "All internal calculations preserve SI units (`K`, `Pa`, `kg`, `mol`, `m`, `s`). "
        "Every metric is recomputed from each run's manifest and `selected_output` table."
    )
    lines.append("")

    # 1. Sweep completion status
    lines.append("## 1. Sweep Coverage Summary")
    lines.append("")
    lines.append(
        "| Sweep ID | Experiment | Total cases | Succeeded | Failed | Cached | Executed | Commit |"
    )
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for sid in SWEEP_IDS:
        m = manifests_by_id[sid]
        dirty = ", dirty" if m.git_dirty else ""
        lines.append(
            f"| `{sid}` | `{m.experiment}` | {m.total_scenarios} | {m.succeeded_count} | "
            f"{m.failed_count} | {m.cached_count} | {m.executed_count} | "
            f"`{m.git_commit[:7]}`{dirty} |"
        )
    lines.append("")
    if not run_index.empty:
        counts = run_index["provenance"].value_counts()
        lines.append(
            "Run provenance in [stage0-run-index.csv](stage0-run-index.csv): "
            + "; ".join(f"{name}: {int(n)}" for name, n in sorted(counts.items()))
            + ". *fresh* runs ran from the clean commit above; *cached-covered* runs are cached "
            "validation runs covered by the T0.10e reproduction check "
            "([t010e-repro.md](../docs/validation/t010e-repro.md))."
        )
        lines.append("")

    # 2. Gate 0 evaluation
    lines.append("## 2. Gate 0 Evaluation (`SPEC.md` §7.4 — Proposed Thresholds)")
    lines.append("")
    lines.append(
        "Each `E0.2` case pairs a kinetic and an equilibrium secondary-precipitation run with the "
        "same reagent, temperature, particle size and redox. Its gain is the smaller of the two "
        "arms' net solid-volume gains within two years "
        f"({gate0.horizon_s:.4g} s), and a waste passes if any case at {window_txt} reaches "
        f"{100.0 * gate0.min_gain_threshold:.0f}%. Equilibrium is a paired comparison, not a "
        "bound on volume: either arm can be the smaller. The value at exactly 2 years is shown "
        "beside it. Cases whose runs carry clamp notes are not evaluable; cases with a missing "
        "arm are not evaluated. `E0.3` is reported in §5, not gated. The G0 decision is Steve's."
    )
    lines.append("")
    lines.append("### 2.1 Uncalibrated rates (primary rate multiplier 1, main grid)")
    lines.append("")
    if gate0.passed:
        verdict = (
            f"**Verdict: {gate0.verdict}.** "
            + ", ".join(f"`{r}`" for r in gate0.qualifying_waste_reagents)
            + " reach the threshold in at least one evaluated case."
        )
    else:
        verdict = (
            f"**Verdict: {gate0.verdict}.** No waste reaches the threshold in any evaluated case."
        )
    if gate0.passed_at_2yr != gate0.passed:
        verdict += (
            f" Taking the gains at exactly 2 years instead gives "
            f"{'PASS' if gate0.passed_at_2yr else 'FAIL'}; this needs Steve's call at G0."
        )
    lines.append(verdict)
    lines.append("")
    if absent_cases:
        lines.append(
            f"**{absent_cases} `E0.2` case(s) have no completed run in either arm** and are absent "
            "from these tables; their failed runs are listed in §7."
        )
        lines.append("")
    lines.append(
        "| Waste reagent | Cases in window | Evaluated | Not evaluable | Not evaluated | "
        "Passing (within 2 yr) | Passing (at 2 yr) | Best min gain | Its kinetic | "
        "Its equilibrium | Its min at 2 yr | Gate 0 |"
    )
    lines.append(
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |"
    )
    for w in gate0.waste_summaries:
        label = REAGENT_LABELS.get(w.reagent_id, w.reagent_id)
        lines.append(
            f"| `{w.reagent_id}` ({label}) | {w.window_case_count} | {w.evaluated_case_count} | "
            f"{w.not_evaluable_case_count} | {w.not_evaluated_case_count} | "
            f"{w.passing_case_count} | {w.passing_case_count_at_2yr} | "
            f"{_fmt_pct(w.best_min_gain)} | {_fmt_pct(w.best_kinetic_gain)} | "
            f"{_fmt_pct(w.best_equilibrium_gain)} | {_fmt_pct(w.best_min_gain_at_2yr)} | "
            f"{'**PASS**' if w.passed else 'FAIL'} |"
        )
    lines.append("")
    lines.append("Best case per waste, with both arms' run keys:")
    lines.append("")
    lines.append("| Waste reagent | Conditions | Kinetic run | Equilibrium run |")
    lines.append("| --- | --- | --- | --- |")
    for w in gate0.waste_summaries:
        if w.best_kinetic_scenario_id is None:
            lines.append(f"| `{w.reagent_id}` | — | — | — |")
            continue
        d_um = (
            f"{w.best_particle_diameter_m * M_TO_MICROMETRE:g} µm"
            if w.best_particle_diameter_m is not None
            else "—"
        )
        lines.append(
            f"| `{w.reagent_id}` | {_fmt_temp_c_k(w.best_temperature_k)}, {w.best_redox}, "
            f"{d_um} | `{w.best_kinetic_scenario_id}` (`{(w.best_kinetic_run_key or '')[:12]}`) | "
            f"`{w.best_equilibrium_scenario_id}` (`{(w.best_equilibrium_run_key or '')[:12]}`) |"
        )
    lines.append("")
    lines.append(
        "> *Note:* Controls (`basalt`, `olivine`) and the additive benchmark (`lime`) are "
        "excluded from the waste-only Gate 0 decision (`SPEC.md` §7.4) and evaluated separately "
        "in §7."
    )
    lines.append("")

    lines.append("### 2.2 Calibrated rates (T0.10g and T0.10h sweeps)")
    lines.append("")
    if calibrated.empty:
        lines.append("No rate-calibration sweeps were found under the results directory.")
    else:
        lines.append(
            "The same rule at the calibrated primary-rate multipliers: 0.027 (olivine, 14 days; "
            "the adopted calibration) and 0.0111 (seeded basalt refit, 60 days; a sensitivity). "
            "All cases are 50 µm and anoxic. The kinetic arm carries the registry growth seed "
            "where such a run exists; otherwise the unseeded run is used and the seed column "
            "says so."
        )
        lines.append("")
        lines.append(
            "| Waste reagent | °C | Multiplier | Kinetic seed (`mol/kgw`) | Kinetic | Equilibrium "
            "| Min within 2 yr | Min at 2 yr | Result | Kinetic run | Equilibrium run |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |")
        for _, row in calibrated.iterrows():
            seed_txt = (
                f"{row['kinetic_seed_mol_per_kgw']:g}"
                if _finite_float_or_none(row["kinetic_seed_mol_per_kgw"])
                else "none"
            )
            lines.append(
                f"| `{row['reagent_id']}` | {row['temperature_k'] - ZERO_CELSIUS_OFFSET_K:g} | "
                f"{_fmt_multiplier(row['primary_rate_multiplier'])} | {seed_txt} | "
                f"{_fmt_pct(_finite_float_or_none(row['kinetic_gain']))} | "
                f"{_fmt_pct(_finite_float_or_none(row['equilibrium_gain']))} | "
                f"{_fmt_pct(_finite_float_or_none(row['min_gain']))} | "
                f"{_fmt_pct(_finite_float_or_none(row['min_gain_at_2yr']))} | "
                f"{_pair_status_text(row)} | `{row['kinetic_scenario_id']}` | "
                f"`{row['equilibrium_scenario_id']}` |"
            )
    lines.append("")

    # 3. Validation findings
    lines.append("## 3. Validation Findings Since the First Stage 0 Report (T0.10a–T0.10h)")
    lines.append("")
    lines.append(
        "Numbers in this section are quoted from the linked validation reports, whose runs are "
        "mostly at older run keys. §2 recomputes the gate-relevant ones from current runs."
    )
    lines.append("")
    lines.extend(VALIDATION_FINDINGS)
    lines.append("")

    # 4. Carbonation capacity, kinetics, and Q0.1 / Q0.2 / Q0.6
    lines.append("## 4. CO₂ Uptake, Solid-Volume Gain, and Reaction Rates (Q0.1, Q0.2, Q0.6)")
    lines.append("")
    lines.append(
        "Figure 1 compares thermodynamic carbonation capacity across the `E0.1` equilibrium sweep "
        "with two-year solid-volume changes across the paired `E0.2` kinetic and equilibrium "
        "runs. Figure 2 resolves full kinetic trajectories from 1 s to 10 yr."
    )
    lines.append("")
    if not e01.empty:
        eq_slice = e01.loc[
            (pd.to_numeric(e01["pressure_pa"], errors="coerce") == gate0.pore_pressure_base_pa)
            & (pd.to_numeric(e01["solid_water_ratio"], errors="coerce") == 1.0)
        ]
        if not eq_slice.empty:
            lines.append(
                f"| Reagent | `E0.1` max CO₂ uptake (`t/t`) at "
                f"{gate0.pore_pressure_base_pa / PA_PER_MPA:g} MPa, 1:1 | "
                "`E0.1` max net ΔV/V₀ | `E0.2` best min(kinetic, equilibrium) 2-yr gain, "
                "any temperature | "
                "`E0.2` cases not evaluable or not evaluated | High-I runs (>1 mol/kgw) |"
            )
            lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
            for rid in (
                "bof_slag",
                "fly_ash_c",
                "fly_ash_f",
                "bayer_red_mud",
                "lime",
                "basalt",
                "olivine",
                "host_granitoid",
            ):
                if rid not in set(eq_slice["reagent_id"]):
                    continue
                s1 = eq_slice.loc[eq_slice["reagent_id"] == rid]
                co2_eq = float(s1["final_co2_mineralised_t_per_t"].max())
                dv_eq = float(s1["final_delta_solid_volume_frac"].max())
                own = pairs.loc[pairs["reagent_id"] == rid] if not pairs.empty else pairs
                ok = own.loc[own["status"] == "evaluated"] if not own.empty else own
                best = float(pd.to_numeric(ok["min_gain"]).max()) if not ok.empty else None
                s2 = (
                    e02.loc[(e02["reagent_id"] == rid) & (e02["precipitation_model"] == "kinetic")]
                    if not e02.empty
                    else pd.DataFrame()
                )
                hi_i = int(s2["high_ionic_strength_warning"].sum()) if not s2.empty else 0
                lines.append(
                    f"| `{rid}` | {co2_eq:.4f} | {_fmt_pct(dv_eq)} | {_fmt_pct(best)} | "
                    f"{len(own) - len(ok)} | {hi_i} |"
                )
            lines.append("")

    lines.append(
        "![E0.1 equilibrium uptake and E0.2 two-year volume change](figures/stage0-carbonation.png)"
    )
    lines.append("")
    lines.append(
        "Figure 1. Top: `E0.1` equilibrium CO₂ mineralisation at 25 MPa and 1 kg reagent per kg "
        "water. Bottom: `E0.2` peak net solid-volume change within two years for kinetic and "
        "equilibrium secondary precipitation at 150–221.5 °C (all runs, including any not "
        "evaluable). "
        "[SVG](figures/stage0-carbonation.svg) · [E0.1 CSV](stage0-E0.1.csv) · "
        "[E0.2 CSV](stage0-E0.2.csv)"
    )
    lines.append("")
    lines.append(
        "![E0.2 kinetic solid-volume evolution over time](figures/stage0-kinetics-timeseries.png)"
    )
    lines.append("")
    lines.append(
        "Figure 2. `E0.2` kinetic time series showing net solid-volume change from 1 s to 10 yr "
        "(3.156×10⁸ s) with the proposed 2-year (+10%) Gate 0 evaluation mark. "
        "[SVG](figures/stage0-kinetics-timeseries.svg)"
    )
    lines.append("")

    # 5. Thermal focusing and cooling (Q0.3, Q0.4)
    lines.append("## 5. Thermal Focusing and Cooling Precipitation (Q0.3, Q0.4)")
    lines.append("")
    if not e03.empty:
        lines.append(
            "`E0.3` heats separated fluid from $T_A$ to $T_B$. Its carbonate deposit is reported, "
            "not gated (`SPEC.md` §7.4): per kilogram of water, and as the kilograms of water "
            "needed to fill one litre of pore."
        )
        lines.append("")
        lines.append(
            "| Reagent | Runs | Runs with carbonate | Max carbonate (`m³/kgw`) | "
            "kg water per litre of pore | Case |"
        )
        lines.append("| --- | ---: | ---: | ---: | ---: | --- |")
        vols_all = pd.to_numeric(e03["precipitated_carbonate_volume_m3_per_kgw"], errors="coerce")
        for rid in [r for r in (*WASTE_REAGENT_ORDER, "lime", *CONTROL_REAGENT_ORDER)] + sorted(
            set(e03["reagent_id"]) - {*WASTE_REAGENT_ORDER, "lime", *CONTROL_REAGENT_ORDER}
        ):
            mask = e03["reagent_id"] == rid
            if not mask.any():
                continue
            vols = vols_all.loc[mask]
            best_idx = vols.idxmax()
            best_vol = _finite_float_or_none(vols.max())
            case = f"`{e03.loc[best_idx, 'scenario_id']}`" if best_vol and best_vol > 0.0 else "—"
            lines.append(
                f"| `{rid}` | {int(mask.sum())} | {int((vols > 0.0).sum())} | "
                f"{_fmt_sci(best_vol)} | {_fmt_kg_water_per_litre(best_vol)} | {case} |"
            )
        lines.append("")
    if not e04.empty:
        e04_pos = int((e04["precipitated_silica_volume_m3_per_kgw"] > 0.0).sum())
        e04_min = float(e04["precipitated_silica_volume_m3_per_kgw"].min())
        e04_max = float(e04["precipitated_silica_volume_m3_per_kgw"].max())
        lines.append(
            f"- **Cooling silica precipitation (`E0.4`):** {e04_pos} of {len(e04)} host-rock "
            f"cooling steps precipitated silica, `{_fmt_sci(e04_min, 'm³/kgw')}` to "
            f"`{_fmt_sci(e04_max, 'm³/kgw')}` "
            f"({_fmt_kg_water_per_litre(e04_max)} to {_fmt_kg_water_per_litre(e04_min)} kg water "
            "per litre of pore)."
        )
        lines.append("")

    lines.append(
        "![E0.3 carbonate on heating and E0.4 silica on cooling](figures/stage0-thermal-steps.png)"
    )
    lines.append("")
    lines.append(
        "Figure 3. Separated-fluid precipitation volumes per kilogram of solvent water in `E0.3` "
        "(heating $T_A \\to T_B$) and `E0.4` (cooling $T_B \\to T_A$). "
        "[SVG](figures/stage0-thermal-steps.svg) · [E0.3 CSV](stage0-E0.3.csv) · "
        "[E0.4 CSV](stage0-E0.4.csv)"
    )
    lines.append("")

    # 6. Trace-metal mobilisation (Q0.5 / E0.5)
    lines.append("## 6. Trace-Metal Mobilisation (Q0.5 / E0.5)")
    lines.append("")
    if not e02.empty:
        kin_wastes = e02.loc[
            e02["reagent_id"].isin(WASTE_REAGENT_ORDER) & (e02["precipitation_model"] == "kinetic")
        ]
        if not kin_wastes.empty:
            lines.append(
                "| Waste reagent | Redox | Max Cr (`mol/kgw`) | Max V (`mol/kgw`) | "
                "Max Ni (`mol/kgw`) | Max As (`mol/kgw`) | Max Se (`mol/kgw`) | "
                "Max Cr(VI) (`mol/kgw`) |"
            )
            lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
            for rid in WASTE_REAGENT_ORDER:
                for redox in ("anoxic", "oxic"):
                    sub = kin_wastes.loc[
                        (kin_wastes["reagent_id"] == rid) & (kin_wastes["redox"] == redox)
                    ]
                    if sub.empty:
                        continue
                    vals = [
                        _fmt_sci(_finite_float_or_none(sub[f"max_{el}_mol_per_kgw"].max()))
                        if f"max_{el}_mol_per_kgw" in sub.columns
                        else "—"
                        for el in ("cr", "v", "ni", "as", "se", "cr6")
                    ]
                    lines.append(f"| `{rid}` | `{redox}` | " + " | ".join(vals) + " |")
            lines.append("")

    lines.append("![E0.5 peak aqueous trace-metal concentrations](figures/stage0-trace-metals.png)")
    lines.append("")
    lines.append(
        "Figure 4. Peak dissolved trace-metal molalities across completed `E0.2` kinetic waste "
        "runs contrasting anoxic host-buffered brine with oxic surface conditioning water. "
        "Trace elements dissolve congruently with their assigned host mineral; these main-grid "
        "runs include no sorption sinks or trace solubility phases, so they are the no-sink, "
        "no-phase estimate. T0.10c (sinks) and T0.10g (Cr and V phases, BOF slag at 150 °C "
        "only) give lower values for some metals (§3). "
        "[SVG](figures/stage0-trace-metals.svg)"
    )
    lines.append("")

    # 7. Control sanity checks
    lines.append("## 7. Control Sanity Checks and Limitations")
    lines.append("")
    for ctrl in gate0.control_summaries:
        lines.append(
            f"- **`{ctrl.reagent_id}` (`{ctrl.role}`):** "
            f"`E0.1` peak uptake {ctrl.e01_max_co2_t_per_t or 0.0:.3f} t CO₂/t; "
            f"{ctrl.e02_kinetic_run_count} completed `E0.2` kinetic runs (peak 10-yr uptake "
            f"{ctrl.e02_best_co2_t_per_t_10yr or 0.0:.3f} t/t, best min(kinetic, equilibrium) "
            f"2-yr gain {_fmt_pct(ctrl.e02_best_min_gain)}; cases not evaluable or not "
            f"evaluated: {ctrl.e02_not_evaluable_case_count}); "
            f"`E0.3` positive carbonate in {ctrl.e03_positive_count} cases."
        )
    lines.append("")
    lines.append(
        "- **Literature control benchmarks:** Experimental basalt carbonation (Rosenbauer et al., "
        "2012) measured ~0.08 t CO₂/t tholeiite to ~0.26 t/t picrite at 100 °C and 30 MPa. "
        "Experimental olivine carbonation (Garcia et al., 2010) measured ~0.26 t CO₂/t in two "
        "weeks at 150 °C and 15 MPa, forming magnesite and silica. At multiplier 1 the model is "
        "higher than both (T0.10b, §3). The T0.10g calibration (multiplier 0.027) fits the "
        "olivine uptake at 14 days; basalt needs a multiplier 2.5 times lower (T0.10h)."
    )
    lines.append(
        "- **Model caveats:** Quantitative solubility accuracy narrows above 200 °C (−13% to −27% "
        "vs Duan & Sun 2003; [t04.md](../docs/validation/t04.md)) and where B-dot ionic strength "
        "exceeds 1 mol/kgw (`SPEC.md` §6.1). Glassy waste phases use crystalline surrogates "
        "([reagents.md](../docs/reagents.md)). Nucleation prefactors and the growth seed are "
        "uncalibrated assumptions ([kinetics.md](../docs/kinetics.md), `SPEC.md` §11 item 7), "
        "and the main grid uses uncalibrated primary rates (§2.2 for calibrated ones)."
    )
    excluded = pairs.loc[pairs["status"] != "evaluated"] if not pairs.empty else pairs
    for _, row in excluded.iterrows():
        sid = _str_or_none(row["kinetic_scenario_id"]) or _str_or_none(
            row["equilibrium_scenario_id"]
        )
        lines.append(
            f"- **{row['status'].capitalize()}:** `{row['reagent_id']}` at "
            f"{_fmt_temp_c_k(row['temperature_k'])}, "
            f"{row['particle_diameter_m'] * M_TO_MICROMETRE:g} µm, {row['redox']} "
            f"(`{sid}`)"
            + (
                f": {int(row['clamp_notes'])} clamp note(s)."
                if row["status"] == "not evaluable"
                else ": one arm has no completed run."
            )
        )
    for sid in SWEEP_IDS:
        m = manifests_by_id[sid]
        for failure in m.failures:
            lines.append(
                f"- **Failed run:** `{failure.scenario_id}` (`{failure.run_key[:12]}`), "
                f"{failure.error_type}: {' '.join(failure.message.split())[:200]}"
            )
    lines.append("")

    # 8. Figure-to-manifest traceability & data index
    lines.append("## 8. Traceability and Run Index")
    lines.append("")
    lines.append(
        "- Run keys, provenance class, clamp notes, manifest paths, PHREEQC versions, database "
        "SHA-256 hashes and diagnostics for every main-grid run and every cached validation run "
        "the report relies on are in [stage0-run-index.csv](stage0-run-index.csv)."
    )
    lines.append(
        "- Exact figure-to-manifest `run_key` mappings are recorded in "
        "[stage0_figure_manifests.json](stage0_figure_manifests.json)."
    )
    lines.append("")

    # 9. Provenance tables MUST close every report per SPEC §5.3 & AGENTS.md
    lines.append("## 9. Provenance Tables")
    lines.append("")
    lines.append("### Parameter Registry")
    lines.append("")
    lines.append(render_provenance_table(registry, bib, parameter_ids))
    lines.append("")
    lines.append("### Reagent Assemblages")
    lines.append("")
    lines.append(render_reagent_provenance_table(reagents, bib, sorted(reagent_ids)))
    lines.append("")
    return "\n".join(lines)


def _index_row(
    experiment: str,
    sweep_id: str,
    scenario_index: int,
    manifest: RunManifest,
    relative_path: Path,
    provenance: str,
) -> dict[str, Any]:
    warnings = manifest.warnings or ""
    clamp_lines = [line for line in warnings.splitlines() if CLAMP_NOTE_MARKER in line]
    return {
        "experiment": experiment,
        "sweep_id": sweep_id,
        "scenario_index": scenario_index,
        "scenario_id": str(manifest.scenario["id"]),
        "run_key": manifest.run_key,
        "status": "completed",
        "provenance": provenance,
        "clamp_notes": len(clamp_lines),
        "evaluable": not clamp_lines,
        "manifest_path": relative_path.as_posix(),
        "git_commit": manifest.git_commit,
        "git_dirty": manifest.git_dirty,
        **manifest.engine_versions.model_dump(),
        "diagnostic": (clamp_lines or warnings.splitlines() or [""])[0],
    }


def _load_runs(
    results: Path,
    sweep: SweepManifest,
    table: pd.DataFrame,
    registry: Registry,
    reagents: ReagentLibrary,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame], list[tuple[int, RunManifest, Path]]]:
    """Recompute every summary metric from each run's manifest and output table."""
    rows: list[dict[str, Any]] = []
    ts_by_run_key: dict[str, pd.DataFrame] = {}
    loaded: list[tuple[int, RunManifest, Path]] = []
    for _, summary_row in table.iterrows():
        key = str(summary_row["run_key"])
        relative_path = Path("stage0", str(summary_row["scenario_id"]), key, "manifest.json")
        manifest_path = results / relative_path
        manifest = RunManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
        if manifest.run_key != key or manifest.scenario["id"] != summary_row["scenario_id"]:
            raise ValueError(
                f"Run key or scenario ID disagrees with sweep summary at {manifest_path}"
            )
        raw = pd.read_parquet(manifest_path.with_name("selected_output.parquet"))
        metrics = compute_batch_metrics((manifest, raw), registry, reagents)
        run = SimpleNamespace(manifest=manifest, from_cache=bool(summary_row.get("from_cache")))
        index = int(summary_row["scenario_index"])
        row = _flatten_summary_row(index, run, metrics.summary)  # type: ignore[arg-type]
        row["sweep_id"] = sweep.sweep_id
        row["primary_rate_multiplier"] = manifest.scenario.get("primary_rate_multiplier", 1.0)
        row["carbonate_seed_mol_per_kgw"] = manifest.resolved_inputs.get(
            "carbonate_seed_mol_per_kgw"
        )
        row["clamp_notes"] = clamp_note_count(manifest.warnings or "")
        row["manifest_path"] = relative_path.as_posix()
        row["engine_warning"] = bool(manifest.warnings)
        if "g_CO2(g)" in raw:
            row["min_free_co2_mol"] = float(raw["g_CO2(g)"].min())
        if sweep.experiment == "E0.2":
            if raw["time"].tolist() != manifest.resolved_inputs["output_times_s"]:
                raise ValueError(f"Incomplete kinetic time series at {manifest_path}")
            ts = metrics.time_series
            ts_by_run_key[key] = ts
            early = ts.loc[ts["time_s"] <= GATE0_EVALUATION_TIME_S]
            row["peak_gain_by_2yr"] = float(early["delta_solid_volume_frac"].max())
            row["peak_gain_time_s"] = float(
                early.loc[early["delta_solid_volume_frac"].idxmax(), "time_s"]
            )
            for days in (10, 100):
                sampled = ts.loc[ts["time_s"] == days * SECONDS_PER_DAY, "co2_mineralised_t_per_t"]
                if not sampled.empty:
                    row[f"co2_mineralised_t_per_t_at_{days}d"] = float(sampled.iloc[0])
        rows.append(row)
        loaded.append((index, manifest, relative_path))
    return pd.DataFrame(rows), ts_by_run_key, loaded


def _read_repro_population(path: Path | None) -> pd.DataFrame:
    """Cached validation runs and the T0.10e reproduction-check outcome per experiment."""
    if path is None or not path.is_file():
        return pd.DataFrame()
    population = pd.read_csv(path)
    sampled = population.loc[population["sampled"].astype(bool)]
    passed = sampled.groupby("experiment")["matched"].apply(lambda s: bool(s.astype(bool).all()))
    population["provenance"] = [
        "cached-covered" if passed.get(exp, False) else "cached-repro-failed"
        for exp in population["experiment"]
    ]
    return population


def render_stage0(
    results: Path,
    reports: Path,
    *,
    registry_dir: Path = Path("data/registry"),
    bib_path: Path = Path("data/bib/references.json"),
    reagents_dir: Path = Path("data/reagents"),
    repro_population: Path | None = Path("docs/validation/t010e-repro.csv"),
) -> Stage0ReportResult:
    """Read completed sweeps, evaluate Gate 0, render figures, and write ``reports/stage0.md``."""
    registry, bib = load_and_validate(registry_dir, bib_path)
    sweeps = [_read_sweep(results, sweep_id) for sweep_id in SWEEP_IDS]
    calibration_sweeps = [
        _read_sweep(results, sweep_id)
        for sweep_id in CALIBRATION_SWEEP_IDS
        if (results / "stage0" / "sweeps" / sweep_id / "sweep_manifest.json").is_file()
    ]
    database = sweeps[0][0].sweep_spec["database"]
    overlay = sweeps[0][0].sweep_spec["overlay"]
    reagents = load_and_validate_reagents(
        reagents_dir,
        bib,
        resolve_thermo_database(database),
        resolve_thermo_database(overlay) if overlay else None,
    )

    reports.mkdir(parents=True, exist_ok=True)
    figures = reports / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    # Remove any stale standalone provenance file superseded by in-report Section 9.
    stale_prov = reports / "stage0-provenance.md"
    if stale_prov.is_file():
        stale_prov.unlink()

    parameter_ids: set[str] = {"pore_pressure_base"}
    reagent_ids: set[str] = set()
    index_rows: list[dict[str, Any]] = []
    ts_by_run_key: dict[str, pd.DataFrame] = {}
    csv_paths: dict[str, Path] = {}
    manifests_by_id: dict[str, SweepManifest] = {}
    tables: list[pd.DataFrame] = []

    for sweep, summary in sweeps:
        manifests_by_id[sweep.sweep_id] = sweep
        parameter_ids.update(sweep.used_parameter_ids)
        table, ts_map, loaded = _load_runs(results, sweep, summary, registry, reagents)
        ts_by_run_key.update(ts_map)
        for index, manifest, relative_path in loaded:
            reagent_ids.update(manifest.used_reagent_ids)
            parameter_ids.update(manifest.used_parameter_ids)
            fresh = (
                not manifest.git_dirty
                and not sweep.git_dirty
                and manifest.git_commit == sweep.git_commit
            )
            index_rows.append(
                _index_row(
                    sweep.experiment,
                    sweep.sweep_id,
                    index,
                    manifest,
                    relative_path,
                    "fresh" if fresh else "cached-uncovered",
                )
            )
        for failure in sweep.failures:
            index_rows.append(
                {
                    "experiment": sweep.experiment,
                    "sweep_id": sweep.sweep_id,
                    "scenario_index": failure.scenario_index,
                    "scenario_id": failure.scenario_id,
                    "run_key": failure.run_key,
                    "status": failure.error_type,
                    "provenance": "not evaluated",
                    "clamp_notes": 0,
                    "evaluable": False,
                    "manifest_path": "",
                    "diagnostic": " ".join(failure.message.split())[:500],
                }
            )
        out_csv = reports / f"stage0-{sweep.experiment}.csv"
        table.sort_values("scenario_index").to_csv(out_csv, index=False)
        csv_paths[sweep.experiment] = out_csv
        tables.append(table)

    calibration_tables = []
    calibration_index_rows: list[dict[str, Any]] = []
    for sweep, summary in calibration_sweeps:
        table, _, loaded = _load_runs(results, sweep, summary, registry, reagents)
        for index, manifest, relative_path in loaded:
            reagent_ids.update(manifest.used_reagent_ids)
            parameter_ids.update(manifest.used_parameter_ids)
            calibration_index_rows.append(
                _index_row(
                    sweep.experiment,
                    sweep.sweep_id,
                    index,
                    manifest,
                    relative_path,
                    "cached-uncovered",
                )
            )
        calibration_tables.append(table)
    e02_calibration = (
        pd.concat(calibration_tables, ignore_index=True) if calibration_tables else pd.DataFrame()
    )

    population = _read_repro_population(repro_population)
    if not population.empty:
        covered_keys = set(population["run_key"])
        missing = sorted(set(e02_calibration.get("run_key", pd.Series(dtype=str))) - covered_keys)
        if missing:
            raise ValueError(
                f"Calibration runs outside the reproduction-check population: {missing[:5]}"
            )
        for _, row in population.iterrows():
            relative_path = Path(
                "stage0", str(row["scenario_id"]), str(row["run_key"]), "manifest.json"
            )
            manifest = RunManifest.model_validate_json(
                (results / relative_path).read_text(encoding="utf-8")
            )
            index_rows.append(
                {
                    **_index_row(
                        str(row["experiment"]),
                        str(row["sweep_id"]),
                        int(row["scenario_index"]),
                        manifest,
                        relative_path,
                        str(row["provenance"]),
                    ),
                    "repro_sampled": bool(row["sampled"]),
                }
            )
    else:
        # No reproduction-check record: the calibration runs the report uses stay indexed,
        # marked as not covered.
        index_rows.extend(calibration_index_rows)

    run_index_path = reports / "stage0-run-index.csv"
    run_index = pd.DataFrame(index_rows).sort_values(["experiment", "sweep_id", "scenario_index"])
    run_index.to_csv(run_index_path, index=False)

    e01, e02, e03, e04 = tables
    gate0 = evaluate_gate0(e01, e02, e03, registry, reagents)
    seed = (
        _finite_float_or_none(registry.value(SEED_PARAMETER_ID))
        if SEED_PARAMETER_ID in registry
        else None
    )
    pairs = pair_e02_cases(e02, seed)
    calibrated = calibrated_gate_pairs(e02_calibration, registry, reagents)
    # Each E0.2 case has one run per precipitation model; a case with no completed arm has no
    # row in ``pairs`` and is flagged in the report instead (its failures are listed in §7).
    e02_sweep = manifests_by_id["e02_kinetic_grid"]
    models = len(e02_sweep.sweep_spec.get("precipitation_models") or ("kinetic",))
    absent_cases = max(0, e02_sweep.total_scenarios // models - len(pairs))
    if SEED_PARAMETER_ID in registry:
        parameter_ids.add(SEED_PARAMETER_ID)

    figure_paths: dict[str, tuple[Path, Path]] = {}
    figure_traces: list[dict[str, Any]] = []
    with matplotlib.rc_context(SVGRENDER_PARAMS):
        png1, svg1, rows1 = _plot_carbonation(e01, e02, figures, gate0.pore_pressure_base_pa)
        figure_paths["stage0-carbonation"] = (png1, svg1)
        figure_traces.append(
            _trace_record(
                "stage0-carbonation",
                png1,
                svg1,
                reports,
                ("e01_equilibrium_grid", "e02_kinetic_grid"),
                rows1,
            )
        )

        png2, svg2, rows2 = _plot_kinetics_timeseries(e02, ts_by_run_key, gate0, figures)
        figure_paths["stage0-kinetics-timeseries"] = (png2, svg2)
        figure_traces.append(
            _trace_record(
                "stage0-kinetics-timeseries",
                png2,
                svg2,
                reports,
                ("e02_kinetic_grid",),
                rows2,
            )
        )

        png3, svg3, rows3 = _plot_thermal(e03, e04, figures)
        figure_paths["stage0-thermal-steps"] = (png3, svg3)
        figure_traces.append(
            _trace_record(
                "stage0-thermal-steps",
                png3,
                svg3,
                reports,
                ("e03_thermal_step_grid", "e04_cooling_step_grid"),
                rows3,
            )
        )

        png4, svg4, rows4 = _plot_trace(e02, figures)
        figure_paths["stage0-trace-metals"] = (png4, svg4)
        figure_traces.append(
            _trace_record(
                "stage0-trace-metals",
                png4,
                svg4,
                reports,
                ("e02_kinetic_grid",),
                rows4,
            )
        )

    manifests_json_path = reports / "stage0_figure_manifests.json"
    manifests_json_path.write_text(
        json.dumps(
            {
                "gate0_passed": gate0.passed,
                "gate0_verdict": gate0.verdict,
                "figures": figure_traces,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    report_path = reports / "stage0.md"
    report_path.write_text(
        _build_stage0_markdown(
            manifests_by_id=manifests_by_id,
            e01=e01,
            e02=e02,
            e03=e03,
            e04=e04,
            gate0=gate0,
            pairs=pairs,
            calibrated=calibrated,
            run_index=run_index,
            absent_cases=absent_cases,
            registry=registry,
            bib=bib,
            reagents=reagents,
            parameter_ids=parameter_ids,
            reagent_ids=reagent_ids,
        ),
        encoding="utf-8",
    )

    return Stage0ReportResult(
        report_path=report_path,
        figures_dir=figures,
        figure_paths=figure_paths,
        manifests_json_path=manifests_json_path,
        run_index_path=run_index_path,
        csv_paths=csv_paths,
        gate0=gate0,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--reports-dir", type=Path, default=Path("reports"))
    parser.add_argument("--registry-dir", type=Path, default=Path("data/registry"))
    parser.add_argument("--bib", type=Path, default=Path("data/bib/references.json"))
    parser.add_argument("--reagents-dir", type=Path, default=Path("data/reagents"))
    args = parser.parse_args()
    render_stage0(
        args.results_dir,
        args.reports_dir,
        registry_dir=args.registry_dir,
        bib_path=args.bib,
        reagents_dir=args.reagents_dir,
    )


if __name__ == "__main__":
    main()
