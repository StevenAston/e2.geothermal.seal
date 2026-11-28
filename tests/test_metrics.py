"""Unit and integration tests for Stage 0 metrics (T0.8, SPEC §7.3–§7.4)."""

from __future__ import annotations

import ast
from pathlib import Path

import pandas as pd
import pytest

from e2seal.batch import (
    DEFAULT_DB_NAME,
    DEFAULT_OVERLAY_NAME,
    RunManifest,
    Stage0Scenario,
    build_batch_experiment,
    load_stage0_scenario,
    run_batch_scenario,
    run_batch_scenarios,
)
from e2seal.engine import EngineVersions, resolve_thermo_database
from e2seal.metrics import (
    CO2_MOLAR_MASS_KG_PER_MOL,
    GATE0_EVALUATION_TIME_S,
    Stage0SummaryMetrics,
    compute_batch_metrics,
    write_batch_metrics,
)
from e2seal.reagents import ReagentLibrary, ReagentSpec, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate

DB = resolve_thermo_database(DEFAULT_DB_NAME)
OVERLAY = resolve_thermo_database(DEFAULT_OVERLAY_NAME)
SCENARIOS_DIR = Path("scenarios/stage0")


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(Path("data/reagents"), bib, DB, overlay_path=OVERLAY)
    return registry, reagents


def _synthetic_manifest(
    *,
    experiment: str,
    reagent: ReagentSpec,
    reagent_mass_kg: float = 1.0,
    scenario_id: str = "synthetic_test",
) -> RunManifest:
    v0 = sum(
        (reagent_mass_kg * p.mass_fraction.value / p.molar_mass.value) * p.molar_volume.value
        for p in reagent.phases
    )
    return RunManifest(
        run_key="a" * 64,
        scenario={"id": scenario_id, "experiment": experiment},
        resolved_inputs={"experiment": experiment, "reagent_id": reagent.id},
        used_parameter_ids=["fluid.nacl_molality"],
        used_parameters={},
        reagent_id=reagent.id,
        used_reagent_ids=[reagent.id],
        initial_solid_volume_m3_per_kgw=v0,
        initial_reagent_mass_kg_per_kgw=reagent_mass_kg,
        initial_primary_moles={
            p.db_phase: reagent_mass_kg * p.mass_fraction.value / p.molar_mass.value
            for p in reagent.phases
        },
        git_commit="test",
        git_dirty=False,
        engine_versions=EngineVersions(
            phreeqc_version="3.0.0",
            binding_name="phreeqcrm.iphreeqc",
            binding_version="0.0.20",
            phreeqcrm_version="0.0.20",
            database_name=DEFAULT_DB_NAME,
            database_sha256="b" * 64,
        ),
        max_ionic_strength=0.1,
        high_ionic_strength_warning=False,
        warnings="",
        output_files=[],
    )


def _pure_forsterite_reagent(reagents: ReagentLibrary) -> ReagentSpec:
    olivine = reagents.get("olivine")
    fo = next(p for p in olivine.phases if p.name == "forsterite")
    pure_fo = fo.model_copy(
        update={"mass_fraction": fo.mass_fraction.model_copy(update={"value": 1.0})}
    )
    zero_traces = [
        tr.model_copy(
            update={
                "host_phase": "forsterite",
                "content": tr.content.model_copy(update={"value": 0.0}),
            }
        )
        for tr in olivine.trace_elements
    ]
    return olivine.model_copy(update={"phases": [pure_fo], "trace_elements": zero_traces})


