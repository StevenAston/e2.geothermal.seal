"""Summarise the T0.10c E0.5 trace-sink runs, pairing each case without and with sorption.

From the project root, after the sweep has run:
    pixi run python docs/validation/t010c_summary.py [SWEEP_ID] [RESULTS_DIR]

Writes ``<RESULTS_DIR>/t010c/<SWEEP_ID>-cases.csv`` (one row per run) and
``<RESULTS_DIR>/t010c/<SWEEP_ID>-paired.csv`` (one row per case, both arms side by side).
"""

import json
import sys
from pathlib import Path

import pandas as pd

from e2seal.batch import SORPTION_HOST_PHASE, TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL, RunManifest
from e2seal.engine import resolve_thermo_database
from e2seal.metrics import compute_batch_metrics
from e2seal.reagents import load_and_validate_reagents
from e2seal.registry import load_and_validate

# (label, metrics column, atomic-mass key). Cr(VI) reports separately for the redox check.
ELEMENTS = (
    ("Cr", "cr_mol_per_kgw", "Cr"),
    ("Cr(6)", "cr6_mol_per_kgw", "Cr"),
    ("V", "v_mol_per_kgw", "V"),
    ("Ni", "ni_mol_per_kgw", "Ni"),
    ("As", "as_mol_per_kgw", "As"),
    ("Se", "se_mol_per_kgw", "Se"),
)
CASE = ["reagent_id", "temperature_k", "particle_diameter_m", "redox"]


def mg_per_kgw(mol_per_kgw: float, element: str) -> float:
    """Molality x molar mass, with no solution-density conversion (T0.10c done condition)."""
    return mol_per_kgw * TRACE_ELEMENT_ATOMIC_MASS_KG_PER_MOL[element] * 1.0e6


def summarise(sweep_id: str, results_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat"),
        resolve_thermo_database("thermoddem_hp_co2_overlay.dat"),
    )
    rows = []
    for path in sorted(
        (results_dir / "stage0").glob(f"{sweep_id}_[0-9][0-9][0-9][0-9]_*/*/manifest.json")
    ):
        manifest = RunManifest.model_validate_json(path.read_text(encoding="utf-8"))
        table = pd.read_parquet(path.parent / "selected_output.parquet")
        metrics = compute_batch_metrics((manifest, table), registry, reagents)
        ts, summary = metrics.time_series, metrics.summary
        scenario = manifest.scenario
        row = {
            "scenario_id": scenario["id"],
            "run_key": manifest.run_key,
            "git_commit": manifest.git_commit,
            "git_dirty": manifest.git_dirty,
            "trace_sorption": scenario["trace_sorption"],
            "sorption_site_basis": scenario["sorption_site_basis"],
            "registry_overrides": json.dumps(scenario["registry_overrides"], sort_keys=True),
            **{key: manifest.resolved_inputs[key] for key in CASE if key != "reagent_id"},
            "reagent_id": manifest.reagent_id,
            "final_pH": summary.final_pH,
            "final_pe": summary.final_pe,
            "delta_volume_2yr": summary.delta_solid_volume_frac_at_2yr,
            "co2_t_per_t_final": summary.final_co2_mineralised_t_per_t,
            "max_host_mol_per_kgw": float(table[SORPTION_HOST_PHASE].max()),
            "clamp_warning": "clamp" in manifest.warnings.lower(),
        }
        for label, column, mass_key in ELEMENTS:
            peak = float(ts[column].max())
            final = float(ts[column].iloc[-1])
            row[f"peak_{label}_mol_per_kgw"] = peak
            row[f"peak_{label}_mg_per_kgw"] = mg_per_kgw(peak, mass_key)
            row[f"final_{label}_mol_per_kgw"] = final
            row[f"final_{label}_mg_per_kgw"] = mg_per_kgw(final, mass_key)
            row[f"peak_{label}_time_s"] = float(ts.loc[ts[column].idxmax(), "time_s"])
        for symbol in ("Cr", "V", "Ni", "As", "Se"):
            column = f"sorbed_{symbol}"
            row[f"final_sorbed_{symbol}_mol_per_kgw"] = (
                float(table[column].iloc[-1]) if column in table else 0.0
            )
        rows.append(row)
    cases = pd.DataFrame(rows).sort_values([*CASE, "trace_sorption"]).reset_index(drop=True)
    paired = cases[~cases["trace_sorption"]].merge(
        cases[cases["trace_sorption"]], on=CASE, how="outer", suffixes=("_off", "_on")
    )
    return cases, paired


if __name__ == "__main__":
    sweep = sys.argv[1] if len(sys.argv) > 1 else "e05_trace_sinks"
    root = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("results")
    cases, paired = summarise(sweep, root)
    out = root / "t010c"
    out.mkdir(parents=True, exist_ok=True)
    cases.to_csv(out / f"{sweep}-cases.csv", index=False)
    paired.to_csv(out / f"{sweep}-paired.csv", index=False)
    print(json.dumps({"runs": len(cases), "cases": len(paired)}))
