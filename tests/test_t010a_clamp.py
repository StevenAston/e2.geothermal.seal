"""T0.10a regression: kinetic CO₂ uptake must not collapse through PHREEQC's CVODE clamp.

See docs/validation/t010a.md. PHREEQC sets a kinetic reactant to exactly zero when one
integration interval removes more than its starting inventory; a new phase whose growth area
scales with its own mass then reads zero while the fluid stays supersaturated.
"""

from __future__ import annotations

import dataclasses
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

from e2seal import batch, sweep
from e2seal.batch import (
    KineticClampError,
    Stage0Scenario,
    build_batch_experiment,
    check_secondary_clamps,
    run_batch_scenario,
)
from e2seal.engine import resolve_thermo_database
from e2seal.kinetics import KineticControls, integration_times
from e2seal.metrics import compute_batch_metrics
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.sweep import Stage0SweepSpec, run_stage0_sweep

YEAR_S = 31_557_600.0
# Stage 0 E0.2 case 0072 through one year: olivine, 204 °C, 25 MPa, 10 µm, anoxic, kinetic.
# Its unrefined schedule lost all 12 mol of new magnesite in the 100 d -> 1 yr interval.
OLIVINE_0072 = {
    "id": "t010a_olivine_0072",
    "name": "T0.10a regression case",
    "experiment": "E0.2",
    "reagent_id": "olivine",
    "temperature_k": "temp_a_initial",
    "pressure_pa": "pore_pressure_base",
    "particle_diameter_m": 1.0e-5,
    "redox": "anoxic",
    "precipitation_model": "kinetic",
    "output_times_s": (1.0, 10.0, 100.0, 1e3, 1e4, 86_400.0, 864_000.0, 8_640_000.0, YEAR_S),
}


@pytest.fixture(scope="module")
def library() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database(batch.DEFAULT_DB_NAME),
        resolve_thermo_database(batch.DEFAULT_OVERLAY_NAME),
    )
    return registry, reagents


