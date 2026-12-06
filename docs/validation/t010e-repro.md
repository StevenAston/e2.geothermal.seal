# T0.10e — Reproduction check of cached validation runs

**Result: pass.** All 23 sampled cached runs reproduce byte for byte under the same run key, and so do the 2 excluded runs over 1 hour that Steve asked to have rerun.

**Why:** the T0.10e main grid (E0.1–E0.4) is fresh from clean commit `b02bad3` ([t010e.md](t010e.md) §2). What `reports/stage0.md` still takes from cache are the T0.10b–T0.10h validation runs at their current keys. This check covers them.

## Method

Script: [t010e_repro.py](t010e_repro.py), run from clean commit `9f314cd`, then `--compare-only` after the comparison fix below.

**Population:** every cache hit of a non-main-grid Stage 0 sweep in the step 1 dry run: 96 E0.2 runs and 241 E0.5 runs. The population, with each run's sample flag and outcome, is in [t010e-repro.csv](t010e-repro.csv). The run index of `reports/stage0.md` reads it.

**Sample:**
- 5 % of each experiment, and at least 10 where that many exist: 10 of 96 E0.2 runs and 13 of 241 E0.5 runs.
- Seeded random draw (`random.Random("20261205-<experiment>")`) from the eligible runs.
- Eligible means a logged wall time of 1 hour or less. A run with no logged wall time would have counted as over the limit, but every run had one.

**Rerun:** each sampled run was force-rerun into `results/t010e/repro` on 7 workers, which took 51 minutes.

**Comparison:**
- Every output file (`input.pqi`, `selected_output.csv`, `selected_output.parquet`, and the `trace_metals` files for E0.5) must be byte-identical.
- The manifest must match apart from `git_commit` and `git_dirty`.
- Old manifests are not rewritten.

## Comparison fix

**First pass:** all 23 cases had byte-identical output files. 17 manifests nonetheless differed in `scenario`, by fields absent from the old manifest:

| Cases | Fields absent from the cached manifest, present in the rerun |
| ---: | --- |
| 4 (E0.2) | `carbonate_seed_mol_per_kgw: null`, `nucleating_tolerance_mol: null` |
| 13 (E0.5) | the same two, plus `primary_rate_multiplier: 1.0` and `trace_phases: false` |

**Why they differ:** these scenario fields were added by T0.10g and T0.10h after those runs were cached. Each sits at its default in `batch.KEY_NEUTRAL_DEFAULTS`, which the run key leaves out so that adding a field does not re-key older runs.

**Fix:** the comparison now drops scenario fields equal to their key-neutral default before comparing. Nothing else was relaxed.

## Result

All 23 sampled cases match:

| Experiment | Scenario | Run key | Prior wall (s) | Files byte-identical | Manifest |
| --- | --- | --- | ---: | --- | --- |
| E0.2 | `e02_seed_fly_ash_c_0005_fly_ash_c` | `eee28dbfba7e` | 150 | yes (3) | same |
| E0.2 | `e02_seed_basalt_0003_basalt` | `7b3f476c5505` | 513 | yes (3) | same |
| E0.2 | `e02_rate_fit_basalt_0002_basalt` | `9e78a1a2a92a` | 28 | yes (3) | same |
| E0.2 | `e02_rate_fit_olivine_0000_olivine` | `14a9f3f1900f` | 148 | yes (3) | same |
| E0.2 | `e02_rate_fit_basalt_0005_basalt` | `12aa625a6fd0` | 194 | yes (3) | same |
| E0.2 | `e02_rate_fit_basalt_seeded_0007_basalt` | `c1774a28a436` | 130 | yes (3) | same |
| E0.2 | `e02_seed_fly_ash_c_0000_fly_ash_c` | `744064e98311` | 372 | yes (3) | same |
| E0.2 | `e02_seed_olivine_0006_olivine` | `3fcc1e762402` | 382 | yes (3) | same |
| E0.2 | `e02_rate_fit_basalt_seeded_0000_basalt` | `b1c4c53f74c2` | 26 | yes (3) | same |
| E0.2 | `e02_rate_calibration_0020_fly_ash_c` | `997140e104cb` | 1029 | yes (3) | same |
| E0.5 | `e05_trace_sinks_0137_fly_ash_f` | `ccdd4ffd4b60` | 378 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0145_fly_ash_c` | `27dff0a41cac` | 420 | yes (5) | same |
| E0.5 | `e05_trace_sinks_bof_hematite_90_0016_bof_slag` | `b9fc812b5b69` | 848 | yes (5) | same |
| E0.5 | `e05_trace_sinks_bof_hematite_90_0008_bof_slag` | `fa9e34b1de43` | 1271 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0081_bayer_red_mud` | `b5c1ce8c0b91` | 337 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0095_bayer_red_mud` | `cc6f553c574b` | 439 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0022_bof_slag` | `5b421fc3491d` | 624 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0118_fly_ash_f` | `53057a5ab056` | 40 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0165_fly_ash_c` | `768e021fbb48` | 288 | yes (5) | same |
| E0.5 | `e05_trace_sinks_bof_hematite_90_0018_bof_slag` | `36030bcd729b` | 2243 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0080_bayer_red_mud` | `b41765528f4f` | 161 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0179_fly_ash_c` | `3986a490ba73` | 327 | yes (5) | same |
| E0.5 | `e05_trace_sinks_0112_fly_ash_f` | `085e57129f6f` | 125 | yes (5) | same |

