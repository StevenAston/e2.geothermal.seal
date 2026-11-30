"""Generate the T0.10b inputs from the production E0.2 grid and registry.

From the project root: pixi run python docs/validation/t010b_cases.py
"""

from pathlib import Path

import yaml

from e2seal.batch import Stage0Scenario
from e2seal.registry import Registry, load_and_validate
from e2seal.sweep import expand_stage0_sweep, load_stage0_sweep

GRID = Path("scenarios/stage0/sweeps/e02_kinetic_grid.yaml")
PHASES = ("calcite", "magnesite", "quartz", "chalcedony")
PERTURBATIONS = (
    ("pref_low", "prefactor", 0.01),
    ("pref_high", "prefactor", 100.0),
    ("barrier_low", "barrier", 0.5),
    ("barrier_high", "barrier", 2.0),
)


def cases(registry: Registry) -> list[Stage0Scenario]:
    scenarios = []
    for base in expand_stage0_sweep(load_stage0_sweep(GRID)):
        temperature = base.temperature_k
        if isinstance(temperature, str):
            temperature = registry.value(temperature)
        at_reference_size = base.particle_diameter_m == 5e-5
        anoxic_kinetic = base.redox == "anoxic" and base.precipitation_model == "kinetic"
        sensitivity = (
            base.reagent_id in {"basalt", "olivine", "bof_slag", "fly_ash_c"}
            and temperature in {423.15, 477.15}
            and at_reference_size
            and anoxic_kinetic
        )
        # Pair both precipitation models across every gate-eligible Class C size and redox.
        ash_size_control = base.reagent_id == "fly_ash_c" and temperature >= 423.15
        basalt_literature_control = (
            base.reagent_id == "basalt"
            and temperature == registry.value("temp_a_cooled")
            and at_reference_size
            and anoxic_kinetic
        )
        if sensitivity or ash_size_control or basalt_literature_control:
            scenarios.append(base)
        if sensitivity:
            for label, parameter, multiplier in PERTURBATIONS:
                keys = [f"kin.{phase}.nucleation_{parameter}" for phase in PHASES]
                scenarios.append(
                    base.model_copy(
                        update={
                            "id": f"{base.id}_{label}",
                            "registry_overrides": {
                                key: registry.value(key) * multiplier for key in keys
                            },
                        }
                    )
                )
    return scenarios


if __name__ == "__main__":
    registry, _ = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    target = Path("results/t010b/scenarios")
    target.mkdir(parents=True, exist_ok=True)
    for scenario in cases(registry):
        (target / f"{scenario.id}.yaml").write_text(
            yaml.safe_dump(scenario.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
        )
        # Sample the experimental durations directly. The production grid has a
        # single interval from day 10 to day 100, over which uptake can change.
        days = {
            "e02_kinetic_grid_0004_basalt": (60,),
            "e02_kinetic_grid_0064_olivine": (14, 28, 56),
        }.get(scenario.id)
        if days:
            times = tuple(t for t in scenario.output_times_s if t <= 10 * 86400)
            timed = scenario.model_copy(
                update={
                    "id": f"{scenario.id}_experiment_times",
                    "output_times_s": times + tuple(d * 86400.0 for d in days),
                }
            )
            benchmark = target.parent / "experiment_times"
            benchmark.mkdir(exist_ok=True)
            (benchmark / f"{timed.id}.yaml").write_text(
                yaml.safe_dump(timed.model_dump(mode="json"), sort_keys=False), encoding="utf-8"
            )
