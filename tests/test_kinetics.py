"""Acceptance checks for SPEC §6.3 using the production RATES/KINETICS in IPhreeqc."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError

from e2seal.engine import resolve_thermo_database, run_phreeqc, temp_k_to_phreeqc_c
from e2seal.kinetics import KineticBlocks, KineticControls, build_kinetics, specific_surface_area
from e2seal.reagents import ReagentLibrary, ReagentSpec, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate

DB = resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat")
OVERLAY = resolve_thermo_database("thermoddem_hp_co2_overlay.dat")


@pytest.fixture(scope="module")
def library() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(Path("data/reagents"), bib, DB, overlay_path=OVERLAY)
    return registry, reagents


def test_area_from_spheres() -> None:
    # One kg of 50 µm spheres at 3000 kg/m³ exposes 40 m² before roughening.
    assert specific_surface_area(3000, 50e-6, 2.5) == pytest.approx(100)
    for invalid in (0, -1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            specific_surface_area(3000, invalid, 1)


@pytest.mark.parametrize("times", [(), (0,), (1, 1), (2, 1), (1, float("inf"))])
def test_schedule_requires_increasing_elapsed_seconds(times: tuple[float, ...]) -> None:
    with pytest.raises(ValidationError):
        KineticControls(output_times_s=times)


@pytest.mark.parametrize("temperature", [298.15, 473.15])
def test_forsterite_initial_rate_and_mg_balance(
    library: tuple[Registry, ReagentLibrary], temperature: float
) -> None:
    registry, reagents = library
    olivine = reagents.get("olivine")
    phase = next(p for p in olivine.phases if p.name == "forsterite")
    mass_kg, diameter_m = 0.1, 50e-6
    # Pure-forsterite test fraction. Leave the independently measured reagent density in place.
    pure = single_phase(olivine, phase.name)
    dt = 1.0
    blocks = build_kinetics(
        registry,
        [(pure, mass_kg)],
        diameter_m,
        KineticControls(output_times_s=(dt,)),
        kinetic_secondaries=False,
    )
    result = run_phreeqc(
        f"""SOLUTION 1
  temp {temp_k_to_phreeqc_c(temperature)}
  pressure 250
  units mol/kgw
  pH 3
  Na 0.05
  Cl 0.051
  -water 10000
{blocks.rates}
{blocks.kinetics}
SELECTED_OUTPUT
  -reset false
  -high_precision true
  -kinetic_reactants primary_olivine_forsterite
USER_PUNCH
  -headings mg_mol omega
  10 PUNCH TOTMOLE("Mg"), SR("Forsterite")
END
""",
        DB,
        OVERLAY,
    ).table
    # Hand reference from Palandri & Kharaka Tables 20/23, independent of the rate library.
    area = 6 * mass_kg / (3310 * diameter_m)
    theta = (1 / 298.15 - 1 / temperature) / 8.314462618
    expected = (
        dt
        * area
        * (
            10**-6.85 * math.exp(67200 * theta) * 10 ** (-3 * 0.470)
            + 10**-10.64 * math.exp(79000 * theta)
        )
    )
    initial, final = result.iloc[0], result.iloc[-1]
    assert initial["omega"] < 1e-6
    reacted = -final["dk_primary_olivine_forsterite"]
    assert reacted == pytest.approx(expected, rel=0.01, abs=0)
    assert final["mg_mol"] - initial["mg_mol"] == pytest.approx(2 * reacted, rel=1e-5, abs=0)


def single_phase(reagent: ReagentSpec, name: str, db_phase: str | None = None) -> ReagentSpec:
    """Make a pure mineral sample for a rate measurement."""
    phase = next(p for p in reagent.phases if p.name == name)
    fraction = phase.mass_fraction.model_copy(update={"value": 1.0})
    sample = phase.model_copy(
        update={"mass_fraction": fraction, "db_phase": db_phase or phase.db_phase}
    )
    return reagent.model_copy(update={"phases": [sample], "trace_elements": []})


def trajectory(
    blocks: KineticBlocks, temp_k: float, solutes: str, names: str, observables: dict[str, str]
) -> pd.DataFrame:
    result = run_phreeqc(
        f"""SOLUTION 1
  temp {temp_k_to_phreeqc_c(temp_k)}
  pressure 250
  units mol/kgw
  Na 0.05
  Cl 0.05 charge
{solutes}
{blocks.rates}
{blocks.kinetics}
SELECTED_OUTPUT
  -reset false
  -high_precision true
  -time true
  -kinetic_reactants {names}
