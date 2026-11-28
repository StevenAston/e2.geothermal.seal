"""Tests for reagent mineralogical specifications, surrogate rules, and PHREEQC loading."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from e2seal.bib import Bibliography, load_bibliography
from e2seal.cli import app
from e2seal.engine import (
    pressure_pa_to_phreeqc_atm,
    resolve_thermo_database,
    run_phreeqc,
    temp_k_to_phreeqc_c,
)
from e2seal.reagents import (
    MASS_FRACTION_SUM_TOLERANCE,
    REQUIRED_REAGENT_IDS,
    REQUIRED_TRACE_ELEMENTS,
    ReagentValidationError,
    aggregate_db_phase_moles,
    load_and_validate_reagents,
    load_database_phase_names,
    render_reagent_provenance_table,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_NAME = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
OVERLAY_NAME = "thermoddem_hp_co2_overlay.dat"

runner = CliRunner()


def _minimal_bib(path: Path, keys: list[str] | None = None) -> Bibliography:
    keys = ["testref2020"] if keys is None else keys
    records = [
        {
            "id": key,
            "type": "article-journal",
            "title": f"Reference {key}",
            "author": [{"family": "Tester", "given": "A."}],
            "issued": {"date-parts": [[2020]]},
        }
        for key in keys
    ]
    path.write_text(json.dumps(records), encoding="utf-8")
    return load_bibliography(path)


def _sample_reagent_yaml(
    *,
    mass_fraction: float = 1.0,
    db_phase: str = "Portlandite",
    density_unit: str = "kg/m^3",
    is_surrogate: bool = False,
    surrogate_for: str | None = None,
    surrogate_rationale: str | None = None,
    source_key: str = "testref2020",
    omit_trace: str | None = None,
    trace_host: str = "portlandite",
) -> str:
    surrogate_lines = ""
    if is_surrogate:
        surrogate_lines = "    is_surrogate: true\n"
        if surrogate_for is not None:
            surrogate_lines += f'    surrogate_for: "{surrogate_for}"\n'
        if surrogate_rationale is not None:
            surrogate_lines += f'    surrogate_rationale: "{surrogate_rationale}"\n'

    trace_items = []
    for elem in REQUIRED_TRACE_ELEMENTS:
        if elem == omit_trace:
            continue
        trace_items.append(
            f"  - element: {elem}\n"
            f"    host_phase: {trace_host}\n"
            "    content:\n"
            "      value: 1.0e-5\n"
            '      unit: "kg/kg"\n'
            "      kind: sourced\n"
            "      source:\n"
            f"        key: {source_key}\n"
            '        locator: "Table 1"'
        )
    trace_block = "\n".join(trace_items)

    return (
        "id: sample_reagent\n"
        'name: "Sample Reagent"\n'
        "role: additive\n"
        "density:\n"
        "  value: 2240.0\n"
        f'  unit: "{density_unit}"\n'
        "  kind: sourced\n"
        "  source:\n"
        f"    key: {source_key}\n"
        '    locator: "Table 1"\n'
        "phases:\n"
        "  - name: portlandite\n"
        f'    db_phase: "{db_phase}"\n'
        "    mass_fraction:\n"
        f"      value: {mass_fraction}\n"
        '      unit: "1"\n'
        "      kind: assumption\n"
        '      notes: "Test fixture."\n'
        "    molar_mass:\n"
        "      value: 0.074092\n"
        '      unit: "kg/mol"\n'
        "      kind: derived\n"
        "      source:\n"
        f"        key: {source_key}\n"
        '        locator: "Formula mass"\n'
        "    molar_volume:\n"
        "      value: 3.306e-5\n"
        '      unit: "m^3/mol"\n'
        "      kind: sourced\n"
        "      source:\n"
        f"        key: {source_key}\n"
        '        locator: "Table 1"\n'
        f"{surrogate_lines}"
        "trace_elements:\n"
        f"{trace_block}\n"
    )


def test_load_all_spec_reagents() -> None:
    bib = load_bibliography(REPO_ROOT / "data" / "bib" / "references.json")
    db_path = resolve_thermo_database(DB_NAME)
    overlay_path = resolve_thermo_database(OVERLAY_NAME)

    library = load_and_validate_reagents(
        REPO_ROOT / "data" / "reagents",
        bib,
        db_path,
        overlay_path=overlay_path,
        require_all_spec_reagents=True,
    )
    assert set(library.ids()) == set(REQUIRED_REAGENT_IDS)

    db_phases = load_database_phase_names(db_path, overlay_path)
    for reagent_id in REQUIRED_REAGENT_IDS:
        reagent = library.get(reagent_id)
        mass_sum = sum(phase.mass_fraction.value for phase in reagent.phases)
        assert abs(mass_sum - 1.0) <= MASS_FRACTION_SUM_TOLERANCE
        for phase in reagent.phases:
            assert phase.db_phase in db_phases
            if phase.is_surrogate:
                assert phase.surrogate_for and phase.surrogate_for.strip()
                assert phase.surrogate_rationale and phase.surrogate_rationale.strip()
        trace_els = {t.element for t in reagent.trace_elements}
        assert trace_els == set(REQUIRED_TRACE_ELEMENTS)
        phase_names = {p.name for p in reagent.phases}
        for t in reagent.trace_elements:
            assert t.host_phase in phase_names


@pytest.mark.parametrize("second_fraction", [0.495, 0.505])
def test_rejects_mass_fraction_sum_out_of_tolerance(tmp_path: Path, second_fraction: float) -> None:
    bib = _minimal_bib(tmp_path / "refs.json")
    reagents_dir = tmp_path / "reagents"
    reagents_dir.mkdir()
    two_phase = _sample_reagent_yaml(mass_fraction=0.500).replace(
        "trace_elements:\n",
        f"""  - name: calcite
    db_phase: "Calcite"
    mass_fraction:
      value: {second_fraction}
      unit: "1"
      kind: assumption
      notes: "Second test phase."
    molar_mass:
      value: 0.100086
      unit: "kg/mol"
      kind: derived
      source:
        key: testref2020
        locator: "Formula mass"
    molar_volume:
      value: 3.69e-5
      unit: "m^3/mol"
      kind: sourced
      source:
        key: testref2020
        locator: "Table 1"
