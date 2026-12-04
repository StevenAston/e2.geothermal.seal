"""Smoke and isolation tests for e2seal.engine, PhreeqcRM, and CoolProp."""

from __future__ import annotations

import multiprocessing
import re
from pathlib import Path

import CoolProp.CoolProp as CP
import pandas as pd
import pytest

from e2seal.engine import (
    ENGINE_SCHEMA_VERSION,
    EngineResult,
    PhreeqcExecutionError,
    PhreeqcJob,
    create_phreeqcrm_module,
    default_worker_count,
    pressure_pa_to_phreeqc_atm,
    resolve_thermo_database,
    run_phreeqc,
    run_phreeqc_parallel,
    run_phreeqc_worker,
    temp_k_to_phreeqc_c,
)


def _extract_native_si(output_text: str, phase_name: str) -> float:
    """Parse the final USER_PRINT saturation index from PHREEQC text output."""
    matches = re.findall(
        rf"NATIVE_SI_{re.escape(phase_name.upper())}\s+([-+]?\d+(?:\.\d+)?)", output_text
    )
    if matches:
        return float(matches[-1])
    raise AssertionError(f"Could not find NATIVE_SI_{phase_name.upper()} in PHREEQC output")


def _extract_native_table_si(output_text: str, phase_name: str) -> float:
    """Parse PHREEQC's last Saturation indices table value (2 decimal places)."""
    sections = output_text.split("Saturation indices")
    if len(sections) < 2:
        raise AssertionError("Saturation indices section not found in PHREEQC output")
    for line in sections[-1].splitlines()[1:]:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(phase_name):
            parts = stripped.split()
            return float(parts[1])
        if stripped.startswith("---"):
            break
    raise AssertionError(f"Phase '{phase_name}' not found in Saturation indices section")


def test_calcite_si_smoke_25c() -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    temp_c = temp_k_to_phreeqc_c(298.15)
    pressure_atm = pressure_pa_to_phreeqc_atm(101_325.0)

    # 1. Pure water equilibrated with Calcite at 25 C: SI must be 0.0 within 1e-6
    equil_input = f"""
SOLUTION 1
    temp {temp_c:.6f}
    pressure {pressure_atm:.6f}
    pH 7.0 charge
EQUILIBRIUM_PHASES 1
    Calcite 0.0 10.0
SELECTED_OUTPUT 1
    -reset false
    -pH true
    -totals Ca C(4)
    -si Calcite
USER_PRINT
10 PRINT "NATIVE_SI_CALCITE", STR_F$(SI("Calcite"), 14, 9)
END
"""
    equil_res = run_phreeqc(equil_input, db_path, capture_output=True)
    assert equil_res.output_text is not None
    assert equil_res.versions.engine_schema_version == ENGINE_SCHEMA_VERSION
    assert len(equil_res.versions.database_sha256) == 64

    df_eq = equil_res.table
    assert list(df_eq.columns) == ["pH", "Ca(mol/kgw)", "C(4)(mol/kgw)", "si_Calcite"]
    si_selected_eq = float(df_eq["si_Calcite"].iloc[-1])
    si_native_eq = _extract_native_si(equil_res.output_text, "Calcite")
    si_table_eq = _extract_native_table_si(equil_res.output_text, "Calcite")

    assert abs(si_selected_eq - 0.0) <= 1e-6
    assert abs(si_selected_eq - si_native_eq) <= 1e-6
    assert abs(si_selected_eq - si_table_eq) <= 1e-2

    # 2. Undersaturated/supersaturated Ca-C solution at 25 C: selected output matches native to 1e-6
    spec_input = f"""
SOLUTION 1
    temp {temp_c:.6f}
    pressure {pressure_atm:.6f}
    pH 7.5
    Ca 1.0e-4
    C(4) 1.0e-3
SELECTED_OUTPUT 1
    -reset false
    -pH true
    -si Calcite
USER_PRINT
10 PRINT "NATIVE_SI_CALCITE", STR_F$(SI("Calcite"), 14, 9)
END
"""
    spec_res = run_phreeqc(spec_input, db_path, capture_output=True)
    assert spec_res.output_text is not None
    si_selected = float(spec_res.table["si_Calcite"].iloc[-1])
    si_native = _extract_native_si(spec_res.output_text, "Calcite")
    si_table = _extract_native_table_si(spec_res.output_text, "Calcite")

    assert abs(si_selected - si_native) <= 1e-6
    assert abs(si_selected - si_table) <= 5e-3


