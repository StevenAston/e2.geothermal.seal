# ADR 0001 — PHREEQC Python Bindings (IPhreeqc & PhreeqcRM)

- **Status:** Proposed (Checkpoint 1 review)
- **Date:** 2026-11-28
- **Task:** T0.3
- **Owner:** Steven Aston

## Context

`SPEC.md` §5.1–§5.2 requires driving USGS PHREEQC 3 from Python 3.12 on both `win-64` and `linux-64` via:

1. A stateless **batch interface** for Stage 0 (`IPhreeqc`), accepting raw PHREEQC input text generated from templates and returning `SELECTED_OUTPUT` tables parsed strictly by header name.
2. A stateful **reaction-module interface** for Stage 1 (`PhreeqcRM`), holding per-cell chemical state across operator-split time steps without rebuilding solution or kinetic blocks from text (built in T1.4; install and import verified in T0.3).

All candidates were evaluated against §5.1 criteria: runs on Windows 11 and Linux (`win-64`/`linux-64`, preferring `conda-forge`), accepts raw PHREEQC input strings, supports `KINETICS`/`RATES` and `SELECTED_OUTPUT`, isolates independent instances per worker process, and carries a maintained permissive licence compatible with `e2seal`'s MIT code licence (§5.6).

## Candidates evaluated

| Candidate | Version & channel | Licence | Platforms (`win-64` / `linux-64`) | Verdict |
| --- | --- | --- | --- | --- |
| **`phreeqcrm`** (USGS official SWIG/C++ module) | `0.0.20` (`conda-forge`) | `BSD-3-Clause AND LicenseRef-USGS-Public-Domain` | Both (`win-64`, `linux-64`), Python 3.12 | **Selected (both interfaces)** |
| **`phreeqpy`** | `0.4.0` (`conda-forge`), `0.6.0` (PyPI) | `BSD-3-Clause` | **Fails out-of-the-box:** conda-forge omits `IPhreeqc.dll` on Windows (`FileNotFoundError`) and checks `sys.platform == 'linux2'` on Linux; PyPI wheel omits binaries | Rejected |
| **`IPhreeqcPy`** | `2026.0.2` (PyPI) | `LGPL-3.0` | PyPI wheels (`win_amd64`, `manylinux2014_x86_64`) | Rejected: PyPI-only and copyleft (`LGPL-3.0`) rather than permissive `conda-forge` |
| **`phreeqpython`** | `1.6.2` (PyPI) | `Apache-2.0` | PyPI wheels (`win_amd64`, `manylinux`) | Rejected: wraps the `VIPhreeqc` fork with a custom OO API rather than stock USGS PHREEQC 3 |

Inspection of the installed `conda-forge` `phreeqcrm` (`0.0.20`) shared library (`_phreeqcrm`) confirmed that it compiles and exports the full USGS `IPhreeqc` C API (`CreateIPhreeqc`, `DestroyIPhreeqc`, `GetVersionString`, `LoadDatabaseString`, `RunString`, `SetOutputStringOn`, `GetOutputString`, `GetSelectedOutputCount`, `GetNthSelectedOutputUserNumber`, `SetCurrentSelectedOutputUserNumber`, `GetSelectedOutputRowCount`, `GetSelectedOutputColumnCount`, `GetSelectedOutputValue`) alongside the `PhreeqcRM` SWIG interface.

## Decision

1. **Single compiled PHREEQC dependency:** Use **`phreeqcrm` (`>=0.0.20,<0.0.21`)** from `conda-forge` on both `win-64` and `linux-64`. Remove `phreeqpy`.
2. **Stage 0 (`IPhreeqc`) adapter in `e2seal.engine`:** Bind directly via Python's standard-library `ctypes` to the `IPhreeqc` C API exported by `phreeqcrm._phreeqcrm.__file__`. Each invocation creates an isolated `IPhreeqc` instance, loads database + optional overlay bytes via `LoadDatabaseString`, executes raw PHREEQC input, parses every `SELECTED_OUTPUT` block strictly by column header name, and destroys the instance in a `finally` block.
3. **Stage 1 (`PhreeqcRM`) adapter (implemented in T1.4):** Use `phreeqcrm.PhreeqcRM` from the same package, capping its OpenMP thread count to `default_worker_count() = max(1, floor(0.5 × logical CPUs))` (`SPEC.md` §5.5, `AGENTS.md` Rule 6).
4. **Thermodynamic databases:** Vendor verified USGS / BRGM `.dat` files under `data/thermo/` with documented provenance and SHA-256 hashes rather than relying on wheel-bundled copies.

## Consequences

- **Positive:** Zero LGPL or PyPI-only native wheels; Stage 0 batch runs and Stage 1 reactive transport run on the exact same USGS PHREEQC 3 C++ library version (`3.0.0-0-x64` API / `phreeqcrm 0.0.20`), eliminating database/parser drift between stages.
- **Positive:** Windows `spawn` multiprocessing works cleanly because each worker imports `e2seal.engine` independently and allocates a fresh `IPhreeqc` instance ID per job.
- **Trade-off:** Updating `phreeqcrm` requires checking that the `IPhreeqc` C symbols remain exported by `_phreeqcrm`, covered directly by the `tests/test_engine.py` smoke suite on both Windows and Ubuntu CI.
- **Revisit if:** A future `conda-forge` update stops exporting `IPhreeqc` C symbols from `_phreeqcrm` (mitigated by swapping only the internal loader in `e2seal.engine`, per `SPEC.md` §5.2).
