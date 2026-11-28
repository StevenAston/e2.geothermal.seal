"""Database audit and validation vs Duan & Sun (2003) and Plummer & Busenberg (1982).

All public interfaces take SI units (K, Pa, mol/kgw) and delegate PHREEQC execution
and unit conversion to ``e2seal.engine`` (SPEC §5.2, §6.1, §6.2; AGENTS.md Rule 3).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import CoolProp.CoolProp as CP
import pandas as pd

from e2seal.engine import (
    pressure_pa_to_bar,
    pressure_pa_to_phreeqc_atm,
    resolve_thermo_database,
    run_phreeqc,
    sha256_file,
    temp_k_to_phreeqc_c,
)

DUAN_SUN_TEMPS_K: tuple[float, ...] = (373.15, 423.15, 473.15, 523.15)
DUAN_SUN_PRESSURES_PA: tuple[float, ...] = (10.0e6, 20.0e6, 35.0e6)
DUAN_SUN_NACL_MOLAL: tuple[float, ...] = (0.0, 1.0)

PLUMMER_BUSENBERG_TEMPS_K: tuple[float, ...] = (
    278.15,
    288.15,
    298.15,
    323.15,
    348.15,
    363.15,
)
STD_ATM_PA: float = 101_325.0


@dataclass(frozen=True)
class DatabaseCandidate:
    """Named thermodynamic database + optional overlay evaluated in T0.4."""

    label: str
    database_name: str
    overlay_name: str | None = None

    @property
    def database_path(self) -> Path:
        return resolve_thermo_database(self.database_name)

    @property
    def overlay_path(self) -> Path | None:
        if self.overlay_name is None:
            return None
        return resolve_thermo_database(self.overlay_name)


DEFAULT_CANDIDATES: tuple[DatabaseCandidate, ...] = (
    DatabaseCandidate(label="phreeqc.dat", database_name="phreeqc.dat"),
    DatabaseCandidate(label="llnl.dat", database_name="llnl.dat"),
    DatabaseCandidate(
        label="Thermoddem V1.10",
        database_name="PHREEQC_ThermoddemV1.10_15Dec2020.dat",
    ),
    DatabaseCandidate(
        label="Thermoddem + HP overlay",
        database_name="PHREEQC_ThermoddemV1.10_15Dec2020.dat",
        overlay_name="thermoddem_hp_co2_overlay.dat",
    ),
)


def _bisect_root(
    fn: Callable[[float], float],
    lo: float,
    hi: float,
    *,
    tol: float = 1e-12,
    max_iter: int = 120,
) -> float:
    flo = fn(lo)
    fhi = fn(hi)
    if flo * fhi > 0.0:
        raise ValueError(f"Root not bracketed on [{lo}, {hi}]: f(lo)={flo}, f(hi)={fhi}")
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        fmid = fn(mid)
        if abs(fmid) < tol or (hi - lo) < tol * max(1.0, abs(mid)):
            return mid
        if flo * fmid <= 0.0:
            hi, fhi = mid, fmid
        else:
            lo, flo = mid, fmid
    return 0.5 * (lo + hi)


def duan_sun_2003_co2_solubility(
    temp_k: float,
    pressure_pa: float,
    m_nacl: float = 0.0,
) -> float:
    """Compute CO2 solubility (mol/kgw) in pure water or NaCl brine via Duan & Sun (2003).

    Uses pure-CO2 fugacity coefficient from the Duan et al. (1992) EOS and
    pure-water saturation pressure (Eq. A1 of Duan & Sun 2003).
    """
    p_bar = pressure_pa_to_bar(pressure_pa)
    if temp_k <= 273.15 or temp_k >= 550.0:
        raise ValueError(f"Temperature {temp_k} K outside Duan & Sun (2003) valid range")
    if p_bar <= 0.0:
        raise ValueError(f"Pressure {pressure_pa} Pa must be positive")

    # Water vapour pressure from Duan & Sun (2003), Appendix A
    tc_h2o = 647.29
    pc_h2o = 220.85
    t_red = (temp_k - tc_h2o) / tc_h2o
    p_h2o_bar = (pc_h2o * temp_k / tc_h2o) * (
        1.0
        - 38.640844 * ((-t_red) ** 1.9)
        + 5.8948420 * t_red
        + 59.876516 * (t_red**2)
        + 26.654627 * (t_red**3)
        + 10.637097 * (t_red**4)
    )
    if p_bar <= p_h2o_bar:
        raise ValueError(
            f"Pressure {p_bar:.2f} bar does not exceed H2O vapour pressure {p_h2o_bar:.2f} bar"
        )
    y_co2 = (p_bar - p_h2o_bar) / p_bar

    # Duan et al. (1992) pure CO2 EOS parameters (Table A1)
    pr = p_bar / 73.8
    tr = temp_k / 304.15
    a = (
        8.99288497e-2,
        -4.94783127e-1,
        4.77922245e-2,
        1.03808883e-2,
        -2.82516861e-2,
        9.49887563e-2,
        5.20600880e-4,
        -2.93540971e-4,
        -1.77265112e-3,
        -2.51101973e-5,
        8.93353441e-5,
        7.88998563e-5,
        -1.66727022e-2,
        1.398,
        2.96e-2,
    )

    def eos_residual(vr: float) -> float:
        t1 = (a[0] + a[1] / tr**2 + a[2] / tr**3) / vr
        t2 = (a[3] + a[4] / tr**2 + a[5] / tr**3) / vr**2
        t3 = (a[6] + a[7] / tr**2 + a[8] / tr**3) / vr**4
        t4 = (a[9] + a[10] / tr**2 + a[11] / tr**3) / vr**5
        t5 = a[12] / (tr**3 * vr**2) * (a[13] + a[14] / vr**2) * math.exp(-a[14] / vr**2)
        return (pr * vr / tr) - (1.0 + t1 + t2 + t3 + t4 + t5)

    vr = _bisect_root(eos_residual, 0.05, 500.0)
    z_factor = pr * vr / tr
    ln_phi = (
        z_factor
        - 1.0
        - math.log(z_factor)
        + (a[0] + a[1] / tr**2 + a[2] / tr**3) / vr
        + (a[3] + a[4] / tr**2 + a[5] / tr**3) / (2.0 * vr**2)
        + (a[6] + a[7] / tr**2 + a[8] / tr**3) / (4.0 * vr**4)
        + (a[9] + a[10] / tr**2 + a[11] / tr**3) / (5.0 * vr**5)
        + a[12]
        / (2.0 * tr**3 * a[14])
        * (a[13] + 1.0 - (a[13] + 1.0 + a[14] / vr**2) * math.exp(-a[14] / vr**2))
    )
    phi_co2 = math.exp(ln_phi)

    # Duan & Sun (2003) Table 2 chemical potential and Pitzer interaction parameters
    denom = 630.0 - temp_k
    mu_rt = (
        28.9447706
        - 0.0354581768 * temp_k
        - 4770.67077 / temp_k
        + 1.02782768e-5 * (temp_k**2)
        + 33.8126098 / denom
        + 9.04037140e-3 * p_bar
        - 1.14934031e-3 * p_bar * math.log(temp_k)
        - 0.307405726 * p_bar / temp_k
        - 0.0907301486 * p_bar / denom
        + 9.32713393e-4 * (p_bar**2) / (denom**2)
    )
    lam_co2_na = (
        -0.411370585
        + 6.07632013e-4 * temp_k
        + 97.5347708 / temp_k
        - 0.0237622469 * p_bar / temp_k
        + 0.0170656236 * p_bar / denom
        + 1.41335834e-5 * temp_k * math.log(p_bar)
    )
    xi_co2_na_cl = (
        3.36389723e-4
        - 1.98298980e-5 * temp_k
        + 2.12220830e-3 * p_bar / temp_k
        - 5.24873303e-3 * p_bar / denom
    )

    ln_m = (
        math.log(y_co2 * phi_co2 * p_bar)
        - mu_rt
        - 2.0 * lam_co2_na * m_nacl
        - xi_co2_na_cl * (m_nacl**2)
    )
    return math.exp(ln_m)


def plummer_busenberg_1982_log_kc(temp_k: float) -> float:
    """Calcite solubility product log10(K_c) from Plummer & Busenberg (1982), Eq. 2."""
    return -171.9065 - 0.077993 * temp_k + 2839.319 / temp_k + 71.595 * math.log10(temp_k)


def _pb82_charge_residual(
    ph: float,
    *,
    a_co2: float,
    k1: float,
    k2: float,
    kc: float,
    kw: float,
    k_cahco3: float,
    g1: float,
    g2: float,
    g_h: float,
    g_oh: float,
    g_ca_hco3: float,
) -> float:
    a_h = 10.0 ** (-ph)
    m_h = a_h / g_h
    m_oh = (kw / a_h) / g_oh
    a_hco3 = k1 * a_co2 / a_h
    m_hco3 = a_hco3 / g1
    a_co3 = k2 * a_hco3 / a_h
    m_co3 = a_co3 / g2
    a_ca = kc / a_co3
    m_ca = a_ca / g2
    m_cahco3 = (k_cahco3 * a_ca * a_hco3) / g_ca_hco3
    return (2.0 * m_ca + m_cahco3 + m_h) - (m_hco3 + 2.0 * m_co3 + m_oh)


def plummer_busenberg_1982_calcite_solubility(temp_k: float) -> float:
    """Compute open-system calcite solubility (mol/kgw) at 1 atm via Plummer & Busenberg (1982).

    Uses PB82 carbonate constants (log K_H, K_1, K_2, K_c), PB82 CaHCO3+ and CaCO3(aq)
    ion-pair associations, water dissociation K_w, water saturation vapour pressure, and
    extended Debye-Huckel activity coefficients.
    """
    log_kh = (
        108.3865
        + 0.01985076 * temp_k
        - 6919.53 / temp_k
        - 40.45154 * math.log10(temp_k)
        + 669365.0 / (temp_k**2)
    )
    log_k1 = (
        -356.3094
        - 0.06091964 * temp_k
        + 21834.37 / temp_k
        + 126.8339 * math.log10(temp_k)
        - 1684915.0 / (temp_k**2)
    )
    log_k2 = (
        -107.8871
        - 0.03252849 * temp_k
        + 5151.79 / temp_k
        + 38.92561 * math.log10(temp_k)
        - 563713.9 / (temp_k**2)
    )
    log_kc = plummer_busenberg_1982_log_kc(temp_k)
    # Water dissociation (Parkhurst & Appelo 2013 / phreeqc.dat fit)
    log_kw = (
        293.29227
        + 0.1360833 * temp_k
        - 10576.913 / temp_k
        - 123.73158 * math.log10(temp_k)
        - 6.996455e-5 * (temp_k**2)
    )
    # Plummer & Busenberg (1982) ion pairs: Ca+2 + HCO3- = CaHCO3+, Ca+2 + CO3-2 = CaCO3(0)
    log_k_cahco3 = 1209.120 + 0.31294 * temp_k - 34765.05 / temp_k - 478.782 * math.log10(temp_k)
    log_k_caco3 = -1228.732 - 0.29944 * temp_k + 35512.75 / temp_k + 485.818 * math.log10(temp_k)

    p_h2o_atm = CP.PropsSI("P", "T", temp_k, "Q", 0, "IF97::Water") / STD_ATM_PA
    p_co2_atm = 1.0 - p_h2o_atm

    kh = 10.0**log_kh
    k1 = 10.0**log_k1
    k2 = 10.0**log_k2
    kc = 10.0**log_kc
    kw = 10.0**log_kw
    k_cahco3 = 10.0**log_k_cahco3
    k_caco3 = 10.0**log_k_caco3

    # Temperature-dependent Debye-Huckel A and B via IF97 density & Bradley-Pitzer permittivity
    tc = temp_k_to_phreeqc_c(temp_k)
    rho_kg_m3 = CP.PropsSI("D", "T", temp_k, "P", STD_ATM_PA, "IF97::Water")
    rho_g_cm3 = rho_kg_m3 / 1000.0
    eps = 87.740 - 0.40008 * tc + 9.398e-4 * (tc**2) - 1.410e-6 * (tc**3)
    dh_a = 1.82483e6 * math.sqrt(rho_g_cm3) / ((eps * temp_k) ** 1.5)
    dh_b = 50.2916 * math.sqrt(rho_g_cm3 / (eps * temp_k))

    def gamma_ion(z: int, a0: float, ionic_str: float) -> float:
        if ionic_str <= 0.0:
            return 1.0
        sq_i = math.sqrt(ionic_str)
        return 10.0 ** (-(dh_a * (z**2) * sq_i) / (1.0 + dh_b * a0 * sq_i))

    # Solve coupled charge-balance + ionic-strength fixed point
    a_co2 = kh * p_co2_atm
    ionic_str = 0.02
    m_ca_total = 0.0
    for _ in range(40):
        g1 = gamma_ion(1, 5.4, ionic_str)
        g2 = gamma_ion(2, 5.0, ionic_str)
        g_h = gamma_ion(1, 9.0, ionic_str)
        g_oh = gamma_ion(1, 3.5, ionic_str)
        g_ca_hco3 = gamma_ion(1, 6.0, ionic_str)

        ph_sol = _bisect_root(
            lambda ph, _g1=g1, _g2=g2, _gh=g_h, _goh=g_oh, _gc=g_ca_hco3: _pb82_charge_residual(
                ph,
                a_co2=a_co2,
                k1=k1,
                k2=k2,
                kc=kc,
                kw=kw,
                k_cahco3=k_cahco3,
                g1=_g1,
                g2=_g2,
                g_h=_gh,
                g_oh=_goh,
                g_ca_hco3=_gc,
            ),
            3.0,
            10.0,
        )
        a_h = 10.0 ** (-ph_sol)
        a_hco3 = k1 * a_co2 / a_h
        a_co3 = k2 * a_hco3 / a_h
        a_ca = kc / a_co3
        m_ca = a_ca / g2
        m_cahco3 = (k_cahco3 * a_ca * a_hco3) / g_ca_hco3
        m_caco3 = k_caco3 * a_ca * a_co3
        m_h = a_h / g_h
        m_oh = (kw / a_h) / g_oh
        m_hco3 = a_hco3 / g1
        m_co3 = a_co3 / g2

        new_is = 0.5 * (4.0 * m_ca + m_cahco3 + m_h + m_hco3 + 4.0 * m_co3 + m_oh)
        m_ca_total = m_ca + m_cahco3 + m_caco3
        if abs(new_is - ionic_str) < 1e-11:
            break
        ionic_str = 0.5 * (ionic_str + new_is)

    return m_ca_total


def run_phreeqc_co2_solubility(
    candidate: DatabaseCandidate,
    temp_k: float,
    pressure_pa: float,
    m_nacl: float = 0.0,
) -> float:
    """Equilibrate pure water or NaCl brine with excess CO2(g) + H2O(g) in PHREEQC."""
    temp_c = temp_k_to_phreeqc_c(temp_k)
    pressure_atm = pressure_pa_to_phreeqc_atm(pressure_pa)
    nacl_block = f"    Na {m_nacl:.6f}\n    Cl {m_nacl:.6f}" if m_nacl > 0.0 else ""
    input_text = f"""
