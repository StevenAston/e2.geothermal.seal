"""Build the T0.10h tables: growth-seed sensitivity, seeded rate fits and Class C Gate 0.

From the project root, after the T0.10h sweeps have run:
    pixi run python docs/validation/t010h_report.py [RESULTS_DIR]

Prints the Markdown tables quoted in ``t010h.md`` and writes ``t010h-run-index.csv``.
"""

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from t010g_fit import TARGETS, fitted_multiplier  # noqa: E402
from t010g_report import BASELINE_KEYS, GATE_FRACTION, LABELS, _assets  # noqa: E402

from e2seal.batch import RunManifest  # noqa: E402
from e2seal.kinetics import SECONDARY_REACTANTS  # noqa: E402
from e2seal.metrics import compute_batch_metrics  # noqa: E402

OUT = Path("docs/validation")
DAY_S = 86400.0
TWO_YEARS_S = 63115200.0  # metrics.TWO_YEAR horizon (SPEC §7.4)
# T0.10h: the seed is a numerical device if results move less than these across seed sizes.
GAIN_SPREAD_LIMIT = 0.01  # 1 percentage point of 2-year volume gain
UPTAKE_SPREAD_LIMIT = 0.01  # t CO2 per t reagent
CASE = ["reagent_id", "temperature_k", "primary_rate_multiplier"]
CASE_LOG = re.compile(r"^\S+ \S+ (\S+) ([0-9a-f]{12}) (\d+) s (ok|FAILED)")
SEED_ID = "kin.carbonate_growth_seed"
# Gate 0 multipliers: olivine 14 d calibration (T0.10g) and the seeded basalt 60 d fit (§3).
GATE_MULTIPLIERS = (0.027, 0.0111)


def wall_times(*logs: Path) -> dict[tuple[str, str], float]:
    """(scenario id, run-key prefix) -> wall seconds from sweep case logs (last entry wins)."""
    out: dict[tuple[str, str], float] = {}
    for log in logs:
        if log.exists():
            for line in log.read_text("utf-8").splitlines():
                if m := CASE_LOG.match(line):
                    out[(m[1], m[2])] = float(m[3])
    return out


def _zero_rows(table: pd.DataFrame) -> int:
    """Reported rows where a new carbonate sits at exactly zero while supersaturated."""
    count = 0
    for name in ("secondary_calcite", "secondary_magnesite"):
        k, si = f"k_{name}", f"si_{SECONDARY_REACTANTS[name]}"
        if k in table and si in table:
            count += int(((table[k] == 0.0) & (table[si] > 0.0)).sum())
    return count


def _row(run_dir: Path, registry, reagents, walls) -> dict:
    manifest = RunManifest.model_validate_json((run_dir / "manifest.json").read_text("utf-8"))
    table = pd.read_parquet(run_dir / "selected_output.parquet")
    metrics = compute_batch_metrics((manifest, table), registry, reagents)
    ts = metrics.time_series
    sid = manifest.scenario["id"]
    row = {
        "scenario_id": sid,
        "run_key": manifest.run_key,
        "git_commit": manifest.git_commit,
        "git_dirty": manifest.git_dirty,
        "reagent_id": manifest.reagent_id,
        "temperature_k": manifest.resolved_inputs["temperature_k"],
        "particle_diameter_m": manifest.resolved_inputs["particle_diameter_m"],
        "precipitation_model": manifest.scenario["precipitation_model"],
        "primary_rate_multiplier": manifest.scenario.get("primary_rate_multiplier", 1.0),
        "seed_mol_per_kgw": manifest.resolved_inputs.get("carbonate_seed_mol_per_kgw", 0.0),
        "clamp_notes": sum("CVODE clamp" in w for w in manifest.warnings.splitlines()),
        "zero_rows_supersaturated": _zero_rows(table),
        "wall_s": walls.get((sid, manifest.run_key[:12]), np.nan),
        "gain_at_2yr": metrics.summary.delta_solid_volume_frac_at_2yr,
    }
    early = ts[ts.time_s <= TWO_YEARS_S].delta_solid_volume_frac
    # Rate-fit runs end before 2 years and have no 2-year gain.
    row["gain_peak_by_2yr"] = (
        max([row["gain_at_2yr"], *early]) if row["gain_at_2yr"] is not None else None
    )
    for t_s, label in [(TWO_YEARS_S, "2yr")] + [
        (d * DAY_S, f"{d}d") for d in sorted({d for v in TARGETS.values() for d, _ in v})
    ]:
        hit = ts[np.isclose(ts.time_s, t_s)]
        if len(hit):
            row[f"uptake_{label}"] = float(hit.co2_mineralised_t_per_t.iloc[0])
    return row