## Runs excluded from the sample

The sample rule excludes cases with a prior wall time over 1 hour. 14 E0.5 runs fell under it, all BOF slag sorption runs from T0.10c, at 3,624–20,424 s.

They are in the E0.5 population and are marked covered in the run index on the strength of the experiment-level check.

**Rerun at Steve's request:** the two shortest, `e05_trace_sinks_0038_bof_slag` and `e05_trace_sinks_bof_hematite_90_0007_bof_slag`. Both were force-rerun into `results/t010e/repro` from clean commit `051a814` with the same rerun and comparison code, taking 69 minutes on 2 workers. Both match:

| Experiment | Scenario | Run key | Prior wall (s) | Files byte-identical | Manifest |
| --- | --- | --- | ---: | --- | --- |
| E0.5 | `e05_trace_sinks_0038_bof_slag` | `5e78dab328f8` | 3624 | yes (5) | same |
| E0.5 | `e05_trace_sinks_bof_hematite_90_0007_bof_slag` | `36520394418a` | 3649 | yes (5) | same |

These two are not in the seeded sample, so [t010e-repro.csv](t010e-repro.csv), which records that sample, still lists them as not sampled. The other 12 remain covered by the experiment-level check alone.

| Scenario | Run key | Prior wall (s) | Rerun |
| --- | --- | ---: | --- |
| `e05_trace_sinks_0026_bof_slag` | `7c7f00a3036f` | 7,620 | — |
| `e05_trace_sinks_0027_bof_slag` | `4f28af2c65ed` | 16,583 | — |
| `e05_trace_sinks_0031_bof_slag` | `74b6e7f4997f` | 3,698 | — |
| `e05_trace_sinks_0035_bof_slag` | `2582599f8648` | 6,839 | — |
| `e05_trace_sinks_0038_bof_slag` | `5e78dab328f8` | 3,624 | matched |
| `e05_trace_sinks_0039_bof_slag` | `fbb489637d63` | 12,867 | — |
| `e05_trace_sinks_0043_bof_slag` | `ed4ebf9bc1bd` | 11,375 | — |
| `e05_trace_sinks_0047_bof_slag` | `dbc2c8cdbc27` | 18,179 | — |
| `e05_trace_sinks_bof_hematite_2_0007_bof_slag` | `be3623295667` | 15,037 | — |
| `e05_trace_sinks_bof_hematite_2_0013_bof_slag` | `373e91081775` | 18,432 | — |
| `e05_trace_sinks_bof_hematite_2_0019_bof_slag` | `775221ce45dc` | 10,826 | — |
| `e05_trace_sinks_bof_hematite_2_0021_bof_slag` | `263656c59b54` | 6,406 | — |
| `e05_trace_sinks_bof_hematite_90_0007_bof_slag` | `36520394418a` | 3,649 | matched |
| `e05_trace_sinks_bof_hematite_90_0013_bof_slag` | `0876cf153ac6` | 20,424 | — |

## Provenance

| Item | Value |
| --- | --- |
| Rerun commit | `9f314cd` (clean); the 2 excluded runs from `051a814` (clean) |
| Rerun outputs | `results/t010e/repro/stage0/<scenario>/<run key>/` (not committed) |
| Logs | `results/t010e/repro.out`, `results/t010e/repro_compare.out`, `results/t010e/repro_extra.out` |
| Population | [t010e-repro.csv](t010e-repro.csv), 337 runs |
