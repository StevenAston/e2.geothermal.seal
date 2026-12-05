"""Tests for Stage 0 sweep expansion, worker cap, caching, and multi-worker equivalence (T0.9)."""

from __future__ import annotations

import ast
import logging
import os
from pathlib import Path

import pandas as pd
import pytest
from pydantic import ValidationError
from typer.testing import CliRunner

import e2seal.engine as engine_mod
import e2seal.sweep as sweep_mod
from e2seal.batch import DEFAULT_DB_NAME, DEFAULT_OVERLAY_NAME
from e2seal.cli import app
from e2seal.engine import default_worker_count, resolve_thermo_database
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.sweep import (
    BatchSweepError,
    Stage0SweepSpec,
    SweepManifest,
    expand_stage0_sweep,
    load_stage0_sweep,
    run_stage0_sweep,
    run_stage0_sweeps,
    validate_stage0_sweep,
)

DB = resolve_thermo_database(DEFAULT_DB_NAME)
OVERLAY = resolve_thermo_database(DEFAULT_OVERLAY_NAME)
SWEEPS_DIR = Path("scenarios/stage0/sweeps")


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(Path("data/reagents"), bib, DB, overlay_path=OVERLAY)
    return registry, reagents


def _twenty_run_e01_sweep() -> Stage0SweepSpec:
    # 5 reagents x 2 temperatures x 2 solid:water ratios = 20 equilibrium scenarios.
    return Stage0SweepSpec(
        id="t09_twenty_run_check",
        name="T0.9 20-run equilibrium verification sweep",
        experiment="E0.1",
        reagent_ids=("basalt", "olivine", "bof_slag", "fly_ash_c", "lime"),
        temperatures_k=(377.15, 423.15),
        pressures_pa=("pore_pressure_base",),
        solid_water_ratios=(0.5, 1.0),
    )