def _runs(results: Path, pattern: str, registry, reagents, walls) -> pd.DataFrame:
    dirs = sorted(p.parent for p in (results / "stage0").glob(f"{pattern}/*/manifest.json"))
    return pd.DataFrame([_row(d, registry, reagents, walls) for d in dirs])


def _at_seed(runs: pd.DataFrame, seed: float) -> pd.DataFrame:
    """Rows run at this seed (sweeps that name the registry seed keep older-default runs)."""
    return runs[np.isclose(runs.seed_mol_per_kgw, seed, rtol=1e-9, atol=0)]


def _seed_label(seed: float) -> str:
    return "none" if seed == 0 else f"{seed:.0e}"


def sensitivity_table(runs: pd.DataFrame) -> tuple[str, pd.DataFrame]:
    """Uptake and 2-year gain per case and seed, with the spread across seeded runs."""
    lines = [
        "| Waste | °C | Multiplier | Measure | "
        + " | ".join(_seed_label(s) for s in sorted(runs.seed_mol_per_kgw.unique()))
        + " | Spread, seeded | Verdict |",
    ]
    seeds = sorted(runs.seed_mol_per_kgw.unique())
    lines.append(
        "| --- | ---: | ---: | --- | " + " | ".join("---:" for _ in seeds) + " | ---: | --- |"
    )
    verdicts = []
    for (rid, temp, mult), g in runs.groupby(CASE, sort=True):
        by_seed = g.set_index("seed_mol_per_kgw")
        measures = [
            c
            for c in ("uptake_14d", "uptake_28d", "uptake_56d", "uptake_60d")
            if c in g and g[c].notna().all()
        ]
        measures = measures or ["uptake_2yr", "gain_at_2yr"]
        for col in measures:
            seeded = by_seed.loc[by_seed.index > 0, col]
            spread = float(seeded.max() - seeded.min())
            limit = GAIN_SPREAD_LIMIT if col == "gain_at_2yr" else UPTAKE_SPREAD_LIMIT
            # A seed that still clamps is reported, but the verdict is on the spread alone.
            numerical = spread < limit
            verdicts.append(numerical)
            reclamped = [
                _seed_label(s)
                for s, r in by_seed[by_seed.index > 0].iterrows()
                if r.clamp_notes or r.zero_rows_supersaturated
            ]
            cells = []
            for s in seeds:
                if s not in by_seed.index:
                    cells.append("—")
                    continue
                r = by_seed.loc[s]
                flag = " ⚠" if r.clamp_notes or r.zero_rows_supersaturated else ""
                cells.append(f"{r[col]:.4f}{flag}")
            lines.append(
                f"| {LABELS.get(rid, rid)} | {temp - 273.15:g} | {mult:g} | {col} | "
                + " | ".join(cells)
                + f" | {spread:.2g} | {'numerical device' if numerical else '**seed-dependent**'}"
                + (f"; clamp notes at {', '.join(reclamped)}" if reclamped else "")
                + " |"
            )
    return "\n".join(lines), runs.assign(all_numerical=all(verdicts))


def refit_table(results: Path, registry, reagents, walls) -> str:
    """Seeded multiplier fits at the registry seed (log-log interpolation, as in T0.10g)."""
    lines = ["| Reagent | Day | Target (t/t) | Fitted multiplier |", "| --- | ---: | ---: | ---: |"]
    for name, targets in TARGETS.items():
        runs = _runs(results, f"e02_rate_fit_{name}_seeded_*", registry, reagents, walls)
        runs = _at_seed(runs, registry.value(SEED_ID)) if not runs.empty else runs
        if runs.empty:
            continue
        for day, target in targets:
            sub = pd.DataFrame(
                {"multiplier": runs.primary_rate_multiplier, "uptake": runs[f"uptake_{day}d"]}
            )
            lines.append(f"| {name} | {day} | {target} | {fitted_multiplier(sub, target):.4g} |")
    return "\n".join(lines)


