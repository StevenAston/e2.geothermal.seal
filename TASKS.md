# TASKS — e2.geothermal.seal

Statuses: `todo` · `doing (<agent/model>)` · `review` · `done` · `blocked (<reason>)`. Agents set `doing`, then `done` once tests and lint pass. Tasks marked **CHECKPOINT** go to `review` and wait for Steve, who alone sets them `done`. There are three checkpoints: binding, database and water properties (T0.3, T0.4); stage 0 results and preprint (T0.10, T0.11, G0); stage 1 results (T1.7, G1). Rules are in `AGENTS.md`; scope and design are in `SPEC.md`.

---

## Stage 0 — batch geochemistry (SPEC §7)

### T0.1 — Scaffold the repository
- **Depends:** —
- **Status:** done — repository scaffolded with pixi (win-64/linux-64), ruff, pytest, CLI stub, licences, ADR template, and GitHub Actions CI.
- **Spec:** §5.1, §5.5, §5.6
- **Do:** `pyproject.toml` with `[tool.pixi]` (Python ≥ 3.12; platforms `win-64`, `linux-64`; tasks `test`, `lint`, `format`), committed `pixi.lock`, `src/e2seal/` with only `__init__.py` and a minimal `cli.py` (each other module is created by the task that implements it), ruff and pytest configuration, `.gitignore` (including `results/`), GitHub Actions CI on Windows and Ubuntu using `prefix-dev/setup-pixi` (test + lint), `LICENSE` (MIT), `LICENSE-docs` (CC-BY-4.0), a stub `README.md`, `docs/adr/0000-template.md`.
- **Done when:** `pytest` and `ruff check` pass locally on Windows and in CI on both operating systems, and the Commands section of `AGENTS.md` matches reality.

### T0.2 — Parameter registry and bibliography
- **Depends:** T0.1
- **Status:** done — pydantic registry, CSL-JSON loader, e2seal validate CLI, and provenance table renderer implemented and tested.
- **Spec:** §5.3
- **Do:** pydantic models, YAML loader for `data/registry/`, CSL-JSON loader for `data/bib/references.json`, `e2seal validate`, and a helper that renders a provenance table.
- **Done when:** `validate` rejects, with a clear message, a parameter missing `unit` or `kind`; a `sourced` or `derived` parameter with no `source`; and a `source` key absent from the bibliography. Each failure case has a test.

