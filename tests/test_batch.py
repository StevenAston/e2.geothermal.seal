"""Acceptance and unit tests for Stage 0 batch builders (T0.7), timeout runner, and progress."""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from typer.testing import CliRunner

from e2seal.batch import (
    DEFAULT_BATCH_TIMEOUT_S,
    DEFAULT_DB_NAME,
    DEFAULT_OVERLAY_NAME,
    BatchScenarioError,
    RunManifest,
    Stage0Scenario,
    build_batch_experiment,
    compute_run_key,
    load_stage0_scenario,
    run_batch_scenario,
    run_batch_scenarios,
)
from e2seal.cli import app
from e2seal.engine import (
    EngineResult,
    PhreeqcExecutionError,
    PhreeqcJob,
    PhreeqcTimeoutError,
    default_worker_count,
    resolve_thermo_database,
    run_phreeqc_parallel,
)
from e2seal.progress import progress_bar
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, RegistryValidationError, load_and_validate

DB = resolve_thermo_database(DEFAULT_DB_NAME)
OVERLAY = resolve_thermo_database(DEFAULT_OVERLAY_NAME)
SCENARIOS_DIR = Path("scenarios/stage0")


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(Path("data/reagents"), bib, DB, overlay_path=OVERLAY)
    return registry, reagents


