"""T0.10c: HFO trace-metal sinks on newly precipitated secondary iron oxide."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from e2seal.batch import (
    DEFAULT_DB_NAME,
    DEFAULT_OVERLAY_NAME,
    SORPTION_HOST_PHASE,
    TRACE_SORPTION_OVERLAY_NAME,
    Stage0Scenario,
    build_batch_experiment,
    load_stage0_scenario,
    run_batch_scenario,
)
from e2seal.engine import resolve_thermo_database, run_phreeqc, sha256_file
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.sweep import expand_stage0_sweep, load_stage0_sweep

DB = resolve_thermo_database(DEFAULT_DB_NAME)
CO2_OVERLAY = resolve_thermo_database(DEFAULT_OVERLAY_NAME)
HFO_OVERLAY = resolve_thermo_database(TRACE_SORPTION_OVERLAY_NAME)
E05 = Path("scenarios/stage0/e05_bayer_red_mud_trace_oxic.yaml")
SHORT_TIMES = (1.0, 100.0)


@pytest.fixture(scope="module")
def assets() -> tuple[Registry, ReagentLibrary]:
    registry, bib = load_and_validate(Path("data/registry"), Path("data/bib/references.json"))
    reagents = load_and_validate_reagents(Path("data/reagents"), bib, DB, overlay_path=CO2_OVERLAY)
    return registry, reagents


def _surface_lines(text: str) -> list[str]:
    block = text.split("SURFACE 2", 1)[1].split("USER_PUNCH", 1)[0]
    return [line.split() for line in block.splitlines()[1:] if line.strip()]


def test_sorption_is_opt_in_and_tied_to_secondary_iron_oxide(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    base = load_stage0_scenario(E05)
    off = build_batch_experiment(base, registry, reagents)
    on = build_batch_experiment(
        base.model_copy(update={"trace_sorption": True}), registry, reagents
    )

    assert "SURFACE" not in off.input_text
    assert "trace_sorption_overlay_sha256" not in off.resolved_inputs
    assert on.run_key != off.run_key
    assert on.resolved_inputs["trace_sorption_overlay_sha256"] == sha256_file(HFO_OVERLAY)
    assert "SURFACE_SPECIES" in on.input_text

    # Sites scale with the secondary EQUILIBRIUM_PHASES host (2 Fe per Fe2O3), never with
    # the waste's primary kinetic reactants.
    fe = 2
    weak, strong = _surface_lines(on.input_text)[1:3]
    assert weak[:3] == ["Hfo_wOH", SORPTION_HOST_PHASE, "equilibrium_phase"]
    assert strong[:3] == ["Hfo_sOH", SORPTION_HOST_PHASE, "equilibrium_phase"]
    assert float(weak[3]) == pytest.approx(fe * registry.value("trace.hfo.weak_site_density"))
    assert float(strong[3]) == pytest.approx(fe * registry.value("trace.hfo.strong_site_density"))
    area = (
        fe
        * registry.value("trace.hfo.specific_surface_area")
        * registry.value("trace.hfo.molar_mass_per_fe")
    )
    assert float(weak[4]) == pytest.approx(area, rel=1e-5)
    assert not any("primary_" in token for line in _surface_lines(on.input_text) for token in line)


def test_hematite_basis_scales_sites_by_surface_area(
    assets: tuple[Registry, ReagentLibrary],
) -> None:
    registry, reagents = assets
    base = load_stage0_scenario(E05).model_copy(update={"trace_sorption": True})
    hfo = build_batch_experiment(base, registry, reagents)
    hem = build_batch_experiment(
        base.model_copy(update={"sorption_site_basis": "hematite"}), registry, reagents
    )
    assert hem.run_key != hfo.run_key
    assert "trace.hematite.specific_surface_area" in hem.used_parameter_ids
    # Same sites per m^2, so every site count and the area scale by the ratio of host areas.
    hfo_area = 2 * registry.value("trace.hfo.specific_surface_area") * 0.089
    hem_area = registry.value("trace.hematite.specific_surface_area") * 0.159687
    ratio = hem_area / hfo_area
    for line_hfo, line_hem in zip(
        _surface_lines(hfo.input_text)[1:3], _surface_lines(hem.input_text)[1:3], strict=True
    ):
        for a, b in zip(line_hfo[3:], line_hem[3:], strict=True):
            assert float(b) == pytest.approx(float(a) * ratio, rel=1e-4)


def test_sorption_rejected_outside_kinetic_batch_runs() -> None:
    e01 = load_stage0_scenario(Path("scenarios/stage0/e01_bof_slag_equilibrium.yaml"))
    with pytest.raises(ValidationError, match="trace_sorption"):
        Stage0Scenario.model_validate({**e01.model_dump(), "trace_sorption": True})
    e05 = load_stage0_scenario(E05)
    with pytest.raises(ValidationError, match="sorption_site_basis needs trace_sorption"):
        Stage0Scenario.model_validate({**e05.model_dump(), "sorption_site_basis": "hematite"})


def test_overlay_species_exist_in_thermoddem() -> None:
    text = DB.read_text(encoding="latin-1")
    species = text[text.index("\nSOLUTION_SPECIES") : text.index("\nPHASES")]
    defined = {
        re.sub(r"^[\d.]+", "", line.split("=")[1].split()[0])
        for line in species.splitlines()
        if "=" in line and not line.lstrip().startswith(("#", "-", "log_k"))
    } | {"Cr+3", "Ni+2", "Ca+2", "Mg+2", "Fe+2", "SO4-2", "CrO4-2", "SeO3-2", "H+", "H2O"}
    overlay = HFO_OVERLAY.read_text(encoding="utf-8")
    reactions = [
        line.split("=")[0] for line in overlay.splitlines() if "=" in line and "#" not in line
    ]
    for lhs in reactions:
        for term in lhs.split(" + "):
            token = re.sub(r"^\d+", "", term.strip())
            if not token.startswith("Hfo_"):
                assert token in defined, f"{token} is not a Thermoddem aqueous species"


@pytest.mark.parametrize(
    "element", ["Cr(3)", "Cr(6)", "V(5)", "Ni", "As(3)", "As(5)", "Se(4)", "Se(6)"]
)
def test_every_trace_species_sorbs(element: str) -> None:
    symbol = element.split("(")[0]
    ph = 9.0 if symbol in ("Ni", "Cr") and element != "Cr(6)" else 5.0
    overlay = HFO_OVERLAY.read_text(encoding="utf-8")
    result = run_phreeqc(
        f"""{overlay}