def test_selected_output_parsed_by_header_name() -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    input_text = """
SOLUTION 1
    temp 25.0
    pH 7.0
    units mol/kgw
    Na 0.1
    Cl 0.1
SELECTED_OUTPUT 10
    -reset false
    -ionic_strength true
    -pH true
    -totals Cl Na
END
"""
    res = run_phreeqc(input_text, db_path)
    df = res.tables[10]
    assert "pH" in df.columns
    assert "mu" in df.columns
    assert "Na(mol/kgw)" in df.columns
    assert "Cl(mol/kgw)" in df.columns
    assert float(df["pH"].iloc[-1]) == pytest.approx(7.0, abs=1e-6)
    assert float(df["Na(mol/kgw)"].iloc[-1]) == pytest.approx(0.1, rel=1e-6)


def test_two_spawn_workers_isolated() -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    job_a = PhreeqcJob(
        input_text="""
SOLUTION 1
    temp 25.0
    pH 7.0 charge
EQUILIBRIUM_PHASES 1
    Calcite 0.0 10.0
SELECTED_OUTPUT 1
    -reset false
    -temp true
    -totals Ca
    -si Calcite
END
""",
        database=db_path,
    )
    job_b = PhreeqcJob(
        input_text="""
SOLUTION 1
    temp 100.0
    pH 7.0 charge
    units mol/kgw
    Na 1.0
    Cl 1.0
EQUILIBRIUM_PHASES 1
    Calcite 0.0 10.0
SELECTED_OUTPUT 1
    -reset false
    -temp true
    -totals Ca Na
    -si Calcite
END
""",
        database=db_path,
    )

    serial_a = run_phreeqc_worker(job_a)
    serial_b = run_phreeqc_worker(job_b)

    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(processes=2) as pool:
        par_a, par_b = pool.map(run_phreeqc_worker, [job_a, job_b])

    assert float(par_a.table["Ca(mol/kgw)"].iloc[-1]) == pytest.approx(
        float(serial_a.table["Ca(mol/kgw)"].iloc[-1]), rel=1e-12
    )
    assert float(par_b.table["Ca(mol/kgw)"].iloc[-1]) == pytest.approx(
        float(serial_b.table["Ca(mol/kgw)"].iloc[-1]), rel=1e-12
    )
    assert float(par_a.table["temp(C)"].iloc[-1]) == pytest.approx(25.0)
    assert float(par_b.table["temp(C)"].iloc[-1]) == pytest.approx(100.0)
    assert "Na(mol/kgw)" not in par_a.table.columns
    assert "Na(mol/kgw)" in par_b.table.columns


def test_overlay_and_error_handling(tmp_path: Path) -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    base_with_end = tmp_path / "base_with_end.dat"
    base_with_end.write_bytes(db_path.read_bytes() + b"\nEND\n")

    overlay_path = tmp_path / "overlay.dat"
    overlay_path.write_text(
        "PHASES\nOverlayTestPhase\n    CaCO3 = Ca+2 + CO3-2\n    -log_k -8.48\nEND\n",
        encoding="utf-8",
    )

    res = run_phreeqc(
        "SOLUTION 1\n temp 25\n pH 7 charge\nEQUILIBRIUM_PHASES 1\n OverlayTestPhase 0.0 1.0\n"
        "SELECTED_OUTPUT 1\n -reset false\n -pH true\n -si OverlayTestPhase\nEND\n",
        base_with_end,
        overlay=overlay_path,
    )
    assert res.versions.overlay_name == "overlay.dat"
    assert res.versions.overlay_sha256 is not None
    assert float(res.table["si_OverlayTestPhase"].iloc[-1]) == pytest.approx(0.0, abs=1e-6)

    with pytest.raises(PhreeqcExecutionError, match="Phase not found"):
        run_phreeqc(
            "SOLUTION 1\n pH 7\nEQUILIBRIUM_PHASES 1\n NonExistentPhaseXYZ 0 1\nEND\n",
            db_path,
        )


