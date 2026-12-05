"""Build the T0.10g tables: Gate 0 at calibrated primary rates, and Cr/V with solubility phases.

From the project root, after the T0.10g sweeps have run:
    pixi run python docs/validation/t010g_report.py [RESULTS_DIR]

Prints the Markdown tables quoted in ``t010g.md`` and writes ``t010g-run-index.csv``.
"""

import sys
from pathlib import Path

import pandas as pd

from e2seal.batch import TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL, TRACE_SOLUBILITY_PHASES, RunManifest
from e2seal.engine import resolve_thermo_database
from e2seal.metrics import compute_batch_metrics
from e2seal.reagents import load_and_validate_reagents
from e2seal.registry import load_and_validate

OUT = Path("docs/validation")
TWO_YEARS_S = 63115200.0  # metrics.TWO_YEAR horizon (SPEC §7.4)
GATE_FRACTION = 0.10  # SPEC §7.4 Gate 0 threshold (PROPOSED; not edited here)
VOLUME_CHECK_FRACTION = 0.005  # T0.10g: trace phases must move 2-year gain by < 0.5 points
CASE = ["reagent_id", "temperature_k", "particle_diameter_m", "redox"]
# Uncalibrated (multiplier 1) E0.2 runs of the same cases, at the newest run key in results/
# (docs/validation/t010b-run-index.csv; 0113 and 0125 exist only at their T0.10 keys).
BASELINE_KEYS = {
    "e02_kinetic_grid_0112_bof_slag": "13b3086c",
    "e02_kinetic_grid_0113_bof_slag": "e043dcae",
    "e02_kinetic_grid_0124_bof_slag": "a02ef2c4",
    "e02_kinetic_grid_0125_bof_slag": "1ce7096d",
    "e02_kinetic_grid_0256_fly_ash_c": "69218ded",
    "e02_kinetic_grid_0257_fly_ash_c": "ce00a6a6",
    "e02_kinetic_grid_0268_fly_ash_c": "bc85becc",
    "e02_kinetic_grid_0269_fly_ash_c": "162a3400",
}
LABELS = {"bof_slag": "BOF slag", "fly_ash_c": "Class C fly ash"}


def _assets():
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat"),
        overlay_path=resolve_thermo_database("thermoddem_hp_co2_overlay.dat"),
    )
    return registry, reagents


def _row(run_dir: Path, registry, reagents) -> dict:
    manifest = RunManifest.model_validate_json((run_dir / "manifest.json").read_text("utf-8"))
    table = pd.read_parquet(run_dir / "selected_output.parquet")
    metrics = compute_batch_metrics((manifest, table), registry, reagents)
    ts, s = metrics.time_series, metrics.summary
    at_2yr = s.delta_solid_volume_frac_at_2yr
    early = ts[ts.time_s <= TWO_YEARS_S].delta_solid_volume_frac
    row = {
        "scenario_id": manifest.scenario["id"],
        "run_key": manifest.run_key,
        "git_commit": manifest.git_commit,
        "git_dirty": manifest.git_dirty,
        "reagent_id": manifest.reagent_id,
        **{k: manifest.resolved_inputs[k] for k in CASE[1:]},
        "precipitation_model": manifest.scenario["precipitation_model"],
        "primary_rate_multiplier": manifest.scenario.get("primary_rate_multiplier", 1.0),
        "trace_phases": manifest.scenario.get("trace_phases", False),
        "tolerance_mol": manifest.scenario["tolerance_mol"],
        # T0.10a guard notes: a new phase held at exactly zero while supersaturated.
        "clamp_notes": sum("CVODE clamp" in line for line in manifest.warnings.splitlines()),
        "gain_at_2yr": at_2yr,
        "gain_peak_by_2yr": max([at_2yr, *early]),
    }
    for element in ("Cr", "Cr(3)", "Cr(6)", "V", "V(4)", "V(5)"):
        col = f"{element}(mol/kgw)"
        if col in table:
            mol = float(table[col].max())
            row[f"peak_{element}_mol_per_kgw"] = mol
            symbol = element.split("(")[0]
            kg_per_mol = TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL[symbol]
            row[f"peak_{element}_mg_per_kgw"] = mol * kg_per_mol * 1e6
    for phase in TRACE_SOLUBILITY_PHASES:
        if phase in table:
            row[f"max_{phase}_mol_per_kgw"] = float(table[phase].max())
            row[f"max_si_{phase}"] = float(table[f"si_{phase}"].max())
    return row