SOLUTION 1
    pH {ph}
    units mol/kgw
    Na 0.1 charge
    Cl 0.1
    {element} 1e-6
SOLUTION 2 Trace-free brine to condition the surface
    pH {ph}
    units mol/kgw
    Na 0.1 charge
    Cl 0.1
END
USE solution 1
SURFACE 1
    -equilibrate 2
    Hfo_wOH 2e-3 600 1
    Hfo_sOH 5e-5
SELECTED_OUTPUT 1
    -reset false
USER_PUNCH 1
    -headings sorbed dissolved
    10 PUNCH SURF("{symbol}", "Hfo"), TOT("{symbol}")
REACTION 1
    NaCl 0
    1 moles
END
""",
        database=DB,
        overlay=CO2_OVERLAY,
    )
    last = result.table.iloc[-1]
    assert last["sorbed"] > 0.0
    assert last["sorbed"] + last["dissolved"] == pytest.approx(1e-6, rel=1e-6)


def test_sorption_run_reports_sorbed_traces(
    assets: tuple[Registry, ReagentLibrary], tmp_path: Path
) -> None:
    registry, reagents = assets
    scenario = load_stage0_scenario(E05).model_copy(
        update={"trace_sorption": True, "output_times_s": SHORT_TIMES}
    )
    result = run_batch_scenario(scenario, registry, reagents, results_dir=tmp_path)
    trace = result.trace_metals
    assert trace is not None
    for symbol in ("Cr", "V", "Ni", "As", "Se"):
        assert f"sorbed_{symbol}" in trace.columns
        assert (trace[f"sorbed_{symbol}"] >= 0.0).all()
    sel = result.selected_output
    empty_host = sel[SORPTION_HOST_PHASE] <= 0.0
    assert (
        (trace.loc[empty_host, [f"sorbed_{s}" for s in ("Cr", "V", "Ni", "As", "Se")]] == 0)
        .all()
        .all()
    )
    assert trace["sorbed_As"].iloc[-1] > 0.0


def test_trace_sink_sweep_pairs_each_case() -> None:
    sweep = load_stage0_sweep(Path("scenarios/stage0/sweeps/e05_trace_sinks.yaml"))
    scenarios = expand_stage0_sweep(sweep)
    assert len(scenarios) == 192
    assert {s.experiment for s in scenarios} == {"E0.5"}
    assert {s.precipitation_model for s in scenarios} == {"kinetic"}
    assert {s.reagent_id for s in scenarios} == {
        "bof_slag",
        "bayer_red_mud",
        "fly_ash_f",
        "fly_ash_c",
    }
    keys = {
        (s.reagent_id, s.temperature_k, s.particle_diameter_m, s.redox, s.trace_sorption)
        for s in scenarios
    }
    assert len(keys) == 192


@pytest.mark.parametrize(("name", "area"), [("90", None), ("2", 2000.0)])
def test_bof_hematite_sensitivity_sweeps(name: str, area: float | None) -> None:
    path = Path(f"scenarios/stage0/sweeps/e05_trace_sinks_bof_hematite_{name}.yaml")
    scenarios = expand_stage0_sweep(load_stage0_sweep(path))
    assert len(scenarios) == 24
    assert {s.reagent_id for s in scenarios} == {"bof_slag"}
    assert {(s.trace_sorption, s.sorption_site_basis) for s in scenarios} == {(True, "hematite")}
    overrides = {
        s.registry_overrides.get("trace.hematite.specific_surface_area") for s in scenarios
    }
    assert overrides == {area}