USER_PUNCH
  -headings {" ".join(observables)}
  10 PUNCH {", ".join(observables.values())}
END
""",
        DB,
        OVERLAY,
    )
    return result.table


with (Path(__file__).parent / "fixtures/primary_flux_ph3.csv").open(encoding="utf-8") as f:
    PRIMARY_REFERENCES = list(csv.DictReader(f))


@pytest.mark.parametrize(
    "reference", PRIMARY_REFERENCES, ids=[r["component"] for r in PRIMARY_REFERENCES]
)
@pytest.mark.parametrize(("temp_k", "column"), [(298.15, "flux_25c"), (473.15, "flux_200c")])
def test_primary_fluxes(
    library: tuple[Registry, ReagentLibrary], reference: dict[str, str], temp_k: float, column: str
) -> None:
    """Independent far-from-equilibrium reference in mol/(m² s), pH 3 and no dissolved CO2."""
    registry, reagents = library
    sample = single_phase(reagents.get(reference["reagent"]), reference["component"])
    phase = sample.phases[0]
    name = f"primary_{sample.id}_{phase.name}"
    mass_kg, diameter_m = 1e-6, 50e-6
    moles = mass_kg / phase.molar_mass.value
    area = 6 * mass_kg / (sample.density.value * diameter_m)
    expected_flux = float(reference[column])
    # Choose a window resolving the initial slope while dissolving just 20 ppm of the grain.
    dt = 2e-5 * moles / (area * expected_flux)
    blocks = build_kinetics(
        registry,
        [(sample, mass_kg)],
        diameter_m,
        KineticControls(output_times_s=(dt,), tolerance_mol=1e-16),
        kinetic_secondaries=False,
    )
    table = trajectory(
        blocks, temp_k, "  pH 3\n  -water 100", name, {"omega": f'SR("{phase.db_phase}")'}
    )
    assert table.iloc[-1]["omega"] < 0.001
    measured = -table.iloc[-1][f"dk_{name}"] / (dt * area)
    assert measured == pytest.approx(expected_flux, rel=0.01, abs=0)


PHASES = {
    "calcite": ("Calcite", "Ca"),
    "magnesite": ("Magnesite(Natur)", "Mg"),
    "quartz": ("Quartz(alpha)", "Si"),
    "chalcedony": ("Chalcedony", "Si"),
}


@pytest.mark.parametrize("mineral", PHASES)
@pytest.mark.parametrize("temp_k", [298.15, 473.15])
@pytest.mark.parametrize("seeded", [False, True], ids=["nucleation", "seeded-growth"])
def test_secondary_initial_rate(
    library: tuple[Registry, ReagentLibrary], mineral: str, temp_k: float, seeded: bool
) -> None:
    registry, reagents = library
    phase, element = PHASES[mineral]
    # Isolate the growth surface by substituting a single end member in a test powder.
    seed = single_phase(reagents.get("bayer_red_mud"), "calcite", phase)
    dt = 1e-4 if seeded else 0.1
    blocks = build_kinetics(
        registry,
        [(seed, 0.05)] if seeded else [],
        50e-6,
        KineticControls(output_times_s=(dt,), tolerance_mol=1e-15),
    )
    # SI 1 gives measurable production from zero. SI 0.1 isolates seeded crystal growth.
    si = 0.1 if seeded else 1
    solutes = f"  pH 7.5\n  {element} 0.001 {phase} {si}"
    if element != "Si":
        solutes += "\n  C(4) 0.005"
    name = f"secondary_{mineral}"
    table = trajectory(
        blocks,
        temp_k,
        solutes,
        name,
        {"omega": f'SR("{phase}")', "h": 'ACT("H+")', "co2": 'ACT("CO2")', "aqsi": 'ACT("H4SiO4")'},
    )
    initial = table.iloc[0]
    omega = initial["omega"]
    assert omega == pytest.approx(10**si)
    nuclei = 1e-10 * math.exp(-1e8 / (temp_k**3 * math.log(omega) ** 2))
    theta = (1 / 298.15 - 1 / temp_k) / 8.314462618
    if mineral == "calcite":
        # PK Table 33 forward flux, dissolved CO2 correction, PHREEQC calcite affinity.
        forward = (
            10**-0.30 * math.exp(14400 * theta) * initial["h"]
            + 10**-5.81 * math.exp(23500 * theta)
            + 10**-3.48 * math.exp(35400 * theta) * initial["co2"]
        )
        growth = forward * (omega ** (2 / 3) - 1)
    elif mineral == "magnesite":
        # Reference is anchored at 100 °C, as measured in Saldi et al. (2009).
        k = 6.5e-12 * math.exp(80200 / 8.314462618 * (1 / 373.15 - 1 / temp_k))
        growth = k * (omega - 1) ** 2
    else:
        # PK Table 6 reverse coefficient times aqueous silica activity excess.
        growth = 10**-9.42 * math.exp(49800 * theta) * initial["aqsi"] * (1 - 1 / omega)
    area = 6 * 0.05 / (3050 * 50e-6) if seeded else 0
    observed = table.iloc[-1][f"k_{name}"] / dt
    assert observed == pytest.approx(nuclei + area * growth, rel=0.01, abs=0)


@pytest.mark.parametrize("temp_k", [298.15, 473.15])
@pytest.mark.parametrize("al", [0, 1e-5])
def test_glass_and_pyroxene_keep_distinct_rates(
    library: tuple[Registry, ReagentLibrary], temp_k: float, al: float
) -> None:
    registry, reagents = library
    basalt = reagents.get("basalt")
    # Same Diopside stoichiometry and initial surface area for both fractions.
    basalt = basalt.model_copy(
        update={"phases": [p for p in basalt.phases if p.db_phase == "Diopside"]}
    )
    dt = 0.1
    blocks = build_kinetics(registry, [(basalt, 0.1)], 50e-6, KineticControls(output_times_s=(dt,)))
    glass = "primary_basalt_basaltic_glass"
    crystal = "primary_basalt_clinopyroxene_diopside"
    table = trajectory(
        blocks,
        temp_k,
        f"  pH 3\n  Al {al}\n  -water 1000",
        f"{glass} {crystal}",
        {"al": 'ACT("Al+3")', "h": 'ACT("H+")', "si_mol": 'TOTMOLE("Si")'},
    )
    initial, final = table.iloc[0], table.iloc[-1]
    area = 6 * 0.1 * 0.20 / (2950 * 50e-6)
    theta = (1 / 298.15 - 1 / temp_k) / 8.314462618
    # Gislason & Oelkers eqs. 12 and 13, mol Si/(cm² s) -> mol CaMgSi2O6/(m² s).
    activity_term = initial["h"] / (initial["al"] + 1e-4 * initial["h"] ** 3) ** (1 / 3)
    glass_flux = (1e4 / 2) * 10**-5.6 * math.exp(-25500 / (8.314462618 * temp_k)) * activity_term
    crystal_flux = 10**-6.36 * math.exp(96100 * theta) * initial[
        "h"
    ] ** 0.710 + 10**-11.11 * math.exp(40600 * theta)
    for name, flux in [(glass, glass_flux), (crystal, crystal_flux)]:
        assert -final[f"dk_{name}"] == pytest.approx(flux * area * dt, rel=0.01, abs=0)
    expected_si = -2 * (final[f"dk_{glass}"] + final[f"dk_{crystal}"])
    assert final["si_mol"] == pytest.approx(expected_si, rel=1e-5, abs=0)


@pytest.mark.parametrize("si", [-3, -0.001, 0, 0.001])
def test_primary_approach_to_equilibrium(
    library: tuple[Registry, ReagentLibrary], si: float
) -> None:
    registry, reagents = library
    quartz = single_phase(reagents.get("host_granitoid"), "quartz")
    name = "primary_host_granitoid_quartz"
    blocks = build_kinetics(
        registry,
        [(quartz, 0.01)],
        50e-6,
        KineticControls(output_times_s=(1,)),
        kinetic_secondaries=False,
    )
    table = trajectory(
        blocks,
        473.15,
        f"  pH 9\n  pe -3\n  Si 0.001 Quartz(alpha) {si}",
        name,
        {"omega": 'SR("Quartz(alpha)")'},
    )
    theta = (1 / 298.15 - 1 / 473.15) / 8.314462618
    # Alkaline pH also exercises the negative H+ order of the quartz base mechanism.
    forward = 10**-13.40 * math.exp(90900 * theta) + 10**-16.29 * math.exp(108366 * theta) * 10**4.5
    expected = (6 * 0.01 / (2670 * 50e-6)) * forward * max(0, 1 - 10**si)
    assert table.iloc[0]["omega"] == pytest.approx(10**si)
    reacted = -table.iloc[-1][f"dk_{name}"]
    assert reacted == pytest.approx(expected, rel=0.01, abs=1e-15)


@pytest.mark.parametrize(
    "reagent_id",
    [
        "basalt",
        "olivine",
        "bof_slag",
        "bayer_red_mud",
        "fly_ash_f",
        "fly_ash_c",
        "lime",
        "host_granitoid",
    ],
)
def test_complete_assemblage_and_elapsed_times(
    library: tuple[Registry, ReagentLibrary], reagent_id: str
) -> None:
    registry, reagents = library
    reagent = reagents.get(reagent_id)
    blocks = build_kinetics(
        registry, [(reagent, 0.001)], 50e-6, KineticControls(output_times_s=(0.1, 0.3, 1))
    )
    names = [f"primary_{reagent_id}_{p.name}" for p in reagent.phases]
    names.extend(f"secondary_{mineral}" for mineral in PHASES)
    data = trajectory(blocks, 423.15, "  pH 5\n  C(4) 0.01", " ".join(names), {"h": 'ACT("H+")'})
    assert data["time"].iloc[1:].tolist() == pytest.approx([0.1, 0.3, 1])
    assert all(data.iloc[-1][f"k_{name}"] >= 0 for name in names)
    assert any(data.iloc[-1][f"dk_{name}"] < 0 for name in names if name.startswith("primary_"))
    assert all(pid in registry for pid in blocks.parameter_ids)


def test_new_solid_can_redissolve_without_negative_inventory(
    library: tuple[Registry, ReagentLibrary],
) -> None:
    registry, _ = library
    blocks = build_kinetics(registry, [], 50e-6, KineticControls(output_times_s=(100,)))
    result = run_phreeqc(
        f"""SOLUTION 1
  temp 150
  pressure 250
  units mol/kgw
  pH 7.5
  Na 0.05
  Cl 0.05 charge
  C(4) 0.005
  Ca 0.001 Calcite 1
{blocks.rates}
{blocks.kinetics}
SELECTED_OUTPUT
  -reset false
  -high_precision true
  -kinetic_reactants secondary_calcite
USER_PUNCH
  -headings ca_mol
  10 PUNCH TOTMOLE("Ca")
END
SOLUTION 2
  temp 150
  pressure 250
  units mol/kgw
  pH 3
  Na 0.05
  Cl 0.05 charge
END
USE solution 2
USE kinetics 1
END
""",
        DB,
        OVERLAY,
    ).table
    first, final = result.iloc[1], result.iloc[-1]
    assert first["k_secondary_calcite"] > 0
    assert 0 <= final["k_secondary_calcite"] < first["k_secondary_calcite"]
    assert final["ca_mol"] == pytest.approx(
        first["k_secondary_calcite"] - final["k_secondary_calcite"], rel=1e-5, abs=0
    )
