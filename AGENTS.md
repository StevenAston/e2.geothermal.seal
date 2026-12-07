# AGENTS.md — e2.geothermal.seal

Python 3.12 simulation study of a CO₂-cured mineral seal between stacked EGS reservoirs. PHREEQC (via IPhreeqc) does all chemistry; Python does orchestration, 1D heat and flow, metrics and reports.

- `SPEC.md` is the source of truth for scope, design and done conditions.
- `TASKS.md` is the task board.

## Commands

- Install: `pixi install`
- Test: `pixi run test`
- Lint and format: `pixi run lint` and `pixi run format`
- CLI: `pixi run e2seal --help`

## Workflow

1. Read the `SPEC.md` sections your task cites, and your task in `TASKS.md`, before writing anything.
2. Take only a task whose dependencies are `done`. Set its status to `doing (<agent/model>)`.
3. Meet the task's "Done when" condition and run tests and lint. Then:
    - **Ordinary task:** set `done` with a one-line note, and carry on to the next unblocked task.
    - **Checkpoint task** (marked **CHECKPOINT** in `TASKS.md`): set `review`. If the next unblocked task belongs to the **same** checkpoint and depends only on tasks in `done` or in that checkpoint's `review`, continue into it (e.g. T0.3 → T0.4). Otherwise stop. Only Steve sets checkpoint tasks to `done`.
    - **Exception:** never start T0.11 until Steve has recorded the G0 decision. Results must be judged before the preprint is drafted.

## Git

1. **One branch per checkpoint:** `cp1-foundation` (T0.1–T0.4), `cp2-stage0` (T0.5–T0.10, G0), `cp2b-preprint` (T0.11), `cp3-stage1` (T1.1–T1.7, G1). Create it from the latest `main` when the checkpoint's first task starts.
2. **Commit per task**, message beginning with the task ID: `T0.2: parameter registry and validator`.
3. **Push after every commit** so GitHub Actions runs on Windows and Ubuntu. A task is not done until CI passes on its last commit.
4. **Open a draft pull request** to `main` when the branch is created; mark it ready at the checkpoint. Reason: the pull request is Steve's checkpoint review.
5. **Never push to `main`, merge, rebase shared history or force-push.** Steve merges.
4. Put out-of-scope ideas in the **Proposed** section of `TASKS.md`. Do not implement them.

## Mandatory rules

1. **No bare numeric parameters in code.** Every input goes through the registry (`data/registry/`) with provenance. Exempt: CODATA constants, numerical tolerances, sweep coordinates and numerical controls, which go in pydantic scenario configs instead (SPEC §5.3). Reason: the preprint must trace every physical number without the registry filling up with solver settings.
2. **Never invent a source.** An unsourced value gets `kind: assumption` and a line in SPEC §11. Reason: fabricated citations sink the project's credibility.
3. **SI everywhere except inside `e2seal.engine`.** Convert to PHREEQC's units (°C, atm, mol/kgw) only there. Reason: unit slips are the likeliest silent bug.
4. **Stay inside your task's scope.** Do not edit unrelated files, even to improve them. Reason: each task's diff must be reviewable on its own.
5. **No new runtime dependency or architecture change without an ADR** in `docs/adr/` that Steve has approved.
6. **Cap parallelism.** Default workers = `max(1, floor(0.5 × logical CPUs))`. Reason: this runs on Steve's working machine.
7. **Deterministic runs.** No unseeded randomness; outputs are keyed by the run key in SPEC §5.5. Bump the engine/solver schema version whenever a change alters what a run computes.
8. **Do not commit `results/`.** Commit only `reports/`, docs and small test fixtures.
9. **Do not change gate thresholds** marked PROPOSED in `SPEC.md` §7.4 and §8.5. Only Steve edits them.
10. **Write tests from the done condition, not from your implementation.** Separate test authorship is preferred but not mandatory.

## Conventions

- Create a module in the task that implements and tests it; do not add empty stubs ahead of time.
- Canadian English in docs and reports; SI units, with Imperial in parentheses only where it helps a reader.
- Type hints throughout; pydantic for configuration and registry models.
- Reports are Markdown with PNG and SVG figures; each report ends with a provenance table.
- PHREEQC input is generated from templates in `src/e2seal/templates/`; never hand-edit generated input.
- Run multi-case PHREEQC diagnostic probes in parallel via `e2seal.engine.run_phreeqc_parallel` (capped at `max(1, floor(0.5 × logical CPUs))`) with a per-case `timeout_s`, so a stiff CVODE case fails fast instead of blocking subsequent cases.
- Use `e2seal.progress.progress_bar` (`alive-progress` → `progiter` → `tqdm` fallback order; see `docs/adr/0004-progress-reporting.md`) for progress indication on multi-case and sweep runs.

## Known pitfalls

- **Dependencies go through pixi**: add with `pixi add` (conda-forge) or `pixi add --pypi` only when conda-forge lacks the package; never `pip install` into the environment. Commit `pixi.lock`.
- **PHREEQC units**: temperature in °C, pressure in atm, concentrations in mol/kgw by default. Convert at the engine boundary.
- **Pressure dependence**: `llnl.dat` carries limited pressure corrections; trust nothing above about 10 MPa until T0.4 has validated it.
- **SELECTED_OUTPUT columns** change with the input; parse by header name, never by position.
- **Windows multiprocessing** uses spawn: worker functions must be top-level and picklable, and each worker loads its own IPhreeqc instance.
- **IPhreeqc library path** differs between Windows and Linux; resolve it in `e2seal.engine` only.
- **Equilibrium precipitation overstates sealing**: magnesite, quartz and chalcedony precipitate kinetically (SPEC §6.3); equilibrium runs are a paired comparison, not an upper bound on volume, and Gate 0 uses the minimum of the two (SPEC §7.4). Never use a fixed saturation-index offset to stand in for nucleation.
- **Stock databases may treat CO₂ as an ideal gas** at high pressure: check Peng–Robinson constants and `-Vm` data before trusting any run above 10 MPa (SPEC §6.1).
- **Stage 1 chemistry is stateful in PhreeqcRM**: never rebuild solution or kinetic state from text between ordinary time steps (it causes drift). The one exception is the exact checkpoint/restart of ADR 0006 (T1.4): full state is dumped at fixed simulated-time boundaries, every run is chunked at the same boundaries whether or not it is interrupted, and a resumed run must match an uninterrupted one exactly.
- **Dolomite** is kinetically inhibited at these temperatures; it is suppressed by default (SPEC §6.3).

## Related documentation

- `SPEC.md`: scope, design, experiments, gates
- `TASKS.md`: task board
- `docs/adr/`: architecture decisions