SOLUTION 1
    temp {temp_c:.4f}
    pressure {pressure_atm:.6f}
    pH 7.0 charge
    units mol/kgw
{nacl_block}
GAS_PHASE 1
    -fixed_pressure
    -pressure {pressure_atm:.6f}
    -volume 1.0
    -temperature {temp_c:.4f}
    CO2(g) {pressure_atm:.6f}
    H2O(g) 0.0
USE solution 1
USE gas_phase 1
REACTION_TEMPERATURE 1
    {temp_c:.4f}
REACTION_PRESSURE 1
    {pressure_atm:.6f}
SELECTED_OUTPUT 1
    -reset false
    -totals C(4)
END
"""
    res = run_phreeqc(input_text, candidate.database_path, overlay=candidate.overlay_path)
    return float(res.table["C(4)(mol/kgw)"].iloc[-1])


def run_phreeqc_calcite_1atm(candidate: DatabaseCandidate, temp_k: float) -> float:
    """Equilibrate pure water with Calcite and 1 atm CO2(g)+H2O(g) in PHREEQC."""
    temp_c = temp_k_to_phreeqc_c(temp_k)
    pressure_atm = pressure_pa_to_phreeqc_atm(STD_ATM_PA)
    input_text = f"""
SOLUTION 1
    temp {temp_c:.4f}
    pressure {pressure_atm:.6f}
    pH 7.0 charge
