# e2.geothermal.seal — Specification

**Version:** 0.1 draft, 2026-11-27 · **Owner:** Steven Aston · **Scope of detail:** stages 0–1 in full, stages 2–4 outlined only.

This file is the source of truth for scope, design and done conditions. `TASKS.md` holds the task board; `AGENTS.md` holds the working rules. Background study outline (private doc): <https://claude.ai/artifact/KEB6jUw2jrHhK7dLNtivtW>.

---

## 1. Purpose

Test by simulation whether a CO₂-cured mineral seal, placed at the base of a thermally depleted EGS zone (**A**), can stop that zone short-circuiting into a fresh, hotter level (**B**) drilled 150–500 m below it from the same pad.

Stages 0–1 answer the chemistry questions cheaply on a desktop. Stages 2–4 are outlined in §9 and get a full specification only if stage 1 passes its gate; a stage 0 or stage 1 failure may invalidate them.

## 2. Decisions already made

| Question | Decision | Note |
| --- | --- | --- |
| Reference site | Cape-like, 204–238 °C | Blanford-like (about 290 °C) later, as a sensitivity |
| Software | All-free stack: PHREEQC, then OpenGeoSys and GEOS | No TOUGHREACT licence |
| Who runs stages 0–1 | Steve, locally (Windows 11) | Aim: a result worth pitching |
| Biochar | Separate carbon-removal add-on | Out of stages 0–1; optional passive layer in stage 2 |
| Wastes | In from stage 0 | Basalt and olivine as controls; trace metals tracked |
| Publishing | Zenodo preprint of stage 0 results | Timestamped |
| Task tracking | `TASKS.md` in the repo | Agent handoff is handled by T3 Code, not by this repo |

## 3. Scope

**In scope (stages 0–1)**

- Batch geochemistry of reagent + CO₂-charged water + host rock at 90–250 °C and 15–35 MPa.
- A 1D vertical reactive-transport column across the A–B boundary with porosity–permeability feedback.
- A reagent library and parameter registry with per-value provenance.
- Reports, figures, and a Zenodo preprint of stage 0.

**Out of scope for stages 0–1**

- Free-phase CO₂ flow (a free CO₂ phase appears only in batch runs; the column carries dissolved CO₂ only).
- Mechanics, thermal stress and fracture propagation (stage 3).
- Slurry particle transport and settling (placement is prescribed as a loading profile).
- 2D/3D geometry, well models, economics beyond reagent mass per square metre of seal.

**Non-goal:** writing a general reactive-transport code. PHREEQC does all chemistry; this repo writes only the thin orchestration, 1D heat/flow and reporting around it.

## 4. Reference case (Cape-like)

All values enter through the registry (§5.3); those marked *assumption* need a source or Steve's sign-off.

| Quantity | Base value | Sweep | Basis |
| --- | --- | --- | --- |
| Depth of level A | 2.5 km (8,200 ft) | — | Cape Phase I order of magnitude (assumption) |
| Offset A → B | 250 m | 150, 250, 400 m | Study outline |
| Original geotherm | 70 °C/km | 50–90 °C/km | LBNL Cape monitoring: 170 °C at about 2.1 km |
| Original temperature at A | 204 °C | — | Fervo Phase I resource temperature |
| Temperature at B | about 222 °C (204 + 0.25 km × 70 °C/km) | 204–238 °C | Derived |
| Cooled zone A at conditioning | 104 °C (100 K drawdown) | 90–140 °C | Assumption pending a production pre-run |
| Pore pressure | 25 MPa (≈ hydrostatic at 2.5 km) | 15, 25, 35 MPa | Derived |
| Formation water | dilute Na–Cl, granite-equilibrated, I ≈ 0.01–0.1 mol/kg | — | Assumption; replace with published Cape or Utah FORGE water if found |
| Host rock | granitoid: quartz, K-feldspar, plagioclase (≈An30), biotite | — | Utah FORGE literature (to source) |
| Fracture porosity of stimulated zone | 0.5% | 0.1–1% | Assumption |

## 5. Architecture

### 5.1 Stack