def test_phreeqcrm_and_coolprop_smoke() -> None:
    assert default_worker_count() >= 1

    db_path = resolve_thermo_database("phreeqc.dat")
    rm = create_phreeqcrm_module(n_grid=2)
    try:
        rc = rm.LoadDatabase(str(db_path))
        assert rc == 0
    finally:
        rm.CloseFiles()

    # Water at 200 C (473.15 K) and 25 MPa via IAPWS-IF97 (CoolProp)
    rho = CP.PropsSI("D", "T", 473.15, "P", 25.0e6, "IF97::Water")
    mu = CP.PropsSI("V", "T", 473.15, "P", 25.0e6, "IF97::Water")
    assert 870.0 < rho < 890.0
    assert 1.2e-4 < mu < 1.5e-4


def test_run_phreeqc_parallel_on_success_callback() -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    good_job = PhreeqcJob(
        input_text=(
            "SOLUTION 1\n temp 25.0\n pH 7.0 charge\n"
            "SELECTED_OUTPUT 1\n -reset false\n -pH true\nEND\n"
        ),
        database=db_path,
    )
    bad_job = PhreeqcJob(
        input_text="SOLUTION 1\n pH 7\nEQUILIBRIUM_PHASES 1\n NonExistentPhaseXYZ 0 1\nEND\n",
        database=db_path,
    )

    seen_single: list[int] = []
    res_single = run_phreeqc_parallel(
        [good_job],
        max_workers=1,
        timeout_s=None,
        show_progress=False,
        on_success=lambda idx, res: (
            seen_single.append(idx) if isinstance(res, EngineResult) else None
        ),
    )
    assert len(res_single) == 1 and isinstance(res_single[0], EngineResult)
    assert seen_single == [0]

    seen_multi: dict[int, float] = {}
    res_multi = run_phreeqc_parallel(
        [good_job, bad_job, good_job],
        max_workers=2,
        timeout_s=30.0,
        show_progress=False,
        on_success=lambda idx, res: seen_multi.__setitem__(idx, float(res.table["pH"].iloc[-1])),
    )
    assert isinstance(res_multi[0], EngineResult)
    assert isinstance(res_multi[1], PhreeqcExecutionError)
    assert isinstance(res_multi[2], EngineResult)
    assert sorted(seen_multi) == [0, 2]

    # on_complete fires once per job for every outcome, failures included.
    finished: dict[int, tuple[str, float]] = {}
    run_phreeqc_parallel(
        [good_job, bad_job],
        max_workers=2,
        timeout_s=30.0,
        show_progress=False,
        on_complete=lambda idx, res, elapsed: finished.__setitem__(
            idx, (type(res).__name__, elapsed)
        ),
    )
    assert finished[0][0] == "EngineResult"
    assert finished[1][0] == "PhreeqcExecutionError"
    assert all(elapsed >= 0.0 for _, elapsed in finished.values())


_KINETIC_INPUT = """RATES
Calcite
  -start
  10 rate = 1e-6 * (1 - SR("Calcite"))
  20 SAVE rate * TIME
  -end
SOLUTION 1
END
USE solution 1
INCREMENTAL_REACTIONS true
KINETICS 1
Calcite
  -m0 1
  -steps 100 1000 10000
  -cvode true
SELECTED_OUTPUT 1
  -reset false
USER_PUNCH 1
  -headings t ca
  10 PUNCH SIM_TIME, TOT("Ca")
END
"""


def test_progress_reports_integration_without_changing_results() -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    plain = run_phreeqc(_KINETIC_INPUT, db_path)
    seen: list[tuple[float, int]] = []
    hooked = run_phreeqc(
        _KINETIC_INPUT, db_path, on_progress=lambda t, step: seen.append((t, step))
    )
    pd.testing.assert_frame_equal(plain.table, hooked.table, check_exact=True)
    assert plain.warnings == hooked.warnings
    # Fires inside steps, not only at output rows, and stays within the simulated span.
    times = [t for t, _ in seen]
    assert len(seen) > len(plain.table)
    assert {step for _, step in seen} == {1, 2, 3}
    assert 0.0 <= min(times) and max(times) <= 100 + 1000 + 10000
    assert any(1100 < t < 11100 for t in times)


def test_parallel_progress_is_forwarded_per_job() -> None:
    db_path = resolve_thermo_database("phreeqc.dat")
    job = PhreeqcJob(input_text=_KINETIC_INPUT, database=db_path)
    seen: list[int] = []
    run_phreeqc_parallel(
        [job, job],
        max_workers=2,
        timeout_s=60.0,
        show_progress=False,
        on_progress=lambda idx, t, step: seen.append(idx),
    )
    # The first rate evaluation in each job is always reported.
    assert sorted(set(seen)) == [0, 1]