def unseeded_twins(results: Path, registry, reagents, walls) -> pd.DataFrame:
    """Unseeded fly ash and BOF slag twins: main grid (multiplier 1) and calibration (0.027)."""
    base = [
        _row(next((results / "stage0" / sid).glob(f"{key}*")), registry, reagents, walls)
        for sid, key in BASELINE_KEYS.items()
    ]
    cal = _runs(results, "e02_rate_calibration_[0-9]*", registry, reagents, walls)
    both = pd.concat([pd.DataFrame(base), cal], ignore_index=True)
    return both[
        (both.precipitation_model == "kinetic")
        & np.isclose(both.particle_diameter_m, 5e-5)
        & both.primary_rate_multiplier.isin([1.0, 0.027])
    ]


def gate_table(seeded: pd.DataFrame, results: Path, registry, reagents, walls) -> str:
    """SPEC §7.4 Gate 0 with the registry seed: min(kinetic, equilibrium) 2-year gain."""
    eq = pd.concat(
        [
            _runs(results, pattern, registry, reagents, walls)
            for pattern in ("e02_rate_calibration_[0-9]*", "e02_rate_basalt_fit_fly_ash_c_eq_*")
        ],
        ignore_index=True,
    )
    eq = eq[eq.precipitation_model == "equilibrium"]
    refit = _runs(results, "e02_rate_basalt_fit_fly_ash_c_[0-9]*", registry, reagents, walls)
    kin = _at_seed(pd.concat([seeded, refit], ignore_index=True), registry.value(SEED_ID))
    kin = kin[kin.primary_rate_multiplier.isin(GATE_MULTIPLIERS)]
    lines = [
        "| Waste | °C | Multiplier | Kinetic at 2 yr | Equilibrium at 2 yr | min, at 2 yr "
        "| min, peak by 2 yr | Clamp notes | Gate (≥ 0.10) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for _, k in kin.sort_values(CASE).iterrows():
        e = eq[
            (eq.reagent_id == k.reagent_id)
            & np.isclose(eq.temperature_k, k.temperature_k)
            & np.isclose(eq.primary_rate_multiplier, k.primary_rate_multiplier)
        ]
        if e.empty:
            continue
        e = e.iloc[0]
        lo_at = min(k.gain_at_2yr, e.gain_at_2yr)
        lo_peak = min(k.gain_peak_by_2yr, e.gain_peak_by_2yr)
        verdict = "pass" if lo_peak >= GATE_FRACTION and not k.clamp_notes else "**fail**"
        lines.append(
            f"| {LABELS[k.reagent_id]} | {k.temperature_k - 273.15:g} "
            f"| {k.primary_rate_multiplier:g} | {k.gain_at_2yr:.4f} "
            f"| {e.gain_at_2yr:.4f} | {lo_at:.4f} | {lo_peak:.4f} | {k.clamp_notes} | {verdict} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results")
    registry, reagents = _assets()
    walls = wall_times(*sorted(Path("results").glob("t010*/*cases.log")))
    seeded = _runs(results, "e02_seed_*", registry, reagents, walls)
    twins = unseeded_twins(results, registry, reagents, walls)
    twins = twins.merge(seeded[CASE].drop_duplicates(), on=CASE)
    sens, frame = sensitivity_table(pd.concat([seeded, twins], ignore_index=True))
    print(sens, "\n")
    print(refit_table(results, registry, reagents, walls), "\n")
    print(gate_table(seeded, results, registry, reagents, walls), "\n")
    fits = _at_seed(
        _runs(results, "e02_rate_fit_*_seeded_*", registry, reagents, walls),
        registry.value(SEED_ID),
    )
    cols = ["scenario_id", "primary_rate_multiplier", "clamp_notes", "zero_rows_supersaturated"]
    print(fits[[*cols, "uptake_14d", "uptake_60d", "wall_s"]].to_string(index=False), "\n")
    print(
        frame[["scenario_id", "seed_mol_per_kgw", "wall_s", "clamp_notes"]].to_string(index=False)
    )
    print(f"\nGate 0 threshold {GATE_FRACTION}")
    basalt_rate = _runs(results, "e02_rate_basalt_fit_fly_ash_c*", registry, reagents, walls)
    pd.concat([frame, fits, basalt_rate], ignore_index=True).to_csv(
        OUT / "t010h-run-index.csv", index=False
    )