- **Python ≥ 3.12**, `src/` layout, package name `e2seal` (rename allowed before T0.1 closes).
- Environment, lockfile and tasks via **pixi** (conda-forge first, PyPI where needed), configured in `pyproject.toml` under `[tool.pixi]`. Platforms: `win-64` and `linux-64`. Prefer conda-forge for compiled dependencies (IPhreeqc if available, later OpenGeoSys, HDF5).
- **PHREEQC (USGS)**, two interfaces, both confirmed in T0.3:
    - **Stage 0 (batch):** IPhreeqc through a maintained Python binding (lead candidate `phreeqpy`; `phreeqpython` wraps VIPhreeqc rather than stock PHREEQC 3, and `IPhreeqcPy` appears unmaintained).
    - **Stage 1 (column):** **PhreeqcRM** (USGS reactive-transport module, `phreeqcrm` Python package), which holds per-cell chemical state and exchanges concentration arrays with the transport code. Its built-in threading must honour the worker cap in §5.5.
    - Selection criteria: runs on Windows 11 and Linux (prefer conda-forge packages); supports KINETICS/RATES; one independent instance per worker; maintained, permissive licence.
- Typer CLI, pydantic models, pandas/pyarrow for tables, matplotlib for figures, pytest, ruff.
- Water properties for the column: IAPWS-IF97 via a maintained package chosen in T0.3, ADR 0003 (candidates: `iapws`, CoolProp).

### 5.2 Design principle

- **Stage 0 and all initialisation:** Python **generates PHREEQC input text** from templates, PHREEQC does the chemistry, and Python **parses SELECTED_OUTPUT into typed tables**.
- **Stage 1 time stepping:** PhreeqcRM is initialised once from the same templates, then stepped statefully (concentration arrays in and out, `RunCells`). Solution and kinetic state are never rebuilt from text between steps, which avoids charge-balance and H/O drift.
- All PHREEQC-specific code lives in `e2seal.engine`, so either interface can be swapped without touching anything else.

### 5.3 Parameter registry and bibliography

- Every numeric input is a registry entry in `data/registry/*.yaml`: `id`, `value` (SI), `unit`, `kind` (`sourced` | `derived` | `assumption`), `source` (CSL-JSON key plus page, table or equation), `notes`.
- Bibliography in `data/bib/references.json` (CSL-JSON).
- Exempt from the registry: CODATA physical constants, numerical tolerances, **experiment sweep coordinates** (the grids in §7.2 and §8.3) and **numerical controls** (cell sizes, Courant limit, output-step counts, solver settings). These live in pydantic-validated scenario configs, not the registry. The registry holds physical, chemical, rock, reagent and site parameters only.
- Every report ends with a provenance table of every parameter it used.

### 5.4 Proposed module map

| Module | Responsibility |
| --- | --- |
| `registry`, `bib` | Load and validate parameters and references |
| `units` | SI ↔ PHREEQC unit conversion (°C, atm, mol/kgw); used only by `engine` |
| `reagents` | Reagent phase assemblages, densities, trace-element hosts |
| `kinetics` | Rate-law parameters and generated PHREEQC RATES blocks |
| `engine` | IPhreeqc adapter (run input, return parsed tables) and PhreeqcRM adapter (stateful cell arrays); records PHREEQC, database and binding versions |
| `batch` | Stage 0 experiment builders (E0.1–E0.5) |
| `column` | Stage 1 grid, heat solver, flow solver, operator-split coupling |
| `metrics` | Solid-volume change, CO₂ uptake, permeability, location and trace-metal metrics |
| `sweep` | Scenario expansion, capped process pool, result caching |
| `report` | Markdown reports, figures, provenance tables |
| `cli` | `e2seal validate | batch run | batch sweep | column run | column sweep | report` |

### 5.5 Runs, outputs and reproducibility

- Scenarios are YAML files in `scenarios/` that reference registry ids and declare overrides.
- Each run writes to `results/<stage>/<scenario>/<run-key>/`: tables (Parquet, with CSV export), and `manifest.json` holding the run key, git commit, PHREEQC version, database file hash and binding version.
- **Run key** = SHA-256 over: the fully resolved run payload (scenario merged with every registry and reagent value it uses), the rendered PHREEQC input text, the database and overlay SHA-256, and an engine/solver schema version bumped whenever rate generators or solvers change meaning. Hashing the scenario YAML alone is not enough: it misses edits to the registry, reagents, rate generators and database.
- Runs are deterministic. Identical run keys reuse cached results.
- **Parallelism:** a process pool whose default size is `max(1, floor(0.5 × logical CPUs))`, overridable with `--workers`. Never default to all cores.
- `results/` is git-ignored; `reports/` and small test fixtures are committed.