GAS_PHASE 1
    -fixed_pressure
    -pressure {pressure_atm:.6f}
    -volume 10.0
    -temperature {temp_c:.4f}
    CO2(g) {pressure_atm:.6f}
    H2O(g) 0.0
EQUILIBRIUM_PHASES 1
    Calcite 0.0 10.0
USE solution 1
USE gas_phase 1
USE equilibrium_phases 1
REACTION_TEMPERATURE 1
    {temp_c:.4f}
REACTION_PRESSURE 1
    {pressure_atm:.6f}
SELECTED_OUTPUT 1
    -reset false
    -totals Ca C(4)
    -pH true
END
"""
    res = run_phreeqc(input_text, candidate.database_path, overlay=candidate.overlay_path)
    return float(res.table["Ca(mol/kgw)"].iloc[-1])


def run_duan_sun_benchmark(
    candidates: tuple[DatabaseCandidate, ...] = DEFAULT_CANDIDATES,
) -> pd.DataFrame:
    """Evaluate all database candidates across the 24-point Duan & Sun (2003) grid."""
    rows: list[dict[str, object]] = []
    for temp_k in DUAN_SUN_TEMPS_K:
        for pressure_pa in DUAN_SUN_PRESSURES_PA:
            for m_nacl in DUAN_SUN_NACL_MOLAL:
                ref_mol = duan_sun_2003_co2_solubility(temp_k, pressure_pa, m_nacl)
                row: dict[str, object] = {
                    "temp_K": temp_k,
                    "temp_C": temp_k_to_phreeqc_c(temp_k),
                    "pressure_MPa": pressure_pa / 1.0e6,
                    "m_NaCl": m_nacl,
                    "ref_mol_kgw": ref_mol,
                }
                for cand in candidates:
                    val = run_phreeqc_co2_solubility(cand, temp_k, pressure_pa, m_nacl)
                    err_pct = (val - ref_mol) / ref_mol * 100.0
                    row[f"{cand.label}__mol"] = val
                    row[f"{cand.label}__pct"] = err_pct
                rows.append(row)
    return pd.DataFrame(rows)


def run_plummer_busenberg_benchmark(
    candidates: tuple[DatabaseCandidate, ...] = DEFAULT_CANDIDATES,
) -> pd.DataFrame:
    """Evaluate all database candidates across the 6-point Plummer & Busenberg (1982) grid."""
    rows: list[dict[str, object]] = []
    for temp_k in PLUMMER_BUSENBERG_TEMPS_K:
        ref_log_kc = plummer_busenberg_1982_log_kc(temp_k)
        ref_ca = plummer_busenberg_1982_calcite_solubility(temp_k)
        row: dict[str, object] = {
            "temp_K": temp_k,
            "temp_C": temp_k_to_phreeqc_c(temp_k),
            "ref_log_Kc": ref_log_kc,
            "ref_Ca_mol_kgw": ref_ca,
        }
        for cand in candidates:
            val = run_phreeqc_calcite_1atm(cand, temp_k)
            err_pct = (val - ref_ca) / ref_ca * 100.0
            row[f"{cand.label}__mol"] = val
            row[f"{cand.label}__pct"] = err_pct
        rows.append(row)
    return pd.DataFrame(rows)


def audit_databases(
    candidates: tuple[DatabaseCandidate, ...] = DEFAULT_CANDIDATES,
) -> pd.DataFrame:
    """Audit Peng-Robinson, -Vm, mineral, and trace-element support for each candidate."""
    key_phases = (
        ("Calcite", ("Calcite",)),
        ("Magnesite", ("Magnesite", "Magnesite(Natur)", "Magnesite(Synth)")),
        ("Quartz", ("Quartz", "Quartz(alpha)")),
        ("Chalcedony", ("Chalcedony",)),
        ("Kaolinite", ("Kaolinite",)),
        ("Wollastonite", ("Wollastonite",)),
        ("Larnite", ("Larnite", "Larnite(alpha)")),
        ("Xonotlite/Tobermorite", ("Xonotlite", "Tobermorite")),
        ("Forsterite", ("Forsterite",)),
        ("Portlandite", ("Portlandite",)),
    )
    trace_elements = ("Cr", "V", "Ni", "As", "Se")

    rows: list[dict[str, object]] = []
    for cand in candidates:
        txt = cand.database_path.read_text(encoding="latin-1", errors="replace")
        if cand.overlay_path is not None:
            txt = txt + "\n" + cand.overlay_path.read_text(encoding="utf-8", errors="replace")

        has_pr = "-T_c" in txt and "-P_c" in txt and "-Omega" in txt
        vm_count = len(re.findall(r"(?im)^\s*-vm\b", txt))
        has_dha_dhb = "-use_phreeqc_dha_dhb" in txt or "LLNL_AQUEOUS_MODEL_PARAMETERS" not in txt

        sms_match = re.search(r"(?ms)^SOLUTION_MASTER_SPECIES.*?(?=^[A-Z_]+\s*$)", txt)
        elements = set()
        if sms_match:
            for ln in sms_match.group(0).splitlines()[1:]:
                s = ln.strip()
                if s and not s.startswith("#"):
                    elements.add(s.split()[0])

        row: dict[str, object] = {
            "candidate": cand.label,
            "db_sha256": sha256_file(cand.database_path)[:12],
            "overlay_sha256": sha256_file(cand.overlay_path)[:12] if cand.overlay_path else "—",
            "peng_robinson": has_pr,
            "vm_entries": vm_count,
            "vm_pressure_active": has_dha_dhb and vm_count > 0,
            "trace_elements": ", ".join(e for e in trace_elements if e in elements) or "none",
        }
        for label, aliases in key_phases:
            present = any(
                re.search(rf"(?m)^\s*{re.escape(alias)}\b", txt) is not None for alias in aliases
            )
            row[label] = present
        rows.append(row)
    return pd.DataFrame(rows)