trace_elements:
""",
    )
    (reagents_dir / "sample_reagent.yaml").write_text(two_phase, encoding="utf-8")

    with pytest.raises(ReagentValidationError, match="mass fractions sum"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))


def test_accepts_mass_fraction_sum_within_tolerance(tmp_path: Path) -> None:
    bib = _minimal_bib(tmp_path / "refs.json")
    reagents_dir = tmp_path / "reagents"
    reagents_dir.mkdir()
    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(mass_fraction=0.9992),
        encoding="utf-8",
    )

    lib = load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))
    assert "sample_reagent" in lib


def test_rejects_unknown_db_phase(tmp_path: Path) -> None:
    bib = _minimal_bib(tmp_path / "refs.json")
    reagents_dir = tmp_path / "reagents"
    reagents_dir.mkdir()
    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(db_phase="TotallyFakePhase"),
        encoding="utf-8",
    )

    with pytest.raises(ReagentValidationError, match="TotallyFakePhase"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))


@pytest.mark.parametrize(
    ("s_for", "s_rat"),
    [(None, "Has rationale only"), ("Has target only", None)],
)
def test_rejects_undocumented_surrogate(
    tmp_path: Path, s_for: str | None, s_rat: str | None
) -> None:
    bib = _minimal_bib(tmp_path / "refs.json")
    reagents_dir = tmp_path / "reagents"
    reagents_dir.mkdir()
    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(
            is_surrogate=True,
            surrogate_for=s_for,
            surrogate_rationale=s_rat,
        ),
        encoding="utf-8",
    )

    with pytest.raises(ReagentValidationError, match="Surrogate phase"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))


def test_rejects_missing_trace_element_and_unknown_host_phase(tmp_path: Path) -> None:
    bib = _minimal_bib(tmp_path / "refs.json")
    reagents_dir = tmp_path / "reagents"
    reagents_dir.mkdir()

    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(omit_trace="Se"),
        encoding="utf-8",
    )
    with pytest.raises(ReagentValidationError, match="missing trace elements: Se"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))

    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(trace_host="ghost_phase"),
        encoding="utf-8",
    )
    with pytest.raises(ReagentValidationError, match="ghost_phase"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))


def test_rejects_non_si_unit_and_missing_bib_key(tmp_path: Path) -> None:
    bib = _minimal_bib(tmp_path / "refs.json")
    reagents_dir = tmp_path / "reagents"
    reagents_dir.mkdir()

    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(density_unit="g/cm^3"),
        encoding="utf-8",
    )
    with pytest.raises(ReagentValidationError, match="SI unit 'kg/m\\^3'"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))

    (reagents_dir / "sample_reagent.yaml").write_text(
        _sample_reagent_yaml(source_key="missing_bib_key"),
        encoding="utf-8",
    )
    with pytest.raises(ReagentValidationError, match="missing_bib_key"):
        load_and_validate_reagents(reagents_dir, bib, resolve_thermo_database(DB_NAME))


def test_cli_validate_includes_reagents(tmp_path: Path) -> None:
    res_ok = runner.invoke(app, ["validate"])
    assert res_ok.exit_code == 0
    assert "8 reagents" in res_ok.stdout

    bad_dir = tmp_path / "empty_reagents"
    bad_dir.mkdir()
    res_err = runner.invoke(app, ["validate", "--reagents-dir", str(bad_dir)])
    assert res_err.exit_code == 1
    assert "No YAML reagent files" in res_err.stderr


def test_render_reagent_provenance_table() -> None:
    bib = load_bibliography(REPO_ROOT / "data" / "bib" / "references.json")
    library = load_and_validate_reagents(
        REPO_ROOT / "data" / "reagents",
        bib,
        resolve_thermo_database(DB_NAME),
        overlay_path=resolve_thermo_database(OVERLAY_NAME),
        require_all_spec_reagents=True,
    )
    table = render_reagent_provenance_table(library, bib, reagent_ids=["lime"])
    lines = table.splitlines()
    assert lines[0].startswith("| Field ID | Value (SI) |")
    assert any("`lime.density`" in line for line in lines)
    assert any("`lime.phases.portlandite.molar_volume`" in line for line in lines)
    assert any("Robie & Hemingway (1995)" in line for line in lines)


@pytest.mark.parametrize("reagent_id", REQUIRED_REAGENT_IDS)
def test_live_phreeqc_equilibrium_smoke_all_reagents(reagent_id: str) -> None:
    bib = load_bibliography(REPO_ROOT / "data" / "bib" / "references.json")
    db_path = resolve_thermo_database(DB_NAME)
    overlay_path = resolve_thermo_database(OVERLAY_NAME)
    library = load_and_validate_reagents(
        REPO_ROOT / "data" / "reagents",
        bib,
        db_path,
        overlay_path=overlay_path,
        require_all_spec_reagents=True,
    )
    reagent = library.get(reagent_id)
    phase_moles = aggregate_db_phase_moles(reagent, reagent_mass_kg=0.1)

    temp_c = temp_k_to_phreeqc_c(423.15)
    press_atm = pressure_pa_to_phreeqc_atm(25.0e6)

    reactant_lines = "\n".join(
        f"  {db_phase} 0.0 {moles:.6f} dissolve_only"
        for db_phase, moles in sorted(phase_moles.items())
    )
    secondary = (
        "Calcite",
        "Magnesite(Natur)",
        "Siderite",
        "Chalcedony",
        "Kaolinite",
        "Hematite",
        "Goethite",
    )
    sec_lines = "\n".join(f"  {p} 0.0 0.0" for p in secondary if p not in phase_moles)
    inp = f"""SOLUTION 1
  temp {temp_c:.2f}
  pressure {press_atm:.4f}
  pH 7 charge
  Na 0.05
  Cl 0.05
EQUILIBRIUM_PHASES 1
{reactant_lines}
{sec_lines}
GAS_PHASE 1
  -fixed_pressure
  -pressure {press_atm:.4f}
  -temperature {temp_c:.2f}
  -volume 10.0
  CO2(g) {press_atm:.4f}
  H2O(g) 0.0
SELECTED_OUTPUT 1
  -reset false
  -pH true
  -totals C(4) Ca Mg Si
END
"""
    res = run_phreeqc(inp, db_path, overlay=overlay_path)
    ph = float(res.table["pH"].iloc[-1])
    assert 2.5 < ph < 9.5