### 5.6 Licensing and citation

MIT for code, CC-BY-4.0 for docs and reports, copyright Steven Aston. `CITATION.cff` and `.zenodo.json` carry ORCID 0009-0001-0772-9932.

## 6. Chemistry model

### 6.1 Thermodynamic database

- Candidates benchmarked in T0.4: `phreeqc.dat`, `llnl.dat` and Thermoddem. Known issue: stock `llnl.dat` and Thermoddem may lack Peng–Robinson critical constants for CO₂(g) and H₂O(g) (PHREEQC then falls back to ideal-gas behaviour, badly overstating CO₂ fugacity at 15–35 MPa) and the Appelo et al. (2014) molar-volume (`-Vm`) pressure corrections. `phreeqc.dat` has both but lacks slag, ash and C-S-H phases.
- A **versioned, checksummed database overlay** is permitted: a base database plus a sourced block of added or corrected phases (e.g. Peng–Robinson and `-Vm` data for the CO₂–H₂O–carbonate–silica system, or waste and C-S-H phases). The overlay lives in `data/thermo/`, every entry has provenance, and its hash goes in every run manifest. Final choice in T0.4 (ADR 0002).
- Activity model: the database default (B-dot for `llnl.dat`). Flag any run whose ionic strength exceeds 1 mol/kg; Pitzer data lack many phases needed here.

### 6.2 CO₂

- Batch: a fixed-pressure GAS_PHASE with Peng–Robinson fugacity, CO₂ in excess unless a run fixes the inventory.
- Column: dissolved CO₂ only, at saturation with the cap at the inlet.
- Validation target: CO₂ solubility in pure water and 1 mol/kg NaCl at 100–250 °C and 10–35 MPa against Duan & Sun (2003).

### 6.3 Kinetics

Transition-state rate law with Arrhenius temperature dependence, per mechanism (acid, neutral, base) where data exist:

$$r = \sum_m k_{25,m}\exp\left[-\frac{E_{a,m}}{R}\left(\frac{1}{T}-\frac{1}{298.15}\right)\right]a_{H^+}^{n_m}\,A\,\left(1-\Omega^{p}\right)^{q}$$

- Parameters from Palandri & Kharaka (2004) unless noted; basaltic glass from Gislason & Oelkers (2003).
- Reactive surface area from particle size: $A = 6\phi_r/(\rho d)$ per kg, where $\phi_r$ is a roughness factor (registry). Diameter sweep: 10, 50, 200 µm.
- Secondary phases: **kinetic precipitation is required** for magnesite, quartz and chalcedony (all strongly inhibited at these temperatures, magnesite especially below about 120 °C), and for calcite where rate data allow, with a nucleation term rather than a fixed saturation-index offset. **Equilibrium precipitation is run as a paired comparison**, always reported beside the kinetic result. It bounds the extent of reaction, not solid volume: kinetic runs can leave bulkier metastable phases, and can also lag far behind equilibrium when nucleation is slow. A fixed saturation-index offset in EQUILIBRIUM_PHASES is not used: it holds the fluid permanently supersaturated rather than modelling nucleation and growth.
- Allowed secondary phases: calcite, magnesite, siderite, amorphous silica, chalcedony, kaolinite, smectites available in the database, tobermorite and xonotlite (for pozzolanic runs), hematite and goethite. Dolomite is suppressed by default (kinetically inhibited) and enabled as a sensitivity.

### 6.4 Reagents

