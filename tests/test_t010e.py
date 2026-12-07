"""T0.10e: seed scope on the main E0.2 grid and the dry-run cache report."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from e2seal import sweep as sweep_module
from e2seal.engine import resolve_thermo_database
from e2seal.reagents import load_and_validate_reagents
from e2seal.registry import load_and_validate
from e2seal.sweep import (
    Stage0SweepSpec,
    dry_run_stage0_sweeps,
    expand_stage0_sweep,
    load_stage0_sweep,
)

SEED_ID = "kin.carbonate_growth_seed"
COMMON = {
    "id": "s",
    "name": "s",
    "experiment": "E0.2",
    "reagent_ids": ("basalt", "olivine"),
    "temperatures_k": (423.15,),
    "precipitation_models": ("kinetic", "equilibrium"),
}


def test_main_grid_seeds_kinetic_cases_only() -> None:
    """Steve's scope: every kinetic E0.2 grid case carries the registry seed; equilibrium none."""
    scenarios = expand_stage0_sweep(
        load_stage0_sweep(Path("scenarios/stage0/sweeps/e02_kinetic_grid.yaml"))
    )
    assert len(scenarios) == 336
    assert sum(s.precipitation_model == "kinetic" for s in scenarios) == 168
    for s in scenarios:
        expected = SEED_ID if s.precipitation_model == "kinetic" else None
        assert s.carbonate_seed_mol_per_kgw == expected


def test_several_seeds_rejected_with_equilibrium_cases() -> None:
    with pytest.raises(ValidationError, match="mixes equilibrium precipitation"):
        Stage0SweepSpec(**COMMON, carbonate_seeds_mol_per_kgw=(1e-8, 1e-6))


def test_dry_run_splits_hits_and_misses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing runs: cases are split by the cache lookup alone."""
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(
        Path("data/reagents"),
        bib,
        resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat"),
        overlay_path=resolve_thermo_database("thermoddem_hp_co2_overlay.dat"),
    )
    spec = Stage0SweepSpec(**COMMON)
    looked_up: list[Path] = []

    def fake_cache(prep, run_dir):  # noqa: ANN001, ANN202
        looked_up.append(run_dir)
        return object() if prep.scenario.reagent_id == "basalt" else None

    monkeypatch.setattr(sweep_module, "_try_load_cached", fake_cache)
    [(got, hits, misses)] = dry_run_stage0_sweeps(
        [(spec, reagents)], registry, results_dir=tmp_path
    )
    assert got is spec
    assert [p.scenario.reagent_id for p in hits] == ["basalt", "basalt"]
    assert [p.scenario.reagent_id for p in misses] == ["olivine", "olivine"]
    assert all(d.parent.parent == tmp_path / "stage0" for d in looked_up)
    assert not any(tmp_path.iterdir())