def test_progress_bar_backends_and_fallback_order(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Default auto path uses installed alive-progress cleanly even in non-TTY pytest capture.
    with progress_bar(2, title="alive test", backend="auto") as advance:
        advance("one")
        advance("two")
    captured = capsys.readouterr()
    assert "alive test" in captured.err or "2/2" in captured.err

    # Fallback 1: alive_progress unavailable -> uses progiter.
    calls: list[tuple[str, object]] = []

    class FakeProgIter:
        def __init__(self, total: int = 0, desc: str = "", stream: object = None) -> None:
            calls.append(("progiter.init", (total, desc)))

        def begin(self) -> None:
            calls.append(("progiter.begin", None))

        def set_extra(self, text: str) -> None:
            calls.append(("progiter.extra", text))

        def step(self, inc: int = 1) -> None:
            calls.append(("progiter.step", inc))

        def end(self) -> None:
            calls.append(("progiter.end", None))

    monkeypatch.setitem(sys.modules, "alive_progress", None)
    monkeypatch.setitem(sys.modules, "progiter", SimpleNamespace(ProgIter=FakeProgIter))
    with progress_bar(2, title="fb1", backend="auto") as advance:
        advance("item-a")
        advance(None)
    assert [name for name, _ in calls] == [
        "progiter.init",
        "progiter.begin",
        "progiter.extra",
        "progiter.step",
        "progiter.step",
        "progiter.end",
    ]

    # Fallback 2: both alive_progress and progiter unavailable -> uses tqdm.
    tqdm_calls: list[tuple[str, object]] = []

    class FakeTqdm:
        def __init__(self, total: int = 0, desc: str | None = None, file: object = None) -> None:
            tqdm_calls.append(("tqdm.init", (total, desc)))

        def __enter__(self) -> FakeTqdm:
            return self

        def __exit__(self, *_args: object) -> None:
            tqdm_calls.append(("tqdm.exit", None))

        def set_postfix_str(self, s: str) -> None:
            tqdm_calls.append(("tqdm.postfix", s))

        def update(self, n: int = 1) -> None:
            tqdm_calls.append(("tqdm.update", n))

    monkeypatch.setitem(sys.modules, "progiter", None)
    monkeypatch.setitem(sys.modules, "tqdm", SimpleNamespace(tqdm=FakeTqdm))
    with progress_bar(1, title="fb2", backend="auto") as advance:
        advance("item-b")
    assert [name for name, _ in tqdm_calls] == [
        "tqdm.init",
        "tqdm.postfix",
        "tqdm.update",
        "tqdm.exit",
    ]

    # Final fallback & disabled / none mode never fail.
    monkeypatch.setitem(sys.modules, "tqdm", None)
    with progress_bar(2, title="silent", backend="auto") as advance:
        advance("noop")
    with progress_bar(2, title="disabled", disable=True, backend="alive_progress") as advance:
        advance("skip")


def test_parallel_phreeqc_timeout_and_error_isolation() -> None:
    fast_script = """
SOLUTION 1
    temp 25
    pH 7.0 charge
    Na 0.1
    Cl 0.1
SELECTED_OUTPUT 1
    -reset false
    -pH true
END
"""
    # Busy PHREEQC BASIC loop inside RATES keeps C-level RunString active past timeout_s.
    slow_script = """
SOLUTION 1
    temp 25
    pH 7.0 charge
    Na 0.1
    Cl 0.1
RATES
    spin_wait
    -start
    10 x = 0
    20 FOR i = 1 TO 1e8
    30 x = x + 1
    40 NEXT i
    50 SAVE 0
    -end
KINETICS 1
    spin_wait
    -steps 1 seconds
SELECTED_OUTPUT 1
    -reset false
    -pH true
END
"""
    bad_script = "SOLUTION 1\n pH 7\nEQUILIBRIUM_PHASES 1\n NonExistentPhaseXYZ 0 1\nEND\n"

    t0 = time.monotonic()
    outcomes = run_phreeqc_parallel(
        [
            PhreeqcJob(input_text=slow_script, database=DB, overlay=OVERLAY),
            PhreeqcJob(input_text=fast_script, database=DB, overlay=OVERLAY),
            PhreeqcJob(input_text=bad_script, database=DB, overlay=OVERLAY),
        ],
        max_workers=min(2, default_worker_count()),
        timeout_s=0.6,
        show_progress=False,
    )
    elapsed = time.monotonic() - t0

    assert elapsed < 15.0
    assert isinstance(outcomes[0], PhreeqcTimeoutError)
    assert isinstance(outcomes[1], EngineResult)
    assert float(outcomes[1].table["pH"].iloc[-1]) == pytest.approx(7.0, abs=0.2)
    assert isinstance(outcomes[2], PhreeqcExecutionError)
    assert not isinstance(outcomes[2], PhreeqcTimeoutError)


def test_scenario_validation_rejects_invalid_configs(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets

    with pytest.raises(ValueError, match="temperature_k"):
        Stage0Scenario(id="s1", name="bad", experiment="E0.1", reagent_id="bof_slag")

    with pytest.raises(ValueError, match="temp_a_k"):
        Stage0Scenario(
            id="s2",
            name="bad",
            experiment="E0.3",
            reagent_id="bof_slag",
            temp_a_k=377.15,
        )

    with pytest.raises(ValueError, match="host_granitoid"):
        Stage0Scenario(
            id="s3",
            name="bad",
            experiment="E0.4",
            reagent_id="bof_slag",
            temp_a_k=377.15,
            temp_b_k=494.65,
        )

    e04_default = Stage0Scenario(
        id="s4",
        name="ok",
        experiment="E0.4",
        temp_a_k=377.15,
        temp_b_k=494.65,
    )
    assert e04_default.reagent_id == "host_granitoid"

    bad_override = Stage0Scenario(
        id="s5",
        name="bad",
        experiment="E0.1",
        reagent_id="bof_slag",
        temperature_k=423.15,
        registry_overrides={"missing.parameter": 1.0},
    )
    with pytest.raises(RegistryValidationError, match="unknown parameter"):
        build_batch_experiment(bad_override, registry, reagents)

    bad_reagent = Stage0Scenario(
        id="s6",
        name="bad",
        experiment="E0.1",
        reagent_id="nonexistent_reagent",
        temperature_k=423.15,
    )
    with pytest.raises(BatchScenarioError, match="nonexistent_reagent"):
        build_batch_experiment(bad_reagent, registry, reagents)

    empty_yaml = tmp_path / "empty.yaml"
    empty_yaml.write_text("", encoding="utf-8")
    with pytest.raises(BatchScenarioError, match="empty"):
        load_stage0_scenario(empty_yaml)


def test_run_key_determinism_and_sensitivity(assets: tuple[Registry, ReagentLibrary]) -> None:
    registry, reagents = assets
    base = load_stage0_scenario(SCENARIOS_DIR / "e01_bof_slag_equilibrium.yaml")
    p1 = build_batch_experiment(base, registry, reagents)
    p2 = build_batch_experiment(base, registry, reagents)
    assert p1.run_key == p2.run_key
    assert p1.input_text == p2.input_text
    assert "host_granitoid" in p1.used_reagents

    # Editing scenario field alters run key.
    modified_scen = base.model_copy(update={"suppress_dolomite": False})
    assert build_batch_experiment(modified_scen, registry, reagents).run_key != p1.run_key

    # Editing registry parameter alters run key.
    override_scen = base.model_copy(update={"registry_overrides": {"fluid.nacl_molality": 0.25}})
    assert build_batch_experiment(override_scen, registry, reagents).run_key != p1.run_key

    # Editing target reagent spec OR anoxic host_granitoid alters run key.
    bof_spec = reagents.get("bof_slag")
    tweaked_bof = bof_spec.model_copy(
        update={"density": bof_spec.density.model_copy(update={"value": 3450.0})}
    )
    lib_tweaked_bof = ReagentLibrary(
        {rid: (tweaked_bof if rid == "bof_slag" else reagents.get(rid)) for rid in reagents.ids()}
    )
    assert build_batch_experiment(base, registry, lib_tweaked_bof).run_key != p1.run_key

    host_spec = reagents.get("host_granitoid")
    tweaked_host = host_spec.model_copy(
        update={"density": host_spec.density.model_copy(update={"value": 2700.0})}
    )
    lib_tweaked_host = ReagentLibrary(
        {
            rid: (tweaked_host if rid == "host_granitoid" else reagents.get(rid))
            for rid in reagents.ids()
        }
    )
    assert build_batch_experiment(base, registry, lib_tweaked_host).run_key != p1.run_key

    # Editing database hash alters run key.
    alt_key = compute_run_key(
        scenario=p1.scenario,
        resolved_inputs=p1.resolved_inputs,
        used_parameters=p1.used_parameters,
        reagent=p1.reagent,
        used_reagents=p1.used_reagents,
        input_text=p1.input_text,
        database_sha256="0" * 64,
        overlay_sha256=p1.overlay_sha256,
    )
    assert alt_key != p1.run_key


def test_batch_module_isolates_unit_conversions_in_engine() -> None:
    tree = ast.parse(Path("src/e2seal/batch.py").read_text(encoding="utf-8"))
    imported_modules = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert "e2seal.units" not in imported_modules
    assert "e2seal.engine" in imported_modules


def test_equilibrium_bound_vs_kinetic_precipitation_model(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    e02_kin = load_stage0_scenario(SCENARIOS_DIR / "e02_fly_ash_c_kinetic.yaml")
    e02_eq = e02_kin.model_copy(
        update={
            "id": "e02_fly_ash_c_eq_bound",
            "precipitation_model": "equilibrium",
            "output_times_s": (1.0, 100.0, 86_400.0),
        }
    )
    e02_kin_short = e02_kin.model_copy(update={"output_times_s": (1.0, 100.0, 86_400.0)})

    prep_kin = build_batch_experiment(e02_kin_short, registry, reagents)
    prep_eq = build_batch_experiment(e02_eq, registry, reagents)
    assert "secondary_calcite" in prep_kin.input_text
    assert "secondary_calcite" not in prep_eq.input_text
    assert prep_kin.run_key != prep_eq.run_key

    res_eq = run_batch_scenario(e02_eq, registry, reagents, results_dir=tmp_path)
    assert len(res_eq.selected_output) == 3
    assert "Quartz(alpha)" in res_eq.selected_output.columns


def test_stage0_example_scenarios_execute_and_cache_cleanly(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    scenario_paths = sorted(SCENARIOS_DIR.glob("*.yaml"))
    assert len(scenario_paths) == 5
    scenarios = [load_stage0_scenario(path) for path in scenario_paths]
    by_exp = {scen.experiment: scen for scen in scenarios}
    assert set(by_exp) == {"E0.1", "E0.2", "E0.3", "E0.4", "E0.5"}

    e05_anoxic = scenarios[4].model_copy(
        update={
            "id": "e05_bayer_red_mud_trace_anoxic",
            "redox": "anoxic",
            "output_times_s": (1.0, 10.0, 100.0, 1000.0),
        }
    )
    results = run_batch_scenarios(
        [*scenarios, e05_anoxic],
        registry,
        reagents,
        results_dir=tmp_path,
        timeout_s=DEFAULT_BATCH_TIMEOUT_S,
        show_progress=False,
    )
    assert len(results) == 6
    assert all(not r.from_cache for r in results)

    res_anoxic = results[-1]
    res_map = {r.manifest.scenario["experiment"]: r for r in results[:5]}
    for exp_id, res in res_map.items():
        manifest_file = res.run_dir / "manifest.json"
        pq_file = res.run_dir / "selected_output.parquet"
        csv_file = res.run_dir / "selected_output.csv"
        inp_file = res.run_dir / "input.pqi"
        assert manifest_file.is_file()
        assert pq_file.is_file()
        assert csv_file.is_file()
        assert inp_file.is_file()
        loaded_manifest = RunManifest.model_validate_json(manifest_file.read_text(encoding="utf-8"))
        assert loaded_manifest.run_key == res.manifest.run_key
        assert loaded_manifest.initial_solid_volume_m3_per_kgw > 0.0
        assert not pd.read_parquet(pq_file).empty
        assert not pd.read_csv(csv_file).empty
        if exp_id == "E0.5":
            assert (res.run_dir / "trace_metals.parquet").is_file()
            assert (res.run_dir / "trace_metals.csv").is_file()
            assert res.trace_metals is not None and not res.trace_metals.empty

    # E0.1 equilibrium carbonation & silica positive
    e01_last = res_map["E0.1"].selected_output.iloc[-1]
    assert float(e01_last["Calcite"]) > 0.0
    assert float(e01_last["Quartz(alpha)"]) > 0.0

    # E0.2 log-spaced time series to 10 yr (12 points)
    e02_df = res_map["E0.2"].selected_output
    assert len(e02_df) == 12
    assert e02_df["time"].is_monotonic_increasing
    assert float(e02_df["k_secondary_quartz"].iloc[-1]) > 0.0

    # E0.3 retrograde carbonate precipitation on heating T_A -> T_B
    e03_last = res_map["E0.3"].selected_output.iloc[-1]
    carb_sum = sum(float(e03_last[col]) for col in ("Calcite", "Magnesite(Natur)", "Siderite"))
    assert carb_sum > 0.0

    # E0.4 silica precipitation on cooling T_B -> T_A
    e04_last = res_map["E0.4"].selected_output.iloc[-1]
    assert float(e04_last["Quartz(alpha)"]) > 0.0

    # E0.5 anoxic vs oxic redox speciation contrast on Bayer red mud
    assert res_map["E0.5"].trace_metals is not None
    e05_oxic_last = res_map["E0.5"].trace_metals.iloc[-1]
    assert float(e05_oxic_last["pe"]) > 5.0
    assert res_anoxic.trace_metals is not None
    anox_last = res_anoxic.trace_metals.iloc[-1]
    assert float(anox_last["pe"]) < 0.0
    assert float(e05_oxic_last["Se(6)(mol/kgw)"]) > 1e6 * float(anox_last["Se(6)(mol/kgw)"])

    # Identical second call hits cache for every scenario.
    cached = run_batch_scenarios(
        scenarios,
        registry,
        reagents,
        results_dir=tmp_path,
        show_progress=False,
    )
    assert all(r.from_cache for r in cached)


def test_cli_validate_and_batch_run(tmp_path: Path) -> None:
    runner = CliRunner()
    val = runner.invoke(app, ["validate"])
    assert val.exit_code == 0, val.output
    assert "5 scenarios" in val.output

    res1 = runner.invoke(
        app,
        [
            "batch",
            "run",
            str(SCENARIOS_DIR / "e01_bof_slag_equilibrium.yaml"),
            str(SCENARIOS_DIR / "e04_host_granitoid_cooling_step.yaml"),
            "--results-dir",
            str(tmp_path),
            "--workers",
            "1",
            "--no-progress",
        ],
    )
    assert res1.exit_code == 0, res1.output
    assert "completed" in res1.output

    res2 = runner.invoke(
        app,
        [
            "batch",
            "run",
            str(SCENARIOS_DIR / "e01_bof_slag_equilibrium.yaml"),
            "--results-dir",
            str(tmp_path),
            "--no-progress",
        ],
    )
    assert res2.exit_code == 0, res2.output
    assert "cached" in res2.output
