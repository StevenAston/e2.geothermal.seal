# AGENTS.md — e2.geothermal.seal

Python 3.12 simulation study of a CO₂-cured mineral seal between stacked EGS reservoirs. PHREEQC (via IPhreeqc) does all chemistry; Python does orchestration, 1D heat and flow, metrics and reports.

- `SPEC.md` is the source of truth for scope, design and done conditions.
- `TASKS.md` is the task board.

## Commands

To be confirmed when T0.1 closes; update this section in that task.

- Install: `pixi install`
- Test: `pixi run test`
- Lint and format: `pixi run lint` and `pixi run format`
- CLI: `pixi run e2seal --help`

## Workflow

1. Read the `SPEC.md` sections your task cites, and your task in `TASKS.md`, before writing anything.
2. Take only a task whose dependencies are `done`. Set its status to `doing (<agent/model>)`.
3. Meet the task's "Done when" condition, run tests and lint, then set status to `review` with a one-line note. Steve moves tasks to `done`.
4. Put out-of-scope ideas in the **Proposed** section of `TASKS.md`. Do not implement them.

## Mandatory rules

1. **No bare numeric parameters in code.** Every input goes through the registry (`data/registry/`) with provenance. Exempt: CODATA constants and numerical tolerances. Reason: the preprint must trace every number.
2. **Never invent a source.** An unsourced value gets `kind: assumption` and a line in SPEC §11. Reason: fabricated citations sink the project's credibility.
3. **SI everywhere except inside `e2seal.engine`.** Convert to PHREEQC's units (°C, atm, mol/kgw) only there. Reason: unit slips are the likeliest silent bug.
4. **Stay inside your task's scope.** Do not edit unrelated files, even to improve them. Reason: Steve reviews each task as a unit.
5. **No new runtime dependency or architecture change without an ADR** in `docs/adr/` that Steve has approved.
6. **Cap parallelism.** Default workers = `max(1, floor(0.5 × logical CPUs))`. Reason: this runs on Steve's working machine.
7. **Deterministic runs.** No unseeded randomness; outputs are keyed by input hash.
8. **Do not commit `results/`.** Commit only `reports/`, docs and small test fixtures.
9. **Do not change gate thresholds** marked PROPOSED in `SPEC.md` §7.4 and §8.5. Only Steve edits them.
10. **Write tests from the done condition, not from your implementation.** Separate test authorship is preferred but not mandatory.

## Conventions

- Canadian English in docs and reports; SI units, with Imperial in parentheses only where it helps a reader.
- Type hints throughout; pydantic for configuration and registry models.
- Reports are Markdown with PNG and SVG figures; each report ends with a provenance table.
- PHREEQC input is generated from templates in `src/e2seal/templates/`; never hand-edit generated input.

## Known pitfalls

- **Dependencies go through pixi**: add with `pixi add` (conda-forge) or `pixi add --pypi` only when conda-forge lacks the package; never `pip install` into the environment. Commit `pixi.lock`.
- **PHREEQC units**: temperature in °C, pressure in atm, concentrations in mol/kgw by default. Convert at the engine boundary.
- **Pressure dependence**: `llnl.dat` carries limited pressure corrections; trust nothing above about 10 MPa until T0.4 has validated it.
- **SELECTED_OUTPUT columns** change with the input; parse by header name, never by position.
- **Windows multiprocessing** uses spawn: worker functions must be top-level and picklable, and each worker loads its own IPhreeqc instance.
- **IPhreeqc library path** differs between Windows and Linux; resolve it in `e2seal.engine` only.
- **Equilibrium precipitation overstates sealing**; always report kinetic runs beside equilibrium runs.
- **Dolomite** is kinetically inhibited at these temperatures; it is suppressed by default (SPEC §6.3).

## Related documentation

- `SPEC.md`: scope, design, experiments, gates
- `TASKS.md`: task board
- `docs/adr/`: architecture decisions
