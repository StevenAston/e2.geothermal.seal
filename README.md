# e2.geothermal.seal

Simulation study testing whether a CO₂-cured mineral seal placed at the base of a thermally depleted Enhanced Geothermal System (EGS) zone (**A**) can prevent thermal short-circuiting into a deeper, hotter zone (**B**).

PHREEQC handles all aqueous geochemistry and reaction kinetics; Python provides orchestration, 1D heat and Darcy flow coupling, metrics, and provenance-tracked reporting.

## Setup and commands

Requires [pixi](https://pixi.prefix.dev/).

```powershell
pixi install
pixi run test
pixi run lint
pixi run format
pixi run e2seal --help
```

## Repository layout

- `SPEC.md`: scope, physics, chemistry, experiment grids, and gate definitions
- `TASKS.md`: task board and checkpoint status
- `AGENTS.md`: working rules and conventions
- `src/e2seal/`: simulation package (`src/` layout)
- `tests/`: pytest suite
- `docs/adr/`: architecture decision records

## Licences

- Source code: [MIT](LICENSE) — Copyright (c) 2026 Steven Aston
- Documentation, specifications, and reports: [CC-BY-4.0](LICENSE-docs) — Copyright (c) 2026 Steven Aston
