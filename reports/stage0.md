# Stage 0 Batch Geochemistry and Gate 0 Evaluation

This report evaluates Stage 0 batch geochemical experiments (`E0.1`–`E0.5`) defined in [SPEC.md §7](../SPEC.md#7-stage-0--batch-geochemistry) using `PHREEQC_ThermoddemV1.10_15Dec2020.dat` paired with `thermoddem_hp_co2_overlay.dat` ([ADR 0002](../docs/adr/0002-thermodynamic-database.md)). All internal calculations preserve SI units (`K`, `Pa`, `kg`, `mol`, `m`, `s`). Every metric is recomputed from each run's manifest and `selected_output` table.

## 1. Sweep Coverage Summary

| Sweep ID | Experiment | Total cases | Succeeded | Failed | Cached | Executed | Commit |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `e01_equilibrium_grid` | `E0.1` | 504 | 504 | 0 | 0 | 504 | `b02bad3` |
| `e02_kinetic_grid` | `E0.2` | 336 | 335 | 1 | 0 | 336 | `b02bad3` |
| `e03_thermal_step_grid` | `E0.3` | 63 | 63 | 0 | 0 | 63 | `b02bad3` |
| `e04_cooling_step_grid` | `E0.4` | 9 | 9 | 0 | 0 | 9 | `b02bad3` |

Run provenance in [stage0-run-index.csv](stage0-run-index.csv): cached-covered: 337; fresh: 911; not evaluated: 1. *fresh* runs ran from the clean commit above; *cached-covered* runs are cached validation runs covered by the T0.10e reproduction check ([t010e-repro.md](../docs/validation/t010e-repro.md)).

## 2. Gate 0 Evaluation (`SPEC.md` §7.4 — Proposed Thresholds)

Each `E0.2` case pairs a kinetic and an equilibrium secondary-precipitation run with the same reagent, temperature, particle size and redox. Its gain is the smaller of the two arms' net solid-volume gains within two years (6.312e+07 s), and a waste passes if any case at 150–222 °C and 25 MPa reaches 10%. Equilibrium is a paired comparison, not a bound on volume: either arm can be the smaller. The value at exactly 2 years is shown beside it. Cases whose runs carry clamp notes are not evaluable; cases with a missing arm are not evaluated. `E0.3` is reported in §5, not gated. The G0 decision is Steve's.

### 2.1 Uncalibrated rates (primary rate multiplier 1, main grid)

**Verdict: PASS.** `bof_slag`, `fly_ash_c` reach the threshold in at least one evaluated case.

| Waste reagent | Cases in window | Evaluated | Not evaluable | Not evaluated | Passing (within 2 yr) | Passing (at 2 yr) | Best min gain | Its kinetic | Its equilibrium | Its min at 2 yr | Gate 0 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `bof_slag` (BOF slag) | 18 | 18 | 0 | 0 | 18 | 18 | +73.50% | +73.50% | +73.50% | +73.50% | **PASS** |
| `fly_ash_c` (Class C ash) | 18 | 18 | 0 | 0 | 18 | 18 | +27.95% | +27.95% | +27.95% | +24.04% | **PASS** |
| `fly_ash_f` (Class F ash) | 18 | 18 | 0 | 0 | 0 | 0 | +3.16% | +7.50% | +3.16% | +3.16% | FAIL |
| `bayer_red_mud` (Red mud) | 18 | 18 | 0 | 0 | 0 | 0 | -0.06% | -0.06% | -0.05% | -10.90% | FAIL |

Best case per waste, with both arms' run keys:

| Waste reagent | Conditions | Kinetic run | Equilibrium run |
| --- | --- | --- | --- |
| `bof_slag` | 221.5 °C (494.65 K), anoxic, 10 µm | `e02_kinetic_grid_0132_bof_slag` (`5e6bbb0f618c`) | `e02_kinetic_grid_0133_bof_slag` (`c51c0a290a38`) |
| `fly_ash_c` | 150.0 °C (423.15 K), anoxic, 50 µm | `e02_kinetic_grid_0256_fly_ash_c` (`a467c165d476`) | `e02_kinetic_grid_0257_fly_ash_c` (`9937eb11993e`) |
| `fly_ash_f` | 221.5 °C (494.65 K), oxic, 10 µm | `e02_kinetic_grid_0230_fly_ash_f` (`37955bb609bb`) | `e02_kinetic_grid_0231_fly_ash_f` (`7b87d25a0aeb`) |
| `bayer_red_mud` | 204.0 °C (477.15 K), anoxic, 200 µm | `e02_kinetic_grid_0176_bayer_red_mud` (`a726f47f2954`) | `e02_kinetic_grid_0177_bayer_red_mud` (`8f3e2d057342`) |

> *Note:* Controls (`basalt`, `olivine`) and the additive benchmark (`lime`) are excluded from the waste-only Gate 0 decision (`SPEC.md` §7.4) and evaluated separately in §7.

### 2.2 Calibrated rates (T0.10g and T0.10h sweeps)

The same rule at the calibrated primary-rate multipliers: 0.027 (olivine, 14 days; the adopted calibration) and 0.0111 (seeded basalt refit, 60 days; a sensitivity). All cases are 50 µm and anoxic. The kinetic arm carries the registry growth seed where such a run exists; otherwise the unseeded run is used and the seed column says so.

| Waste reagent | °C | Multiplier | Kinetic seed (`mol/kgw`) | Kinetic | Equilibrium | Min within 2 yr | Min at 2 yr | Result | Kinetic run | Equilibrium run |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| `bof_slag` | 150 | 0.027 | none | +61.57% | +56.16% | +56.16% | +56.16% | **pass** | `e02_rate_calibration_0000_bof_slag` | `e02_rate_calibration_0003_bof_slag` |
| `bof_slag` | 204 | 0.027 | 1e-06 | +61.56% | +56.26% | +56.26% | +56.26% | **pass** | `e02_seed_bof_slag_0005_bof_slag` | `e02_rate_calibration_0009_bof_slag` |
| `fly_ash_c` | 150 | 0.027 | 1e-06 | +10.84% | +10.84% | +10.84% | +10.84% | **pass** | `e02_seed_fly_ash_c_0005_fly_ash_c` | `e02_rate_calibration_0015_fly_ash_c` |
| `fly_ash_c` | 204 | 0.027 | 1e-06 | +11.58% | +11.58% | +11.58% | +11.58% | **pass** | `e02_seed_fly_ash_c_0011_fly_ash_c` | `e02_rate_calibration_0021_fly_ash_c` |
| `fly_ash_c` | 150 | 0.0111 | 1e-06 | +9.34% | +9.34% | +9.34% | +9.34% | fail | `e02_rate_basalt_fit_fly_ash_c_0000_fly_ash_c` | `e02_rate_basalt_fit_fly_ash_c_eq_0000_fly_ash_c` |
| `fly_ash_c` | 204 | 0.0111 | 1e-06 | +9.70% | +9.70% | +9.70% | +9.70% | fail | `e02_rate_basalt_fit_fly_ash_c_0001_fly_ash_c` | `e02_rate_basalt_fit_fly_ash_c_eq_0001_fly_ash_c` |

## 3. Validation Findings Since the First Stage 0 Report (T0.10a–T0.10h)

Numbers in this section are quoted from the linked validation reports, whose runs are mostly at older run keys. §2 recomputes the gate-relevant ones from current runs.

- **T0.10a, CVODE clamp** ([t010a.md](../docs/validation/t010a.md)). The olivine uptake collapse in the first report (`e02_kinetic_grid_0072`, 0.588 t/t at 100 days to 0.0584 t/t at 1 year) was numerical: PHREEQC's CVODE clamp emptied 12.04 mol of growing magnesite while it was still supersaturated (SI +8.44). 54 of 161 cached kinetic runs were flagged. The fix integrates new kinetic phases by backward Euler with 10 output sub-intervals per decade, and rejects any run whose clamp loses at least 10⁻³ of the initial solid volume; smaller clamp notes are logged in the manifest. This report marks every `E0.2` case with a clamp note not evaluable.
- **T0.10b, sensitivity and plausibility** ([t010b.md](../docs/validation/t010b.md)). Thirty-two nucleation perturbations moved 2-year uptake by at most 0.00233 t/t. At 204 °C every volume gain stayed within 0.011 percentage points, but at 150 °C a 100-fold prefactor moved it by up to 9.59 points (olivine; BOF slag 4.51) as silica phases swapped. Uncalibrated rates overpredict laboratory uptake: basalt 0.278 t/t at 60 days against 7.5–7.6 wt% measured (more than three times higher), olivine 0.573 t/t at 14 days against 0.256–0.264 t/t (about 2.2 times). The multiplier-1 grid in §2.1 is therefore an uncalibrated prediction biased towards early uptake. These runs predate the growth seed and are quoted, not recomputed.
- **T0.10c, trace-metal sinks** ([t010c.md](../docs/validation/t010c.md)). Sorption on newly formed hematite, at hydrous-ferric-oxide site density (an upper bound on capacity), cut BOF slag's median peak As to 0.096–0.114 of the no-sink value and V to 0.48–0.57, and left its oxic Cr(VI) at 0.875 and Se unchanged. Red mud's V and Ni fell about 30- to 50-fold, on hematite that is recrystallised primary goethite; the fly ashes formed almost no hematite. Sorption moved 2-year volume gain by at most 0.89 points. Without a sink, oxic BOF slag reached 1.41–6.03 mmol/kgw Cr(VI) (73–314 mg/kgw) in 11 of 12 cases, while anoxic placement kept it below 2 × 10⁻¹⁶ mol/kgw, so BOF slag needs oxygen-free placement. Sorbed As, Ni and Se are upper bounds; sorbed Cr and V are not. The main-grid trace values in §6 include no sinks.
- **T0.10d, former timeouts** ([t010d.md](../docs/validation/t010d.md)). The seven `E0.2` cases that exceeded the first 2,700 s limit all completed with the corrected solver and needed no case-specific solver settings.
- **T0.10g, Cr and V phases and rate calibration** ([t010g.md](../docs/validation/t010g.md)). In the three BOF slag cases run (150 °C; 10, 50 and 200 µm), allowing eskolaite holds dissolved Cr near 6 × 10⁻⁶ mg/kgw against no-phase peaks of 272–1,084 mg/kgw, and V₂O₄ caps V at 0.05 mg/kgw by 2 years after an early oxidised transient of 440–487 mg/kgw. With these equilibrium phases the dissolved values are lower bounds; without them they are upper bounds. The 204 °C pair was not evaluated and the full trace-phase sweep was not launched. Fitting the primary dissolution rates to olivine uptake at 14 days gives a rate multiplier of 0.027, adopted as the calibration.
- **T0.10h, growth seed and basalt refit** ([t010h.md](../docs/validation/t010h.md)). A growth-area floor of 10⁻⁶ mol/kgw on new calcite and magnesite (`kin.carbonate_growth_seed`, an assumption) stops the clamp holding them at zero. Across 10⁻¹⁰ to 10⁻⁶ mol/kgw it moved 2-year gain by at most 0.027 percentage points and uptake by at most 0.00054 t/t, so it is a numerical device. Every kinetic main-grid case (§2.1) carries it; §2.2 marks the calibrated arms that do not. Refitted with the seed, basalt gives a multiplier of 0.0111, 2.5 times below olivine's 0.0273. The rocks disagree, so the calibration stays 0.027; §2.2 shows 0.0111 as a sensitivity.

## 4. CO₂ Uptake, Solid-Volume Gain, and Reaction Rates (Q0.1, Q0.2, Q0.6)

Figure 1 compares thermodynamic carbonation capacity across the `E0.1` equilibrium sweep with two-year solid-volume changes across the paired `E0.2` kinetic and equilibrium runs. Figure 2 resolves full kinetic trajectories from 1 s to 10 yr.

| Reagent | `E0.1` max CO₂ uptake (`t/t`) at 25 MPa, 1:1 | `E0.1` max net ΔV/V₀ | `E0.2` best min(kinetic, equilibrium) 2-yr gain, any temperature | `E0.2` cases not evaluable or not evaluated | High-I runs (>1 mol/kgw) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `bof_slag` | 0.5288 | +74.21% | +73.50% | 0 | 0 |
| `fly_ash_c` | 0.1747 | +36.13% | +28.46% | 0 | 0 |
| `fly_ash_f` | 0.0000 | +11.73% | +3.16% | 0 | 0 |
| `bayer_red_mud` | 0.0017 | -33.16% | -0.06% | 0 | 24 |
| `lime` | 0.5939 | +11.60% | +11.59% | 1 | 0 |
| `basalt` | 0.3155 | +46.46% | +49.02% | 1 | 0 |
| `olivine` | 0.5904 | +79.21% | +79.04% | 0 | 0 |
| `host_granitoid` | 0.0426 | -3.03% | — | 0 | 0 |

![E0.1 equilibrium uptake and E0.2 two-year volume change](figures/stage0-carbonation.png)

Figure 1. Top: `E0.1` equilibrium CO₂ mineralisation at 25 MPa and 1 kg reagent per kg water. Bottom: `E0.2` peak net solid-volume change within two years for kinetic and equilibrium secondary precipitation at 150–221.5 °C (all runs, including any not evaluable). [SVG](figures/stage0-carbonation.svg) · [E0.1 CSV](stage0-E0.1.csv) · [E0.2 CSV](stage0-E0.2.csv)

![E0.2 kinetic solid-volume evolution over time](figures/stage0-kinetics-timeseries.png)

Figure 2. `E0.2` kinetic time series showing net solid-volume change from 1 s to 10 yr (3.156×10⁸ s) with the proposed 2-year (+10%) Gate 0 evaluation mark. [SVG](figures/stage0-kinetics-timeseries.svg)

## 5. Thermal Focusing and Cooling Precipitation (Q0.3, Q0.4)

`E0.3` heats separated fluid from $T_A$ to $T_B$. Its carbonate deposit is reported, not gated (`SPEC.md` §7.4): per kilogram of water, and as the kilograms of water needed to fill one litre of pore.

| Reagent | Runs | Runs with carbonate | Max carbonate (`m³/kgw`) | kg water per litre of pore | Case |
| --- | ---: | ---: | ---: | ---: | --- |
| `bof_slag` | 9 | 9 | 9.092e-08 | 10,999 | `e03_thermal_step_grid_0026_bof_slag` |
| `fly_ash_c` | 9 | 9 | 4.920e-07 | 2,032 | `e03_thermal_step_grid_0047_fly_ash_c` |
| `fly_ash_f` | 9 | 0 | 0.000e+00 | no deposit | — |
| `bayer_red_mud` | 9 | 0 | 0.000e+00 | no deposit | — |
| `lime` | 9 | 9 | 5.517e-07 | 1,812 | `e03_thermal_step_grid_0056_lime` |
| `basalt` | 9 | 9 | 1.228e-07 | 8,145 | `e03_thermal_step_grid_0002_basalt` |
| `olivine` | 9 | 9 | 3.206e-07 | 3,119 | `e03_thermal_step_grid_0011_olivine` |

- **Cooling silica precipitation (`E0.4`):** 9 of 9 host-rock cooling steps precipitated silica, `7.092e-08 m³/kgw` to `1.304e-07 m³/kgw` (7,670 to 14,100 kg water per litre of pore).

![E0.3 carbonate on heating and E0.4 silica on cooling](figures/stage0-thermal-steps.png)

Figure 3. Separated-fluid precipitation volumes per kilogram of solvent water in `E0.3` (heating $T_A \to T_B$) and `E0.4` (cooling $T_B \to T_A$). [SVG](figures/stage0-thermal-steps.svg) · [E0.3 CSV](stage0-E0.3.csv) · [E0.4 CSV](stage0-E0.4.csv)

## 6. Trace-Metal Mobilisation (Q0.5 / E0.5)

| Waste reagent | Redox | Max Cr (`mol/kgw`) | Max V (`mol/kgw`) | Max Ni (`mol/kgw`) | Max As (`mol/kgw`) | Max Se (`mol/kgw`) | Max Cr(VI) (`mol/kgw`) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bof_slag` | `anoxic` | 2.389e-02 | 1.258e-02 | 6.400e-04 | 8.516e-05 | 3.232e-05 | 1.823e-16 |
| `bof_slag` | `oxic` | 2.399e-02 | 1.253e-02 | 6.426e-04 | 8.492e-05 | 3.223e-05 | 6.031e-03 |
| `fly_ash_c` | `anoxic` | 3.180e-07 | 4.121e-03 | 2.196e-07 | 5.605e-04 | 8.862e-05 | 5.612e-13 |
| `fly_ash_c` | `oxic` | 3.486e-09 | 4.100e-03 | 2.407e-09 | 5.575e-04 | 8.816e-05 | 3.486e-09 |
| `fly_ash_f` | `anoxic` | 1.551e-06 | 9.419e-03 | 8.360e-07 | 2.971e-03 | 2.123e-04 | 5.670e-10 |
| `fly_ash_f` | `oxic` | 2.721e-08 | 9.419e-03 | 1.467e-08 | 2.950e-03 | 2.108e-04 | 2.721e-08 |
| `bayer_red_mud` | `anoxic` | 4.168e-12 | 2.367e-02 | 5.644e-03 | 1.854e-03 | 7.994e-05 | 5.262e-21 |
| `bayer_red_mud` | `oxic` | 2.146e-14 | 2.356e-02 | 5.618e-03 | 1.848e-03 | 7.971e-05 | 2.146e-14 |

![E0.5 peak aqueous trace-metal concentrations](figures/stage0-trace-metals.png)

Figure 4. Peak dissolved trace-metal molalities across completed `E0.2` kinetic waste runs contrasting anoxic host-buffered brine with oxic surface conditioning water. Trace elements dissolve congruently with their assigned host mineral; these main-grid runs include no sorption sinks or trace solubility phases, so they are the no-sink, no-phase estimate. T0.10c (sinks) and T0.10g (Cr and V phases, BOF slag at 150 °C only) give lower values for some metals (§3). [SVG](figures/stage0-trace-metals.svg)

## 7. Control Sanity Checks and Limitations

- **`basalt` (`control`):** `E0.1` peak uptake 0.317 t CO₂/t; 23 completed `E0.2` kinetic runs (peak 10-yr uptake 0.315 t/t, best min(kinetic, equilibrium) 2-yr gain +49.02%; cases not evaluable or not evaluated: 1); `E0.3` positive carbonate in 9 cases.
- **`olivine` (`control`):** `E0.1` peak uptake 0.591 t CO₂/t; 24 completed `E0.2` kinetic runs (peak 10-yr uptake 0.590 t/t, best min(kinetic, equilibrium) 2-yr gain +79.04%; cases not evaluable or not evaluated: 0); `E0.3` positive carbonate in 9 cases.
- **`lime` (`additive`):** `E0.1` peak uptake 0.594 t CO₂/t; 24 completed `E0.2` kinetic runs (peak 10-yr uptake 0.594 t/t, best min(kinetic, equilibrium) 2-yr gain +11.59%; cases not evaluable or not evaluated: 1); `E0.3` positive carbonate in 9 cases.

- **Literature control benchmarks:** Experimental basalt carbonation (Rosenbauer et al., 2012) measured ~0.08 t CO₂/t tholeiite to ~0.26 t/t picrite at 100 °C and 30 MPa. Experimental olivine carbonation (Garcia et al., 2010) measured ~0.26 t CO₂/t in two weeks at 150 °C and 15 MPa, forming magnesite and silica. At multiplier 1 the model is higher than both (T0.10b, §3). The T0.10g calibration (multiplier 0.027) fits the olivine uptake at 14 days; basalt needs a multiplier 2.5 times lower (T0.10h).
- **Model caveats:** Quantitative solubility accuracy narrows above 200 °C (−13% to −27% vs Duan & Sun 2003; [t04.md](../docs/validation/t04.md)) and where B-dot ionic strength exceeds 1 mol/kgw (`SPEC.md` §6.1). Glassy waste phases use crystalline surrogates ([reagents.md](../docs/reagents.md)). Nucleation prefactors and the growth seed are uncalibrated assumptions ([kinetics.md](../docs/kinetics.md), `SPEC.md` §11 item 7), and the main grid uses uncalibrated primary rates (§2.2 for calibrated ones).
- **Not evaluated:** `basalt` at 204.0 °C (477.15 K), 200 µm, anoxic (`e02_kinetic_grid_0033_basalt`): one arm has no completed run.
- **Not evaluable:** `lime` at 221.5 °C (494.65 K), 50 µm, anoxic (`e02_kinetic_grid_0328_lime`): 1 clamp note(s).
- **Failed run:** `e02_kinetic_grid_0032_basalt` (`3670baa05ebb`), PhreeqcTimeoutError: PHREEQC job 370 exceeded timeout of 7200.0 s

## 8. Traceability and Run Index

- Run keys, provenance class, clamp notes, manifest paths, PHREEQC versions, database SHA-256 hashes and diagnostics for every main-grid run and every cached validation run the report relies on are in [stage0-run-index.csv](stage0-run-index.csv).
- Exact figure-to-manifest `run_key` mappings are recorded in [stage0_figure_manifests.json](stage0_figure_manifests.json).

## 9. Provenance Tables

### Parameter Registry

| Parameter ID | Value (SI) | Unit | Kind | Source | Notes |
| --- | ---: | --- | --- | --- | --- |
| `fluid.batch_gas_volume_per_kg_water` | 0.02 | m^3/kg | assumption | — | SPEC §11 item 8: fixed-pressure Stage 0 headspace volume per kg solvent water (20 L/kgw), keeping excess CO2 available at 90-250 °C and 15-35 MPa. |
| `fluid.host_equilibration_solid_water_ratio` | 1 | kg/kg | assumption | — | SPEC §11 item 8: solid-to-water mass ratio used to pre-equilibrate the host-rock-buffered baseline formation brine. |
| `fluid.nacl_molality` | 0.1 | mol/kg | assumption | — | SPEC §11 item 8: baseline 0.1 mol/kg NaCl brine concentration used until site formation-water assays are supplied. |
| `fluid.oxic_dissolved_o2_molality` | 0.000258 | mol/kg | assumption | — | SPEC §11 item 8: baseline air-saturated surface conditioning water dissolved O2 (~8.26 mg/L at 25 °C in 0.1 mol/kg NaCl) for oxic sensitivity runs. |
| `kin.affinity_p` | 1 | 1 | assumption | — | First-order saturation ratio for dissolution where phase-specific data are absent at the study conditions. |
| `kin.affinity_q` | 1 | 1 | assumption | — | Linear outer affinity exponent for dissolution across the study grid. |
| `kin.akermanite.acid.ea` | 96100 | J/mol | assumption | Palandri & Kharaka (2004), Table 26, Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy (acid) | Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy. |
| `kin.akermanite.acid.k25` | 4.36516e-07 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 26, Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy (acid) | Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy. Analogue log10 k = -6.36. |
| `kin.akermanite.acid.order` | 0.71 | 1 | assumption | Palandri & Kharaka (2004), Table 26, Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy (acid) | Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy. |
| `kin.akermanite.neutral.ea` | 40600 | J/mol | assumption | Palandri & Kharaka (2004), Table 26, Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy (neutral) | Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy. |
| `kin.akermanite.neutral.k25` | 7.76247e-12 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 26, Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy (neutral) | Diopside is a Ca-Mg silicate rate analogue for the slag glass proxy. Analogue log10 k = -11.11. |
| `kin.albite.acid.ea` | 65000 | J/mol | derived | Palandri & Kharaka (2004), Table 13, albite (acid) | — |
| `kin.albite.acid.k25` | 6.91831e-11 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 13, albite (acid) | 10^(-10.16) from the tabulated log10 k. |
| `kin.albite.acid.order` | 0.457 | 1 | sourced | Palandri & Kharaka (2004), Table 13, albite (acid) | — |
| `kin.albite.base.ea` | 71000 | J/mol | derived | Palandri & Kharaka (2004), Table 13, albite (base) | — |
| `kin.albite.base.k25` | 2.51189e-16 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 13, albite (base) | 10^(-15.60) from the tabulated log10 k. |
| `kin.albite.base.order` | -0.572 | 1 | sourced | Palandri & Kharaka (2004), Table 13, albite (base) | — |
| `kin.albite.neutral.ea` | 69800 | J/mol | derived | Palandri & Kharaka (2004), Table 13, albite (neutral) | — |
| `kin.albite.neutral.k25` | 2.75423e-13 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 13, albite (neutral) | 10^(-12.56) from the tabulated log10 k. |
| `kin.amorphous_silica.neutral.ea` | 74500 | J/mol | derived | Palandri & Kharaka (2004), Table 6, amorphous silica, Icenhower and Dove row d | — |
| `kin.amorphous_silica.neutral.k25` | 5.88844e-13 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 6, amorphous silica, Icenhower and Dove row d | 10^(-12.23) from the tabulated log10 k. |
| `kin.anorthite.acid.ea` | 16600 | J/mol | derived | Palandri & Kharaka (2004), Table 13, anorthite (acid) | — |
| `kin.anorthite.acid.k25` | 0.000316228 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 13, anorthite (acid) | 10^(-3.50) from the tabulated log10 k. |
| `kin.anorthite.acid.order` | 1.411 | 1 | sourced | Palandri & Kharaka (2004), Table 13, anorthite (acid) | — |
| `kin.anorthite.neutral.ea` | 17800 | J/mol | derived | Palandri & Kharaka (2004), Table 13, anorthite (neutral) | — |
| `kin.anorthite.neutral.k25` | 7.58578e-10 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 13, anorthite (neutral) | 10^(-9.12) from the tabulated log10 k. |
| `kin.basalt_glass.k4` | 0.0001 | 1 | assumption | Gislason & Oelkers (2003), Equations 6 and 12, p. 3820 and discussion p. 3827 | A finite low-Al dissolution plateau. K4 is poorly constrained, particularly as a function of temperature. |
| `kin.basalt_glass.neutral.ea` | 25500 | J/mol | derived | Gislason & Oelkers (2003), Equation 13, fitted activation energy | — |
| `kin.basalt_glass.neutral.k25` | 4.28118e-07 | mol/(m^2 s) | derived | Gislason & Oelkers (2003), Equations 12–13, p. 3827 | AA = 10^-5.6 mol Si/(cm² s). Convert to m², evaluate at 298.15 K and divide by two Si per Diopside. |
| `kin.boehmite.acid.ea` | 47500 | J/mol | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (acid) | Gibbsite is the Al hydroxide rate analogue for boehmite. |
| `kin.boehmite.acid.k25` | 2.23872e-08 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (acid) | Gibbsite is the Al hydroxide rate analogue for boehmite. Analogue log10 k = -7.65. |
| `kin.boehmite.acid.order` | 0.992 | 1 | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (acid) | Gibbsite is the Al hydroxide rate analogue for boehmite. |
| `kin.boehmite.base.ea` | 80100 | J/mol | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (base) | Gibbsite is the Al hydroxide rate analogue for boehmite. |
| `kin.boehmite.base.k25` | 2.23872e-17 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (base) | Gibbsite is the Al hydroxide rate analogue for boehmite. Analogue log10 k = -16.65. |
| `kin.boehmite.base.order` | -0.784 | 1 | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (base) | Gibbsite is the Al hydroxide rate analogue for boehmite. |
| `kin.boehmite.neutral.ea` | 61200 | J/mol | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (neutral) | Gibbsite is the Al hydroxide rate analogue for boehmite. |
| `kin.boehmite.neutral.k25` | 3.16228e-12 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 32, Gibbsite is the Al hydroxide rate analogue for boehmite (neutral) | Gibbsite is the Al hydroxide rate analogue for boehmite. Analogue log10 k = -11.5. |
| `kin.calcite.acid.ea` | 14400 | J/mol | derived | Palandri & Kharaka (2004), Table 33, calcite (acid) | — |
| `kin.calcite.acid.k25` | 0.501187 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 33, calcite (acid) | 10^(-0.30) from the tabulated log10 k. |
| `kin.calcite.acid.order` | 1 | 1 | sourced | Palandri & Kharaka (2004), Table 33, calcite (acid) | — |
| `kin.calcite.affinity_p` | 0.666667 | 1 | sourced | Parkhurst & Appelo (2013), RATES, calcite example, line 120 | Applied to the Table 33 forward flux as an approximate reversible calcite law. |
| `kin.calcite.carbonate.ea` | 35400 | J/mol | derived | Palandri & Kharaka (2004), Table 33, calcite (carbonate) | — |
| `kin.calcite.carbonate.k25` | 0.000331131 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 33, calcite (carbonate) | 10^(-3.48) from the tabulated log10 k. |
| `kin.calcite.carbonate.order` | 1 | 1 | sourced | Palandri & Kharaka (2004), Table 33, calcite (carbonate) | Uses dissolved CO2 activity per Weiss et al. (2025), equation 4. |
| `kin.calcite.molar_volume` | 3.69e-05 | m^3/mol | derived | Parkhurst & Appelo (2013), phreeqc.dat, Calcite -Vm | SI conversion of the reference solid volume in thermoddem_hp_co2_overlay.dat. |
| `kin.calcite.neutral.ea` | 23500 | J/mol | derived | Palandri & Kharaka (2004), Table 33, calcite (neutral) | — |
| `kin.calcite.neutral.k25` | 1.54882e-06 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 33, calcite (neutral) | 10^(-5.81) from the tabulated log10 k. |
| `kin.calcite.nucleation_barrier` | 1e+08 | K^3 | assumption | — | Effective calcite barrier B in exp[-B/(T^3 ln(Omega)^2)]. Common starting value pending mineral- and substrate-specific induction data. |
| `kin.calcite.nucleation_prefactor` | 1e-10 | mol/(kg s) | assumption | — | Effective calcite nuclei production per kg water at large supersaturation. Initial solid mass is zero. An uncalibrated sensitivity parameter. |
| `kin.carbonate_growth_seed` | 1e-06 | mol/kg | assumption | — | T0.10h opt-in growth seed: new calcite and magnesite grow on the area of this many moles of crystals per kg water as well as their own, so PHREEQC's CVODE clamp cannot hold them at zero (T0.10a mode B). No solid is added. A numerical device only if results do not depend on its size; see docs/validation/t010h.md. Set to 1e-6 (Steve, T0.10h): results moved at most 0.0003 in 2-year gain across 1e-10 to 1e-6, and 1e-6 sits two orders above the 1e-8 mol CVODE tolerance. |
| `kin.chalcedony.molar_volume` | 2.31e-05 | m^3/mol | derived | Parkhurst & Appelo (2013), phreeqc.dat, Chalcedony -Vm | SI conversion of the reference solid volume in thermoddem_hp_co2_overlay.dat. |
| `kin.chalcedony.nucleation_barrier` | 1e+08 | K^3 | assumption | — | Effective chalcedony barrier B in exp[-B/(T^3 ln(Omega)^2)]. Common starting value pending mineral- and substrate-specific induction data. |
| `kin.chalcedony.nucleation_prefactor` | 1e-10 | mol/(kg s) | assumption | — | Effective chalcedony nuclei production per kg water at large supersaturation. Initial solid mass is zero. An uncalibrated sensitivity parameter. |
| `kin.crystallite_diameter` | 1e-06 | m | assumption | — | Effective diameter of new secondary crystallites for area per mole after nucleation. Validate against grain-size measurements. |
| `kin.diopside.acid.ea` | 96100 | J/mol | derived | Palandri & Kharaka (2004), Table 26, diopside (acid) | — |
| `kin.diopside.acid.k25` | 4.36516e-07 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 26, diopside (acid) | 10^(-6.36) from the tabulated log10 k. |
| `kin.diopside.acid.order` | 0.71 | 1 | sourced | Palandri & Kharaka (2004), Table 26, diopside (acid) | — |
| `kin.diopside.neutral.ea` | 40600 | J/mol | derived | Palandri & Kharaka (2004), Table 26, diopside (neutral) | — |
| `kin.diopside.neutral.k25` | 7.76247e-12 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 26, diopside (neutral) | 10^(-11.11) from the tabulated log10 k. |
| `kin.enstatite.acid.ea` | 80000 | J/mol | derived | Palandri & Kharaka (2004), Table 26, enstatite (acid) | — |
| `kin.enstatite.acid.k25` | 9.54993e-10 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 26, enstatite (acid) | 10^(-9.02) from the tabulated log10 k. |
| `kin.enstatite.acid.order` | 0.6 | 1 | sourced | Palandri & Kharaka (2004), Table 26, enstatite (acid) | — |
| `kin.enstatite.neutral.ea` | 80000 | J/mol | derived | Palandri & Kharaka (2004), Table 26, enstatite (neutral) | — |
| `kin.enstatite.neutral.k25` | 1.90546e-13 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 26, enstatite (neutral) | 10^(-12.72) from the tabulated log10 k. |
| `kin.fayalite.acid.ea` | 94400 | J/mol | derived | Palandri & Kharaka (2004), Tables 20 and 23, fayalite (acid) | — |
| `kin.fayalite.acid.k25` | 1.58489e-05 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Tables 20 and 23, fayalite (acid) | 10^(-4.80) from the tabulated log10 k. |
| `kin.fayalite.acid.order` | 1 | 1 | sourced | Palandri & Kharaka (2004), Tables 20 and 23, fayalite (acid) | — |
| `kin.fayalite.neutral.ea` | 94400 | J/mol | derived | Palandri & Kharaka (2004), Tables 20 and 23, fayalite (neutral) | — |
| `kin.fayalite.neutral.k25` | 1.58489e-13 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Tables 20 and 23, fayalite (neutral) | 10^(-12.80) from the tabulated log10 k. |
| `kin.forsterite.acid.ea` | 67200 | J/mol | derived | Palandri & Kharaka (2004), Table 23, forsterite (acid) | — |
| `kin.forsterite.acid.k25` | 1.41254e-07 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 23, forsterite (acid) | 10^(-6.85) from the tabulated log10 k. |
| `kin.forsterite.acid.order` | 0.47 | 1 | sourced | Palandri & Kharaka (2004), Table 23, forsterite (acid) | — |
| `kin.forsterite.neutral.ea` | 79000 | J/mol | derived | Palandri & Kharaka (2004), Table 23, forsterite (neutral) | — |
| `kin.forsterite.neutral.k25` | 2.29087e-11 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 23, forsterite (neutral) | 10^(-10.64) from the tabulated log10 k. |
| `kin.gehlenite.acid.ea` | 16600 | J/mol | assumption | Palandri & Kharaka (2004), Table 13, Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy (acid) | Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy. |
| `kin.gehlenite.acid.k25` | 0.000316228 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 13, Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy (acid) | Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy. Analogue log10 k = -3.5. |
| `kin.gehlenite.acid.order` | 1.411 | 1 | assumption | Palandri & Kharaka (2004), Table 13, Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy (acid) | Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy. |
| `kin.gehlenite.neutral.ea` | 17800 | J/mol | assumption | Palandri & Kharaka (2004), Table 13, Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy (neutral) | Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy. |
| `kin.gehlenite.neutral.k25` | 7.58578e-10 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 13, Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy (neutral) | Anorthite provides a Ca-aluminosilicate rate analogue for the Ca-rich glass proxy. Analogue log10 k = -9.12. |
| `kin.gibbsite.acid.ea` | 47500 | J/mol | derived | Palandri & Kharaka (2004), Table 32, gibbsite (acid) | — |
| `kin.gibbsite.acid.k25` | 2.23872e-08 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 32, gibbsite (acid) | 10^(-7.65) from the tabulated log10 k. |
| `kin.gibbsite.acid.order` | 0.992 | 1 | sourced | Palandri & Kharaka (2004), Table 32, gibbsite (acid) | — |
| `kin.gibbsite.base.ea` | 80100 | J/mol | derived | Palandri & Kharaka (2004), Table 32, gibbsite (base) | — |
| `kin.gibbsite.base.k25` | 2.23872e-17 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 32, gibbsite (base) | 10^(-16.65) from the tabulated log10 k. |
| `kin.gibbsite.base.order` | -0.784 | 1 | sourced | Palandri & Kharaka (2004), Table 32, gibbsite (base) | — |
| `kin.gibbsite.neutral.ea` | 61200 | J/mol | derived | Palandri & Kharaka (2004), Table 32, gibbsite (neutral) | — |
| `kin.gibbsite.neutral.k25` | 3.16228e-12 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 32, gibbsite (neutral) | 10^(-11.50) from the tabulated log10 k. |
| `kin.goethite.neutral.ea` | 86500 | J/mol | derived | Palandri & Kharaka (2004), Table 31, goethite (neutral) | — |
| `kin.goethite.neutral.k25` | 1.14815e-08 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 31, goethite (neutral) | 10^(-7.94) from the tabulated log10 k. |
| `kin.hedenbergite.acid.ea` | 96100 | J/mol | assumption | Palandri & Kharaka (2004), Table 26, Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member (acid) | Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member. |
| `kin.hedenbergite.acid.k25` | 4.36516e-07 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 26, Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member (acid) | Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member. Analogue log10 k = -6.36. |
| `kin.hedenbergite.acid.order` | 0.71 | 1 | assumption | Palandri & Kharaka (2004), Table 26, Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member (acid) | Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member. |
| `kin.hedenbergite.neutral.ea` | 40600 | J/mol | assumption | Palandri & Kharaka (2004), Table 26, Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member (neutral) | Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member. |
| `kin.hedenbergite.neutral.k25` | 7.76247e-12 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 26, Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member (neutral) | Diopside is the Ca-Mg clinopyroxene rate analogue for its Fe end member. Analogue log10 k = -11.11. |
| `kin.hematite.acid.ea` | 66200 | J/mol | derived | Palandri & Kharaka (2004), Table 31, hematite (acid) | — |
| `kin.hematite.acid.k25` | 4.0738e-10 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 31, hematite (acid) | 10^(-9.39) from the tabulated log10 k. |
| `kin.hematite.acid.order` | 1 | 1 | sourced | Palandri & Kharaka (2004), Table 31, hematite (acid) | — |
| `kin.hematite.neutral.ea` | 66200 | J/mol | derived | Palandri & Kharaka (2004), Table 31, hematite (neutral) | — |
| `kin.hematite.neutral.k25` | 2.51189e-15 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 31, hematite (neutral) | 10^(-14.60) from the tabulated log10 k. |
| `kin.hydrogarnet.acid.ea` | 94400 | J/mol | assumption | Palandri & Kharaka (2004), Table 23, Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6 (acid) | Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6. |
| `kin.hydrogarnet.acid.k25` | 6.30957e-06 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 23, Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6 (acid) | Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6. Analogue log10 k = -5.2. |
| `kin.hydrogarnet.acid.order` | 1 | 1 | assumption | Palandri & Kharaka (2004), Table 23, Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6 (acid) | Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6. |
| `kin.hydrogarnet.neutral.ea` | 103800 | J/mol | assumption | Palandri & Kharaka (2004), Table 23, Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6 (neutral) | Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6. |
| `kin.hydrogarnet.neutral.k25` | 1.99526e-11 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 23, Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6 (neutral) | Andradite is the Ca-Fe(III) garnet rate analogue for C3FH6. Analogue log10 k = -10.7. |
| `kin.larnite.neutral.ea` | 54700 | J/mol | assumption | — | Temperature dependence borrowed from wollastonite (Table 26) in Palandri and Kharaka (2004). |
| `kin.larnite.neutral.k25` | 1.84e-05 | mol/(m^2 s) | assumption | Nicoleau et al. (2013), Table 11, beta-C2S in water at 20 °C | The measured 20 °C water rate anchors the study's 25 °C forward rate. |
| `kin.lime.neutral.ea` | 42000 | J/mol | assumption | — | Temperature dependence borrowed from brucite (Table 32) in Palandri and Kharaka (2004). |
| `kin.lime.neutral.k25` | 6.32e-06 | mol/(m^2 s) | assumption | Nicoleau et al. (2013), Table 11, CaO in water at 20 °C | The measured 20 °C water rate anchors the study's 25 °C forward rate. |
| `kin.magnesite.acid.ea` | 14400 | J/mol | derived | Palandri & Kharaka (2004), Table 33, magnesite (acid) | — |
| `kin.magnesite.acid.k25` | 4.16869e-07 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 33, magnesite (acid) | 10^(-6.38) from the tabulated log10 k. |
| `kin.magnesite.acid.order` | 1 | 1 | sourced | Palandri & Kharaka (2004), Table 33, magnesite (acid) | — |
| `kin.magnesite.affinity_p` | 4 | 1 | sourced | Palandri & Kharaka (2004), Section 3.8, chemical affinity parameters for magnesite dissolution at 25 °C | Temperature transfer is a modelling assumption. |
| `kin.magnesite.carbonate.ea` | 62800 | J/mol | derived | Palandri & Kharaka (2004), Table 33, magnesite (carbonate) | — |
| `kin.magnesite.carbonate.k25` | 6.0256e-06 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 33, magnesite (carbonate) | 10^(-5.22) from the tabulated log10 k. |
| `kin.magnesite.carbonate.order` | 1 | 1 | sourced | Palandri & Kharaka (2004), Table 33, magnesite (carbonate) | Uses dissolved CO2 activity per Weiss et al. (2025), equation 4. |
| `kin.magnesite.molar_volume` | 2.802e-05 | m^3/mol | derived | Robie & Hemingway (1995), Magnesite, molar volume used in the selected overlay | SI conversion of the reference solid volume in thermoddem_hp_co2_overlay.dat. |
| `kin.magnesite.neutral.ea` | 23500 | J/mol | derived | Palandri & Kharaka (2004), Table 33, magnesite (neutral) | — |
| `kin.magnesite.neutral.k25` | 4.57088e-10 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 33, magnesite (neutral) | 10^(-9.34) from the tabulated log10 k. |
| `kin.magnesite.nucleation_barrier` | 1e+08 | K^3 | assumption | — | Effective magnesite barrier B in exp[-B/(T^3 ln(Omega)^2)]. Common starting value pending mineral- and substrate-specific induction data. |
| `kin.magnesite.nucleation_prefactor` | 1e-10 | mol/(kg s) | assumption | — | Effective magnesite nuclei production per kg water at large supersaturation. Initial solid mass is zero. An uncalibrated sensitivity parameter. |
| `kin.magnesite_growth.neutral.ea` | 80200 | J/mol | assumption | Saldi et al. (2012), Figure 7, Arrhenius slope for surface-complex growth coefficient | Transfer this slope to the 2009 fixed-composition rate. This bounds seeded growth without resolving composition-dependent site coverage. |
| `kin.magnesite_growth.neutral.k25` | 9.74754e-15 | mol/(m^2 s) | assumption | Saldi et al. (2009), 100 °C HAFM area-normalised parabolic growth fit | 6.5e-16 mol/(cm² s) at 373.15 K, transferred to 298.15 K with the 80.2 kJ/mol slope of Saldi et al. (2012). |
| `kin.magnesite_growth.order` | 2 | 1 | sourced | Saldi et al. (2009), 100 °C HAFM fit to (Omega - 1)^2 | — |
| `kin.magnetite.acid.ea` | 18600 | J/mol | derived | Palandri & Kharaka (2004), Table 31, magnetite (acid) | — |
| `kin.magnetite.acid.k25` | 2.5704e-09 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 31, magnetite (acid) | 10^(-8.59) from the tabulated log10 k. |
| `kin.magnetite.acid.order` | 0.279 | 1 | sourced | Palandri & Kharaka (2004), Table 31, magnetite (acid) | — |
| `kin.magnetite.neutral.ea` | 18600 | J/mol | derived | Palandri & Kharaka (2004), Table 31, magnetite (neutral) | — |
| `kin.magnetite.neutral.k25` | 1.65959e-11 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 31, magnetite (neutral) | 10^(-10.78) from the tabulated log10 k. |
| `kin.mullite.acid.ea` | 53900 | J/mol | assumption | Palandri & Kharaka (2004), Table 23, Refractory Al silicate analogue from kyanite (acid) | Refractory Al silicate analogue from kyanite. Positive Ea follows section 3.2.3 and the temperature trend in Table 21. |
| `kin.mullite.acid.k25` | 6.76083e-11 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 23, Refractory Al silicate analogue from kyanite (acid) | Refractory Al silicate analogue from kyanite. Positive Ea follows section 3.2.3 and the temperature trend in Table 21. Analogue log10 k = -10.17. |
| `kin.mullite.acid.order` | 1.268 | 1 | assumption | Palandri & Kharaka (2004), Table 23, Refractory Al silicate analogue from kyanite (acid) | Refractory Al silicate analogue from kyanite. Positive Ea follows section 3.2.3 and the temperature trend in Table 21. |
| `kin.mullite.neutral.ea` | 53900 | J/mol | assumption | Palandri & Kharaka (2004), Table 23, Refractory Al silicate analogue from kyanite (neutral) | Refractory Al silicate analogue from kyanite. Positive Ea follows section 3.2.3 and the temperature trend in Table 21. |
| `kin.mullite.neutral.k25` | 3.63078e-18 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 23, Refractory Al silicate analogue from kyanite (neutral) | Refractory Al silicate analogue from kyanite. Positive Ea follows section 3.2.3 and the temperature trend in Table 21. Analogue log10 k = -17.44. |
| `kin.nepheline.acid.ea` | 62900 | J/mol | derived | Palandri & Kharaka (2004), Table 18, nepheline (acid) | — |
| `kin.nepheline.acid.k25` | 0.00186209 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 18, nepheline (acid) | 10^(-2.73) from the tabulated log10 k. |
| `kin.nepheline.acid.order` | 1.13 | 1 | sourced | Palandri & Kharaka (2004), Table 18, nepheline (acid) | — |
| `kin.nepheline.base.ea` | 37800 | J/mol | derived | Palandri & Kharaka (2004), Table 18, nepheline (base) | — |
| `kin.nepheline.base.k25` | 1.7378e-11 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 18, nepheline (base) | 10^(-10.76) from the tabulated log10 k. |
| `kin.nepheline.base.order` | -0.2 | 1 | sourced | Palandri & Kharaka (2004), Table 18, nepheline (base) | — |
| `kin.nepheline.neutral.ea` | 65400 | J/mol | derived | Palandri & Kharaka (2004), Table 18, nepheline (neutral) | — |
| `kin.nepheline.neutral.k25` | 2.75423e-09 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 18, nepheline (neutral) | 10^(-8.56) from the tabulated log10 k. |
| `kin.periclase.acid.ea` | 59000 | J/mol | assumption | Palandri & Kharaka (2004), Table 32, Brucite represents dissolution of hydrated MgO surfaces (acid) | Brucite represents dissolution of hydrated MgO surfaces. |
| `kin.periclase.acid.k25` | 1.86209e-05 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 32, Brucite represents dissolution of hydrated MgO surfaces (acid) | Brucite represents dissolution of hydrated MgO surfaces. Analogue log10 k = -4.73. |
| `kin.periclase.acid.order` | 0.5 | 1 | assumption | Palandri & Kharaka (2004), Table 32, Brucite represents dissolution of hydrated MgO surfaces (acid) | Brucite represents dissolution of hydrated MgO surfaces. |
| `kin.periclase.neutral.ea` | 42000 | J/mol | assumption | Palandri & Kharaka (2004), Table 32, Brucite represents dissolution of hydrated MgO surfaces (neutral) | Brucite represents dissolution of hydrated MgO surfaces. |
| `kin.periclase.neutral.k25` | 5.7544e-09 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 32, Brucite represents dissolution of hydrated MgO surfaces (neutral) | Brucite represents dissolution of hydrated MgO surfaces. Analogue log10 k = -8.24. |
| `kin.portlandite.neutral.ea` | 42000 | J/mol | assumption | — | Use the brucite neutral activation energy from Palandri and Kharaka (2004), Table 32, for this alkaline-earth hydroxide. |
| `kin.portlandite.neutral.k25` | 6.3e-06 | mol/(m^2 s) | assumption | Feng et al. (2014), Portlandite dissolution model, rate coefficient | Use the model's ambient rate as a 25 °C reference. |
| `kin.quartz.base.ea` | 108366 | J/mol | derived | Palandri & Kharaka (2004), Table 4, alkaline mechanism, row i | 108366 J/mol, consistent with log k and A in the same row. |
| `kin.quartz.base.k25` | 5.12861e-17 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 4, alkaline mechanism, row i | 10^(-16.29) from the tabulated log10 k. |
| `kin.quartz.base.order` | -0.5 | 1 | sourced | Palandri & Kharaka (2004), Table 4, alkaline mechanism, row i | — |
| `kin.quartz.molar_volume` | 2.267e-05 | m^3/mol | derived | Parkhurst & Appelo (2013), phreeqc.dat, Quartz -Vm | SI conversion of the reference solid volume in thermoddem_hp_co2_overlay.dat. |
| `kin.quartz.neutral.ea` | 90900 | J/mol | derived | Palandri & Kharaka (2004), Table 4, geometric surface area, row e | — |
| `kin.quartz.neutral.k25` | 3.98107e-14 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 4, geometric surface area, row e | 10^(-13.40) from the tabulated log10 k. |
| `kin.quartz.nucleation_barrier` | 1e+08 | K^3 | assumption | — | Effective quartz barrier B in exp[-B/(T^3 ln(Omega)^2)]. Common starting value pending mineral- and substrate-specific induction data. |
| `kin.quartz.nucleation_prefactor` | 1e-10 | mol/(kg s) | assumption | — | Effective quartz nuclei production per kg water at large supersaturation. Initial solid mass is zero. An uncalibrated sensitivity parameter. |
| `kin.reference_temperature` | 298.15 | K | sourced | Palandri & Kharaka (2004), Equation 6, reference temperature | — |
| `kin.roughness` | 1 | 1 | assumption | — | Smooth spherical grains as the baseline. Effective reactive area has not been measured on the project powders. |
| `kin.silica_growth.neutral.ea` | 49800 | J/mol | derived | Palandri & Kharaka (2004), Table 6, precipitation of all SiO2 polymorphs | — |
| `kin.silica_growth.neutral.k25` | 3.80189e-10 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 6, precipitation of all SiO2 polymorphs | Reverse coefficient multiplying the H4SiO4 activity excess above saturation. |
| `kin.sillimanite.acid.ea` | 53900 | J/mol | assumption | Palandri & Kharaka (2004), Table 23, Kyanite is an Al2SiO5 analogue (acid) | Kyanite is an Al2SiO5 analogue. Positive acid Ea follows the equal-Ea statement in section 3.2.3 and the temperature trend in Table 21. |
| `kin.sillimanite.acid.k25` | 6.76083e-11 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 23, Kyanite is an Al2SiO5 analogue (acid) | Kyanite is an Al2SiO5 analogue. Positive acid Ea follows the equal-Ea statement in section 3.2.3 and the temperature trend in Table 21. Analogue log10 k = -10.17. |
| `kin.sillimanite.acid.order` | 1.268 | 1 | assumption | Palandri & Kharaka (2004), Table 23, Kyanite is an Al2SiO5 analogue (acid) | Kyanite is an Al2SiO5 analogue. Positive acid Ea follows the equal-Ea statement in section 3.2.3 and the temperature trend in Table 21. |
| `kin.sillimanite.neutral.ea` | 53900 | J/mol | assumption | Palandri & Kharaka (2004), Table 23, Kyanite is an Al2SiO5 analogue (neutral) | Kyanite is an Al2SiO5 analogue. Positive acid Ea follows the equal-Ea statement in section 3.2.3 and the temperature trend in Table 21. |
| `kin.sillimanite.neutral.k25` | 3.63078e-18 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 23, Kyanite is an Al2SiO5 analogue (neutral) | Kyanite is an Al2SiO5 analogue. Positive acid Ea follows the equal-Ea statement in section 3.2.3 and the temperature trend in Table 21. Analogue log10 k = -17.44. |
| `kin.sodium_oxide.neutral.ea` | 42000 | J/mol | assumption | — | Temperature dependence borrowed from brucite (Table 32) in Palandri and Kharaka (2004). |
| `kin.sodium_oxide.neutral.k25` | 6.32e-06 | mol/(m^2 s) | assumption | Nicoleau et al. (2013), Table 11, CaO in water at 20 °C | CaO rate analogue for caustic release. |
| `kin.wollastonite.acid.ea` | 54700 | J/mol | derived | Palandri & Kharaka (2004), Table 26, wollastonite (acid) | — |
| `kin.wollastonite.acid.k25` | 4.2658e-06 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 26, wollastonite (acid) | 10^(-5.37) from the tabulated log10 k. |
| `kin.wollastonite.acid.order` | 0.4 | 1 | sourced | Palandri & Kharaka (2004), Table 26, wollastonite (acid) | — |
| `kin.wollastonite.neutral.ea` | 54700 | J/mol | derived | Palandri & Kharaka (2004), Table 26, wollastonite (neutral) | — |
| `kin.wollastonite.neutral.k25` | 1.31826e-09 | mol/(m^2 s) | derived | Palandri & Kharaka (2004), Table 26, wollastonite (neutral) | 10^(-8.88) from the tabulated log10 k. |
| `kin.wustite.acid.ea` | 18600 | J/mol | assumption | Palandri & Kharaka (2004), Table 31, Magnetite is a mixed-valence iron oxide analogue for the RO phase (acid) | Magnetite is a mixed-valence iron oxide analogue for the RO phase. |
| `kin.wustite.acid.k25` | 2.5704e-09 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 31, Magnetite is a mixed-valence iron oxide analogue for the RO phase (acid) | Magnetite is a mixed-valence iron oxide analogue for the RO phase. Analogue log10 k = -8.59. |
| `kin.wustite.acid.order` | 0.279 | 1 | assumption | Palandri & Kharaka (2004), Table 31, Magnetite is a mixed-valence iron oxide analogue for the RO phase (acid) | Magnetite is a mixed-valence iron oxide analogue for the RO phase. |
| `kin.wustite.neutral.ea` | 18600 | J/mol | assumption | Palandri & Kharaka (2004), Table 31, Magnetite is a mixed-valence iron oxide analogue for the RO phase (neutral) | Magnetite is a mixed-valence iron oxide analogue for the RO phase. |
| `kin.wustite.neutral.k25` | 1.65959e-11 | mol/(m^2 s) | assumption | Palandri & Kharaka (2004), Table 31, Magnetite is a mixed-valence iron oxide analogue for the RO phase (neutral) | Magnetite is a mixed-valence iron oxide analogue for the RO phase. Analogue log10 k = -10.78. |
| `pore_pressure_base` | 2.5e+07 | Pa | derived | Lawrence Berkeley National Laboratory, SPEC §4: approximate hydrostatic pore pressure at level_a_depth (25 MPa) | 25 MPa base pore pressure (sweep: 15, 25, 35 MPa). |
| `sec.amorphous_silica.molar_volume` | 2.727e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Silica glass/vitreous SiO2 molar volume (27.27 cm^3/mol) | — |
| `sec.beidellite_ca.molar_volume` | 0.0001341 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated 2:1 dioctahedral Ca-beidellite baseline (134.10 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.beidellite_mg.molar_volume` | 0.0001341 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated 2:1 dioctahedral Mg-beidellite baseline (134.10 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.beidellite_na.molar_volume` | 0.0001341 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated 2:1 dioctahedral Na-beidellite baseline (134.10 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.goethite.molar_volume` | 2.082e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, goethite standard molar volume (20.82 cm^3/mol) | — |
| `sec.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `sec.kaolinite.molar_volume` | 9.935e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Kaolinite -Vm (99.35 cm^3/mol) | — |
| `sec.montmorillonite_hcca.molar_volume` | 0.00015616 | m^3/mol | assumption | — | SPEC §11 item 9: Ca-montmorillonite baseline (156.16 cm^3/mol, aligned with phreeqc.dat Ca-Montmorillonite -Vm) where Thermoddem omits -Vm. |
| `sec.nontronite_ca.molar_volume` | 0.00013374 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated Fe(III)-smectite Ca-nontronite baseline (133.74 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.saponite_ca.molar_volume` | 0.00014257 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated trioctahedral Ca-saponite baseline (142.57 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.saponite_mg.molar_volume` | 0.00014257 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated trioctahedral Mg-saponite baseline (142.57 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.saponite_na.molar_volume` | 0.00014257 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated trioctahedral Na-saponite baseline (142.57 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.siderite.molar_volume` | 2.92e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Siderite -Vm (29.2 cm^3/mol) | — |
| `sec.smectite_mx80.molar_volume` | 0.00013492 | m^3/mol | assumption | — | SPEC §11 item 9: dehydrated MX-80 smectite baseline (134.92 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.tobermorite_11a.molar_volume` | 0.0002862 | m^3/mol | assumption | — | SPEC §11 item 9: crystalline 11 A tobermorite baseline (286.2 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.tobermorite_14a.molar_volume` | 0.000349 | m^3/mol | assumption | — | SPEC §11 item 9: hydrated 14 A plombierite/tobermorite baseline (349.0 cm^3/mol) where Thermoddem omits -Vm. |
| `sec.xonotlite.molar_volume` | 0.0002648 | m^3/mol | assumption | — | SPEC §11 item 9: crystalline xonotlite baseline (264.8 cm^3/mol) where Thermoddem omits -Vm. |
| `temp_a_cooled` | 377.15 | K | assumption | — | SPEC §4: 104 °C (100 K drawdown) at conditioning, pending a production pre-run (sweep: 90–140 °C). |
| `temp_a_initial` | 477.15 | K | sourced | Fervo Energy, SPEC §4: 204 °C Fervo Phase I resource temperature | — |
| `temp_b_initial` | 494.65 | K | derived | Fervo Energy, SPEC §4: temp_a_initial + offset_a_to_b * geothermal_gradient (204 + 0.25 * 70 = 221.5 °C) | SPEC §4 quotes approximately 222 °C; exact derived value is 221.5 °C (494.65 K). |

### Reagent Assemblages

| Field ID | Value (SI) | Unit | Kind | Source | Notes |
| --- | ---: | --- | --- | --- | --- |
| `basalt.density` | 2950 | kg/m^3 | sourced | Gudbrandsson et al. (2011), Materials description: crystalline basalt bulk density (~2950 kg/m^3) | Representative dense tholeiitic basalt grain density. |
| `basalt.phases.plagioclase_anorthite.mass_fraction` | 0.2 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~41-44% plagioclase, Ca end-member for An60) | CaAl2Si2O8 end-member of calcic plagioclase (~An60). |
| `basalt.phases.plagioclase_anorthite.molar_mass` | 0.278203 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca(Al2Si2)O8 | — |
| `basalt.phases.plagioclase_anorthite.molar_volume` | 0.00010079 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, anorthite standard molar volume (100.79 cm^3/mol) | — |
| `basalt.phases.plagioclase_albite.mass_fraction` | 0.13 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~41-44% plagioclase, Na end-member for An60) | NaAlSi3O8 end-member of calcic plagioclase (~An60). |
| `basalt.phases.plagioclase_albite.molar_mass` | 0.262218 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry NaAlSi3O8 | — |
| `basalt.phases.plagioclase_albite.molar_volume` | 0.00010007 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, low albite standard molar volume (100.07 cm^3/mol) | — |
| `basalt.phases.clinopyroxene_diopside.mass_fraction` | 0.2 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~39% augite, Ca-Mg pyroxene component) | CaMg(SiO3)2 component of tholeiitic augite. |
| `basalt.phases.clinopyroxene_diopside.molar_mass` | 0.216547 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaMg(SiO3)2 | — |
| `basalt.phases.clinopyroxene_diopside.molar_volume` | 6.609e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, diopside standard molar volume (66.09 cm^3/mol) | — |
| `basalt.phases.clinopyroxene_hedenbergite.mass_fraction` | 0.08 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~39% augite, Ca-Fe pyroxene component) | CaFe(SiO3)2 component supplying Fe(II) for siderite/redox buffering. |
| `basalt.phases.clinopyroxene_hedenbergite.molar_mass` | 0.248087 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaFe(SiO3)2 | — |
| `basalt.phases.clinopyroxene_hedenbergite.molar_volume` | 6.788e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hedenbergite standard molar volume (67.88 cm^3/mol) | — |
| `basalt.phases.olivine_forsterite.mass_fraction` | 0.11 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~17% Fo85-90 olivine, Mg end-member) | — |
| `basalt.phases.olivine_forsterite.molar_mass` | 0.140691 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Mg2SiO4 | — |
| `basalt.phases.olivine_forsterite.molar_volume` | 4.365e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, forsterite standard molar volume (43.65 cm^3/mol) | — |
| `basalt.phases.olivine_fayalite.mass_fraction` | 0.03 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~17% Fo85-90 olivine, Fe end-member) | — |
| `basalt.phases.olivine_fayalite.molar_mass` | 0.203771 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2SiO4 | — |
| `basalt.phases.olivine_fayalite.molar_volume` | 4.628e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, fayalite standard molar volume (46.28 cm^3/mol) | — |
| `basalt.phases.basaltic_glass.mass_fraction` | 0.2 | 1 | assumption | — | 20 wt% interstitial basaltic glass typical of CarbFix tholeiitic flood/pillow basalt; crystalline balance adjusted accordingly. |
| `basalt.phases.basaltic_glass.molar_mass` | 0.216547 | kg/mol | derived | Gislason & Oelkers (2003), Stapafell basaltic glass Ca-Mg-Si divalent-cation proxy | Diopside stoichiometry provides ~9.24 mol divalent Ca+Mg per kg for carbonation bounding. |
| `basalt.phases.basaltic_glass.molar_volume` | 6.609e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, diopside molar volume proxy (66.09 cm^3/mol) | — |
| `basalt.phases.magnetite.mass_fraction` | 0.05 | 1 | assumption | — | 5 wt% accessory Fe-oxide representative of tholeiitic basalts. |
| `basalt.phases.magnetite.molar_mass` | 0.231531 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe3O4 | — |
| `basalt.phases.magnetite.molar_volume` | 4.452e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, magnetite standard molar volume (44.52 cm^3/mol) | — |
| `basalt.trace_elements.Cr.content` | 0.00028 | kg/kg | sourced | Wilson (1997), Certified Cr = 280 mg/kg in BHVO-2 Hawaiian basalt | — |
| `basalt.trace_elements.V.content` | 0.000317 | kg/kg | sourced | Wilson (1997), Certified V = 317 mg/kg in BHVO-2 Hawaiian basalt | — |
| `basalt.trace_elements.Ni.content` | 0.000119 | kg/kg | sourced | Wilson (1997), Certified Ni = 119 mg/kg in BHVO-2 Hawaiian basalt | — |
| `basalt.trace_elements.As.content` | 1e-06 | kg/kg | assumption | — | Midpoint of uncertified GeoReM information range (~0.8-1.2 mg/kg) for BHVO-2 basalt. |
| `basalt.trace_elements.Se.content` | 8e-08 | kg/kg | assumption | — | Information-level Se abundance (~0.05-0.1 mg/kg) for tholeiitic basalt. |
| `bayer_red_mud.density` | 3050 | kg/m^3 | sourced | Gräfe et al. (2011), Bauxite residue mineralogical compilation (hematite/goethite/aluminate matrix density ~2900-3300 kg/m^3) | Dry solid grain density of iron-oxide-dominated Bayer process residue. |
| `bayer_red_mud.phases.hematite.mass_fraction` | 0.35 | 1 | sourced | Gräfe et al. (2011), Major iron oxide in Bayer residue (10-40 wt% hematite) | — |
| `bayer_red_mud.phases.hematite.molar_mass` | 0.159687 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2O3 | — |
| `bayer_red_mud.phases.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `bayer_red_mud.phases.goethite.mass_fraction` | 0.2 | 1 | sourced | Gräfe et al. (2011), Common iron oxyhydroxide fraction (0-45 wt% goethite) | — |
| `bayer_red_mud.phases.goethite.molar_mass` | 0.088851 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry FeOOH | — |
| `bayer_red_mud.phases.goethite.molar_volume` | 2.082e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, goethite standard molar volume (20.82 cm^3/mol) | — |
| `bayer_red_mud.phases.boehmite.mass_fraction` | 0.12 | 1 | sourced | Gräfe et al. (2011), Residual Al-oxyhydroxide (0-15 wt% boehmite) | — |
| `bayer_red_mud.phases.boehmite.molar_mass` | 0.059988 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry AlO(OH) | — |
| `bayer_red_mud.phases.boehmite.molar_volume` | 1.954e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, boehmite standard molar volume (19.54 cm^3/mol) | — |
| `bayer_red_mud.phases.gibbsite.mass_fraction` | 0.06 | 1 | sourced | Gräfe et al. (2011), Residual trihydrate Al(OH)3 (0-10 wt% gibbsite) | — |
| `bayer_red_mud.phases.gibbsite.molar_mass` | 0.078003 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al(OH)3 | — |
| `bayer_red_mud.phases.gibbsite.molar_volume` | 3.196e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, gibbsite standard molar volume (31.96 cm^3/mol) | — |
| `bayer_red_mud.phases.desilication_product.mass_fraction` | 0.17 | 1 | sourced | Gräfe et al. (2011), Desilication product (sodalite/cancrinite, 5-25 wt% in Bayer red mud) | — |
| `bayer_red_mud.phases.desilication_product.molar_mass` | 0.142052 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Na(AlSi)O4 | — |
| `bayer_red_mud.phases.desilication_product.molar_volume` | 5.416e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, nepheline standard molar volume (54.16 cm^3/mol) | — |
| `bayer_red_mud.phases.calcite.mass_fraction` | 0.07 | 1 | sourced | Gräfe et al. (2011), Carbonated/causticization calcite fraction (1-15 wt%) | — |
| `bayer_red_mud.phases.calcite.molar_mass` | 0.100086 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaCO3 | — |
| `bayer_red_mud.phases.calcite.molar_volume` | 3.69e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Calcite -Vm (36.9 cm^3/mol) | — |
| `bayer_red_mud.phases.residual_naoh.mass_fraction` | 0.03 | 1 | sourced | Gräfe et al. (2011), Entrained caustic liquor alkalinity (equivalent to ~2-4 wt% residual NaOH/Na2O) | — |
| `bayer_red_mud.phases.residual_naoh.molar_mass` | 0.061979 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Na2O | — |
| `bayer_red_mud.phases.residual_naoh.molar_volume` | 2.588e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, Na2O standard molar volume (25.88 cm^3/mol) | — |
| `bayer_red_mud.trace_elements.Cr.content` | 0.00083 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud Cr range (733-934 mg/kg; midpoint 830 mg/kg) | — |
| `bayer_red_mud.trace_elements.V.content` | 0.00091 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud V range (860-963 mg/kg; midpoint 910 mg/kg) | — |
| `bayer_red_mud.trace_elements.Ni.content` | 0.00025 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud Ni (>250 mg/kg reported) | — |
| `bayer_red_mud.trace_elements.As.content` | 0.00011 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud As (~37-150 mg/kg; representative 110 mg/kg) | — |
| `bayer_red_mud.trace_elements.Se.content` | 5e-06 | kg/kg | assumption | — | Representative trace Se (~5 mg/kg) in bauxite residue pending site assay (Gräfe et al. 2011 notes minor Se enrichment relative to parent ore). |
| `bof_slag.density` | 3400 | kg/m^3 | sourced | Yildirim & Prezzi (2011), Table/Section on BOF slag physical properties (specific gravity ~3.3-3.5) | High particle density reflecting iron oxide (wustite) and Ca-silicate content. |
| `bof_slag.phases.larnite.mass_fraction` | 0.28 | 1 | sourced | Chaurand et al. (2007), Major beta-Ca2SiO4 (larnite) silicate phase (~10-30 wt% typical in BOF slag) | — |
| `bof_slag.phases.larnite.molar_mass` | 0.172237 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca2SiO4 | — |
| `bof_slag.phases.larnite.molar_volume` | 5.16e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, larnite standard molar volume (51.60 cm^3/mol) | — |
| `bof_slag.phases.wollastonite.mass_fraction` | 0.08 | 1 | sourced | Yildirim & Prezzi (2011), Mineralogy review: minor CaSiO3/wollastonite (~5-10 wt%) in lower-basicity slag domains | — |
| `bof_slag.phases.wollastonite.molar_mass` | 0.11616 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaSiO3 | — |
| `bof_slag.phases.wollastonite.molar_volume` | 3.993e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, wollastonite standard molar volume (39.93 cm^3/mol) | — |
| `bof_slag.phases.srebrodolskite.mass_fraction` | 0.12 | 1 | sourced | Chaurand et al. (2007), Calcium-ferrite/brownmillerite-srebrodolskite matrix (~5-15 wt% in BOF slag) | — |
| `bof_slag.phases.srebrodolskite.molar_mass` | 0.436008 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca3Fe2(OH)12 | — |
| `bof_slag.phases.srebrodolskite.molar_volume` | 0.0001545 | m^3/mol | sourced | Blanc et al. (2012), Thermoddem V1.10 Fe-hydrogarnet C3FH6 molar volume (154.5 cm^3/mol) | — |
| `bof_slag.phases.free_lime.mass_fraction` | 0.06 | 1 | sourced | Yildirim & Prezzi (2011), Free CaO range (1-10 wt%) in unweathered BOF steel slag | — |
| `bof_slag.phases.free_lime.molar_mass` | 0.056077 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaO | — |
| `bof_slag.phases.free_lime.molar_volume` | 1.676e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, lime standard molar volume (16.76 cm^3/mol) | — |
| `bof_slag.phases.periclase.mass_fraction` | 0.06 | 1 | sourced | Yildirim & Prezzi (2011), BOF slag periclase (MgO) and RO solid-solution MgO component (~5-8 wt%) | — |
| `bof_slag.phases.periclase.molar_mass` | 0.040304 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry MgO | — |
| `bof_slag.phases.periclase.molar_volume` | 1.125e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, periclase standard molar volume (11.25 cm^3/mol) | — |
| `bof_slag.phases.wustite.mass_fraction` | 0.25 | 1 | sourced | Chaurand et al. (2007), Wustite/RO solid-solution abundance (10-35 wt%) in BOF slag | — |
| `bof_slag.phases.wustite.molar_mass` | 0.068884 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe0.947O | — |
| `bof_slag.phases.wustite.molar_volume` | 1.204e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, wustite standard molar volume (12.04 cm^3/mol) | — |
| `bof_slag.phases.slag_glass.mass_fraction` | 0.15 | 1 | assumption | — | 15 wt% residual vitreous Ca-Mg-Si slag phase representing quenched interstitial melt alongside melilite. |
| `bof_slag.phases.slag_glass.molar_mass` | 0.272624 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca2MgSi2O7 | — |
| `bof_slag.phases.slag_glass.molar_volume` | 9.281e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, akermanite standard molar volume (92.81 cm^3/mol) | — |
| `bof_slag.trace_elements.Cr.content` | 0.000992 | kg/kg | sourced | Proctor et al. (2000), BOF slag arithmetic mean Cr = 992 mg/kg (hosted primarily in RO/spinel oxides per Chaurand et al. 2007) | — |
| `bof_slag.trace_elements.V.content` | 0.0005 | kg/kg | sourced | Proctor et al. (2000), BOF slag arithmetic mean V (~420-600 mg/kg; Chaurand et al. 2007 places V in brownmillerite/dicalcium silicate) | — |
| `bof_slag.trace_elements.Ni.content` | 3e-05 | kg/kg | assumption | — | Representative BOF slag Ni concentration (~30 mg/kg, within Proctor et al. 2000 <100 mg/kg BOF range). |
| `bof_slag.trace_elements.As.content` | 5e-06 | kg/kg | assumption | — | Representative BOF slag As concentration (~5 mg/kg, within Proctor et al. 2000 low-ppm slag range). |
| `bof_slag.trace_elements.Se.content` | 2e-06 | kg/kg | assumption | — | Representative BOF slag Se concentration (~2 mg/kg, within Proctor et al. 2000 low-ppm slag range). |
| `fly_ash_c.density` | 2600 | kg/m^3 | sourced | National Institute of Standards and Technology, High-Ca sub-bituminous Class C fly ash typical solid density (~2550-2700 kg/m^3) | Higher particle density than Class F due to Ca-rich glass and free CaO. |
| `fly_ash_c.phases.ca_rich_glass.mass_fraction` | 0.35 | 1 | derived | National Institute of Standards and Technology, High-Ca (~18-26 wt% CaO) depolymerized Ca-aluminosilicate glass fraction | — |
| `fly_ash_c.phases.ca_rich_glass.molar_mass` | 0.274197 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca2(Al2Si)O7 | — |
| `fly_ash_c.phases.ca_rich_glass.molar_volume` | 9.024e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, gehlenite standard molar volume (90.24 cm^3/mol) | — |
| `fly_ash_c.phases.aluminosilicate_glass_sio2.mass_fraction` | 0.22 | 1 | derived | Izquierdo & Querol (2012), Class C siliceous glass fraction (~20-35 wt% Amorphous_silica balance) | — |
| `fly_ash_c.phases.aluminosilicate_glass_sio2.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_c.phases.aluminosilicate_glass_sio2.molar_volume` | 2.727e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Silica glass/vitreous SiO2 molar volume (27.27 cm^3/mol) | — |
| `fly_ash_c.phases.aluminosilicate_glass_alsi.mass_fraction` | 0.1 | 1 | derived | Izquierdo & Querol (2012), Class C aluminosilicate glass component (~10 wt% Al2SiO5 balance) | — |
| `fly_ash_c.phases.aluminosilicate_glass_alsi.molar_mass` | 0.162043 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al2SiO5 | — |
| `fly_ash_c.phases.aluminosilicate_glass_alsi.molar_volume` | 4.99e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, sillimanite standard molar volume (49.90 cm^3/mol) | — |
| `fly_ash_c.phases.mullite.mass_fraction` | 0.12 | 1 | sourced | Izquierdo & Querol (2012), Reduced crystalline mullite in sub-bituminous Class C fly ash (~8-15 wt%) | — |
| `fly_ash_c.phases.mullite.molar_mass` | 0.426046 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al6Si2O13 | — |
| `fly_ash_c.phases.mullite.molar_volume` | 0.00013455 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, mullite standard molar volume (134.55 cm^3/mol) | — |
| `fly_ash_c.phases.quartz.mass_fraction` | 0.08 | 1 | sourced | Izquierdo & Querol (2012), Crystalline quartz (~5-10 wt%) in sub-bituminous coal fly ash | — |
| `fly_ash_c.phases.quartz.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_c.phases.quartz.molar_volume` | 2.267e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Quartz -Vm (22.67 cm^3/mol) | — |
| `fly_ash_c.phases.free_lime.mass_fraction` | 0.08 | 1 | sourced | Izquierdo & Querol (2012), High-calcium Class C fly ash reactive free CaO/C-A phases (~2-15 wt%) | — |
| `fly_ash_c.phases.free_lime.molar_mass` | 0.056077 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaO | — |
| `fly_ash_c.phases.free_lime.molar_volume` | 1.676e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, lime standard molar volume (16.76 cm^3/mol) | — |
| `fly_ash_c.phases.hematite.mass_fraction` | 0.05 | 1 | sourced | National Institute of Standards and Technology, Certified Fe content (~6 wt% Fe2O3 equivalent represented as hematite) | — |
| `fly_ash_c.phases.hematite.molar_mass` | 0.159687 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2O3 | — |
| `fly_ash_c.phases.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `fly_ash_c.trace_elements.Cr.content` | 6.8e-05 | kg/kg | sourced | National Institute of Standards and Technology, NIST SRM 2691 information value Cr = 68 mg/kg | — |
| `fly_ash_c.trace_elements.V.content` | 0.00015 | kg/kg | assumption | — | Typical sub-bituminous Class C fly ash V (~150 mg/kg within Izquierdo & Querol 2012 coal ash range 50-400 mg/kg; omitted on SRM 2691 certificate). |
| `fly_ash_c.trace_elements.Ni.content` | 5.3e-05 | kg/kg | sourced | National Institute of Standards and Technology, NIST SRM 2691 information value Ni = 53 mg/kg | — |
| `fly_ash_c.trace_elements.As.content` | 3e-05 | kg/kg | sourced | National Institute of Standards and Technology, NIST SRM 2691 information value As = 30 mg/kg | — |
| `fly_ash_c.trace_elements.Se.content` | 5e-06 | kg/kg | assumption | — | Representative Class C Se (~5 mg/kg within Izquierdo & Querol 2012 coal ash range; omitted on SRM 2691 certificate). |
| `fly_ash_f.density` | 2300 | kg/m^3 | sourced | Chancey et al. (2010), Class F fly ash particle specific gravity (~2.2-2.4) and QXRD characterization | Lower bulk particle density than Class C due to high-silica cenospheres and lower Ca/Fe content. |
| `fly_ash_f.phases.aluminosilicate_glass_sio2.mass_fraction` | 0.42 | 1 | derived | Chancey et al. (2010), Class F amorphous glass (~50-85 wt% total; siliceous network component) | 0.42 Amorphous_silica + 0.23 Sillimanite represents 65 wt% low-Ca aluminosilicate glass. |
| `fly_ash_f.phases.aluminosilicate_glass_sio2.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_f.phases.aluminosilicate_glass_sio2.molar_volume` | 2.727e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Silica glass/vitreous SiO2 molar volume (27.27 cm^3/mol) | — |
| `fly_ash_f.phases.aluminosilicate_glass_alsi.mass_fraction` | 0.23 | 1 | derived | Chancey et al. (2010), Class F amorphous glass (aluminosilicate network component alongside silica glass) | — |
| `fly_ash_f.phases.aluminosilicate_glass_alsi.molar_mass` | 0.162043 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al2SiO5 | — |
| `fly_ash_f.phases.aluminosilicate_glass_alsi.molar_volume` | 4.99e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, sillimanite standard molar volume (49.90 cm^3/mol) | — |
| `fly_ash_f.phases.mullite.mass_fraction` | 0.22 | 1 | sourced | Chancey et al. (2010), Class F crystalline mullite abundance (~15-35 wt% by QXRD) | — |
| `fly_ash_f.phases.mullite.molar_mass` | 0.426046 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al6Si2O13 | — |
| `fly_ash_f.phases.mullite.molar_volume` | 0.00013455 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, mullite standard molar volume (134.55 cm^3/mol) | — |
| `fly_ash_f.phases.quartz.mass_fraction` | 0.08 | 1 | sourced | Chancey et al. (2010), Class F crystalline quartz abundance (~3-10 wt% by QXRD) | — |
| `fly_ash_f.phases.quartz.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_f.phases.quartz.molar_volume` | 2.267e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Quartz -Vm (22.67 cm^3/mol) | — |
| `fly_ash_f.phases.hematite.mass_fraction` | 0.05 | 1 | sourced | Chancey et al. (2010), Class F crystalline iron oxide (hematite/spinel ~3-8 wt%) | — |
| `fly_ash_f.phases.hematite.molar_mass` | 0.159687 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2O3 | — |
| `fly_ash_f.phases.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `fly_ash_f.trace_elements.Cr.content` | 0.0001982 | kg/kg | sourced | National Institute of Standards and Technology, Certified Cr = 198.2 ± 4.7 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.V.content` | 0.0002957 | kg/kg | sourced | National Institute of Standards and Technology, Certified V = 295.7 ± 3.6 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.Ni.content` | 0.0001206 | kg/kg | sourced | National Institute of Standards and Technology, Certified Ni = 120.6 ± 1.8 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.As.content` | 0.0001362 | kg/kg | sourced | National Institute of Standards and Technology, Certified As = 136.2 ± 2.6 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.Se.content` | 1.026e-05 | kg/kg | sourced | National Institute of Standards and Technology, Certified Se = 10.26 ± 0.17 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `host_granitoid.density` | 2670 | kg/m^3 | sourced | Jones et al. (2019), Mineral Mountains batholith granitoid bulk grain density (~2650-2700 kg/m^3) | Quartz monzonite / granodiorite basement grain density. |
| `host_granitoid.phases.quartz.mass_fraction` | 0.3 | 1 | sourced | Jones et al. (2019), Mineral Mountains granitoid modal quartz (~25-32 wt%; felsic phases 90-97 wt%) | — |
| `host_granitoid.phases.quartz.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `host_granitoid.phases.quartz.molar_volume` | 2.267e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Quartz -Vm (22.67 cm^3/mol) | — |
| `host_granitoid.phases.k_feldspar.mass_fraction` | 0.26 | 1 | sourced | Jones et al. (2019), Mineral Mountains granitoid alkali feldspar abundance (~22-30 wt%) | — |
| `host_granitoid.phases.k_feldspar.molar_mass` | 0.278327 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry K(AlSi3)O8 | — |
| `host_granitoid.phases.k_feldspar.molar_volume` | 0.00010872 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, microcline standard molar volume (108.72 cm^3/mol) | — |
| `host_granitoid.phases.plagioclase_albite.mass_fraction` | 0.247 | 1 | derived | Jones et al. (2019), Modal plagioclase (~36 wt% total) partitioned at SPEC §4 An30 oligoclase-andesine ratio | 24.7 wt% Albite + 11.3 wt% Anorthite yields an exact 70:30 Na:Ca molar ratio (An30.0). |
| `host_granitoid.phases.plagioclase_albite.molar_mass` | 0.262218 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry NaAlSi3O8 | — |
| `host_granitoid.phases.plagioclase_albite.molar_volume` | 0.00010007 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, low albite standard molar volume (100.07 cm^3/mol) | — |
| `host_granitoid.phases.plagioclase_anorthite.mass_fraction` | 0.113 | 1 | derived | Jones et al. (2019), Modal plagioclase (~36 wt% total) partitioned at SPEC §4 An30 oligoclase-andesine ratio | — |
| `host_granitoid.phases.plagioclase_anorthite.molar_mass` | 0.278203 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca(Al2Si2)O8 | — |
| `host_granitoid.phases.plagioclase_anorthite.molar_volume` | 0.00010079 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, anorthite standard molar volume (100.79 cm^3/mol) | — |
| `host_granitoid.phases.biotite_phlogopite.mass_fraction` | 0.04 | 1 | derived | Jones et al. (2019), Mafic biotite abundance (~3-10% mafic/accessory; 8 wt% split 50:50 Mg:Fe mica) | — |
| `host_granitoid.phases.biotite_phlogopite.molar_mass` | 0.417254 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry KMg3(AlSi3)O10(OH)2 | — |
| `host_granitoid.phases.biotite_phlogopite.molar_volume` | 0.00014966 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, phlogopite standard molar volume (149.66 cm^3/mol) | — |
| `host_granitoid.phases.biotite_annite.mass_fraction` | 0.04 | 1 | derived | Jones et al. (2019), Mafic biotite abundance (8 wt% split 50:50 Mg:Fe end-members) | Provides Fe(II) for rock-buffered anoxic redox baseline in Stage 0/1 (SPEC §6.4). |
| `host_granitoid.phases.biotite_annite.molar_mass` | 0.511874 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry KFe3(AlSi3)O10(OH)2 | — |
| `host_granitoid.phases.biotite_annite.molar_volume` | 0.00015432 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1 / Thermoddem annite molar volume (154.32 cm^3/mol) | — |
| `host_granitoid.trace_elements.Cr.content` | 2e-05 | kg/kg | sourced | Wilson (1998), Recommended Cr = 20 ± 6 mg/kg in USGS GSP-2 granodiorite | — |
| `host_granitoid.trace_elements.V.content` | 5.2e-05 | kg/kg | sourced | Wilson (1998), Recommended V = 52 ± 4 mg/kg in USGS GSP-2 granodiorite | — |
| `host_granitoid.trace_elements.Ni.content` | 1.7e-05 | kg/kg | sourced | Wilson (1998), Recommended Ni = 17 ± 2 mg/kg in USGS GSP-2 granodiorite | — |
| `host_granitoid.trace_elements.As.content` | 1.5e-06 | kg/kg | assumption | — | Upper-crustal granitoid As baseline (~1.5 mg/kg; uncertified in USGS GSP-2 certificate). |
| `host_granitoid.trace_elements.Se.content` | 1e-07 | kg/kg | assumption | — | Upper-crustal granitoid Se baseline (~0.1 mg/kg; uncertified in USGS GSP-2 certificate). |
| `lime.density` | 2240 | kg/m^3 | sourced | Robie & Hemingway (1995), Table 1, portlandite crystal density (~2241 kg/m^3 from Vm = 33.056 cm^3/mol) | Pure Ca(OH)2 crystal density. |
| `lime.phases.portlandite.mass_fraction` | 1 | 1 | assumption | — | SPEC §6.4 defines hydrated lime additive as pure Ca(OH)2 (portlandite) benchmark. |
| `lime.phases.portlandite.molar_mass` | 0.074092 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca(OH)2 | — |
| `lime.phases.portlandite.molar_volume` | 3.306e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, portlandite standard molar volume (33.056 cm^3/mol) | — |
| `lime.trace_elements.Cr.content` | 1e-05 | kg/kg | assumption | — | Baseline low-impurity commercial limestone hydrated lime assumption (10 mg/kg Cr pending supplier assay). |
| `lime.trace_elements.V.content` | 1.5e-05 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (15 mg/kg V pending supplier assay). |
| `lime.trace_elements.Ni.content` | 5e-06 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (5 mg/kg Ni pending supplier assay). |
| `lime.trace_elements.As.content` | 1e-06 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (1 mg/kg As pending supplier assay). |
| `lime.trace_elements.Se.content` | 2e-07 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (0.2 mg/kg Se pending supplier assay). |
| `olivine.density` | 3310 | kg/m^3 | sourced | Hangx & Spiers (2009), Section 2: Åheim/Twin Sisters Fo90 dunite control density (~3310 kg/m^3) | Dense ultramafic dunite grain density dominated by Fo90 olivine. |
| `olivine.phases.forsterite.mass_fraction` | 0.822 | 1 | derived | Hangx & Spiers (2009), Section 2: Fo90-93 dunite (>90-95 wt% olivine) normalized to Fo90 molar ratio | 82.2 wt% Forsterite + 13.2 wt% Fayalite gives exact Fo90.0 molar Mg/(Mg+Fe). |
| `olivine.phases.forsterite.molar_mass` | 0.140691 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Mg2SiO4 | — |
| `olivine.phases.forsterite.molar_volume` | 4.365e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, forsterite standard molar volume (43.65 cm^3/mol) | — |
| `olivine.phases.fayalite.mass_fraction` | 0.132 | 1 | derived | Hangx & Spiers (2009), Section 2: Fo90 olivine iron end-member component | 13.2 wt% Fe2SiO4 complements 82.2 wt% Mg2SiO4 at Fo90. |
| `olivine.phases.fayalite.molar_mass` | 0.203771 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2SiO4 | — |
| `olivine.phases.fayalite.molar_volume` | 4.628e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, fayalite standard molar volume (46.28 cm^3/mol) | — |
| `olivine.phases.enstatite.mass_fraction` | 0.036 | 1 | derived | Hangx & Spiers (2009), Section 2: accessory orthopyroxene (<5-10% total accessory assemblage) | — |
| `olivine.phases.enstatite.molar_mass` | 0.100387 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry MgSiO3 | — |
| `olivine.phases.enstatite.molar_volume` | 3.131e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, clinoenstatite/enstatite standard molar volume (31.31 cm^3/mol) | — |
| `olivine.phases.spinel_oxide.mass_fraction` | 0.01 | 1 | assumption | — | 1.0 wt% accessory Cr-spinel/magnetite phase consistent with <10% dunite accessories; Magnetite used as db_phase so Cr release is governed solely by DTS-2b trace_elements without stoichiometric Cr double-counting. |
| `olivine.phases.spinel_oxide.molar_mass` | 0.231531 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe3O4 | — |
| `olivine.phases.spinel_oxide.molar_volume` | 4.452e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, magnetite standard molar volume (44.52 cm^3/mol) | — |
| `olivine.trace_elements.Cr.content` | 0.00155 | kg/kg | sourced | Wilson, Certified/recommended Cr = 1550 mg/kg in DTS-2b Twin Sisters dunite | — |
| `olivine.trace_elements.V.content` | 2.2e-05 | kg/kg | sourced | Wilson, Recommended V = 22 mg/kg in DTS-2b Twin Sisters dunite | — |
| `olivine.trace_elements.Ni.content` | 0.00378 | kg/kg | sourced | Wilson, Certified Ni = 3780 mg/kg substituting in olivine (DTS-2b) | — |
| `olivine.trace_elements.As.content` | 1e-07 | kg/kg | assumption | — | Ultramafic dunite As information bound (<0.1-0.5 mg/kg in DTS-2b; below routine quantification). |
| `olivine.trace_elements.Se.content` | 2e-08 | kg/kg | assumption | — | Ultramafic dunite Se detection-limit bound (<0.05 mg/kg in DTS-2b). |
