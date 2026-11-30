"""Tests for Stage 0 Gate 0 evaluation, figure traceability, and report generation (T0.10)."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from e2seal.batch import DEFAULT_BATCH_TIMEOUT_S
from e2seal.cli import app
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.report import (
    GATE0_MIN_DELTA_SOLID_VOLUME_FRAC,
    evaluate_gate0,
    render_stage0,
)
from e2seal.sweep import Stage0SweepSpec, run_stage0_sweep

DB_NAME = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
OVERLAY_NAME = "thermoddem_hp_co2_overlay.dat"


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    from e2seal.engine import resolve_thermo_database

    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database(DB_NAME),
        overlay_path=resolve_thermo_database(OVERLAY_NAME),
    )
    return registry, reagents


def _e02_row(
    reagent_id: str,
    *,
    gain_at_2yr: float = 0.0,
    peak_gain_by_2yr: float | None = None,
    temp_k: float = 423.15,
    pressure_pa: float = 25.0e6,
    precipitation_model: str = "kinetic",
    redox: str = "anoxic",
    particle_diameter_m: float = 1.0e-5,
) -> dict[str, object]:
    return {
        "scenario_index": 0,
        "scenario_id": f"e02_{reagent_id}",
        "run_key": f"{reagent_id:0<64}"[:64].replace(reagent_id, "a" * min(len(reagent_id), 64)),
        "reagent_id": reagent_id,
        "temperature_k": temp_k,
        "pressure_pa": pressure_pa,
        "particle_diameter_m": particle_diameter_m,
        "redox": redox,
        "precipitation_model": precipitation_model,
        "delta_solid_volume_frac_at_2yr": gain_at_2yr,
        **({"peak_gain_by_2yr": peak_gain_by_2yr} if peak_gain_by_2yr is not None else {}),
    }


def _e03_row(
    reagent_id: str,
    *,
    carb_vol: float,
    temp_a_k: float = 393.15,
    temp_b_k: float = 494.65,
) -> dict[str, object]:
    return {
        "scenario_index": 0,
        "scenario_id": f"e03_{reagent_id}",
        "run_key": "b" * 64,
        "reagent_id": reagent_id,
        "temp_a_k": temp_a_k,
        "temp_b_k": temp_b_k,
        "precipitated_carbonate_volume_m3_per_kgw": carb_vol,
    }


def test_evaluate_gate0_strict_waste_kinetic_window_and_thermal_rules(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    empty_e01 = pd.DataFrame()

    # 1. Passing waste reagent (kinetic >= 10% at 150 °C, 25 MPa, and E0.3 carbonate > 0)
    ev_pass = evaluate_gate0(
        empty_e01,
        pd.DataFrame([_e02_row("bof_slag", gain_at_2yr=0.18)]),
        pd.DataFrame([_e03_row("bof_slag", carb_vol=5.0e-8)]),
        registry,
        reagents,
    )
    assert ev_pass.passed is True
    assert ev_pass.verdict == "PASS"
    assert "bof_slag" in ev_pass.qualifying_waste_reagents

    # 2. Fail if only equilibrium bound >= 10% while kinetic < 10%
    ev_eq_only = evaluate_gate0(
        empty_e01,
        pd.DataFrame(
            [
                _e02_row("bof_slag", gain_at_2yr=0.04, precipitation_model="kinetic"),
                _e02_row("bof_slag", gain_at_2yr=0.60, precipitation_model="equilibrium"),
            ]
        ),
        pd.DataFrame([_e03_row("bof_slag", carb_vol=5.0e-8)]),
        registry,
        reagents,
    )
    assert ev_eq_only.passed is False
    assert ev_eq_only.verdict == "FAIL"

    # 3. Fail if only additive (lime) or control (olivine) qualifies while all wastes fail
    ev_ctrl_only = evaluate_gate0(
        empty_e01,
        pd.DataFrame(
            [
                _e02_row("lime", gain_at_2yr=0.80),
                _e02_row("olivine", gain_at_2yr=0.80),
                _e02_row("bof_slag", gain_at_2yr=0.05),
            ]
        ),
        pd.DataFrame(
            [
                _e03_row("lime", carb_vol=1.0e-6),
                _e03_row("olivine", carb_vol=1.0e-6),
                _e03_row("bof_slag", carb_vol=1.0e-7),
            ]
        ),
        registry,
        reagents,
    )
    assert ev_ctrl_only.passed is False

    # 4. Fail if E0.2 passes for waste A and E0.3 passes only for waste B, or E0.3 carbonate == 0
    ev_no_e03 = evaluate_gate0(
        empty_e01,
        pd.DataFrame([_e02_row("bof_slag", gain_at_2yr=GATE0_MIN_DELTA_SOLID_VOLUME_FRAC)]),
        pd.DataFrame([_e03_row("bof_slag", carb_vol=0.0), _e03_row("fly_ash_c", carb_vol=1.0e-7)]),
        registry,
        reagents,
    )
    assert ev_no_e03.passed is False

    # 5. Fail if waste kinetic gain >= 10% occurs only outside 150–222 °C (e.g. 104 °C)
    ev_cold_only = evaluate_gate0(
        empty_e01,
        pd.DataFrame([_e02_row("bof_slag", gain_at_2yr=0.50, temp_k=377.15)]),
        pd.DataFrame([_e03_row("bof_slag", carb_vol=5.0e-8)]),
        registry,
        reagents,
    )
    assert ev_cold_only.passed is False


def test_render_stage0_end_to_end_synthetic_and_cli(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    res_dir = tmp_path / "results"
    rep_dir = tmp_path / "reports"

    sweeps = [
        Stage0SweepSpec(
            id="e01_equilibrium_grid",
            name="Synthetic E0.1",
            experiment="E0.1",
            reagent_ids=("bof_slag", "basalt"),
            temperatures_k=(423.15, 494.65),
            pressures_pa=("pore_pressure_base",),
            solid_water_ratios=(1.0,),
        ),
        Stage0SweepSpec(
            id="e02_kinetic_grid",
            name="Synthetic E0.2",
            experiment="E0.2",
            reagent_ids=("fly_ash_c", "bayer_red_mud"),
            temperatures_k=(423.15,),
            pressures_pa=("pore_pressure_base",),
            solid_water_ratios=(1.0,),
            particle_diameters_m=(5.0e-5,),
            redox_modes=("anoxic", "oxic"),
            precipitation_models=("kinetic", "equilibrium"),
        ),
        Stage0SweepSpec(
            id="e03_thermal_step_grid",
            name="Synthetic E0.3",
            experiment="E0.3",
            reagent_ids=("bof_slag",),
            temp_a_k_list=(377.15,),
            temp_b_k_list=(494.65,),
            pressures_pa=("pore_pressure_base",),
        ),
        Stage0SweepSpec(
            id="e04_cooling_step_grid",
            name="Synthetic E0.4",
            experiment="E0.4",
            temp_a_k_list=(377.15,),
            temp_b_k_list=(494.65,),
            pressures_pa=("pore_pressure_base",),
        ),
    ]
    for spec in sweeps:
        run_stage0_sweep(
            spec,
            registry,
            reagents,
            results_dir=res_dir,
            max_workers=2,
            timeout_s=DEFAULT_BATCH_TIMEOUT_S,
            show_progress=False,
        )

    runner = CliRunner()
    cli_res = runner.invoke(
        app,
        [
            "report",
            "stage0",
            "--results-dir",
            str(res_dir),
            "--reports-dir",
            str(rep_dir),
        ],
    )
    assert cli_res.exit_code == 0, cli_res.output
    assert "Gate 0:" in cli_res.output

    # Direct API call yields identical traceable assets
    report_res = render_stage0(res_dir, rep_dir)
    assert report_res.report_path.is_file()
    assert report_res.manifests_json_path.is_file()
    assert report_res.run_index_path.is_file()
    for png, svg in report_res.figure_paths.values():
        assert png.is_file() and png.stat().st_size > 0
        assert svg.is_file() and svg.stat().st_size > 0

    trace = json.loads(report_res.manifests_json_path.read_text(encoding="utf-8"))
    assert len(trace["figures"]) == 4
    for fig_entry in trace["figures"]:
        assert fig_entry["run_count"] > 0
        for rel_manifest in fig_entry["manifest_paths"]:
            assert (res_dir / rel_manifest).is_file()

    md_text = report_res.report_path.read_text(encoding="utf-8")
    assert "## 2. Gate 0 Evaluation" in md_text
    assert "## 8. Provenance Tables" in md_text
    assert md_text.index("## 8. Provenance Tables") > md_text.index("## 7. Traceability")


def test_committed_stage0_report_and_unit_boundary() -> None:
    # AST unit conversion isolation check (AGENTS.md Rule 3)
    tree = ast.parse(Path("src/e2seal/report.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert "e2seal.units" not in imported_modules
    assert "e2seal.engine" in imported_modules

    reports_dir = Path("reports")
    report_md = reports_dir / "stage0.md"
    manifests_json = reports_dir / "stage0_figure_manifests.json"
    run_index_csv = reports_dir / "stage0-run-index.csv"

    assert report_md.is_file()
    assert manifests_json.is_file()
    assert run_index_csv.is_file()

    md_text = report_md.read_text(encoding="utf-8")
    assert "## 2. Gate 0 Evaluation" in md_text
    assert ("**Verdict: PASS.**" in md_text) or ("**Verdict: FAIL.**" in md_text)
    assert "10%" in md_text
    assert "## 8. Provenance Tables" in md_text
    assert "Parameter Registry" in md_text
    assert "Reagent Assemblages" in md_text
    assert md_text.index("## 8. Provenance Tables") > md_text.index("## 2. Gate 0 Evaluation")

    trace = json.loads(manifests_json.read_text(encoding="utf-8"))
    expected_figs = {
        "stage0-carbonation",
        "stage0-kinetics-timeseries",
        "stage0-thermal-steps",
        "stage0-trace-metals",
    }
    assert {f["figure_id"] for f in trace["figures"]} == expected_figs
    for entry in trace["figures"]:
        assert (reports_dir / entry["png_path"]).is_file()
        assert (reports_dir / entry["svg_path"]).is_file()
        assert entry["run_count"] > 0
        assert len(entry["run_keys"]) == len(entry["manifest_paths"])
        for key, mpath in zip(entry["run_keys"], entry["manifest_paths"], strict=True):
            assert len(key) == 64
            assert mpath.startswith("stage0/") and mpath.endswith(f"/{key}/manifest.json")

    run_index_df = pd.read_csv(run_index_csv)
    assert set(run_index_df["experiment"]) == {"E0.1", "E0.2", "E0.3", "E0.4"}
    assert len(run_index_df) == 504 + 336 + 63 + 9
