"""Command-line interface for e2seal."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

import typer

from e2seal import __version__
from e2seal.batch import (
    DEFAULT_BATCH_TIMEOUT_S,
    BatchRunResult,
    BatchScenarioError,
    build_batch_experiment,
    load_stage0_scenario,
    run_batch_scenarios,
)
from e2seal.engine import PhreeqcExecutionError, resolve_thermo_database
from e2seal.preprint import PreprintValuesError, write_figure_manifest, write_preprint_values
from e2seal.reagents import ReagentLibrary, load_and_validate_reagents
from e2seal.registry import RegistryValidationError, load_and_validate
from e2seal.report import render_stage0
from e2seal.sweep import (
    BatchSweepError,
    dry_run_stage0_sweeps,
    load_stage0_sweep,
    run_stage0_sweeps,
    validate_stage0_sweep,
)

DEFAULT_DB_NAME = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
DEFAULT_OVERLAY_NAME = "thermoddem_hp_co2_overlay.dat"

app = typer.Typer(
    name="e2seal",
    no_args_is_help=True,
    help="Simulation study of a CO2-cured mineral seal between stacked EGS reservoirs.",
)
batch_app = typer.Typer(
    name="batch",
    no_args_is_help=True,
    help="Stage 0 batch geochemistry experiments (E0.1-E0.5).",
)
app.add_typer(batch_app, name="batch")
report_app = typer.Typer(
    name="report",
    no_args_is_help=True,
    help="Generate evaluation reports and figures from completed simulation sweeps.",
)
app.add_typer(report_app, name="report")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"e2seal {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show the e2seal version and exit.",
        ),
    ] = False,
) -> None:
    """Root command for e2seal."""


@app.command()
def validate(
    registry_dir: Annotated[
        Path,
        typer.Option(
            "--registry-dir",
            help="Directory containing parameter registry YAML files.",
        ),
    ] = Path("data/registry"),
    bib: Annotated[
        Path,
        typer.Option(
            "--bib",
            help="Path to CSL-JSON bibliography file.",
        ),
    ] = Path("data/bib/references.json"),
    reagents_dir: Annotated[
        Path | None,
        typer.Option(
            "--reagents-dir",
            help="Directory containing reagent YAML specifications.",
        ),
    ] = None,
    scenarios_dir: Annotated[
        Path | None,
        typer.Option(
            "--scenarios-dir",
            help="Directory containing Stage 0 scenario YAML files.",
        ),
    ] = None,
) -> None:
    """Validate parameter registry, reagent specs, and Stage 0 scenarios."""
    try:
        registry, bibliography = load_and_validate(registry_dir, bib)
        default_reagents = Path("data/reagents")
        target_reagents: Path | None = reagents_dir
        if (
            target_reagents is None
            and registry_dir.resolve() == Path("data/registry").resolve()
            and bib.resolve() == Path("data/bib/references.json").resolve()
            and default_reagents.is_dir()
        ):
            target_reagents = default_reagents

        reagent_lib: ReagentLibrary | None = None
        reagent_msg = ""
        if target_reagents is not None:
            require_all = target_reagents.resolve() == default_reagents.resolve()
            reagent_lib = load_and_validate_reagents(
                target_reagents,
                bibliography,
                resolve_thermo_database(DEFAULT_DB_NAME),
                overlay_path=resolve_thermo_database(DEFAULT_OVERLAY_NAME),
                require_all_spec_reagents=require_all,
            )
            reagent_msg = f", {len(reagent_lib)} reagents"

        default_scenarios = Path("scenarios/stage0")
        target_scenarios: Path | None = scenarios_dir
        if target_scenarios is None and reagent_lib is not None and default_scenarios.is_dir():
            target_scenarios = default_scenarios

        scenario_msg = ""
        sweep_msg = ""
        if target_scenarios is not None:
            if not target_scenarios.is_dir():
                raise BatchScenarioError(f"Scenarios directory not found: {target_scenarios}")
            if reagent_lib is None:
                raise BatchScenarioError(
                    "Reagent directory is required to validate Stage 0 scenarios"
                )
            yaml_paths = sorted(
                p
                for p in target_scenarios.iterdir()
                if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
            )
            if not yaml_paths:
                raise BatchScenarioError(f"No scenario YAML files found in: {target_scenarios}")
            for yaml_path in yaml_paths:
                scen = load_stage0_scenario(yaml_path)
                build_batch_experiment(scen, registry, reagent_lib)
            scenario_msg = f", {len(yaml_paths)} scenarios"

            sweeps_subdir = target_scenarios / "sweeps"
            if sweeps_subdir.is_dir():
                sweep_paths = sorted(
                    p
                    for p in sweeps_subdir.iterdir()
                    if p.is_file() and p.suffix.lower() in {".yaml", ".yml"}
                )
                for sweep_path in sweep_paths:
                    sweep_spec = load_stage0_sweep(sweep_path)
                    validate_stage0_sweep(sweep_spec, registry, reagent_lib)
                sweep_msg = f", {len(sweep_paths)} sweeps"
    except (
        RegistryValidationError,
        BatchScenarioError,
        BatchSweepError,
        FileNotFoundError,
    ) as exc:
        typer.echo(f"Validation failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Validation passed: {len(registry)} parameters, "
        f"{len(bibliography)} bibliography entries{reagent_msg}{scenario_msg}{sweep_msg}."
    )


@batch_app.command("run")
def batch_run(
    scenarios: Annotated[
        list[Path],
        typer.Argument(help="One or more Stage 0 batch scenario YAML files."),
    ],
    registry_dir: Annotated[
        Path,
        typer.Option("--registry-dir", help="Directory containing parameter registry YAML files."),
    ] = Path("data/registry"),
    bib: Annotated[
        Path,
        typer.Option("--bib", help="Path to CSL-JSON bibliography file."),
    ] = Path("data/bib/references.json"),
    reagents_dir: Annotated[
        Path,
        typer.Option("--reagents-dir", help="Directory containing reagent YAML specifications."),
    ] = Path("data/reagents"),
    results_dir: Annotated[
        Path,
        typer.Option("--results-dir", help="Output root directory for simulation artefacts."),
    ] = Path("results"),
    force: Annotated[
        bool,
        typer.Option(
            "--force", help="Re-run PHREEQC even if cached results exist for the run key."
        ),
    ] = False,
    workers: Annotated[
        int | None,
        typer.Option(
            "--workers",
            min=1,
            help="Worker processes (defaults to capped floor(0.5 * logical CPUs)).",
        ),
    ] = None,
    timeout: Annotated[
        float,
        typer.Option(
            "--timeout",
            min=0.0,
            help="Per-scenario PHREEQC timeout in seconds (0 disables timeout).",
        ),
    ] = DEFAULT_BATCH_TIMEOUT_S,
    no_progress: Annotated[
        bool,
        typer.Option("--no-progress", help="Disable progress bar output."),
    ] = False,
) -> None:
    """Execute Stage 0 batch experiments and write Parquet/CSV tables plus manifest.json."""
    try:
        loaded = [load_stage0_scenario(path) for path in scenarios]
        registry, bibliography = load_and_validate(registry_dir, bib)
        effective_timeout: float | None = None if timeout == 0.0 else timeout

        by_db: dict[tuple[str, str | None], list[int]] = {}
        for idx, scen in enumerate(loaded):
            by_db.setdefault((scen.database, scen.overlay), []).append(idx)

        run_results: list[BatchRunResult | None] = [None] * len(loaded)
        for (db_name, overlay_name), indices in by_db.items():
            reagent_lib = load_and_validate_reagents(
                reagents_dir,
                bibliography,
                resolve_thermo_database(db_name),
                overlay_path=(
                    resolve_thermo_database(overlay_name) if overlay_name is not None else None
                ),
            )
            group_scenarios = [loaded[i] for i in indices]
            group_results = run_batch_scenarios(
                group_scenarios,
                registry,
                reagent_lib,
                results_dir=results_dir,
                force=force,
                max_workers=workers,
                timeout_s=effective_timeout,
                show_progress=not no_progress,
            )
            for idx, res in zip(indices, group_results, strict=True):
                run_results[idx] = res
    except (
        RegistryValidationError,
        BatchScenarioError,
        PhreeqcExecutionError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Batch run failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc

    for scen, run_result in zip(loaded, run_results, strict=True):
        status = "cached" if run_result.from_cache else "completed"
        typer.echo(
            f"{scen.experiment} ({scen.id}) {status}: {len(run_result.selected_output)} rows | "
            f"run_key={run_result.manifest.run_key[:12]} | dir={run_result.run_dir}"
        )
        if run_result.manifest.high_ionic_strength_warning:
            typer.echo(
                f"Warning: maximum ionic strength "
                f"{run_result.manifest.max_ionic_strength:.3f} mol/kg "
                "exceeds 1.0 mol/kg (SPEC §6.1).",
                err=True,
            )


@batch_app.command("sweep")
def batch_sweep(
    sweeps: Annotated[
        list[Path],
        typer.Argument(help="One or more Stage 0 sweep YAML files."),
    ],
    registry_dir: Annotated[
        Path,
        typer.Option("--registry-dir", help="Directory containing parameter registry YAML files."),
    ] = Path("data/registry"),
    bib: Annotated[
        Path,
        typer.Option("--bib", help="Path to CSL-JSON bibliography file."),
    ] = Path("data/bib/references.json"),
    reagents_dir: Annotated[
        Path,
        typer.Option("--reagents-dir", help="Directory containing reagent YAML specifications."),
    ] = Path("data/reagents"),
    results_dir: Annotated[
        Path,
        typer.Option("--results-dir", help="Output root directory for simulation artefacts."),
    ] = Path("results"),
    force: Annotated[
        bool,
        typer.Option("--force", help="Re-run PHREEQC even if cached results exist for run keys."),
    ] = False,
    workers: Annotated[
        int | None,
        typer.Option(
            "--workers",
            min=1,
            help="Worker processes (defaults to capped floor(0.5 * logical CPUs)).",
        ),
    ] = None,
    timeout: Annotated[
        float,
        typer.Option(
            "--timeout",
            min=0.0,
            help="Per-scenario PHREEQC timeout in seconds (0 disables timeout).",
        ),
    ] = DEFAULT_BATCH_TIMEOUT_S,
    allow_failures: Annotated[
        bool,
        typer.Option(
            "--allow-failures",
            help="Record failed/timed-out sweep cases in sweep_manifest.json instead of aborting.",
        ),
    ] = False,
    no_progress: Annotated[
        bool,
        typer.Option("--no-progress", help="Disable progress bar output."),
    ] = False,
    log_file: Annotated[
        Path | None,
        typer.Option(
            "--log-file",
            help=(
                "Append timestamped lines here: one per finished case (elapsed time, failures) "
                "and in-run kinetic progress (simulated day) every 30 s per running case."
            ),
        ),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run", help="List cache hits and misses per sweep without running anything."
        ),
    ] = False,
) -> None:
    """Expand and execute Stage 0 batch sweeps through one capped, shared worker queue."""
    if log_file is not None:
        handler = logging.FileHandler(log_file, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        sweep_logger = logging.getLogger("e2seal.sweep")
        sweep_logger.addHandler(handler)
        sweep_logger.setLevel(logging.INFO)
    try:
        specs = [load_stage0_sweep(path) for path in sweeps]
        registry, bibliography = load_and_validate(registry_dir, bib)
        effective_timeout: float | None = None if timeout == 0.0 else timeout

        sweep_inputs = [
            (
                spec,
                load_and_validate_reagents(
                    reagents_dir,
                    bibliography,
                    resolve_thermo_database(spec.database),
                    overlay_path=(
                        resolve_thermo_database(spec.overlay) if spec.overlay is not None else None
                    ),
                ),
            )
            for spec in specs
        ]
        if dry_run:
            for spec, hits, misses in dry_run_stage0_sweeps(
                sweep_inputs, registry, results_dir=results_dir
            ):
                typer.echo(
                    f"{spec.experiment} ({spec.id}): total={len(hits) + len(misses)}, "
                    f"hits={len(hits)}, misses={len(misses)}"
                )
                for prep in misses:
                    typer.echo(f"  miss {prep.scenario.id} {prep.run_key[:12]}")
            return
        sweep_results = run_stage0_sweeps(
            sweep_inputs,
            registry,
            results_dir=results_dir,
            force=force,
            max_workers=workers,
            timeout_s=effective_timeout,
            allow_failures=allow_failures,
            show_progress=not no_progress,
        )
    except (
        RegistryValidationError,
        BatchSweepError,
        PhreeqcExecutionError,
        FileNotFoundError,
        ValueError,
    ) as exc:
        typer.echo(f"Batch sweep failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc

    for res in sweep_results:
        m = res.manifest
        typer.echo(
            f"{m.experiment} ({m.sweep_id}): total={m.total_scenarios}, "
            f"executed={m.executed_count}, cached={m.cached_count}, failed={m.failed_count}, "
            f"workers={m.effective_workers} | dir={res.sweep_dir}"
        )


@report_app.command("stage0")
def report_stage0(
    results_dir: Annotated[
        Path,
        typer.Option(
            "--results-dir", help="Input root directory containing Stage 0 sweep outputs."
        ),
    ] = Path("results"),
    reports_dir: Annotated[
        Path,
        typer.Option("--reports-dir", help="Output directory for stage0.md, figures, and indices."),
    ] = Path("reports"),
    registry_dir: Annotated[
        Path,
        typer.Option("--registry-dir", help="Directory containing parameter registry YAML files."),
    ] = Path("data/registry"),
    bib: Annotated[
        Path,
        typer.Option("--bib", help="Path to CSL-JSON bibliography file."),
    ] = Path("data/bib/references.json"),
    reagents_dir: Annotated[
        Path,
        typer.Option("--reagents-dir", help="Directory containing reagent YAML specifications."),
    ] = Path("data/reagents"),
    repro_population: Annotated[
        Path,
        typer.Option(
            "--repro-population",
            help="CSV of cached validation runs covered by the T0.10e reproduction check "
            "(skipped if the file is absent).",
        ),
    ] = Path("docs/validation/t010e-repro.csv"),
) -> None:
    """Evaluate Gate 0, render Stage 0 PNG/SVG figures, and build reports/stage0.md."""
    try:
        res = render_stage0(
            results_dir,
            reports_dir,
            registry_dir=registry_dir,
            bib_path=bib,
            reagents_dir=reagents_dir,
            repro_population=repro_population,
        )
    except (RegistryValidationError, BatchSweepError, FileNotFoundError, ValueError) as exc:
        typer.echo(f"Report generation failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Stage 0 report generated: {res.report_path} | Gate 0: {res.gate0.verdict} "
        f"| Figures: {len(res.figure_paths)} | Manifest index: {res.manifests_json_path}"
    )


@report_app.command("preprint-values")
def report_preprint_values(
    root: Annotated[
        Path,
        typer.Option("--root", help="Repository root holding reports/, data/ and docs/."),
    ] = Path("."),
    out: Annotated[
        Path,
        typer.Option("--out", help="Values file for the preprint's val shortcodes."),
    ] = Path("docs/preprint/_values.yml"),
    manifest_out: Annotated[
        Path,
        typer.Option("--manifest-out", help="Figure manifest for the provenance appendix."),
    ] = Path("docs/preprint/figure-provenance.json"),
) -> None:
    """Write the preprint values file and figure manifest from committed reports (ADR 0007)."""
    try:
        count = write_preprint_values(root, out)
        figures = write_figure_manifest(root, manifest_out)
    except (PreprintValuesError, RegistryValidationError, FileNotFoundError, KeyError) as exc:
        typer.echo(f"Preprint values failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        f"Preprint values written: {out} | entries: {count} "
        f"| figure manifest: {manifest_out} ({figures} figures)"
    )