| Reagent | Representation |
| --- | --- |
| Basalt (control) | MORB-like assemblage plus basaltic glass |
| Olivine (control) | Fo90 dunite |
| BOF steel slag | larnite (or a surrogate), wollastonite, srebrodolskite, free lime, periclase, wüstite/RO phase, glass |
| Bayer red mud | hematite, goethite, boehmite/gibbsite, sodalite/cancrinite (desilication product), calcite, residual NaOH |
| Fly ash, class F | aluminosilicate glass, mullite, quartz, hematite |
| Fly ash, class C | as class F plus free CaO and Ca-rich glass |
| Lime | portlandite |
| Host granitoid | quartz, K-feldspar, plagioclase (An30), biotite |

- Compositions start from typical published values (each with provenance), to be replaced by supplier assays later.
- Glassy and poorly characterised phases use documented **surrogate** phases and rate laws; results for those reagents are reported as bounds.
- Trace elements Cr, V, Ni, As and Se are assigned to a host phase and released congruently with it.
- **Redox:** baseline is an **anoxic, rock-buffered** fluid (pe set by Fe(II)/Fe(III) equilibrium with the host assemblage). Sensitivity: **oxic** conditioning water (air-saturated at the surface, dissolved O₂ from the registry). Cr(III)/Cr(VI), V, As and Se speciation and Fe(II) oxidation from slag and biotite differ by orders of magnitude between the two, so both are reported for every waste run.
- Solid-volume change uses molar volumes from the database, or published values where the database lacks them (with provenance).

## 7. Stage 0 — batch geochemistry

### 7.1 Questions

- **Q0.1** Which reagents react with CO₂-charged water fast enough at 90–250 °C?
- **Q0.2** What net solid-volume change does each produce?
- **Q0.3** Does a CO₂-charged, cation-bearing fluid from cooled zone A precipitate carbonate when heated to zone B conditions (retrograde focusing)?
- **Q0.4** Does hot fluid from B deposit silica when cooled to zone A conditions (the opposite front)?
- **Q0.5** What trace metals are mobilised, and how much?
- **Q0.6** How much CO₂ is mineralised per tonne of reagent?

### 7.2 Experiments

| ID | Design | Grid |
| --- | --- | --- |
| E0.1 | Equilibrium sweep, excess CO₂ | reagent × T {90, 120, 150, 180, 204, 222, 250 °C} × P {15, 25, 35 MPa} × solid:water {0.5, 1, 2 kg/kg} |
| E0.2 | Kinetic time series (kinetic secondary precipitation per §6.3), log-spaced output to 10 years | reagent × T subset {104, 150, 204, 222 °C} × P 25 MPa × d {10, 50, 200 µm} × redox {anoxic, oxic} × precipitation model {kinetic, equilibrium bound} |
| E0.3 | Thermal step: equilibrate fluid with reagent and CO₂ at T_A, separate the fluid, heat to T_B at constant P, precipitate | T_A {90, 104, 120 °C} × T_B {180, 204, 222 °C} × reagent |
| E0.4 | Cooling step: equilibrate fluid with host granitoid at T_B, cool to T_A, precipitate | T_B {204, 222, 238 °C} × T_A {90, 104, 120 °C} |
| E0.5 | Trace-metal release, read from E0.2 runs | as E0.2 |

### 7.3 Outputs

Per run: phase amounts over time; net solid-volume change as a fraction of initial reagent solid volume; CO₂ mineralised (mol/kg reagent and t/t); pH; aqueous Cr, V, Ni, As, Se; precipitated carbonate and silica volume per kg water (E0.3, E0.4).

### 7.4 Gate 0 (thresholds confirmed by Steve with G0, 2026-12-06)

Pass if **at least one** waste-containing mix:

1. gains net solid volume of **at least 10%** of its initial solid volume within **2 years** at some temperature in 150–222 °C at 25 MPa, where the 2-year gain is taken as **min(kinetic, equilibrium)** for the same E0.2 case (same reagent, temperature, particle size and redox; `precipitation_model` = `kinetic` and `equilibrium` respectively). Both must reach +10%. This guards against both metastable volume inflation (kinetic above equilibrium, as in BOF slag) and slow nucleation (kinetic far below equilibrium, as in most Class C ash runs). "Equilibrium" here means the time-resolved E0.2 equilibrium-precipitation run, not the timeless E0.1 sweep.

The E0.3 thermal-step deposit is **reported, not gated**: as m³ per kg of water and as kg of water needed per litre of pore filled. Stage 0 showed it is small (about 2,000–11,000 kg of water per litre), so the seal must come mainly from in-place reaction of placed solids rather than from dissolved cations carried into the hot zone.

