"""T0.10e step 3: force-rerun a seeded sample of cached validation runs and compare outputs.

From the project root, on a clean committed tree:
    pixi run python docs/validation/t010e_repro.py [--compare-only]

Samples the cache hits of every non-main-grid Stage 0 sweep: 5 % of each experiment, at least
10 where that many exist, excluding cases whose logged wall time exceeds 1 hour. Reruns them
into ``results/t010e/repro``, prints the Markdown table quoted in ``t010e-repro.md`` and writes
``t010e-repro.csv``: every cached run in the sampled population, which the run index of
``reports/stage0.md`` marks as covered by this check.
"""

import json
import math
import random
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from t010h_report import wall_times  # noqa: E402

from e2seal.batch import KEY_NEUTRAL_DEFAULTS, _git_state, _write_batch_outputs  # noqa: E402
from e2seal.engine import PhreeqcJob, resolve_thermo_database, run_phreeqc_parallel  # noqa: E402
from e2seal.reagents import load_and_validate_reagents  # noqa: E402
from e2seal.registry import load_and_validate  # noqa: E402
from e2seal.sweep import dry_run_stage0_sweeps, load_stage0_sweep  # noqa: E402

SEED = 20261205  # sample seed: the T0.10e run date
FRACTION, MINIMUM, MAX_WALL_S = 0.05, 10, 3600.0
MAIN_GRID = {
    "e01_equilibrium_grid",
    "e02_kinetic_grid",
    "e03_thermal_step_grid",
    "e04_cooling_step_grid",
}
RESULTS, SCRATCH = Path("results"), Path("results/t010e/repro")
# Run metadata that legitimately differs between the original run and the rerun.
VOLATILE = {"git_commit", "git_dirty"}
POPULATION_CSV = Path("docs/validation/t010e-repro.csv")


def sample() -> tuple[list, list]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    sweeps = []
    for path in sorted(Path("scenarios/stage0/sweeps").glob("*.yaml")):
        spec = load_stage0_sweep(path)
        if spec.id in MAIN_GRID:
            continue
        overlay = resolve_thermo_database(spec.overlay) if spec.overlay else None
        reagents = load_and_validate_reagents(
            Path("data/reagents"), bib, resolve_thermo_database(spec.database), overlay_path=overlay
        )
        sweeps.append((spec, reagents))
    walls = wall_times(*sorted(p for p in RESULTS.rglob("*.log") if "stage0" not in p.parts))
    by_exp: dict[str, list] = {}
    population = []
    for spec, hits, _ in dry_run_stage0_sweeps(sweeps, registry, results_dir=RESULTS):
        by_exp.setdefault(spec.experiment, []).extend(hits)
        population += [
            (spec.experiment, spec.id, p, walls.get((p.scenario.id, p.run_key[:12]))) for p in hits
        ]
    chosen = []
    for exp, hits in sorted(by_exp.items()):
        eligible = sorted(
            # No logged wall time counts as over the limit.
            (p for p in hits if walls.get((p.scenario.id, p.run_key[:12]), math.inf) <= MAX_WALL_S),
            key=lambda p: p.scenario.id,
        )
        n = min(len(eligible), max(MINIMUM, math.ceil(FRACTION * len(hits))))
        picked = random.Random(f"{SEED}-{exp}").sample(eligible, n)
        print(f"{exp}: {len(hits)} cached, {len(eligible)} under 1 h, sampled {n}")
        chosen += [(exp, p, walls[(p.scenario.id, p.run_key[:12])]) for p in picked]
    return population, chosen


def rerun(chosen: list) -> None:
    git_state = _git_state()
    preps = [p for _, p, _ in chosen]
    jobs = [PhreeqcJob(p.input_text, p.database_path, p.overlay_path) for p in preps]

    def save(i: int, result) -> None:
        p = preps[i]
        _write_batch_outputs(
            p, result, SCRATCH / "stage0" / p.scenario.id / p.run_key, git_state=git_state
        )

    outcomes = run_phreeqc_parallel(jobs, max_workers=7, timeout_s=2 * MAX_WALL_S, on_success=save)
    failed = [preps[i].scenario.id for i, o in enumerate(outcomes) if isinstance(o, Exception)]
    if failed:
        raise SystemExit(f"Reruns failed: {failed}")


def compare(chosen: list) -> dict[str, bool]:
    print(
        "\n| Experiment | Scenario | Run key | Prior wall (s) | Files byte-identical | Manifest |"
    )
    print("| --- | --- | --- | ---: | --- | --- |")
    matched: dict[str, bool] = {}
    for exp, p, wall in chosen:
        old = RESULTS / "stage0" / p.scenario.id / p.run_key
        new = SCRATCH / "stage0" / p.scenario.id / p.run_key
        files = sorted(f.name for f in old.iterdir() if f.name != "manifest.json")
        diff = [f for f in files if (old / f).read_bytes() != (new / f).read_bytes()]
        for f in [f for f in diff if f.endswith(".parquet")]:  # report tables separately
            if pd.read_parquet(old / f).equals(pd.read_parquet(new / f)):
                diff[diff.index(f)] = f"{f} (bytes only; table equal)"
        m_old, m_new = (json.loads((d / "manifest.json").read_text("utf-8")) for d in (old, new))
        # Scenario fields added after a run was cached sit at key-neutral defaults, which the
        # run key leaves out (batch.KEY_NEUTRAL_DEFAULTS); compare without them.
        for m in (m_old, m_new):
            m["scenario"] = {
                k: v
                for k, v in m["scenario"].items()
                if not (k in KEY_NEUTRAL_DEFAULTS and KEY_NEUTRAL_DEFAULTS[k] == v)
            }
        m_diff = sorted(
            k
            for k in m_old.keys() | m_new.keys()
            if k not in VOLATILE and m_old.get(k) != m_new.get(k)
        )
        ok = not diff and not m_diff
        matched[p.run_key] = ok
        print(
            f"| {exp} | `{p.scenario.id}` | `{p.run_key[:12]}` | {wall:.0f} | "
            f"{'yes (' + str(len(files)) + ')' if not diff else 'NO: ' + ', '.join(diff)} | "
            f"{'same' if not m_diff else 'DIFFERS: ' + ', '.join(m_diff)} |"
        )
    print(f"\nAll {len(chosen)} sampled cases match: {all(matched.values())}")
    return matched


def write_population(population: list, matched: dict[str, bool]) -> None:
    rows = [
        {
            "experiment": exp,
            "sweep_id": sweep_id,
            # Scenario ids are "<sweep id>_<4-digit index>_<reagent>" (sweep.expand_stage0_sweep).
            "scenario_index": int(p.scenario.id[len(sweep_id) + 1 :][:4]),
            "scenario_id": p.scenario.id,
            "run_key": p.run_key,
            "prior_wall_s": wall,
            "sampled": p.run_key in matched,
            "matched": matched.get(p.run_key),
        }
        for exp, sweep_id, p, wall in population
    ]
    pd.DataFrame(rows).sort_values(["experiment", "sweep_id", "scenario_index"]).to_csv(
        POPULATION_CSV, index=False, lineterminator="\n"
    )


if __name__ == "__main__":
    cached, picked = sample()
    if "--compare-only" not in sys.argv:
        rerun(picked)
    outcome = compare(picked)
    write_population(cached, outcome)
    sys.exit(0 if all(outcome.values()) else 1)
