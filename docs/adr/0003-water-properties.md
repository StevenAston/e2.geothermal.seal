# ADR 0003 — IAPWS-IF97 Water-Property Package

- **Status:** Proposed (Checkpoint 1 review)
- **Date:** 2026-11-28
- **Task:** T0.3
- **Owner:** Steven Aston

## Context

Stage 1 (`SPEC.md` §8.2) solves 1D steady mass-flux Darcy flow ($\partial(\rho q)/\partial z = 0$) and implicit finite-volume heat transport across 40–250 °C (313.15–523.15 K) and 15–35 MPa using IAPWS-IF97 water density $\rho(T, P)$, dynamic viscosity $\mu(T, P)$, and thermal properties. `SPEC.md` §5.1 requires a maintained package available on `win-64` and `linux-64` with a permissive licence compatible with `e2seal`'s MIT licence (§5.6).

## Candidates evaluated

| Candidate | Version & channel | Licence | Platforms | IAPWS-IF97 support & speed | Verdict |
| --- | --- | --- | --- | --- | --- |
| **`coolprop`** | `8.0.0` (`conda-forge`) | **MIT** | `win-64`, `linux-64` (Python 3.12) | Native C++ `IF97::Water` backend (fast, high-accuracy IAPWS-IF97 plus `HEOS::Water` reference) | **Selected** |
| **`iapws`** | `1.5.5` (`conda-forge`) | **`GPL-3.0-or-later`** | `noarch` | Pure Python `IAPWS97` | **Rejected:** strong copyleft licence incompatible with MIT project licence (§5.1, §5.6) |

## Decision

Adopt **`coolprop` (`>=8.0.0,<9`, MIT licence)** from `conda-forge`, using the `IF97::Water` backend (`CoolProp.CoolProp.PropsSI`) for Stage 1 fluid density, viscosity, and heat-capacity/conductivity evaluations (in strict SI units: `T` in K, `P` in Pa).

## Consequences

- **Positive:** Fully MIT-compatible dependency stack on both Windows and Linux with compiled C++ performance for multi-cell Stage 1 time-stepping loops.
- **Positive:** Also provides IAPWS-95 (`HEOS::Water`) saturation vapour pressure $P_{\mathrm{H_2O}}^{\mathrm{sat}}(T)$ for high-$T$ $\mathrm{CO_2}$–$\mathrm{H_2O}$ fugacity validation in `T0.4`.
- **Trade-off:** Larger binary wheel (~8.7 MiB) than pure-Python `iapws`, negligible within the `pixi` environment.
- **Revisit if:** `IF97::Water` encounters near-critical discontinuities (outside our 40–250 °C, 15–35 MPa subcritical liquid regime).