The basalt and olivine controls must reproduce published carbonation trends in direction and order of magnitude (sanity check, not a pass condition).

### 7.5 Deliverables

`reports/stage0.md` with figures and provenance table; a preprint draft in `docs/preprint/`; `CITATION.cff`; `.zenodo.json`.

## 8. Stage 1 — 1D column across the A–B boundary

### 8.1 Domain and grid

- Vertical column 400 m long: the lower 200 m of zone A (seal layer at its base), the boundary layer, and the upper part of zone B.
- Non-uniform grid: 1 m cells within ±50 m of the boundary, growing to at most 10 m elsewhere.

### 8.2 Physics

- **Heat:** 1D finite-volume conduction plus advection, implicit in time; rock and fluid thermal properties from the registry.
- **Flow:** 1D single-phase Darcy flow, quasi-steady, conserving **mass flux** $\partial(\rho q)/\partial z = 0$ (storage neglected), with temperature- and pressure-dependent density and viscosity (IAPWS-IF97) and a gravity term. Water density falls roughly 12–15% between zone A and zone B, so volumetric flux $q$ is not constant along the column. Mass-flux conservation also matches PHREEQC's per-kg-water (molal) bookkeeping.
- **Boundary condition:** a **prescribed pressure difference** governs the gate runs, so flow throttles naturally as the seal forms. Prescribed-flux runs are a sensitivity only, capped at a maximum pressure difference from the registry.
- **Permeability update:** Kozeny–Carman for filled (porous) cells. Open-fracture cells use the **continuum** cubic law for aperture $a$ and fracture spacing $s$ (fracture porosity $\phi = a/s$), not the single-slot value $a^2/12$:

$$k = k_0\left(\frac{\phi}{\phi_0}\right)^3\left(\frac{1-\phi_0}{1-\phi}\right)^2,\qquad k_{\text{cell}}=\frac{a^3}{12\,s}=k_0\left(\frac{\phi}{\phi_0}\right)^3$$

- **Chemistry:** one PhreeqcRM cell per grid cell, coupled by sequential non-iterative operator splitting. The time step is limited to a Courant number of 1 or less and to at most 1% porosity change per step (adaptive).

### 8.3 Initial and boundary conditions

- Temperature: cooled zone A at T_A, an error-function transition of thickness δ (registry, base 100 m) into zone B at T_B.
- Reagent loading: a layer of thickness h ∈ {10, 25, 50 m} at the base of A, filling a pore-volume fraction f ∈ {0.3, 0.6}.
- Inflow at the top: CO₂-saturated water at T_A and P. **Delayed-trigger** variant: inflow at 40 °C so reactions stay slow near the inlet.
- Darcy flux sweep: {0.01, 0.1, 1, 10 m/yr} (assumption; the natural density-driven rate is unknown).
- Bottom: zone B fluid composition (host-equilibrated at T_B).

### 8.4 Verification

- Heat solver against the analytic error-function solution for a temperature step: maximum error ≤ 1%.
- Flow solver: mass balance closes to 1e-10 relative.
- Coupled transport against PHREEQC's own TRANSPORT block for (a) a conservative tracer and (b) calcite dissolution with permeability feedback off: L2 difference ≤ 1%.

### 8.5 Gate 1 (thresholds **PROPOSED**, Steve to confirm)

Pass if, for at least one mix and placement:

Runs use the prescribed-pressure-difference boundary condition (§8.2).

1. effective vertical permeability across the seal and boundary interval (harmonic mean) falls **at least 100×** within **2 years**, measured against the **post-placement** value $k(t=0^+)$, i.e. chemical sealing alone. The drop from the unfilled open-fracture value $k_{\text{open}}$ is reported alongside but does not count toward the gate; and
2. the top 10 m of the column keeps **at least 10%** of its initial permeability until the reagent layer has reacted (no inlet clogging); and
3. **at least 70%** of the precipitated volume lies in the reagent layer plus the boundary layer.

### 8.6 Known limitations

No free CO₂ phase, no mechanics, 1D only, prescribed reagent placement. These are stage 2–3 questions.

