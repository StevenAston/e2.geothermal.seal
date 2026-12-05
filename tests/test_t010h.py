"""T0.10h: opt-in growth seed for new calcite and magnesite (calcite clamp fix)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from e2seal.batch import Stage0Scenario, build_batch_experiment, load_stage0_scenario
from e2seal.engine import resolve_thermo_database
from e2seal.kinetics import GROWTH_SEED_LINE, NUCLEATING_SECONDARIES, SECONDARY_REACTANTS
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.sweep import BatchSweepError, Stage0SweepSpec, expand_stage0_sweep

E05 = Path("scenarios/stage0/e05_bayer_red_mud_trace_oxic.yaml")
E01 = Path("scenarios/stage0/e01_bof_slag_equilibrium.yaml")
SEED_ID = "kin.carbonate_growth_seed"


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat"),
        overlay_path=resolve_thermo_database("thermoddem_hp_co2_overlay.dat"),
    )
    return registry, reagents


def _rate_programs(text: str) -> dict[str, str]:
    rates = text[text.index("RATES") : text.index("KINETICS")]
    return dict(re.findall(r"^(\w+)\n  -start\n(.*?)  -end\n", rates, re.MULTILINE | re.DOTALL))


def _inventories(text: str) -> dict[str, str]:
    kinetics = text[text.index("KINETICS") :]
    return dict(re.findall(r"^(secondary_\w+)\n((?:    .*\n)+)", kinetics, re.MULTILINE))


@pytest.mark.parametrize(("seed", "expected"), [(SEED_ID, 1e-8), (2.5e-7, 2.5e-7)])
def test_growth_seed_adds_area_only_to_calcite_and_magnesite_growth(
    assets: tuple[Registry, ReagentLibrary], seed: float | str, expected: float
) -> None:
    registry, reagents = assets
    base = load_stage0_scenario(E05)
    off = build_batch_experiment(base, registry, reagents)
    on = build_batch_experiment(
        base.model_copy(update={"carbonate_seed_mol_per_kgw": seed}), registry, reagents
    )
    line = re.compile(rf"^  {GROWTH_SEED_LINE} area = area \+ (\S+) \* PARM\(1\)$", re.MULTILINE)
    programs_on, programs_off = _rate_programs(on.input_text), _rate_programs(off.input_text)
    assert set(SECONDARY_REACTANTS) <= set(programs_on)
    for name, body in programs_on.items():
        found = line.findall(body)
        if name in NUCLEATING_SECONDARIES:
            assert [float(v) for v in found] == [pytest.approx(expected, rel=1e-12)]
            # Growth branch only: after "100 REM", before the growth rate at 1000.
            assert (
                body.index("  100 REM")
                < body.index(f"  {GROWTH_SEED_LINE} ")
                < body.index("  1000 growth")
            )
        else:
            assert not found
        assert not line.findall(programs_off[name])
    # No solid is added: the inventories are unchanged.
    assert _inventories(on.input_text) == _inventories(off.input_text)
    assert on.resolved_inputs["carbonate_seed_mol_per_kgw"] == pytest.approx(expected)
    assert "carbonate_seed_mol_per_kgw" not in off.resolved_inputs
    assert (SEED_ID in on.used_parameter_ids) == (seed == SEED_ID)
    assert SEED_ID not in off.used_parameter_ids
    assert on.run_key != off.run_key


def test_growth_seed_rejected_outside_kinetic_precipitation() -> None:
    e05 = load_stage0_scenario(E05).model_dump()
    with pytest.raises(ValidationError, match="carbonate_seed_mol_per_kgw applies only"):
        Stage0Scenario.model_validate(
            {**e05, "precipitation_model": "equilibrium", "carbonate_seed_mol_per_kgw": SEED_ID}
        )
    e01 = load_stage0_scenario(E01).model_dump()
    with pytest.raises(ValidationError, match="carbonate_seed_mol_per_kgw applies only"):
        Stage0Scenario.model_validate({**e01, "carbonate_seed_mol_per_kgw": 1e-8})


def test_growth_seed_rejects_non_positive_values(assets: tuple[Registry, ReagentLibrary]) -> None:
    registry, reagents = assets
    bad = load_stage0_scenario(E05).model_copy(update={"carbonate_seed_mol_per_kgw": 0.0})
    with pytest.raises(Exception, match="must be > 0"):
        build_batch_experiment(bad, registry, reagents)
    with pytest.raises(ValidationError, match="must be > 0"):
        Stage0SweepSpec(
            id="s",
            name="s",
            experiment="E0.2",
            reagent_ids=("basalt",),
            temperatures_k=(423.15,),
            carbonate_seeds_mol_per_kgw=(-1e-8,),
        )


def test_seed_axis_appends_cases_without_renumbering() -> None:
    common = {
        "id": "s",
        "name": "s",
        "experiment": "E0.2",
        "reagent_ids": ("basalt", "olivine"),
        "temperatures_k": (423.15,),
    }
    plain = expand_stage0_sweep(Stage0SweepSpec(**common))
    seeded = expand_stage0_sweep(
        Stage0SweepSpec(**common, carbonate_seeds_mol_per_kgw=(1e-10, 1e-8, 1e-6))
    )
    assert [s.id for s in plain] == ["s_0000_basalt", "s_0001_olivine"]
    assert len(seeded) == 6
    assert [s.carbonate_seed_mol_per_kgw for s in seeded[:3]] == [1e-10, 1e-8, 1e-6]
    assert {s.reagent_id for s in seeded[:3]} == {"basalt"}
    assert all(s.carbonate_seed_mol_per_kgw is None for s in plain)
    e03 = Stage0SweepSpec(
        id="t",
        name="t",
        experiment="E0.3",
        reagent_ids=("basalt",),
        temp_a_k_list=(423.15,),
        temp_b_k_list=(373.15,),
        carbonate_seeds_mol_per_kgw=(1e-8,),
    )
    with pytest.raises(BatchSweepError, match="applies only to E0.2/E0.5"):
        expand_stage0_sweep(e03)