def test_hand_calculated_forsterite_full_carbonation_analytical_and_phreeqc(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    pure_fo = _pure_forsterite_reagent(reagents)
    fo_phase = pure_fo.phases[0]
    m0_mol = 1.0 / fo_phase.molar_mass.value

    vm_mag = registry.get("kin.magnesite.molar_volume").value
    vm_qtz = registry.get("kin.quartz.molar_volume").value
    vm_fo = fo_phase.molar_volume.value
    expected_ratio = (2.0 * vm_mag + vm_qtz) / vm_fo
    expected_delta_frac = expected_ratio - 1.0
    expected_co2_mol_kg = 2.0 / fo_phase.molar_mass.value
    expected_co2_t_t = expected_co2_mol_kg * CO2_MOLAR_MASS_KG_PER_MOL

    # 1. Exact synthetic full conversion: Mg2SiO4 + 2 CO2 -> 2 MgCO3 + SiO2
    manifest = _synthetic_manifest(experiment="E0.1", reagent=pure_fo, reagent_mass_kg=1.0)
    synthetic_df = pd.DataFrame(
        [
            {
                "time": 0.0,
                "temp(C)": 150.0,
                "pH": 5.2,
                "pe": -1.5,
                "mu": 0.2,
                "mass_H2O": 0.92,
                "Magnesite(Natur)": 2.0 * m0_mol,
                "Quartz(alpha)": m0_mol,
            }
        ]
    )
    pure_lib = ReagentLibrary(
        {"olivine": pure_fo, "host_granitoid": reagents.get("host_granitoid")}
    )
    res = compute_batch_metrics((manifest, synthetic_df), registry, pure_lib)
    assert res.summary.final_solid_volume_ratio == pytest.approx(expected_ratio, rel=1e-12)
    assert res.summary.final_delta_solid_volume_frac == pytest.approx(
        expected_delta_frac, rel=1e-12
    )
    assert res.summary.final_co2_mineralised_mol_per_kg_reagent == pytest.approx(
        expected_co2_mol_kg, rel=1e-12
    )
    assert res.summary.final_co2_mineralised_t_per_t == pytest.approx(expected_co2_t_t, rel=1e-12)
    assert res.summary.final_temperature_k == pytest.approx(423.15)
    assert "kin.magnesite.molar_volume" in res.summary.used_parameter_ids
    assert "kin.quartz.molar_volume" in res.summary.used_parameter_ids

    # 2. Live PHREEQC E0.1 confirmation on pure forsterite (oxic NaCl avoids host-rock cations).
    scen = Stage0Scenario(
        id="pure_fo_e01",
        name="Pure forsterite E0.1 stoichiometry check",
        experiment="E0.1",
        reagent_id="olivine",
        temperature_k=423.15,
        pressure_pa="pore_pressure_base",
        solid_water_ratio=1.0,
        redox="oxic",
    )
    live_run = run_batch_scenario(scen, registry, pure_lib, results_dir=tmp_path)
    live_metrics = compute_batch_metrics(live_run, registry, pure_lib)
    assert live_metrics.summary.final_solid_volume_ratio == pytest.approx(expected_ratio, rel=2e-3)
    assert live_metrics.summary.final_co2_mineralised_t_per_t == pytest.approx(
        expected_co2_t_t, rel=2e-3
    )


def test_preexisting_carbonate_baseline_and_dolomite_stoichiometry(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    red_mud = reagents.get("bayer_red_mud")
    mass_kg = 2.0
    moles_map = {
        p.name: mass_kg * p.mass_fraction.value / p.molar_mass.value for p in red_mud.phases
    }

    # Unreacted kinetic E0.2 t=0 state must give exactly zero delta volume and zero CO2 mineralised.
    manifest_kin = _synthetic_manifest(experiment="E0.2", reagent=red_mud, reagent_mass_kg=mass_kg)
    df_zero = pd.DataFrame(
        [
            {
                "time": 1.0,
                "temp(C)": 150.0,
                "pH": 7.0,
                "pe": 6.0,
                "mu": 0.1,
                "mass_H2O": 1.0,
                **{f"k_primary_bayer_red_mud_{name}": val for name, val in moles_map.items()},
                "k_secondary_calcite": 0.0,
                "k_secondary_magnesite": 0.0,
                "k_secondary_quartz": 0.0,
                "k_secondary_chalcedony": 0.0,
            }
        ]
    )
    res_zero = compute_batch_metrics((manifest_kin, df_zero), registry, reagents)
    assert res_zero.summary.final_delta_solid_volume_frac == pytest.approx(0.0, abs=1e-12)
    assert res_zero.summary.final_co2_mineralised_mol_per_kg_reagent == pytest.approx(
        0.0, abs=1e-12
    )
    assert res_zero.summary.final_co2_mineralised_t_per_t == pytest.approx(0.0, abs=1e-12)

    # E0.1 with pre-existing primary Calcite + Dolomite (2 C/mol) + extra Siderite.
    manifest_eq = _synthetic_manifest(experiment="E0.1", reagent=red_mud, reagent_mass_kg=mass_kg)
    df_dol = pd.DataFrame(
        [
            {
                "time": 0.0,
                "temp(C)": 150.0,
                "pH": 5.8,
                "pe": -1.0,
                "mu": 0.2,
                "mass_H2O": 1.0,
                "Calcite": moles_map["calcite"],
                "Hematite": moles_map["hematite"],
                "Goethite": moles_map["goethite"],
                "Dolomite": 1.5,
                "Siderite": 0.5,
            }
        ]
    )
    res_dol = compute_batch_metrics((manifest_eq, df_dol), registry, reagents)
    expected_c_added_mol_per_kg = (1.5 * 2.0 + 0.5 * 1.0) / mass_kg
    assert res_dol.summary.final_co2_mineralised_mol_per_kg_reagent == pytest.approx(
        expected_c_added_mol_per_kg, rel=1e-12
    )
    assert res_dol.summary.final_co2_mineralised_t_per_t == pytest.approx(
        expected_c_added_mol_per_kg * CO2_MOLAR_MASS_KG_PER_MOL, rel=1e-12
    )


def test_e02_kinetic_interpolation_and_separated_step_volumes(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    lime = reagents.get("lime")
    port = lime.phases[0]
    m0 = 1.0 / port.molar_mass.value
    v0 = m0 * port.molar_volume.value
    vm_cal = registry.get("kin.calcite.molar_volume").value

    # Bracket 2 yr (63,115,200 s) linearly between 3e7 s and 1e8 s.
    t_vals = [1.0e6, 3.0e7, 1.0e8]
    react_fracs = [0.2, 0.5, 1.0]
    rows = []
    for t_s, frac in zip(t_vals, react_fracs, strict=True):
        rows.append(
            {
                "time": t_s,
                "temp(C)": 150.0,
                "pH": 6.2,
                "pe": -2.0,
                "mu": 0.25,
                "mass_H2O": 0.96,
                "k_primary_lime_portlandite": m0 * (1.0 - frac),
                "k_secondary_calcite": m0 * frac,
                "Cr(6)(mol/kgw)": 1.0e-7 * frac,
            }
        )

    manifest_e02 = _synthetic_manifest(experiment="E0.2", reagent=lime, reagent_mass_kg=1.0)
    res_e02 = compute_batch_metrics((manifest_e02, pd.DataFrame(rows)), registry, reagents)

    delta_frac_3e7 = ((m0 * 0.5 * port.molar_volume.value + m0 * 0.5 * vm_cal) - v0) / v0
    delta_frac_1e8 = ((m0 * vm_cal) - v0) / v0
    expected_2yr = delta_frac_3e7 + ((GATE0_EVALUATION_TIME_S - 3.0e7) / (1.0e8 - 3.0e7)) * (
        delta_frac_1e8 - delta_frac_3e7
    )

    assert res_e02.summary.delta_solid_volume_frac_at_2yr == pytest.approx(expected_2yr, rel=1e-12)
    assert res_e02.summary.final_delta_solid_volume_frac == pytest.approx(
        (vm_cal / port.molar_volume.value) - 1.0, rel=1e-12
    )
    assert res_e02.summary.max_trace_mol_per_kgw["Cr(6)"] == pytest.approx(1.0e-7, rel=1e-12)

    # E0.3 / E0.4 separated-step precipitated volumes divide cleanly by mass_H2O != 1.0.
    vm_mag = registry.get("kin.magnesite.molar_volume").value
    vm_qtz = registry.get("kin.quartz.molar_volume").value
    manifest_e03 = _synthetic_manifest(experiment="E0.3", reagent=lime, reagent_mass_kg=1.0)
    df_e03 = pd.DataFrame(
        [
            {
                "time": 0.0,
                "temp(C)": 204.0,
                "pH": 4.4,
                "pe": -1.8,
                "mu": 0.2,
                "mass_H2O": 0.95,
                "Calcite": 0.01,
                "Magnesite(Natur)": 0.002,
                "Quartz(alpha)": 0.004,
            }
        ]
    )
    res_e03 = compute_batch_metrics((manifest_e03, df_e03), registry, reagents)
    assert res_e03.summary.final_solid_volume_ratio is None
    assert res_e03.summary.final_delta_solid_volume_frac is None
    assert res_e03.summary.final_co2_mineralised_t_per_t is None
    assert res_e03.summary.precipitated_carbonate_volume_m3_per_kgw == pytest.approx(
        (0.01 * vm_cal + 0.002 * vm_mag) / 0.95, rel=1e-12
    )
    assert res_e03.summary.precipitated_silica_volume_m3_per_kgw == pytest.approx(
        (0.004 * vm_qtz) / 0.95, rel=1e-12
    )


def test_live_stage0_examples_metrics_and_serialization(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    scenarios = [load_stage0_scenario(p) for p in sorted(SCENARIOS_DIR.glob("*.yaml"))]
    # Ensure build_batch_experiment stays unaffected by additional secondary_phases registry IDs.
    assert build_batch_experiment(scenarios[0], registry, reagents).run_key

    runs = run_batch_scenarios(
        scenarios, registry, reagents, results_dir=tmp_path, show_progress=False
    )
    by_exp = {r.manifest.scenario["experiment"]: r for r in runs}

    m_e01 = compute_batch_metrics(by_exp["E0.1"], registry, reagents)
    assert m_e01.summary.final_delta_solid_volume_frac is not None
    assert m_e01.summary.final_delta_solid_volume_frac > 0.0
    assert m_e01.summary.final_co2_mineralised_t_per_t is not None
    assert m_e01.summary.final_co2_mineralised_t_per_t > 0.0

    m_e02 = compute_batch_metrics(by_exp["E0.2"], registry, reagents)
    assert len(m_e02.time_series) == 12
    assert m_e02.summary.delta_solid_volume_frac_at_2yr is not None

    m_e03 = compute_batch_metrics(by_exp["E0.3"], registry, reagents)
    assert m_e03.summary.precipitated_carbonate_volume_m3_per_kgw > 0.0

    m_e04 = compute_batch_metrics(by_exp["E0.4"], registry, reagents)
    assert m_e04.summary.precipitated_silica_volume_m3_per_kgw > 0.0

    m_e05 = compute_batch_metrics(by_exp["E0.5"], registry, reagents)
    assert 2.0 <= m_e05.summary.final_pH <= 13.0
    assert m_e05.summary.max_trace_mol_per_kgw["V(5)"] > 0.0
    assert m_e05.summary.max_trace_mol_per_kgw["Se(6)"] > 0.0

    written = write_batch_metrics(by_exp["E0.2"].run_dir, m_e02)
    assert all(p.is_file() for p in written.values())
    assert len(pd.read_parquet(written["timeseries_parquet"])) == 12
    assert not pd.read_csv(written["phase_amounts_csv"]).empty
    reloaded = Stage0SummaryMetrics.model_validate_json(
        written["summary_json"].read_text(encoding="utf-8")
    )
    assert reloaded == m_e02.summary


def test_metrics_module_isolates_unit_conversions_in_engine() -> None:
    tree = ast.parse(Path("src/e2seal/metrics.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert "e2seal.units" not in imported_modules
    assert "e2seal.engine" in imported_modules