def test_default_schedule_keeps_new_magnesite_and_uptake(
    library: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = library
    run = run_batch_scenario(
        Stage0Scenario.model_validate(OLIVINE_0072),
        registry,
        reagents,
        results_dir=tmp_path,
        timeout_s=batch.DEFAULT_BATCH_TIMEOUT_S,
    )
    table = run.selected_output
    assert table["time"].tolist() == list(OLIVINE_0072["output_times_s"])
    co2 = compute_batch_metrics(run, registry, reagents).time_series["co2_mineralised_t_per_t"]
    # The T0.10a anomaly: uptake fell from 0.584 t/t at 100 d to 0.0589 t/t at 1 yr.
    assert co2.max() > 0.5
    assert co2.iloc[-1] >= 0.9 * co2.max()
    magnesite = table["k_secondary_magnesite"]
    assert magnesite.iloc[-1] >= 0.99 * magnesite.iloc[-2] > 0
    # Interval deltas span each requested interval; new phases start from zero.
    for name in batch.SECONDARY_REACTANTS:
        expected = table[f"k_{name}"].diff().fillna(table[f"k_{name}"])
        assert table[f"dk_{name}"].tolist() == pytest.approx(expected.tolist(), abs=1e-9)


@pytest.mark.skipif(
    sys.platform != "win32",
    reason=(
        "The T0.10 settings clamp case 0072 on the Windows PHREEQC build, bit for bit with the "
        "cached Stage 0 run; the Linux build's floating-point path missed that clamp in CI "
        "(docs/validation/t010a.md, section 3). The synthetic guard tests run everywhere."
    ),
)
def test_unrefined_schedule_is_rejected_by_the_guard(
    library: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = library
    # The Stage 0 (T0.10) solver settings: one CVODE interval per output, BDF order up to 5.
    scenario = Stage0Scenario.model_validate(
        {**OLIVINE_0072, "integration_steps_per_decade": 0, "cvode_order": 5}
    )
    with pytest.raises(KineticClampError, match="secondary_magnesite"):
        run_batch_scenario(
            scenario,
            registry,
            reagents,
            results_dir=tmp_path,
            timeout_s=batch.DEFAULT_BATCH_TIMEOUT_S,
        )
    # Nothing is cached for a rejected run.
    assert not list(tmp_path.rglob("manifest.json"))


def _clamp_table(moles: tuple[float, float], si: tuple[float, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {"time": [1.0, 2.0], "k_secondary_magnesite": moles, "si_Magnesite(Natur)": si}
    )


VOLUMES = {"secondary_magnesite": 3.0e-5}


@pytest.mark.parametrize(
    ("moles", "si", "flagged"),
    [
        ((12.0, 0.0), (0.2, 8.4), "raise"),  # material inventory emptied while supersaturated
        ((0.0, 0.0), (-0.5, 2.4), "hidden"),  # possibly nucleated and emptied in one interval
        ((1e-10, 0.0), (2.0, 2.4), "clamp"),  # trace nuclei: logged, not fatal
        ((12.0, 0.0), (0.2, -0.4), None),  # genuine redissolution in undersaturated fluid
        ((12.0, 1e-9), (0.2, 8.4), None),  # inventory survives
        ((0.0, 0.0), (-0.5, 0.5), None),  # never precipitated; nucleation may underflow
    ],
)
def test_clamp_guard(moles: tuple[float, float], si: tuple[float, float], flagged: str | None):
    table = _clamp_table(moles, si)
    initial_volume = 3.0e-4  # 12 mol x 3e-5 m³/mol is 1.2 V0; 1e-10 mol is 1e-11 V0
    if flagged == "raise":
        with pytest.raises(KineticClampError, match="after 12 mol"):
            check_secondary_clamps(table, VOLUMES, initial_volume)
        return
    notes = check_secondary_clamps(table, VOLUMES, initial_volume)
    assert len(notes) == (flagged is not None)
    if flagged:
        assert ("hidden" in notes[0]) == (flagged == "hidden")


@pytest.mark.parametrize(
    "outputs", [batch.DEFAULT_STAGE0_OUTPUT_TIMES_S, (2 * YEAR_S,), (0.5, 3.0, 3e5)]
)
@pytest.mark.parametrize("per_decade", [0, 10])
def test_integration_grid(outputs: tuple[float, ...], per_decade: int) -> None:
    controls = KineticControls(output_times_s=outputs, steps_per_decade=per_decade)
    times, steps = integration_times(controls)
    assert [times[s - 1] for s in steps] == list(outputs)
    assert all(b > a for a, b in zip((0.0, *times), times, strict=False))
    if per_decade == 0:
        assert times == outputs
        return
    # A single late output is refined too: the first interval ends at the anchor.
    assert times[0] == min(controls.integration_anchor_s, outputs[0])
    limit = 10 ** (1 / per_decade) * (1 + 1e-12)
    assert all(b / a <= limit for a, b in zip(times, times[1:], strict=False))
    assert len(times) >= per_decade * math.log10(outputs[-1] / times[0])


@pytest.mark.parametrize(
    ("model", "order", "expected"),
    [("kinetic", None, 1), ("equilibrium", None, 5), ("kinetic", 3, 3)],
)
def test_cvode_order(
    library: tuple[Registry, ReagentLibrary], model: str, order: int | None, expected: int
) -> None:
    # Backward Euler wherever new phases are kinetic; PHREEQC's default order otherwise.
    registry, reagents = library
    scenario = Stage0Scenario.model_validate(
        {**OLIVINE_0072, "precipitation_model": model, "cvode_order": order}
    )
    text = build_batch_experiment(scenario, registry, reagents).input_text
    assert text.count("-cvode_order") == 1
    assert f"-cvode_order {expected}\n" in text


def test_output_rows_sum_interval_deltas(library: tuple[Registry, ReagentLibrary]) -> None:
    registry, reagents = library
    prepared = build_batch_experiment(
        Stage0Scenario.model_validate({**OLIVINE_0072, "output_times_s": (2.0, 4.0)}),
        registry,
        reagents,
    )
    prepared = dataclasses.replace(prepared, output_steps=(2, 4))
    k = [1.0, 3.0, 6.0, 10.0]
    internal = pd.DataFrame(
        {
            "step": [1, 2, 3, 4],
            "time": [1.0, 2.0 + 1e-12, 3.0, 4.0 - 1e-12],
            "k_secondary_calcite": k,
            "dk_secondary_calcite": [1.0, 2.0, 3.0, 4.0],
            "Siderite": [0.5, 0.5, 0.25, 0.0],
            "d_Siderite": [0.5, 0.0, -0.25, -0.25],
        }
    )
    picked = batch._select_output_rows(internal, prepared)
    assert picked["time"].tolist() == [2.0, 4.0]
    assert picked["k_secondary_calcite"].tolist() == [3.0, 10.0]
    assert picked["dk_secondary_calcite"].tolist() == [3.0, 7.0]
    assert picked["d_Siderite"].tolist() == [0.5, -0.5]


def test_sweep_records_a_guard_rejection_as_that_case_failure(
    library: tuple[Registry, ReagentLibrary], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The guard raises inside the parallel runner's success callback; one rejected case must
    # not abort the sweep or lose the other case.
    registry, reagents = library
    write = sweep._write_batch_outputs

    def reject_olivine(prepared, result, run_dir, **kwargs):  # type: ignore[no-untyped-def]
        if prepared.scenario.reagent_id == "olivine":
            raise KineticClampError("synthetic clamp")
        return write(prepared, result, run_dir, **kwargs)

    monkeypatch.setattr(sweep, "_write_batch_outputs", reject_olivine)
    spec = Stage0SweepSpec(
        id="t010a_guard",
        name="T0.10a guard rejection",
        experiment="E0.1",
        reagent_ids=("basalt", "olivine"),
        temperatures_k=(423.15,),
        pressures_pa=("pore_pressure_base",),
    )
    kwargs = {"max_workers": 2, "show_progress": False}
    result = run_stage0_sweep(
        spec, registry, reagents, results_dir=tmp_path / "a", allow_failures=True, **kwargs
    )
    assert (result.manifest.succeeded_count, result.manifest.failed_count) == (1, 1)
    failure = result.manifest.failures[0]
    assert failure.error_type == "KineticClampError"
    assert "olivine" in failure.scenario_id
    with pytest.raises(KineticClampError, match="synthetic clamp"):
        run_stage0_sweep(spec, registry, reagents, results_dir=tmp_path / "b", **kwargs)