### 8.7 Deliverables

`reports/stage1.md` with figures, the gate evaluation and the provenance table.

## 9. Stages 2–4 — outline only

Detailed specification only after Gate 1 passes.

| Stage | Purpose | Tools | Inputs from earlier stages | Gate (from the study outline) |
| --- | --- | --- | --- | --- |
| 2 | 2D THC cross-section and screening (about 30 runs: mix, placement, offset, cap, fracture model) | OpenGeoSys with PHREEQC | Best mixes, kinetics, permeability law, 1D seal growth rates | ≥ 70% of precipitate in the basal 100 m of zone A |
| 3 | THMC with level B stimulated; fracture growth through the cooled, sealed stress field | GEOS or MOOSE, on stage 2 permeability and stress fields | Seal geometry and properties from stage 2 | B fracture tips stay ≥ 50 m below the seal |
| 4 | 30 years of B operation: net MWe for sealed, unsealed and no-A cases; seal durability; CO₂ leakage | OpenGeoSys (+ GEOS checks) | Stage 3 fracture network | B output within 5% of no-A; leakage under 0.01%/yr |

Biochar returns in stage 2 as an optional passive layer above the seal.

## 10. Thresholds awaiting confirmation

All gate thresholds in §7.4 and §8.5 are proposals. Agents must not change them; Steve confirms or edits them here.

## 11. Open questions

1. How accurate is PHREEQC with `llnl.dat` at 25–35 MPa? (Answered by T0.4.)
2. Is there published water chemistry for Cape Station or Utah FORGE to replace the formation-water assumption?
3. Molar volumes and rate laws for slag and fly-ash glasses: which surrogates are defensible?
4. Natural vertical Darcy flux between A and B after depletion: what range is physically plausible?
5. Baseline reagent trace-metal assays (`As`, `Se`, and representative `Cr`, `V`, `Ni` where published studies quote ranges or uncertified information values; marked `kind: assumption` in `data/reagents/*.yaml` until supplier assays are supplied).
6. Which dissolution rates and reactive areas apply to the actual powders? T0.6 assigns analogues to hedenbergite, C3FH6, periclase, wüstite, akermanite, boehmite, gehlenite, sillimanite, mullite, annite and residual caustic. The larnite, lime and portlandite temperature extrapolations, smooth-grain roughness, baseline affinity exponents and low-Al basalt-glass plateau need experimental constraints. See [kinetic assumptions and sources](docs/kinetics.md).
7. What induction times and new crystal sizes apply to calcite, magnesite, quartz and chalcedony in these brines? Each phase has an uncalibrated nucleation prefactor and barrier. A fixed effective crystallite diameter relates new mass to growth area. The calcite affinity approximation, magnesite growth-temperature transfer and application of laboratory rates at reservoir pressure also require validation. These assumptions can affect the time to reach Gate 0. The opt-in carbonate growth seed (`kin.carbonate_growth_seed`, T0.10h) is an assumed virtual crystal area that keeps PHREEQC's CVODE clamp from holding new calcite and magnesite at zero; its size sensitivity is in `docs/validation/t010h.md`.
8. Baseline brine salinity, oxic dissolved oxygen content, host-rock equilibration solid-to-water ratio, and sealed-autoclave headspace volume per kilogram of water (`data/registry/fluid.yaml`): until fluid-specific site or autoclave values are fixed, Stage 0 uses a simplified 0.1 mol/kgw NaCl brine with baseline O₂ and fixed headspace/host-equilibration ratios marked `kind: assumption`.
9. Standard molar volumes for secondary smectites and C-S-H phases lacking `-Vm` in `PHREEQC_ThermoddemV1.10_15Dec2020.dat` (`Beidellite(Ca/Na/Mg)`, `Saponite(Ca/Na/Mg)`, `Nontronite(Ca)`, `Montmorillonite(HcCa)`, `Smectite(MX80)`, `Tobermorite(11A/14A)`, `Xonotlite` in `data/registry/secondary_phases.yaml`): Stage 0 uses dehydrated/crystalline literature baseline values marked `kind: assumption` pending sourced Thermoddem/Cemdata volumetric entries.
10. Trace-metal sinks (T0.10c): Dzombak & Morel (1990) hydrous-ferric-oxide site densities, surface area and 25 °C intrinsic constants are applied to newly precipitated secondary Hematite, the only secondary iron oxide that forms in the Stage 0 waste runs, at 104–222 °C without temperature correction. For Bayer red mud that Hematite is recrystallised primary goethite. Silicate competition is omitted, which overstates anion sorption. Site capacity is therefore an upper bound, but species coverage is not: reduced V (V(IV), V(III), V(II)), Cr(III) on weak sites, Cr(II), Se(−II) and As(−III) have no Dzombak & Morel constant and never sorb, and the single vanadate constant under-sorbs by its source's own account (HydroGeoLogic 1999, p. 7). Selenite and vanadate surface constants were fitted with MINTEQA2-lineage aqueous models; with Thermoddem's, selenite binds about 1.1 log units more strongly at 25 °C (narrowing to about 0 by 222 °C) and vanadate 0–1.6 log units more strongly. Sorbed Cr and V are therefore not upper bounds; sorbed As, Ni and Se are. Fe(III) oxyhydroxides transform to hematite at these temperatures, hence the hematite host. The BOF slag sensitivity rescales the sites to a hematite specific surface area of 2–90 m²/g (`trace.hematite.specific_surface_area`, 90 m²/g in the registry), a range quoted by Velarde-Apaza et al. (2025) from Benjamin et al. (1996) whose primary table was not checked.
11. Trace-metal solubility phases (T0.10g): the opt-in `trace_phases` runs allow Thermoddem's `Cr(OH)3(s)` and `Eskolaite`, and three V oxides from `llnl.dat` (`Shcherbinaite`, `Karelianite`, `V2O4`) rewritten onto VO²⁺ with llnl's own redox couples (`data/thermo/vanadium_llnl_overlay.dat`). This assumes that the two databases' VO²⁺ share standard properties; their VO²⁺/VO₂⁺ and VO²⁺/V³⁺ couples diverge by 0.4–1.6 log units at 104–222 °C. All five are equilibrium phases, so dissolved Cr and V with them are lower bounds. Their molar volumes (`sec.cr_hydroxide`, `sec.eskolaite`, `sec.shcherbinaite`, `sec.karelianite`, `sec.vanadium_dioxide`) are formula mass over a handbook density, not checked against a source.

