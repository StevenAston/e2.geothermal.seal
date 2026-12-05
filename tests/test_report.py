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
    pair_e02_cases,
    render_stage0,
)
from e2seal.sweep import Stage0SweepSpec, run_stage0_sweep

DB_NAME = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
MAIN_GRID_SWEEPS = {
    "e01_equilibrium_grid",
    "e02_kinetic_grid",
    "e03_thermal_step_grid",
    "e04_cooling_step_grid",
}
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


def _pair(reagent_id: str, kinetic: float, equilibrium: float, **kw: object) -> list[dict]:
    """Kinetic and equilibrium arms of one E0.2 case (SPEC §7.4 pairing)."""
    return [
        _e02_row(reagent_id, gain_at_2yr=kinetic, precipitation_model="kinetic", **kw),  # type: ignore[arg-type]
        _e02_row(reagent_id, gain_at_2yr=equilibrium, precipitation_model="equilibrium", **kw),  # type: ignore[arg-type]
    ]


def _gate(e02_rows: list[dict], assets, e03_rows: list[dict] | None = None):
    registry, reagents = assets
    return evaluate_gate0(
        pd.DataFrame(), pd.DataFrame(e02_rows), pd.DataFrame(e03_rows or []), registry, reagents
    )


def test_gate0_uses_min_of_kinetic_and_equilibrium(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    # Both arms reach 10% → pass; the case's gain is the smaller arm.
    ev = _gate(_pair("bof_slag", 0.18, 0.15), assets)
    assert ev.passed is True and ev.verdict == "PASS"
    assert ev.qualifying_waste_reagents == ("bof_slag",)
    bof = next(w for w in ev.waste_summaries if w.reagent_id == "bof_slag")
    assert bof.best_min_gain == pytest.approx(0.15)

    # Either arm below 10% fails: equilibrium is not a bound on the kinetic arm, or vice versa.
    assert _gate(_pair("bof_slag", 0.04, 0.60), assets).passed is False
    assert _gate(_pair("bof_slag", 0.60, 0.04), assets).passed is False

    # Exactly at the threshold passes.
    threshold = GATE0_MIN_DELTA_SOLID_VOLUME_FRAC
    assert _gate(_pair("bof_slag", threshold, threshold), assets).passed is True


def test_gate0_needs_both_arms_of_the_same_case(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    # A kinetic arm with no equilibrium twin is not evaluated.
    ev = _gate([_e02_row("bof_slag", gain_at_2yr=0.5)], assets)
    assert ev.passed is False
    bof = next(w for w in ev.waste_summaries if w.reagent_id == "bof_slag")
    assert bof.not_evaluated_case_count == 1 and bof.evaluated_case_count == 0

    # Arms with different particle size or redox are different cases.
    for differ in ({"particle_diameter_m": 5.0e-5}, {"redox": "oxic"}, {"temp_k": 477.15}):
        rows = [
            _e02_row("bof_slag", gain_at_2yr=0.5, precipitation_model="kinetic"),
            _e02_row("bof_slag", gain_at_2yr=0.5, precipitation_model="equilibrium", **differ),  # type: ignore[arg-type]
        ]
        assert _gate(rows, assets).passed is False


def test_gate0_clamp_notes_make_a_case_not_evaluable(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    rows = _pair("bof_slag", 0.5, 0.5)
    rows[0]["clamp_notes"] = 1
    ev = _gate(rows, assets)
    assert ev.passed is False
    bof = next(w for w in ev.waste_summaries if w.reagent_id == "bof_slag")
    assert bof.not_evaluable_case_count == 1


def test_gate0_waste_window_and_e03_not_gated(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    # Controls and additives never qualify.
    rows = _pair("lime", 0.8, 0.8) + _pair("olivine", 0.8, 0.8) + _pair("bof_slag", 0.05, 0.05)
    assert _gate(rows, assets).passed is False

    # Outside 150–222 °C or away from 25 MPa does not count.
    assert _gate(_pair("bof_slag", 0.5, 0.5, temp_k=377.15), assets).passed is False
    assert _gate(_pair("bof_slag", 0.5, 0.5, temp_k=523.15), assets).passed is False
    assert _gate(_pair("bof_slag", 0.5, 0.5, pressure_pa=15.0e6), assets).passed is False

    # E0.3 is reported, not gated (SPEC §7.4): a zero deposit does not fail a passing case.
    e03 = [_e03_row("bof_slag", carb_vol=0.0)]
    assert _gate(_pair("bof_slag", 0.5, 0.5), assets, e03).passed is True


def test_gate0_reports_value_at_2yr_beside_peak(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    rows = [
        _e02_row("bof_slag", gain_at_2yr=0.08, peak_gain_by_2yr=0.12, precipitation_model=m)
        for m in ("kinetic", "equilibrium")
    ]
    ev = _gate(rows, assets)
    assert ev.passed is True
    assert ev.passed_at_2yr is False


def test_pairing_prefers_registry_seed_for_kinetic_arm(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, _ = assets
    seed = registry.value("kin.carbonate_growth_seed")
    rows = _pair("fly_ash_c", 0.11, 0.11)
    rows[0]["carbonate_seed_mol_per_kgw"] = seed
    unseeded = dict(rows[0], gain_at_2yr=-0.05, carbonate_seed_mol_per_kgw=None, clamp_notes=60)
    other_seed = dict(rows[0], gain_at_2yr=0.3, carbonate_seed_mol_per_kgw=seed * 1e-4)
    pairs = pair_e02_cases(pd.DataFrame([unseeded, other_seed, *rows]), seed)
    assert len(pairs) == 1
    assert pairs.iloc[0]["status"] == "evaluated"
    assert pairs.iloc[0]["kinetic_gain"] == pytest.approx(0.11)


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
            "--repro-population",
            str(tmp_path / "absent.csv"),
        ],
    )
    assert cli_res.exit_code == 0, cli_res.output
    assert "Gate 0:" in cli_res.output

    # Direct API call yields identical traceable assets
    report_res = render_stage0(res_dir, rep_dir, repro_population=None)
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
    assert "## 9. Provenance Tables" in md_text
    assert md_text.index("## 9. Provenance Tables") > md_text.index("## 8. Traceability")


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
    assert "## 9. Provenance Tables" in md_text
    assert "Parameter Registry" in md_text
    assert "Reagent Assemblages" in md_text
    assert md_text.index("## 9. Provenance Tables") > md_text.index("## 2. Gate 0 Evaluation")
    assert "upper bound on volume" not in md_text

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

    # T0.10e done condition: every run is fresh from the clean commit or cached and covered by
    # the reproduction check; failed runs are listed as not evaluated.
    run_index_df = pd.read_csv(run_index_csv)
    main = run_index_df.loc[run_index_df["sweep_id"].isin(MAIN_GRID_SWEEPS)]
    assert len(main) == 504 + 336 + 63 + 9
    assert set(main["provenance"]) <= {"fresh", "not evaluated"}
    cached = run_index_df.loc[~run_index_df["sweep_id"].isin(MAIN_GRID_SWEEPS)]
    assert set(cached["provenance"]) == {"cached-covered"}
    assert (
        run_index_df.loc[run_index_df["status"] != "completed", "provenance"] == "not evaluated"
    ).all()
