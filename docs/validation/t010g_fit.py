"""T0.10g rate fit: model CO2 uptake at the experimental durations for each primary-rate multiplier.

From the project root, after the e02_rate_fit_* sweeps have run:
    pixi run python docs/validation/t010g_fit.py [RESULTS_DIR]
Prints uptake per multiplier and the multiplier that matches each measurement (log-log
interpolation between bracketing runs).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from e2seal.batch import RunManifest
from e2seal.engine import resolve_thermo_database
from e2seal.metrics import compute_batch_metrics
from e2seal.reagents import load_and_validate_reagents
from e2seal.registry import load_and_validate

DAY_S = 86400.0
# Measured uptake (t CO2 per t reagent) at the experimental durations, as quoted in
# docs/validation/t010b.md: Garcia et al. (2010) olivine E-05 to E-19 (midpoints of each
# group's range), Rosenbauer et al. (2012) Lassen tholeiite 7.5-7.6 wt% read as t/t.
TARGETS = {
    "olivine": [(14, 0.26), (28, 0.42), (56, 0.394)],
    "basalt": [(60, 0.0755)],
}


def uptake_table(results: Path) -> pd.DataFrame:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat"),
        overlay_path=resolve_thermo_database("thermoddem_hp_co2_overlay.dat"),
    )
    rows = []
    for name in TARGETS:
        for path in sorted((results / "stage0").glob(f"e02_rate_fit_{name}_*/*/manifest.json")):
            manifest = RunManifest.model_validate_json(path.read_text(encoding="utf-8"))
            table = pd.read_parquet(path.parent / "selected_output.parquet")
            ts = compute_batch_metrics((manifest, table), registry, reagents).time_series
            for day, _ in TARGETS[name]:
                hit = ts[np.isclose(ts.time_s, day * DAY_S)]
                rows.append(
                    {
                        "reagent": name,
                        "multiplier": manifest.scenario["primary_rate_multiplier"],
                        "day": day,
                        "uptake": float(hit.co2_mineralised_t_per_t.iloc[0]),
                    }
                )
    return pd.DataFrame(rows)


def fitted_multiplier(sub: pd.DataFrame, target: float) -> float:
    """Multiplier giving ``target`` uptake, interpolated in log-log between bracketing runs."""
    sub = sub.sort_values("multiplier")
    m, u = np.log(sub.multiplier.to_numpy()), np.log(sub.uptake.to_numpy())
    if not (u.min() <= np.log(target) <= u.max()):
        return float("nan")
    return float(np.exp(np.interp(np.log(target), u, m)))


if __name__ == "__main__":
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results")
    table = uptake_table(results)
    print(table.pivot_table(index=["reagent", "day"], columns="multiplier", values="uptake"))
    for name, targets in TARGETS.items():
        for day, target in targets:
            sub = table[(table.reagent == name) & (table.day == day)]
            print(f"{name} {day} d target {target}: m = {fitted_multiplier(sub, target):.4g}")