## 12. Key references (verify each before adding to the bibliography)

- Parkhurst, D. L., & Appelo, C. A. J. (2013). PHREEQC version 3. USGS Techniques and Methods 6-A43.
- Palandri, J. L., & Kharaka, Y. K. (2004). Rate parameters of water–mineral interaction kinetics. USGS Open-File Report 2004-1068.
- Gislason, S. R., & Oelkers, E. H. (2003). Basaltic glass dissolution rates. Geochimica et Cosmochimica Acta.
- Appelo, C. A. J., Parkhurst, D. L., & Post, V. E. A. (2014). Equations for calculating hydrogeochemical reactions of minerals and gases such as CO₂ at high pressures and temperatures. Geochimica et Cosmochimica Acta.
- Charlton, S. R., & Parkhurst, D. L. (2011). Modules based on the geochemical model PHREEQC for use in scripting and programming languages. Computers & Geosciences. (IPhreeqc)
- Parkhurst, D. L., & Wissmeier, L. (2015). PhreeqcRM: a reaction module for transport simulators based on the geochemical model PHREEQC. Advances in Water Resources.
- Duan, Z., & Sun, R. (2003). CO₂ solubility in pure water and NaCl solutions. Chemical Geology.
- Plummer, L. N., & Busenberg, E. (1982). Calcite solubility, 0–90 °C, in CO₂–H₂O solutions. Geochimica et Cosmochimica Acta.
- Phillips, A. J., et al. (2016). Fracture sealing with microbially induced calcium carbonate precipitation: a field study. Environmental Science & Technology.
- LBNL Cape Station monitoring: <https://newscenter.lbl.gov/?p=57528>
- Fervo well designs: <https://www.barchart.com/story/news/3193818/fervo-energy-learning-curve-continues-on-3rd-generation-well-design-boosting-drilling-rates-by-143-since-its-first-cape-station-well>
