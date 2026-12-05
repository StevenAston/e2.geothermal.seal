"""T0.10g: opt-in Cr/V solubility phases and the primary dissolution-rate multiplier."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from e2seal.batch import (
    DEFAULT_DB_NAME,
    DEFAULT_OVERLAY_NAME,
    TRACE_PHASES_OVERLAY_NAME,
    TRACE_SOLUBILITY_PHASES,
    Stage0Scenario,
    build_batch_experiment,
    load_stage0_scenario,
    run_batch_scenario,
)
from e2seal.engine import resolve_thermo_database, sha256_file
from e2seal.kinetics import NUCLEATING_SECONDARIES, KineticControls, build_kinetics
from e2seal.metrics import SECONDARY_PHASE_MOLAR_VOLUME_IDS, compute_batch_metrics
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.sweep import expand_stage0_sweep, load_stage0_sweep

DB = resolve_thermo_database(DEFAULT_DB_NAME)
CO2_OVERLAY = resolve_thermo_database(DEFAULT_OVERLAY_NAME)
E05 = Path("scenarios/stage0/e05_bayer_red_mud_trace_oxic.yaml")
SWEEPS = Path("scenarios/stage0/sweeps")


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(Path("data/reagents"), bib, DB, overlay_path=CO2_OVERLAY)
    return registry, reagents


def test_new_fields_leave_committed_run_keys_unchanged(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    """Main-grid keys must not move: rebuild T0.10c cases and match the committed run index."""
    registry, reagents = assets
    recorded = {
        DB: "063d44f93713d64798a9b629a91bdd423f57da3783b718b246cda6c403226a03",
        CO2_OVERLAY: "dfe2d21a732079883c640b550d09c6f83d2b3cea99f6e6913d8a9c5a4d2c0fe0",
    }
    if any(sha256_file(path) != sha for path, sha in recorded.items()):
        # A CRLF checkout changes the database hashes, and so every key (TASKS.md Proposed).
        pytest.skip("thermo files differ from data/thermo/README.md checksums")
    committed = {
        row["scenario_id"]: row["run_key"]
        for row in csv.DictReader(Path("docs/validation/t010c-run-index.csv").open())
    }
    scenarios = expand_stage0_sweep(load_stage0_sweep(SWEEPS / "e05_trace_sinks.yaml"))
    for scenario in scenarios[:4]:
        assert scenario.trace_phases is False and scenario.primary_rate_multiplier == 1.0
        assert scenario.nucleating_tolerance_mol is None
        assert scenario.carbonate_seed_mol_per_kgw is None
        prepared = build_batch_experiment(scenario, registry, reagents)
        assert prepared.run_key == committed[scenario.id]


def test_trace_phases_are_opt_in(assets: tuple[Registry, ReagentLibrary]) -> None:
    registry, reagents = assets
    base = load_stage0_scenario(E05)
    off = build_batch_experiment(base, registry, reagents)
    on = build_batch_experiment(base.model_copy(update={"trace_phases": True}), registry, reagents)

    for phase in TRACE_SOLUBILITY_PHASES:
        assert phase not in off.input_text
        assert re.search(rf"^    {re.escape(phase)} 0\.0 0$", on.input_text, re.MULTILINE)
        assert phase in SECONDARY_PHASE_MOLAR_VOLUME_IDS
    assert "trace_phases_overlay_sha256" not in off.resolved_inputs
    assert on.resolved_inputs["trace_phases_overlay_sha256"] == sha256_file(
        resolve_thermo_database(TRACE_PHASES_OVERLAY_NAME)
    )
    assert on.run_key != off.run_key


def test_trace_phases_rejected_outside_e02_e05_and_with_sorption(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    e01 = load_stage0_scenario(Path("scenarios/stage0/e01_bof_slag_equilibrium.yaml"))
    with pytest.raises(ValidationError, match="trace_phases applies only"):
        Stage0Scenario.model_validate({**e01.model_dump(), "trace_phases": True})
    e05 = load_stage0_scenario(E05).model_dump()
    with pytest.raises(ValidationError, match="cannot be combined"):
        Stage0Scenario.model_validate({**e05, "trace_phases": True, "trace_sorption": True})
    with pytest.raises(ValidationError, match="primary_rate_multiplier applies only"):
        Stage0Scenario.model_validate({**e01.model_dump(), "primary_rate_multiplier": 0.5})
    with pytest.raises(ValidationError):
        Stage0Scenario.model_validate({**e05, "primary_rate_multiplier": 0.0})


def test_trace_phase_run_reports_saturation_and_counts_volume(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    scenario = load_stage0_scenario(E05).model_copy(
        update={"trace_phases": True, "output_times_s": (1.0, 100.0)}
    )
    result = run_batch_scenario(scenario, registry, reagents, results_dir=tmp_path)
    sel = result.selected_output
    for phase in TRACE_SOLUBILITY_PHASES:
        assert phase in sel.columns
        assert f"si_{phase}" in sel.columns
    manifest = result.manifest
    amounts = compute_batch_metrics((manifest, sel), registry, reagents).phase_amounts
    assert "secondary_Eskolaite_m3" in amounts.columns


def _parms(text: str) -> dict[str, list[float]]:
    blocks = re.findall(r"^(\w+)\n(?:    .*\n)*?    -parms ([^\n]+)", text, re.MULTILINE)
    return {name: [float(x) for x in parms.split()] for name, parms in blocks}


def test_rate_multiplier_scales_primary_area_but_not_seed_areas(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    loads = [(reagents.get("fly_ash_c"), 1.0)]
    controls = KineticControls(output_times_s=(1.0, 100.0))
    base = _parms(build_kinetics(registry, loads, 5e-5, controls).kinetics)
    scaled = _parms(
        build_kinetics(registry, loads, 5e-5, controls, primary_rate_multiplier=0.01).kinetics
    )
    primaries = [name for name in base if name.startswith("primary_")]
    assert primaries
    for name in primaries:
        assert scaled[name][0] == pytest.approx(0.01 * base[name][0], rel=1e-12)
    # Class C fly ash carries primary quartz, which seeds secondary quartz.
    assert len(base["secondary_quartz"]) == 2
    assert scaled["secondary_quartz"] == pytest.approx(base["secondary_quartz"], rel=1e-12)


def test_t010g_sweeps_expand_as_documented() -> None:
    phases = expand_stage0_sweep(load_stage0_sweep(SWEEPS / "e05_trace_phases.yaml"))
    assert len(phases) == 96
    assert {(s.trace_phases, s.trace_sorption) for s in phases} == {(True, False)}
    for name, reagent in (("basalt", "basalt"), ("olivine", "olivine")):
        fit = expand_stage0_sweep(load_stage0_sweep(SWEEPS / f"e02_rate_fit_{name}.yaml"))
        assert {s.reagent_id for s in fit} == {reagent}
        assert len({s.primary_rate_multiplier for s in fit}) == len(fit) > 1


def _tols(text: str) -> dict[str, float]:
    blocks = re.findall(r"^(\w+)\n(?:    .*\n)*?    -tol ([^\n]+)", text, re.MULTILINE)
    return {name: float(tol) for name, tol in blocks}


def test_nucleating_tolerance_tightens_only_calcite_and_magnesite(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    base = load_stage0_scenario(E05)
    assert base.precipitation_model == "kinetic"
    off = build_batch_experiment(base, registry, reagents)
    on = build_batch_experiment(
        base.model_copy(update={"nucleating_tolerance_mol": 1e-12}), registry, reagents
    )
    tols_off, tols_on = _tols(off.input_text), _tols(on.input_text)
    assert set(tols_on) == set(tols_off) and NUCLEATING_SECONDARIES <= set(tols_on)
    for name, tol in tols_on.items():
        expected = 1e-12 if name in NUCLEATING_SECONDARIES else base.tolerance_mol
        assert tol == pytest.approx(expected, rel=1e-12)
        assert tols_off[name] == pytest.approx(base.tolerance_mol, rel=1e-12)
    assert on.run_key != off.run_key


def test_nucleating_tolerance_rejected_without_kinetic_new_phases() -> None:
    e05 = load_stage0_scenario(E05).model_dump()
    with pytest.raises(ValidationError, match="nucleating_tolerance_mol applies only"):
        Stage0Scenario.model_validate(
            {**e05, "precipitation_model": "equilibrium", "nucleating_tolerance_mol": 1e-12}
        )
    e01 = load_stage0_scenario(Path("scenarios/stage0/e01_bof_slag_equilibrium.yaml"))
    with pytest.raises(ValidationError, match="nucleating_tolerance_mol applies only"):
        Stage0Scenario.model_validate({**e01.model_dump(), "nucleating_tolerance_mol": 1e-12})
    with pytest.raises(ValidationError):
        Stage0Scenario.model_validate({**e05, "nucleating_tolerance_mol": 0.0})