### T0.3 — Choose the PHREEQC binding (ADR 0001) and water-property package (ADR 0003); build the engine adapter — CHECKPOINT 1
- **Depends:** T0.1
- **Status:** done — phreeqcrm 0.0.20 (IPhreeqc/PhreeqcRM) and CoolProp IF97::Water selected; ADRs 0001 and 0003 approved by Steve (PR #3).
- **Spec:** §5.1, §5.2
- **Do:** check conda-forge and PyPI availability of IPhreeqc bindings and `phreeqcrm` on `win-64` and `linux-64`; evaluate against the §5.1 criteria; write ADR 0001; choose the IAPWS-IF97 package for stage 1 and write ADR 0003; implement the IPhreeqc side of `e2seal.engine` (run input text, return tables parsed by header, record versions). The PhreeqcRM adapter is built in T1.4, but ADR 0001 must confirm it installs and imports on both platforms.
- **Done when:** Steve approves ADRs 0001 and 0003; a smoke test (calcite saturation index in pure water at 25 °C) passes on Windows and Linux and matches PHREEQC's own output to 1e-6; two worker processes run at once without interfering.

### T0.4 — Validate and choose the thermodynamic database (ADR 0002) — CHECKPOINT 1
- **Depends:** T0.2, T0.3
- **Status:** done — Thermoddem V1.10 + thermoddem_hp_co2_overlay.dat validated against Duan & Sun (2003) and Plummer & Busenberg (1982); ADR 0002 approved by Steve (PR #3).
- **Spec:** §6.1, §6.2, §11 Q1
- **Do:** check each candidate (`phreeqc.dat`, `llnl.dat`, Thermoddem) for Peng–Robinson constants on CO₂(g)/H₂O(g) and `-Vm` data; build any needed overlay in `data/thermo/` (§6.1) with provenance; compare all candidates and overlays against Duan & Sun (2003) CO₂ solubility (100–250 °C; 10, 20, 35 MPa; 0 and 1 mol/kg NaCl) and Plummer & Busenberg (1982) calcite solubility (to 90 °C). Write `docs/validation/t04.md` and ADR 0002.
- **Done when:** deviations are tabulated for every grid point; ADR 0002 records the chosen database and the pressure range it can be trusted over; Steve approves it.

### T0.5 — Reagent library
- **Depends:** T0.2, T0.4
- **Status:** done — eight reagent YAML specs, surrogate documentation, and validator implemented and tested.
- **Spec:** §6.4
- **Do:** one YAML file per reagent in `data/reagents/` (phase assemblage by mass, density, trace-element hosts, provenance), plus `docs/reagents.md` explaining every surrogate.
- **Done when:** all eight reagents in §6.4 load and validate; every phase exists in the chosen database or maps to a documented surrogate; mass fractions sum to 1 ± 0.001.

### T0.6 — Kinetic rate library
- **Depends:** T0.4, T0.5
- **Status:** done — rate-library tests passed at 25 °C and 200 °C on Windows and Ubuntu at `a169b8f`.
- **Spec:** §6.3
- **Do:** rate parameters with provenance for every reactive primary phase and for kinetic secondary precipitation of magnesite, quartz, chalcedony and calcite (with a nucleation term, §6.3); generator for PHREEQC RATES and KINETICS blocks; surface-area calculation from particle size.
- **Done when:** generated rates match hand-calculated values at 25 °C and 200 °C within 1%, and the far-from-equilibrium and near-equilibrium limits behave correctly (tests).

### T0.7 — Batch experiment builders (E0.1–E0.5)
- **Depends:** T0.3, T0.5, T0.6
- **Status:** done — batch experiment builders (E0.1–E0.5), scenarios, parallel timeout runner with alive-progress, and run manifests implemented and tested.
- **Spec:** §7.2, §5.5
- **Do:** builders that turn a scenario YAML into PHREEQC input for each experiment; example scenarios in `scenarios/stage0/`.
- **Done when:** one run of each experiment completes and writes tables plus `manifest.json` as §5.5 specifies.

### T0.8 — Stage 0 metrics
- **Depends:** T0.7
- **Status:** done — Stage 0 solid-volume, CO2 mineralisation, E0.3/E0.4 precipitated volume, pH, and trace-metal metrics implemented and tested.
- **Spec:** §7.3
- **Do:** net solid-volume change, CO₂ mineralised, pH, trace-metal concentrations, and E0.3 and E0.4 precipitated volumes.
- **Done when:** tests against hand-calculated cases pass, including full forsterite → magnesite + silica conversion (volume ratio from molar volumes) and CO₂ uptake stoichiometry.

### T0.9 — Sweep runner
- **Depends:** T0.7
- **Status:** done — scenario expansion, capped parallel sweep runner, input-hash caching, and Stage 0 sweep grids implemented and tested.
- **Spec:** §5.5
- **Do:** scenario expansion, capped process pool, result caching by input hash.
- **Done when:** a 20-run sweep uses at most half the logical CPUs by default; a rerun makes zero PHREEQC calls; results are identical with 1 worker and with N workers.

### T0.10 — Stage 0 runs and report
- **Depends:** T0.8, T0.9
- **Status:** done (set by Steve, 2026-11-28; the review moves to T0.10e) — Stage 0 sweeps (E0.1–E0.5; 905/912 completed, 7 high-T anoxic timeouts logged), Gate 0 evaluation, PNG/SVG figures, manifest traceability, and reports/stage0.md complete.
- **Spec:** §7.2–§7.5
- **Do:** run the full E0.1–E0.5 grids; write `reports/stage0.md` with figures, the Gate 0 evaluation and the provenance table.
- **Done when:** every figure traces to a run manifest, and the Gate 0 section states pass or fail against §7.4 with the supporting numbers.

### T0.10a — Find and fix the CO₂-uptake drop anomaly
- **Depends:** T0.10
- **Status:** done — PHREEQC's CVODE clamp zeroed new-phase inventories (54 of 161 kinetic E0.2 runs flagged); fixed with backward Euler, sub-intervals and a clamp guard, validated on 11 reruns (`docs/validation/t010a.md`).
- **Spec:** §7.3
- **Do:** run `e02_kinetic_grid` olivine at 477.15 K, 10 µm, anoxic reaches 0.584 t/t at 10 d but ends at 0.0589 t/t. Find the root cause (real carbonate redissolution, gas-phase exhaustion, or a parsing/unit bug). Scan every E0.2 run for CO₂ uptake falling more than 10% below its own peak and explain each case.
- **Done when:** the root cause is documented in `docs/validation/t010a.md`, fixed if it is a bug, and covered by a regression test; the scan's results are listed.

### T0.10b — Kinetic sensitivity and plausibility checks
- **Depends:** T0.10a
- **Status:** done — [77 verified cases](docs/validation/t010b.md) cover all 32 nucleation perturbations, 18 passing Class C volume pairs and matched-duration experimental controls. Early uptake needs calibration.
- **Spec:** §6.3, §7.2
- **Do:** for BOF slag, Class C ash, olivine and basalt at 150 °C and 204 °C (50 µm, anoxic), rerun E0.2 with nucleation prefactor ×10⁻² and ×10², and barrier ×0.5 and ×2. Explain why Class C passes at 50 µm but not at 10 µm or 200 µm. Compare basalt and olivine uptake against the published experimental range (Rosenbauer et al. 2012; Garcia et al. 2010) and state whether the model needs a passivation or rate correction.
- **Done when:** `docs/validation/t010b.md` tabulates how much each 2-year volume gain and CO₂ uptake moves under each perturbation, explains the Class C size result, and states a recommendation on passivation.

### T0.10c — Trace-metal sinks
- **Depends:** T0.10a
- **Status:** done — peaks with and without sinks in mol/kgw and mg/kgw from 238 of 240 runs (two stalled runs documented); oxic BOF slag Cr(VI) exceeds anoxic by >13 orders of magnitude, so oxygen-free placement is stated as a design requirement. [Report](docs/validation/t010c.md).
- **Spec:** §6.4, §7.3
- **Do:** Thermoddem V1.10 has no surface-complexation data and `phreeqc.dat` lacks Cr, V, Ni, As and Se, so build a sourced Dzombak & Morel (1990) hydrous-ferric-oxide (HFO) SURFACE overlay in `data/thermo/`, written against Thermoddem's exact aqueous master species (Cr(III) and chromate, vanadate, Ni²⁺, arsenite and arsenate, selenite and selenate). Every reaction needs provenance; species with no published HFO constants are listed, not guessed. Tie HFO site counts to **newly precipitated secondary hematite**, not to unreacted primary hematite or wüstite in the waste: Fe(III) oxyhydroxides (ferrihydrite, goethite) transform to hematite at these temperatures, so hematite is the secondary iron oxide the Stage 0 runs form. Sites at HFO density on hematite make the result an upper bound; for Bayer red mud the secondary hematite is recrystallised primary goethite, not new iron, and is flagged as such. For BOF slag only, bracket the sink with a sensitivity run whose sites scale to a hematite specific surface area (registry assumption with a cited range). Rerun the E0.5 waste cases with and without sorption; bump the engine schema version.
- **Done when:** peak concentrations are reported with and without sinks, in mol/kgw and mg/kgw (molality × molar mass; no solution-density conversion); the report states that oxygen-free placement is a design requirement for BOF slag if oxic Cr(VI) remains above the anoxic case by orders of magnitude.

### T0.10d — Retry timed-out runs
- **Depends:** T0.10a
- **Status:** done — all seven retries reached 10 simulated years with zero clamp warnings. [Run keys and validation](docs/validation/t010d.md).
- **Do:** rerun the 7 E0.2 cases that hit `PhreeqcTimeoutError` (5 basalt, 1 BOF slag, 1 Class C ash) with a longer wall-clock `timeout_s` first (it is outside the run key, so results stay comparable). Change solver controls (`cvode_steps`, `bad_step_max`, output-step density) only for a case where PHREEQC itself aborts with a CVODE step-limit error, and then only for that case, recording the change in its scenario.
- **Done when:** each case completes, or its failure is diagnosed and documented.

### T0.10f — In-run progress for kinetic runs
- **Depends:** T0.10c (requested by Steve during its rerun)
- **Status:** done — `test_engine.py` shows hooked output identical to unhooked; sweeps log step and simulated day every 30 s; CI green at `0ddf0f6`.
- **Do:** report simulated time from inside long kinetic runs. IPhreeqc `SetBasicCallback` with a `CALLBACK(SIM_TIME, STEP_NO, "progress")` line in the first RATES program (RATES runs on every CVODE evaluation; USER_PUNCH only at output rows), added by the engine at execution time after the run key is hashed, so cached results stay valid. Spawned workers forward it at most every 30 s; sweeps log it to `--log-file`.
- **Done when:** a hooked run returns output identical to an unhooked one, progress from inside steps reaches the sweep log, and CI passes.

### T0.10g — Cr/V solubility check and rate-calibration sensitivity
- **Depends:** T0.10b, T0.10c
- **Status:** done — eskolaite caps Cr(III) and V₂O₄ caps V on three 150 °C BOF slag cases (≤0.25-point volume change; 204 °C not evaluated: stalled at 2 h, and the uncapped 50 µm rerun clamped from day 191); calibration multiplier 0.027 (olivine 14 d); BOF slag passes Gate 0 at it; Class C fly ash not evaluable under calibrated rates (calcite clamp; per-phase tolerance pilot timed out). [Report](docs/validation/t010g.md)
- **Spec:** §6.3, §6.4, §7.3, §7.4
- **Do:**
    1. **Cr(III) and V solubility.** T0.10c reports about 900 mg/kgw dissolved Cr(III) under anoxic placement, which is implausible if a Cr(III) phase can precipitate. Check whether Thermoddem V1.10 (plus overlays) contains Cr(OH)₃, eskolaite (Cr₂O₃) and solubility-limiting V phases, and whether the E0.2/E0.5 runs allow them to precipitate. If they are missing or blocked, add them as a **trace-metal-only** paired sweep (like T0.10c), not as a change to the main E0.2 inputs, so main-grid run keys do not change. Confirm on 3 BOF slag cases that the change moves 2-year volume gain by under 0.5 percentage points; if it moves more, stop and report to Steve before going further.
    2. **Rate-calibration sensitivity.** T0.10b shows model uptake 2.2× (olivine, 14 d) to 3.7× (basalt, 60 d) above experiment. Find a single dissolution-rate multiplier for the primary phases that brings olivine and basalt uptake to the measured values at the experimental durations. Apply it to BOF slag and Class C fly ash at 150 and 204 °C, 50 µm, anoxic, both precipitation models, and re-evaluate the §7.4 Gate 0 criterion on those cases. These are new run keys by design; keep the case count small.
- **Long-run budget:** before starting any case, look up its prior wall time in the run index or manifests. Do not launch any case expected to exceed 2 hours without Steve's go-ahead.
- **Done when:** `docs/validation/t010g.md` reports (1) which Cr/V phases exist and are allowed, and peak Cr and V with them; (2) the calibration multiplier, its fit, and whether BOF slag and Class C fly ash still pass Gate 0 with it.

### T0.10h — Seeded secondary carbonates (calcite clamp fix)
- **Depends:** T0.10g
- **Status:** done — growth-area floor (plain seed dissolves) is a numerical device; seed default 10⁻⁶ mol/kgw (Steve). Basalt refit 0.0111 vs olivine 0.027, so calibration stays 0.027. Class C passes Gate 0 at 0.027 (0.108/0.116) but fails at 0.0111 (0.093/0.097). Steve's T0.10e scope: seed the whole kinetic E0.2 grid with a 2 h cap, keep run keys and rerun the main grid fresh. [Report](docs/validation/t010h.md)
- **Spec:** §6.3, §7.4
- **Why:** backward Euler at 10⁻⁸ mol still holds calcite at exactly zero when supersaturation builds slowly (T0.10g): basalt fit runs at multiplier ≤ 0.15, Class C fly ash at 0.027–0.13, and some main-grid kinetic E0.2 runs carrying clamp notes. Per-phase tolerances failed because PHREEQC tolerance is absolute only. Seeding secondary minerals with a tiny initial amount is standard reactive-transport practice, so growth never starts from zero.
- **Do:**
    1. Add an opt-in seed for kinetic secondary calcite and magnesite (mol per kg water, registry assumption with provenance). Its default (no seed) must leave every existing run key unchanged; test against the committed run indexes, as for `trace_phases`.
    2. **Seed-size sensitivity** at 10⁻¹⁰, 10⁻⁸ and 10⁻⁶ mol/kgw on a small set: the basalt rate-fit case (104 °C), olivine 150 °C, Class C fly ash 150 and 204 °C (50 µm, anoxic) at multipliers 1 and 0.027, and BOF slag 204 °C 50 µm. Compare with unseeded results where those are clamp-free, and record wall times. If 2-year volume gain and uptake move less than 1 percentage point and 0.01 t/t across the range, the seed is a numerical device; if they move more, nucleation genuinely controls the result. Report which.
    3. If the seed is a numerical device: redo the basalt rate fit, and evaluate Class C fly ash Gate 0 at the calibrated multiplier (0.027, or the refit value if basalt and olivine now agree).
    4. **Scope proposal for T0.10e:** list the main-grid kinetic E0.2 runs whose manifests carry clamp notes, and the prior wall time of every kinetic E0.2 case. Propose to Steve whether T0.10e applies the seed to the whole kinetic grid (new run keys for all kinetic E0.2 cases) or only to the clamp-flagged ones, with the list of cases over 2 hours that each option would rerun.
- **Long-run budget:** pilot cases capped at 1 hour; any case expected over 2 hours needs Steve's go-ahead.
- **Done when:** `docs/validation/t010h.md` reports the seed sensitivity, wall times, the basalt refit, the calibrated Class C Gate 0 result (or why it remains not evaluable), and the scope proposal; Steve has chosen the scope.

### T0.10e — Incremental rerun, reproduction check and revised Stage 0 report — CHECKPOINT 2
- **Depends:** T0.10b, T0.10c, T0.10d, T0.10g, T0.10h
- **Status:** done (set by Steve, 2026-12-06, with G0) — main grid fresh from `b02bad3` (911/912; basalt 0032 timed out, not evaluated); reproduction check 23/23 byte-identical; Gate 0 on min(kinetic, equilibrium): PASS uncalibrated (BOF slag, Class C), BOF slag and Class C pass at 0.027, Class C fails at 0.0111. [Report](docs/validation/t010e.md)
- **Spec:** §5.5, §7.3, §7.4, §7.5
- **Do:**
    1. **Dry run.** Apply Steve's T0.10h seed scope: every kinetic-precipitation case in `e02_kinetic_grid` gets the registry growth seed (`kin.carbonate_growth_seed`, 10⁻⁶ mol/kgw). Equilibrium cases get none, so the sweep expander must apply the seed axis to kinetic cases only. From a clean, committed tree, run every Stage 0 sweep **without `--force`** in dry-run mode (add one if missing) and list, per experiment, cache hits and misses.
        - **Expected misses:** every main-grid case, that is E0.1, E0.3, E0.4 and both E0.2 precipitation models. Their stored runs are at engine schema 2 and batch schema 1, from dirty tree `8cee5c9`. T0.10a's schema bumps and new scenario fields moved those keys, and its CVODE fix changed the input of every E0.2 case.
        - **T0.10c's engine bump (3 → 4) stays** (Steve, T0.10h §6): undoing it would restore only 48 schema-3 E0.2 cases and would re-key 191 later validation runs.
        - **Expected hits:** the T0.10b–T0.10h validation sweeps hit at their current keys, except their documented failures and timeouts, which are not rerun.
        - If anything else misses, explain why before running it.
    2. **Rerun the main grid fresh.** Run the main-grid misses from the clean tree, longest first under the worker cap.
        - **Kinetic E0.2 cases:** 2-hour cap per case. List timeouts for Steve and don't retry them automatically; each retry needs his approval, BOF slag and Class C first. Basalt 0032 (12,514 s unseeded) may time out; it is then marked not evaluated.
        - **E0.2 equilibrium cases:** report their expected total wall time to Steve before launching (T0.10h §6).
    3. **Reproduction check.** The whole main grid is fresh from the clean commit, so the check covers what the report takes from cache: the T0.10b–T0.10h validation runs at their current keys.
        - Force-rerun a seeded random sample of them into a scratch results folder: 5 % of each experiment, and at least 10 per experiment where that many exist. Exclude any case with a prior wall time over 1 hour.
        - Compare tables with the cached outputs and record matches and any differences in `docs/validation/t010e-repro.md`. Byte-identical output under the same run key is the provenance evidence for cached runs; do not rewrite their old manifests.
        - If any sampled case differs, stop and report to Steve.
    4. **Report.** Recompute all metrics from the run outputs (not from old summary CSVs), so post-processing changes are captured. Revise `reports/stage0.md`: gate on the minimum of kinetic and equilibrium 2-year gain (§7.4); stop calling equilibrium an upper bound on volume; give E0.3 deposits as m³/kgw and kg water per litre of pore filled; add the T0.10a–T0.10d, T0.10g and T0.10h findings, including the rate-calibration result (BOF slag and Class C fly ash) beside the uncalibrated gate result. Any kinetic run still carrying clamp notes is marked not evaluable.
- **Done when:** the run index marks every run as either fresh-from-clean-commit or cached-and-covered-by-the-reproduction-check; the reproduction check passes; the revised report and Gate 0 evaluation are complete.

### G0 — Gate 0 review (Steve) — CHECKPOINT 2 (decided before T0.11 starts)
- **Depends:** T0.10e
- **Status:** done — **GO (Steve, 2026-12-06).** BOF slag is the lead reagent (passes at every rate tested, about 56–74 % min 2-year gain). Class C fly ash is a rate-dependent secondary candidate (passes uncalibrated and at 0.027; fails at 0.0111). Class F fly ash and red mud fail standalone. SPEC §7.4 threshold confirmed as used. The 14 long BOF slag sorption runs stay covered by the E0.5 reproduction check; their reruns (T0.10i) are non-blocking.
- **Done when:** Steve records go or no-go here. No-go ends the project or triggers a rescope.

### T0.10i — Reproduction reruns of the 14 long BOF slag sorption runs (non-blocking)
- **Depends:** T0.10e
- **Status:** todo — 2 of 14 done (`e05_trace_sinks_0038` and `_bof_hematite_90_0007` rerun 2026-12-06, both byte-identical, `5e4677e`). The comparison script stops each case at 2 hours, so raise that limit for the remaining 12.
- **Do:** whenever cores are free, force-rerun the 14 E0.5 BOF slag sorption runs listed in `docs/validation/t010e-repro.md` ("Runs excluded from the sample") into a scratch folder, shortest first (`e05_trace_sinks_0038` and `_bof_hematite_90_0007` at about 1 h first), using the T0.10e comparison script. These cases are expected to exceed 2 hours; Steve approved them with G0. Blocks nothing.
- **Done when:** each rerun's outputs are compared byte for byte with the cached run and the result is added to `docs/validation/t010e-repro.md`. Any mismatch is reported to Steve.

### T0.11 — Preprint package — CHECKPOINT 2
- **Depends:** G0 (Steve's go/no-go comes before any drafting; if Gate 0 fails, Steve decides whether a negative-result preprint is written)
- **Status:** review — draft, `CITATION.cff` and `.zenodo.json` ready for Steve (PR #14); 235 tests and lint pass. Nothing uploaded to Zenodo.
- **Spec:** §5.6, §7.5
- **Do:** preprint draft in `docs/preprint/`, `CITATION.cff` (ORCID 0009-0001-0772-9932), `.zenodo.json`.
- **Done when:** Steve approves the draft for upload to Zenodo.

### T0.11a — Build the preprint with sci.pub.kit (ADR 0007)
- **Depends:** T0.11 (draft text in review), ADR 0007 (accepted 2026-12-09)
- **Status:** review — renders PDF (21 pages, two-column body, one-column appendix) and self-contained HTML on both CI runners with no kit warnings; 131 traced values; default pixi environment unchanged. Waiting for Steve's OK on the clarified done condition. (claude/opus-5.5)
- **Spec:** §5.6, §7.5; ADR 0007
- **Branch:** `cp2b-preprint`
- **Do:**
  - Add Quarto 1.11 and Node.js 26 in a separate pixi `paper` feature and environment; the default environment is unchanged.
  - Vendor the `scipub` extension at `v0.1.0` with `quarto add`; commit `_extensions/scipub/`, ignore its `node_modules/`.
  - Convert `docs/preprint/stage0-preprint.md` to `docs/preprint/paper.qmd`. Keep the wording except where the kit's checks flag it; use `ce`, `pu`, `qty` and `val` shortcodes and `[@key]` citations.
  - Add an `e2seal report preprint-values` command that writes `docs/preprint/_values.yml` (registry, run-key and hashed-file sources; assumptions also in SPEC §11) and `figure-provenance.json` (figure → run keys).
  - Replace the hand-kept appendix with `{{< provenance >}}`.
  - Add a CI job that renders PDF and HTML on Windows and Ubuntu with pinned TinyTeX and the kit's `tex-packages.txt`, `latex-auto-install:false`.
  - ~~Wire the kit's reusable `zenodo-deposit.yml` in dry-run mode only.~~ Deferred by Steve (2026-12-10) to a kit release; see Proposed and ADR 0007 decision 7.
- **Done when:** `paper.qmd` renders to PDF and HTML in CI on both platforms with no `val` errors and no bare-number or hand-written-citation warnings; every result and registry parameter in the text comes from `_values.yml`; sweep coordinates and cited literature conditions use `qty`/`num` (AGENTS.md rule 1 exemption); the only other numbers are durations (60 days, 14 days, 10 years), "1:1", "100-fold", list and experiment numbering, and identifiers (commit, versions, dates) *(wording clarified during T0.11a; needs Steve's OK)*; CI fails on any kit warning; tests cover the values command; tests and lint pass.

---

## Stage 1 — 1D column (SPEC §8)

### T1.1 — Grid and initial temperature profile
- **Depends:** G0
- **Status:** todo
- **Spec:** §8.1, §8.3
- **Done when:** tests confirm cell-size limits (1 m near the boundary, ≤ 10 m elsewhere) and the error-function profile's end temperatures and thickness.

### T1.2 — Heat solver
- **Depends:** T1.1
- **Status:** todo
- **Spec:** §8.2, §8.4
- **Done when:** maximum error against the analytic temperature-step solution is ≤ 1%, and the energy balance closes.

### T1.3 — Flow solver and permeability laws
- **Depends:** T1.1
- **Status:** todo
- **Spec:** §8.2, §8.4
- **Done when:** mass flux $\rho q$ is conserved to 1e-10 relative with density varying across the column; a hydrostatic column with zero imposed pressure difference stays static; both boundary-condition modes (prescribed pressure difference; capped prescribed flux) work; Kozeny–Carman and continuum cubic-law updates pass unit tests.

### T1.4 — Operator-split coupling through PhreeqcRM
- **Depends:** T1.2, T1.3
- **Status:** todo
- **Spec:** §5.2, §8.2, §8.4
- **Do:** build the PhreeqcRM adapter in `e2seal.engine` (initialise from templates, step concentration arrays, thread count within the worker cap).
- **Checkpoint/restart (ADR 0006, written and approved by Steve before coding):** write the full model state (PhreeqcRM chemistry plus heat, flow, porosity and permeability fields, and the time-step controller) to disk at fixed simulated-time boundaries set in the scenario. Every run is chunked at the same boundaries whether or not it is interrupted, so a resumed run cannot be told apart from an uninterrupted one. A killed run resumes from its last checkpoint. The chunk interval is part of the run key. Basis: the 2026-12-04 Stage 0 step-and-reload test (bit-exact resume; about 1e-4 relative difference from a single-pass run).
- **Done when:** a run killed mid-chunk and resumed in a new process matches an uninterrupted run byte for byte; the difference between chunked and single-pass runs is reported as a numerical uncertainty; charge balance and total H and O drift stay below a registry tolerance over 10,000 steps; L2 difference from PHREEQC's TRANSPORT block is ≤ 1% for a conservative tracer and for calcite dissolution with feedback off; the adaptive step respects Courant ≤ 1 and ≤ 1% porosity change per step.

### T1.5 — Initial and boundary conditions, stage 1 scenarios
- **Depends:** T1.4, T0.5
- **Status:** todo
- **Spec:** §8.3
- **Done when:** loading profiles, inflow (including the delayed-trigger variant) and the flux sweep are expressible as scenarios that validate; the base case runs to completion.

### T1.6 — Stage 1 metrics
- **Depends:** T1.4
- **Status:** todo
- **Spec:** §8.5
- **Done when:** harmonic-mean permeability, inlet permeability and precipitate-location metrics pass tests on synthetic profiles.

### T1.7 — Stage 1 sweeps and report — CHECKPOINT 3
- **Depends:** T1.5, T1.6, T0.9
- **Status:** todo
- **Spec:** §8.5, §8.7
- **Done when:** `reports/stage1.md` contains figures, the Gate 1 evaluation against §8.5 and the provenance table.

### G1 — Gate 1 review (Steve) — CHECKPOINT 3
- **Depends:** T1.7
- **Status:** todo
- **Done when:** Steve records go or no-go here. Go triggers a full specification of stages 2–4 (SPEC §9).

---

## Proposed

Agents add out-of-scope ideas here as one line each: what, why, which task it would touch. Steve accepts or rejects.

- T0.10b: check the magnesite (and calcite) carbonate-mechanism dissolution term at 150–222 °C. Extrapolated with E_a = 62.8 kJ/mol, it gives 0.081 mol m⁻² s⁻¹ per unit a(CO₂) at 204 °C, 4×10⁷ times the Saldi growth coefficient, which makes new-phase inventories extremely stiff near Ω = 1 (root of the T0.10a clamp; `docs/validation/t010a.md`). (T0.10a, claude/opus-5.5)
- T0.10b/T0.10e: test CVODE order 1 with a 10⁻¹² mol new-phase tolerance on real E0.2 cases. It was the only setting that cured the T0.10a fluid-only nucleation control (`docs/validation/t010a.md` §4.3), but it has not run on a real case. (T0.10a, claude/opus-5.5)
- T1.x: Stage 1 cells receive supersaturated, unseeded fluid. That is the state in which backward Euler still lost new calcite in the T0.10a control (`docs/validation/t010a.md` §4.3), so PhreeqcRM steps need the same clamp check. (T0.10a, claude/opus-5.5)
- T0.10d: add `e02_kinetic_grid_0032_basalt` to the timeout retries. At the T0.10a settings it took 12,514 s (3.5 h), beyond the 3,600 s default timeout, so it needs a longer `--timeout`. (T0.10a, claude/opus-5.5)
- T0.10c follow-up: add Swedlund & Webster (1999) HFO silicate constants (carried in `wateq4f.dat` on H4SiO4), checked against the primary paper, as a competitor. Silicate is the main anion competitor in these Si-rich runs, and leaving it out overstates As, Se and Cr(VI) sorption. (T0.10c, claude/opus-5.5)
- T0.10c follow-up: find surface constants for reduced V (V(IV)/V(III)) and weak-site Cr(III), and the missing vanadate reactions HydroGeoLogic (1999, p. 7) says are needed, so that sorbed V and Cr under anoxic placement become bounds rather than partial sinks. (T0.10c, claude/opus-5.5)
- T0.10e: explain the oxic Bayer red mud runs ending with O(0) of about 0.46 mol/kgw in both sorption arms. The dissolved O₂ is far above air saturation and may be a redox-mode artefact. (T0.10c, claude/opus-5.5)
- **Accepted by Steve 2026-12-06 for Stage 1 only (T1.4, ADR 0006); not retrofitted to Stage 0**, because re-keying every finished Stage 0 run would cost about 31+ CPU-hours for a ~1e-4 change that cannot move a Gate 0 verdict. Original note: T0.10e (Steve: decide with the T0.10e rerun, needs an ADR and a schema bump): resumable kinetic runs. Run every case step by step, DUMP all state (`*_RAW` blocks) to disk after each chunk of kinetic steps, and start the next chunk in a fresh IPhreeqc instance from that dump, whether or not the run was interrupted. A 2026-12-04 test on a real fly ash case with sorption (75 output rows) gave a bit-exact match between an uninterrupted step-and-reload run and one killed in chunk 4 and resumed in a new process. Step-and-reload differed from the current one-pass run by up to ~1e-4 relative (pH 1.8e-5, Ca 1.2e-4), so all run keys change. This is the state rebuild AGENTS.md forbids for Stage 1, so Stage 0 needs an explicit exception. (T0.10f follow-up, claude/opus-5.5)
- T0.10e: diagnose two T0.10c sorption runs that stall deterministically: `e05_trace_sinks_0177_fly_ash_c` at kinetic step 84, simulated day 1155.02 (reached in ~20 min), and `e05_trace_sinks_bof_hematite_90_0019_bof_slag` at step 71, day 79.4328 (~41 min). Simulated time did not advance for 2.5 h in instrumented reruns while CVODE kept retrying. Candidates: the overloaded tiny hematite surface (fly ash), solver controls per T0.10d's rule. (T0.10c, claude/opus-5.5)
- Repo-wide: add `.gitattributes` with `data/thermo/** -text` (or `eol=lf`). With `core.autocrlf=true`, a fresh Windows checkout writes CRLF, which changes the SHA-256 recorded in `data/thermo/README.md` and every run key. (T0.10c, claude/opus-5.5)
- Sweep runner: one shared case queue across sweeps launched together, under the same global worker cap (AGENTS.md Rule 6), keeping case IDs, run keys, report order and per-sweep accounting, with cases measured as long dispatched first. In the T0.10c rerun, 14 of 16 slots idled while two 221.5 °C BOF slag cases (~58 CPU min each) held the first sweep's barrier and 216 queued cases waited. Saving not benchmarked. (T0.10c performance review)
- Sweep runner: log timestamped case completions, errors and a periodic list of active cases with elapsed times to a file. Case progress currently goes only to stderr, so unattended runs record only sweep boundaries. (T0.10c performance review)
- Engine: before trimming output, time DB load, `RunString`, table extraction and result writing separately. Then benchmark precomputed temperature-only Arrhenius factors in isothermal inputs, checking clamp histories, warnings and two-year metrics against ADR 0005. (T0.10c performance review)
- Kinetics: the T0.10a mode-B calcite clamp is still unsolved when supersaturation builds slowly. A 10⁻¹² mol tolerance failed both globally and on calcite/magnesite only (`nucleating_tolerance_mol`; three 1-hour pilots timed out), because PHREEQC has no relative tolerance. Untested alternatives: a tiny initial calcite/magnesite inventory so growth never starts from M = 0, or rescaling the secondary inventories. Either changes run keys, so it needs Steve's decision. (T0.10g, claude/opus-5.5) — **Accepted by Steve 2026-12-05 as T0.10h (seeding).**
- T0.10e: diagnose the T0.10g trace-phase stalls at 204 °C: `e05_trace_phases_check_0002_bof_slag` (50 µm, stopped at simulated day 154 after 2 h) and `_0003_bof_slag` (200 µm, day 0.14). Their no-phase twins took about 10 min. (T0.10g, claude/opus-5.5) — Update (T0.10h): uncapped, `_0002` reached 10 years in 19,507 s, then the clamp guard rejected it (calcite at zero from day 191, SI +5.88), so it is slow and clamped, not hung. A seeded rerun would cure the clamp but takes over 2 hours, so it needs Steve's go-ahead.
- Preprint: build the Stage 0 preprint with sci.pub.kit (Quarto `scipub`, `v0.1.0`). Convert `docs/preprint/stage0-preprint.md` to `paper.qmd`, generate `_values.yml` and the figure manifest from the registry and run keys, and replace the hand-kept appendix with the generated provenance appendix. Every preprint number then traces to a source, and the PDF is ready for Zenodo. Needs ADR 0007 (`docs/adr/0007-preprint-publishing-pipeline.md`, Proposed). (T0.11 follow-up, claude/opus-5.5) — **Accepted by Steve 2026-12-09 as T0.11a (ADR 0007 accepted).**
- T0.10e: backward Euler at 10⁻⁸ mol, the T0.10a fix, still holds calcite at exactly zero when supersaturation builds slowly. Examples: every basalt fit run at multiplier ≤ 0.15, and the Class C fly ash runs at 0.027–0.13 (SI 4.7–5.3 for two years). Treat any main-grid E0.2 kinetic run whose manifest carries clamp notes as not evaluable. (T0.10g, claude/opus-5.5)
- sci.pub.kit v0.1.1: give `zenodo-deposit.yml` an input for the pixi environment (e2 keeps Quarto in `paper`, ADR 0007) and let the source archive take files outside `paper-dir` (e2's bibliography, figures and reports). Then wire e2's dry-run deposit and add `docs/preprint/zenodo.yml`. (T0.11a, claude/opus-5.5)
- sci.pub.kit: in two-column PDF, the `twocolumn.lua` filter turns tables into raw LaTeX before citeproc, so `[@key]` inside a table cell prints literally. T0.11a moved the three reference-case citations below the table as a workaround. (T0.11a, claude/opus-5.5)
- sci.pub.kit: provenance-appendix references are set in monospace without break points, so in two-column layout long locators (CSV column names with underscores) run into the next column. T0.11a puts `\onecolumn` before the appendix as a workaround. Also, plain `scipub-html` output links figures outside the project by a path that breaks under `_output/`; T0.11a sets `embed-resources: true`. (T0.11a, claude/opus-5.5)
- `e2seal report stage0`: also save figures as PDF so the preprint's LaTeX build gets vector figures (kit SPEC §12 item 4); the preprint uses the PNGs for now. (T0.11a, claude/opus-5.5)
- Preprint text (T0.11 wording): §2.2 says "24 red mud runs" were flagged for ionic strength above 1 mol/kg. That counts E0.2 kinetic runs only, as `reports/stage0.md` §4 does; E0.1 has another 47 of 63 red mud runs above the limit. (T0.11a, claude/opus-5.5)
