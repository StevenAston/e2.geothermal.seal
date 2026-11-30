# ADR 0005 — Preserve secondary mineral inventories in Stage 0

- **Status:** Accepted
- **Date:** 2026-11-29
- **Task:** T0.10a, T0.10d
- **Owner:** Steven Aston

## Context

In E0.2 case 0072, PHREEQC removed 12 mol of newly formed magnesite in a single reporting interval. Once the inventory reached zero, growth stopped despite supersaturation. Shortening the time intervals while keeping the default CVODE order corrected 0072 but still lost carbonate in four basalt cases at 104 °C. The solver comparison and run keys are in [the T0.10a validation](../validation/t010a.md).

## Decision

Use the validated T0.10a settings for Stage 0 kinetic secondaries. Limit CVODE to first-order backward Euler and subdivide the integration grid at ten steps per time decade. Check inventories at every internal time point before selecting the requested output rows. Reject a material loss and record smaller losses and suspected hidden losses in the manifest.

## Consequences

The 11 production validation cases retained carbonate. Case 0072 took about nine times its previous runtime. Basalt 0032 took 12,514 s. Slow-case retries can use a longer per-case wall-clock limit with the same run key.

A faster solver setting can replace this one after it reproduces the inventory histories and two-year metrics on the documented failure cases. The unseeded, supersaturated calcite control remains an open question for Stage 1. The Stage 0 report must identify clamp warnings when interpreting the full rerun.