def test_canonical_stage0_sweep_grids_validate_and_expand(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    expected_counts = {
        "e01_equilibrium_grid.yaml": 504,
        "e02_kinetic_grid.yaml": 336,
        "e02_nucleating_tol_check_basalt.yaml": 1,
        "e02_nucleating_tol_check_fly_ash_c.yaml": 1,
        "e02_rate_calibration.yaml": 24,
        "e02_rate_calibration_tol.yaml": 6,
        "e02_rate_fit_basalt.yaml": 10,
        "e02_rate_fit_basalt_pilot.yaml": 1,
        "e02_rate_fit_basalt_tol.yaml": 10,
        "e02_rate_fit_olivine.yaml": 6,
        "e02_rate_basalt_fit_fly_ash_c.yaml": 2,
        "e02_rate_basalt_fit_fly_ash_c_eq.yaml": 2,
        "e02_rate_fit_basalt_seeded.yaml": 10,
        "e02_rate_fit_olivine_seeded.yaml": 8,
        "e02_seed_basalt.yaml": 8,
        "e02_seed_bof_slag.yaml": 6,
        "e02_seed_fly_ash_c.yaml": 12,
        "e02_seed_olivine.yaml": 8,
        "e03_thermal_step_grid.yaml": 63,
        "e04_cooling_step_grid.yaml": 9,
        "e05_trace_sinks.yaml": 192,
        "e05_trace_sinks_bof_hematite_2.yaml": 24,
        "e05_trace_sinks_bof_hematite_90.yaml": 24,
        "e05_trace_phases.yaml": 96,
        "e05_trace_phases_check.yaml": 4,
        "e05_trace_phases_check_10um.yaml": 1,
    }
    sweep_files = sorted(SWEEPS_DIR.glob("*.yaml"))
    assert [p.name for p in sweep_files] == sorted(expected_counts)

    for path in sweep_files:
        spec = load_stage0_sweep(path)
        prepared = validate_stage0_sweep(spec, registry, reagents)
        assert len(prepared) == expected_counts[path.name]
        # Every run key within a single sweep must be distinct.
        assert len({p.run_key for p in prepared}) == len(prepared)


def test_sweep_spec_rejects_invalid_and_duplicate_axes(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="Duplicate"):
        Stage0SweepSpec(
            id="dup",
            name="dup",
            experiment="E0.1",
            reagent_ids=("basalt", "basalt"),
            temperatures_k=(423.15,),
        )

    with pytest.raises(ValidationError, match="particle_diameters_m"):
        Stage0SweepSpec(
            id="nonkin",
            name="nonkin",
            experiment="E0.1",
            reagent_ids=("basalt",),
            temperatures_k=(423.15,),
            particle_diameters_m=(1.0e-5, 5.0e-5),
        )

    with pytest.raises(ValidationError, match="host_granitoid"):
        Stage0SweepSpec(
            id="bad_e04",
            name="bad_e04",
            experiment="E0.4",
            reagent_ids=("basalt",),
            temp_a_k_list=(377.15,),
            temp_b_k_list=(494.65,),
        )

    with pytest.raises(ValidationError, match="temperatures_k"):
        Stage0SweepSpec(
            id="no_t",
            name="no_t",
            experiment="E0.2",
            reagent_ids=("basalt",),
        )

    e04 = Stage0SweepSpec(
        id="ok_e04",
        name="ok_e04",
        experiment="E0.4",
        temp_a_k_list=(363.15, 377.15),
        temp_b_k_list=(494.65,),
    )
    assert e04.reagent_ids == ("host_granitoid",)
    assert len(expand_stage0_sweep(e04)) == 2

    bad_yaml = tmp_path / "empty_sweep.yaml"
    bad_yaml.write_text("", encoding="utf-8")
    with pytest.raises(BatchSweepError, match="empty"):
        load_stage0_sweep(bad_yaml)


def test_default_worker_cap_respects_half_logical_cpus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(os, "cpu_count", lambda: 6)
    assert default_worker_count() == 3

    monkeypatch.setattr(os, "cpu_count", lambda: 1)
    assert default_worker_count() == 1


def test_twenty_run_sweep_cap_and_zero_phreeqc_cached_rerun(
    assets: tuple[Registry, ReagentLibrary],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    registry, reagents = assets
    sweep = _twenty_run_e01_sweep()
    cache_dir = tmp_path / "cap_cache"

    res1 = run_stage0_sweep(sweep, registry, reagents, results_dir=cache_dir, show_progress=False)
    expected_cap = max(1, (os.cpu_count() or 2) // 2)

    assert res1.manifest.total_scenarios == 20
    assert res1.manifest.succeeded_count == 20
    assert res1.manifest.failed_count == 0
    assert res1.manifest.executed_count == 20
    assert res1.manifest.cached_count == 0
    assert res1.manifest.effective_workers == expected_cap
    assert res1.manifest.effective_workers <= expected_cap
    assert len(res1.summary_table) == 20
    assert (res1.sweep_dir / "sweep_summary.parquet").is_file()
    assert (res1.sweep_dir / "sweep_summary.csv").is_file()
    assert (res1.sweep_dir / "sweep_manifest.json").is_file()

    # Rerun from cache: forbid any PHREEQC execution or worker pool dispatch.
    def _forbid_phreeqc(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("PHREEQC must not execute on a cached sweep rerun")

    monkeypatch.setattr(sweep_mod, "run_phreeqc_parallel", _forbid_phreeqc)
    monkeypatch.setattr(engine_mod, "run_phreeqc", _forbid_phreeqc)

    res2 = run_stage0_sweep(sweep, registry, reagents, results_dir=cache_dir, show_progress=False)
    assert res2.manifest.total_scenarios == 20
    assert res2.manifest.executed_count == 0
    assert res2.manifest.cached_count == 20
    assert all(run.from_cache for run in res2.runs)
    assert res2.manifest.run_keys == res1.manifest.run_keys
    assert not pd.read_parquet(res2.sweep_dir / "sweep_summary.parquet").empty


def test_twenty_run_sweep_identical_across_1_and_n_workers(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    sweep = _twenty_run_e01_sweep()
    n_workers = max(2, min(4, default_worker_count()))

    res_1 = run_stage0_sweep(
        sweep,
        registry,
        reagents,
        results_dir=tmp_path / "w1",
        max_workers=1,
        show_progress=False,
    )
    res_n = run_stage0_sweep(
        sweep,
        registry,
        reagents,
        results_dir=tmp_path / "wn",
        max_workers=n_workers,
        show_progress=False,
    )

    assert res_1.manifest.run_keys == res_n.manifest.run_keys
    assert len(res_1.runs) == 20 and len(res_n.runs) == 20

    for r1, rn in zip(res_1.runs, res_n.runs, strict=True):
        assert r1.manifest.run_key == rn.manifest.run_key
        pd.testing.assert_frame_equal(
            r1.selected_output, rn.selected_output, rtol=1e-12, atol=1e-15
        )

    t1 = res_1.summary_table.drop(columns=["from_cache"])
    tn = res_n.summary_table.drop(columns=["from_cache"])
    pd.testing.assert_frame_equal(t1, tn, rtol=1e-12, atol=1e-15)


def test_sweep_allow_failures_and_cli_and_unit_isolation(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets

    # Verify unit conversion isolation via AST.
    tree = ast.parse(Path("src/e2seal/sweep.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert "e2seal.units" not in imported_modules
    assert "e2seal.engine" in imported_modules

    # Verify timeout failure handling with allow_failures=True on a mixed 2-case sweep.
    mixed = Stage0SweepSpec(
        id="mixed_timeout",
        name="mixed timeout test",
        experiment="E0.2",
        reagent_ids=("fly_ash_c",),
        temperatures_k=(423.15,),
        pressures_pa=("pore_pressure_base",),
        redox_modes=("anoxic", "oxic"),
        precipitation_models=("kinetic",),
        output_times_s=(1.0, 10.0, 100.0, 1000.0, 10_000.0, 86_400.0, 31_557_600.0),
    )
    res_fail = run_stage0_sweep(
        mixed,
        registry,
        reagents,
        results_dir=tmp_path / "timeout_test",
        max_workers=2,
        timeout_s=0.05,
        allow_failures=True,
        show_progress=False,
    )
    assert res_fail.manifest.failed_count >= 1
    assert res_fail.manifest.succeeded_count + res_fail.manifest.failed_count == 2
    reloaded = SweepManifest.model_validate_json(
        (res_fail.sweep_dir / "sweep_manifest.json").read_text(encoding="utf-8")
    )
    assert reloaded.failed_count == res_fail.manifest.failed_count

    # CLI validate and batch sweep commands.
    runner = CliRunner()
    val = runner.invoke(app, ["validate"])
    assert val.exit_code == 0, val.output
    assert f"{len(list(SWEEPS_DIR.glob('*.yaml')))} sweeps" in val.output

    small_sweep_yaml = tmp_path / "cli_sweep.yaml"
    small_sweep_yaml.write_text(
        """schema_version: "1"
id: cli_small_e01
name: CLI small E0.1 sweep
experiment: E0.1
reagent_ids:
  - basalt
  - olivine
temperatures_k:
  - 423.15
pressures_pa:
  - pore_pressure_base
""",
        encoding="utf-8",
    )
    out1 = runner.invoke(
        app,
        [
            "batch",
            "sweep",
            str(small_sweep_yaml),
            "--results-dir",
            str(tmp_path / "cli_res"),
            "--no-progress",
        ],
    )
    assert out1.exit_code == 0, out1.output
    assert "executed=2, cached=0" in out1.output

    out2 = runner.invoke(
        app,
        [
            "batch",
            "sweep",
            str(small_sweep_yaml),
            "--results-dir",
            str(tmp_path / "cli_res"),
            "--no-progress",
        ],
    )
    assert out2.exit_code == 0, out2.output
    assert "executed=0, cached=2" in out2.output


def test_sweeps_share_one_queue_longest_first_and_match_separate_runs(
    assets: tuple[Registry, ReagentLibrary],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    registry, reagents = assets
    cold = Stage0SweepSpec(
        id="shared_cold",
        name="shared queue, cold",
        experiment="E0.1",
        reagent_ids=("basalt", "lime"),
        temperatures_k=(377.15,),
    )
    hot = cold.model_copy(update={"id": "shared_hot", "temperatures_k": (473.15,)})
    separate = [
        run_stage0_sweep(
            spec, registry, reagents, results_dir=tmp_path / "sep", show_progress=False
        )
        for spec in (cold, hot)
    ]

    calls: list[list[str]] = []
    real_parallel = sweep_mod.run_phreeqc_parallel

    def _spy(jobs, **kwargs):  # type: ignore[no-untyped-def]
        calls.append([job.input_text for job in jobs])
        return real_parallel(jobs, **kwargs)

    monkeypatch.setattr(sweep_mod, "run_phreeqc_parallel", _spy)
    with caplog.at_level(logging.INFO, logger="e2seal.sweep"):
        shared = run_stage0_sweeps(
            [(cold, reagents), (hot, reagents)],
            registry,
            results_dir=tmp_path / "shared",
            max_workers=2,
            show_progress=False,
        )

    # One queue for both sweeps, hottest cases dispatched first.
    assert len(calls) == 1 and len(calls[0]) == 4
    hot_inputs = {run.input_text for run in validate_stage0_sweep(hot, registry, reagents)}
    assert set(calls[0][:2]) == hot_inputs
    # One timestamped log line per finished case, naming its scenario.
    done = [r.getMessage() for r in caplog.records if r.getMessage().endswith(" ok")]
    assert len(done) == 4
    assert {line.split()[0] for line in done} == {
        run.scenario.id
        for spec in (cold, hot)
        for run in validate_stage0_sweep(spec, registry, reagents)
    }
    # Each sweep keeps its own manifest, case order and results.
    for sep, sh in zip(separate, shared, strict=True):
        assert sh.manifest.sweep_id == sep.manifest.sweep_id
        assert sh.manifest.run_keys == sep.manifest.run_keys
        assert (sh.manifest.executed_count, sh.manifest.cached_count) == (2, 0)
        pd.testing.assert_frame_equal(
            sh.summary_table.drop(columns=["from_cache"]),
            sep.summary_table.drop(columns=["from_cache"]),
            rtol=1e-12,
            atol=1e-15,
        )


def test_shared_queue_failure_finalises_clean_sweeps_then_raises(
    assets: tuple[Registry, ReagentLibrary],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    registry, reagents = assets
    clean = Stage0SweepSpec(
        id="fail_clean",
        name="clean sweep",
        experiment="E0.1",
        reagent_ids=("lime",),
        temperatures_k=(377.15,),
    )
    broken = clean.model_copy(update={"id": "fail_broken", "temperatures_k": (473.15,)})
    broken_inputs = {run.input_text for run in validate_stage0_sweep(broken, registry, reagents)}
    real_parallel = sweep_mod.run_phreeqc_parallel

    def _fail_broken(jobs, **kwargs):  # type: ignore[no-untyped-def]
        outcomes = real_parallel(jobs, **kwargs)
        return [
            engine_mod.PhreeqcExecutionError("injected") if job.input_text in broken_inputs else o
            for job, o in zip(jobs, outcomes, strict=True)
        ]

    monkeypatch.setattr(sweep_mod, "run_phreeqc_parallel", _fail_broken)
    with pytest.raises(engine_mod.PhreeqcExecutionError, match="injected"):
        run_stage0_sweeps(
            [(broken, reagents), (clean, reagents)],
            registry,
            results_dir=tmp_path,
            max_workers=2,
            show_progress=False,
        )
    sweeps_dir = tmp_path / "stage0" / "sweeps"
    assert (sweeps_dir / "fail_clean" / "sweep_manifest.json").is_file()
    assert not (sweeps_dir / "fail_broken").exists()

    with pytest.raises(BatchSweepError, match="Duplicate sweep ids"):
        run_stage0_sweeps([(clean, reagents), (clean, reagents)], registry, results_dir=tmp_path)