def _runs(results: Path, pattern: str, registry, reagents) -> pd.DataFrame:
    dirs = sorted(p.parent for p in (results / "stage0").glob(f"{pattern}/*/manifest.json"))
    return pd.DataFrame([_row(d, registry, reagents) for d in dirs])


def gate_table(results: Path, registry, reagents) -> tuple[str, pd.DataFrame]:
    """SPEC §7.4 min(kinetic, equilibrium) 2-year gain per case and multiplier."""
    runs = _runs(results, "e02_rate_calibration_*", registry, reagents)
    base = pd.DataFrame(
        [
            _row(next((results / "stage0" / sid).glob(f"{key}*")), registry, reagents)
            for sid, key in BASELINE_KEYS.items()
        ]
    )
    both = pd.concat([base, runs], ignore_index=True)
    lines = [
        "| Waste | °C | Multiplier | Kinetic at 2 yr | Equilibrium at 2 yr | min, at 2 yr "
        "| min, peak by 2 yr | Kinetic tolerance (mol) | Clamp notes | Gate (≥ 0.10) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for (rid, temp, mult), g in both.groupby(
        ["reagent_id", "temperature_k", "primary_rate_multiplier"], sort=True
    ):
        e = g[g.precipitation_model == "equilibrium"].iloc[0]
        for _, k in g[g.precipitation_model == "kinetic"].sort_values("tolerance_mol").iterrows():
            lo_at = min(k.gain_at_2yr, e.gain_at_2yr)
            lo_peak = min(k.gain_peak_by_2yr, e.gain_peak_by_2yr)
            if k.clamp_notes:
                verdict = "not evaluable (clamp)"
            else:
                verdict = "pass" if lo_peak >= GATE_FRACTION else "**fail**"
            lines.append(
                f"| {LABELS[rid]} | {temp - 273.15:g} | {mult:g} | {k.gain_at_2yr:.3f} "
                f"| {e.gain_at_2yr:.3f} | {lo_at:.3f} | {lo_peak:.3f} | {k.tolerance_mol:g} "
                f"| {k.clamp_notes} | {verdict} |"
            )
    return "\n".join(lines), both


def trace_table(results: Path, registry, reagents) -> tuple[str, pd.DataFrame]:
    """Peak Cr and V without and with solubility phases, paired on the T0.10c no-sink arm."""
    on = _runs(results, "e05_trace_phases_[0-9][0-9][0-9][0-9]_*", registry, reagents)
    off = pd.read_csv(OUT / "t010c-run-index.csv")
    off = off[(off.sweep_id == "e05_trace_sinks") & ~off.trace_sorption.astype(bool)]
    paired = on.merge(off, on=CASE, suffixes=("_on", "_off"))
    lines = [
        "| Waste | Redox | Cases | Cr, no phases (mg/kgw) | Cr, with phases (mg/kgw) "
        "| V, no phases (mg/kgw) | V, with phases (mg/kgw) | Max abs. change in 2-yr gain |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for (rid, redox), g in paired.groupby(["reagent_id", "redox"]):
        dv = (g.gain_at_2yr - g.delta_volume_2yr).abs().max()
        lines.append(
            f"| {rid} | {redox} | {len(g)} | {g['peak_Cr_mg_per_kgw_off'].median():.3g} "
            f"| {g['peak_Cr_mg_per_kgw_on'].median():.3g} "
            f"| {g['peak_V_mg_per_kgw_off'].median():.3g} "
            f"| {g['peak_V_mg_per_kgw_on'].median():.3g} | {dv:.4f} |"
        )
    return "\n".join(lines), paired


if __name__ == "__main__":
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results")
    registry, reagents = _assets()
    gate, gate_runs = gate_table(results, registry, reagents)
    print(gate, "\n")
    frames = [gate_runs, _runs(results, "e05_trace_phases_check*", registry, reagents)]
    if any((results / "stage0").glob("e05_trace_phases_[0-9]*")):
        trace, trace_runs = trace_table(results, registry, reagents)
        print(trace)
        frames.append(trace_runs)
    pd.concat(frames, ignore_index=True).to_csv(OUT / "t010g-run-index.csv", index=False)
