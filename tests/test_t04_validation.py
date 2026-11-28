"""Tests for T0.4 thermodynamic database audit and solubility validation."""

from __future__ import annotations

import pytest

from e2seal.engine import resolve_thermo_database, run_phreeqc
from e2seal.validation import (
    DEFAULT_CANDIDATES,
    DatabaseCandidate,
    audit_databases,
    duan_sun_2003_co2_solubility,
    plummer_busenberg_1982_calcite_solubility,
    plummer_busenberg_1982_log_kc,
    run_duan_sun_benchmark,
    run_phreeqc_calcite_1atm,
    run_phreeqc_co2_solubility,
    run_plummer_busenberg_benchmark,
)


@pytest.mark.parametrize(
    ("temp_k", "pressure_pa", "expected_mol_kgw"),
    [
        (393.15, 10.0e6, 0.7314),
        (423.15, 10.0e6, 0.7054),
        (453.15, 10.0e6, 0.7131),
        (393.15, 20.0e6, 1.1100),
        (423.15, 20.0e6, 1.1569),
        (453.15, 20.0e6, 1.2634),
    ],
)
def test_duan_sun_reference_matches_published_table3(
    temp_k: float, pressure_pa: float, expected_mol_kgw: float
) -> None:
    calc = duan_sun_2003_co2_solubility(temp_k, pressure_pa, m_nacl=0.0)
    assert abs(calc - expected_mol_kgw) / expected_mol_kgw <= 0.0015


def test_plummer_busenberg_log_kc_values() -> None:
    assert plummer_busenberg_1982_log_kc(298.15) == pytest.approx(-8.480, abs=1e-3)
    assert plummer_busenberg_1982_log_kc(323.15) == pytest.approx(-8.663, abs=1e-3)
    assert plummer_busenberg_1982_log_kc(363.15) == pytest.approx(-9.122, abs=1e-3)
    assert plummer_busenberg_1982_calcite_solubility(298.15) == pytest.approx(9.26e-3, rel=0.02)


def test_database_audit_coverage() -> None:
    df_audit = audit_databases()
    assert len(df_audit) == len(DEFAULT_CANDIDATES)
    chosen = df_audit.loc[df_audit["candidate"] == "Thermoddem + HP overlay"].iloc[0]
    assert bool(chosen["peng_robinson"]) is True
    assert bool(chosen["vm_pressure_active"]) is True
    assert chosen["trace_elements"] == "Cr, V, Ni, As, Se"
    for col in (
        "Calcite",
        "Magnesite",
        "Quartz",
        "Chalcedony",
        "Kaolinite",
        "Wollastonite",
        "Larnite",
        "Xonotlite/Tobermorite",
        "Forsterite",
        "Portlandite",
    ):
        assert bool(chosen[col]) is True


def test_stock_llnl_and_thermoddem_overpredict_high_pressure_co2() -> None:
    ref = duan_sun_2003_co2_solubility(373.15, 35.0e6, m_nacl=0.0)
    for db_name in ("llnl.dat", "PHREEQC_ThermoddemV1.10_15Dec2020.dat"):
        cand = DatabaseCandidate(label=db_name, database_name=db_name)
        val = run_phreeqc_co2_solubility(cand, 373.15, 35.0e6, m_nacl=0.0)
        assert (val - ref) / ref > 1.0


def test_chosen_overlay_duan_sun_and_plummer_busenberg_bounds() -> None:
    chosen = DEFAULT_CANDIDATES[-1]
    assert chosen.label == "Thermoddem + HP overlay"

    df_ds = run_duan_sun_benchmark((chosen,))
    assert len(df_ds) == 24
    assert not df_ds.isna().any().any()

    pct_100_150 = df_ds.loc[df_ds["temp_C"] <= 150.0, f"{chosen.label}__pct"].abs().max()
    pct_200 = df_ds.loc[df_ds["temp_C"] == 200.0, f"{chosen.label}__pct"].abs().max()
    pct_250 = df_ds.loc[df_ds["temp_C"] == 250.0, f"{chosen.label}__pct"].abs().max()
    assert pct_100_150 <= 11.0
    assert pct_200 <= 17.5
    assert pct_250 <= 27.0

    df_pb = run_plummer_busenberg_benchmark((chosen,))
    assert len(df_pb) == 6
    assert not df_pb.isna().any().any()
    assert df_pb[f"{chosen.label}__pct"].abs().max() <= 8.0


def test_chosen_overlay_activates_species_and_mineral_vm() -> None:
    db = resolve_thermo_database("PHREEQC_ThermoddemV1.10_15Dec2020.dat")
    overlay = resolve_thermo_database("thermoddem_hp_co2_overlay.dat")
    res = run_phreeqc(
        """
SOLUTION 1
    temp 200.0
    pressure 246.73
    pH 7.0 charge
    units mol/kgw
    Na 0.5
    Cl 0.5
GAS_PHASE 1
    -fixed_pressure
    -pressure 246.73
    -volume 1.0
    -temperature 200.0
    CO2(g) 246.73
    H2O(g) 0.0
USE solution 1
USE gas_phase 1
USER_PRINT
10 PRINT "VM_CO2=", VM("CO2"), "PHI_CO2=", PR_PHI("CO2(g)")
END
""",
        db,
        overlay=overlay,
        capture_output=True,
    )
    assert res.output_text is not None
    lines = [ln for ln in res.output_text.splitlines() if "VM_CO2=" in ln and "10 PRINT" not in ln]
    assert lines
    parts = lines[-1].split()
    assert float(parts[1]) > 30.0
    assert 0.5 < float(parts[3]) < 1.0
    # Verify calcite 1 atm helper also works at 25 C
    assert run_phreeqc_calcite_1atm(DEFAULT_CANDIDATES[-1], 298.15) == pytest.approx(
        0.00917, rel=0.05
    )
