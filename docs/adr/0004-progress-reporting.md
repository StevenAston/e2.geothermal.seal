# ADR 0004 — Progress Reporting for Multi-Case and Sweep Runs

- **Status:** Accepted (approved by Steven Aston during T0.7)
- **Date:** 2026-11-28
- **Task:** T0.7
- **Owner:** Steven Aston

## Context

Stage 0 batch sweeps (`SPEC.md` §7.2) and multi-scenario CLI invocations dispatch tens to hundreds of independent IPhreeqc runs concurrently across capped worker processes. Interactive users need live elapsed-time, completion-rate, and ETA feedback without corrupting non-TTY CI logs or adding copyleft/unmaintained dependencies (`SPEC.md` §5.1, §5.6).

## Candidates evaluated

| Candidate | Version & channel | Licence | Platforms | Features & behaviour | Verdict |
| --- | --- | --- | --- | --- | --- |
| **`alive-progress`** | `3.3.0` (`conda-forge`) | **MIT** | `noarch` (Python >=3.10) | Live throughput/ETA bar, clean non-TTY fallback, animated spinner, thread/callback updates | **Selected (primary)** |
| **`progiter`** | pure Python fallback | **Apache-2.0** | `noarch` | Minimal zero-magic progress iteration fallback when `alive-progress` is unavailable | **Fallback 1** |
| **`tqdm`** | optional fallback | **MIT / MPL-2.0** | `noarch` | Widely available terminal bar fallback | **Fallback 2** |

## Decision

Adopt **`alive-progress` (`>=3.1`, MIT licence)** from `conda-forge` as the primary progress-reporting dependency in `pyproject.toml`. Wrap all progress display inside `src/e2seal/progress.py` (`progress_bar`), resolving backends at runtime in strict order **`alive_progress` -> `progiter` -> `tqdm` -> silent no-op**, with automatic TTY-safe configuration and explicit opt-out (`disable=True` / CLI `--no-progress`).

## Consequences

- **Positive:** Fully MIT-compatible `noarch` dependency across both Windows and Linux with rich ETA diagnostics for long geochemical sweeps.
- **Positive:** Isolating progress rendering in `e2seal.progress` keeps solver modules (`engine`, `batch`, `sweep`) independent of UI formatting libraries and preserves testability of all fallback paths.
- **Revisit if:** Terminal multiplexed logging in HPC batch queues requires structured JSON progress lines instead of carriage-return progress output (controlled by `--no-progress`).
