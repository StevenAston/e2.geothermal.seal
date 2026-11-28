# ADR 0002 — Thermodynamic Database Selection and High-Pressure Envelope

- **Status:** Proposed (Checkpoint 1 review)
- **Date:** 2026-11-28
- **Task:** T0.4
- **Owner:** Steven Aston

## Context

`SPEC.md` §6.1–§6.4 requires a single PHREEQC thermodynamic database (optionally paired with a versioned, checksummed overlay in `data/thermo/`) that simultaneously provides:

1. Validated $\mathrm{CO_2}$ solubility in pure water and $1\text{ mol/kgw}$ $\mathrm{NaCl}$ across $100\text{–}250\text{ °C}$ ($373.15\text{–}523.15\text{ K}$) and $10\text{–}35\text{ MPa}$ against Duan & Sun (2003), plus calcite solubility across $5\text{–}90\text{ °C}$ at $1\text{ atm}$ against Plummer & Busenberg (1982).
2. Mineralogy for all eight reagents and host phases (`Calcite`, `Magnesite`, `Quartz`, `Chalcedony`, `Kaolinite`, smectites, `Wollastonite`, `Larnite`, `Tobermorite`/`Xonotlite`, `Forsterite`, `Portlandite`, feldspars, micas, Fe-oxides).
3. Aqueous speciation for all five tracked trace elements (`Cr`, `V`, `Ni`, `As`, `Se`).

Full point-by-point verification tables and audit metrics are recorded in `docs/validation/t04.md`.

## Candidates evaluated

| Candidate | Peng–Robinson & `-Vm` | Mineral & trace-metal coverage | Duan & Sun (2003) error (mean / max `|%|`) | Plummer & Busenberg (1982) max `|%|` | Verdict |
| --- | --- | --- | --- | --- | --- |
| **`phreeqc.dat`** | Native (`132` `-Vm`) | Missing `Magnesite`, `Larnite`, `Wollastonite`, C-S-H, `Forsterite`, `Portlandite`, and all 5 trace metals | `17.75%` / `47.28%` | `11.02%` | Rejected: incomplete mineralogy and trace metals; large underprediction at 250 °C |
| **`llnl.dat`** (stock) | None (`0` `-Vm`) | Good mineral & trace-metal coverage (lacks `Mullite`) | `54.30%` / `174.99%` | `8.40%` | Rejected: ideal-gas CO₂ fallback causes +87% to +175% overprediction at 20–35 MPa |
| **`PHREEQC_ThermoddemV1.10_15Dec2020.dat`** (stock) | None (`0` `-Vm`) | Best waste/cement/clay/trace-metal coverage (includes C-S-H, Mg-carbonates, `Mullite`, smectites, `Cr/V/Ni/As/Se`) | `51.61%` / `175.25%` | `7.02%` | Rejected unmodified: ideal-gas CO₂ fallback causes +88% to +175% overprediction at 20–35 MPa |
| **`PHREEQC_ThermoddemV1.10_15Dec2020.dat` + `thermoddem_hp_co2_overlay.dat`** | Active (`-use_phreeqc_dha_dhb True`, Peng–Robinson + `16` `-Vm` + `(CO2)2`) | Complete Stage 0–1 mineralogy and all 5 trace elements | **`11.97%` / `26.59%`** | **`7.33%`** (`-1.03%` at 25 °C) | **Selected** |

## Decision

1. **Adopt `PHREEQC_ThermoddemV1.10_15Dec2020.dat` paired with `thermoddem_hp_co2_overlay.dat`** (SHA-256 hashes tracked in `data/thermo/README.md` and recorded in every run manifest).
2. **Engine handling:** `e2seal.engine` strips any trailing `END` line from the base database before concatenating the overlay in `LoadDatabaseString`, preserving unmodified SHA-256 digests of both files on disk.
3. **Trusted operating envelope (`SPEC.md` §11 Q1):**
   - **Temperature & pressure (`0.1–35 MPa`):**
     - **$5\text{–}150\text{ °C}$, up to $35\text{ MPa}$:** High accuracy ($\le 10.4\%$ vs Duan & Sun 2003 across $10\text{–}35\text{ MPa}$ and $0\text{–}1\text{ mol/kgw}$ $\mathrm{NaCl}$; $\le 7.3\%$ vs Plummer & Busenberg 1982 at $1\text{ atm}$).
     - **$150\text{–}222\text{ °C}$ (Cape reference Zone A–B range), up to $35\text{ MPa}$:** Moderate conservative bias ($-12.8\%$ to $-16.7\%$ at $200\text{ °C}$).
     - **$250\text{ °C}$ (upper Stage 0 sweep edge), up to $35\text{ MPa}$:** Conservative underprediction ($-17.0\%$ at $10\text{ MPa}$ to $-26.6\%$ at $35\text{ MPa}$), arising from Peng–Robinson $\mathrm{H_2O}$–$\mathrm{CO_2}$ vapour-fraction partitioning and B-dot activity extrapolation. Because it *underpredicts* dissolved $\mathrm{CO_2}$ availability rather than overpredicting it (+175% in stock databases), it will not produce false-positive carbonation passes.
   - **Ionic strength:** Restrict interpretation to $I \le 1\text{ mol/kgw}$ (`SPEC.md` §6.1); runs exceeding $1\text{ mol/kgw}$ must be flagged.

## Consequences

- **Positive:** Resolves SPEC §11 Q1 completely before Stage 0 reagent/kinetic runs begin: every run has both full waste/C-S-H/trace-metal coverage and Peng–Robinson + `-Vm` high-pressure gas/aqueous thermodynamics.
- **Positive:** Accuracy across the full $100\text{–}250\text{ °C}$, $10\text{–}35\text{ MPa}$ matrix beats stock `phreeqc.dat` (`11.97%` vs `17.75%` mean `|error|`).
- **Trade-off:** Any supplementary waste/surrogate phase molar volumes added later (e.g. during `T0.5` for `larnite` or `wollastonite` volume-change metrics) must preserve Thermoddem's `HCO3-` master species stoichiometry and document provenance in `data/thermo/`.
- **Revisit if:** Stage 0 sensitively depends on $\mathrm{CO_2}$ solubility within $20\%$ at $238\text{–}250\text{ °C}$ or $I > 1\text{ mol/kgw}$, in which case a Pitzer cross-check or fitted high-$T$ `(CO2)2` / `CO2(g)` sensitivity may be added via a versioned overlay bump.
