"""Command-line interface for e2seal."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from e2seal import __version__
from e2seal.engine import resolve_thermo_database
from e2seal.reagents import load_and_validate_reagents
from e2seal.registry import RegistryValidationError, load_and_validate

DEFAULT_DB_NAME = "PHREEQC_ThermoddemV1.10_15Dec2020.dat"
DEFAULT_OVERLAY_NAME = "thermoddem_hp_co2_overlay.dat"

app = typer.Typer(
    name="e2seal",
    no_args_is_help=True,
    help="Simulation study of a CO2-cured mineral seal between stacked EGS reservoirs.",
)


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
) -> None:
    """Validate parameter registry and reagent specs against the CSL-JSON bibliography."""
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
    except RegistryValidationError as exc:
        typer.echo(f"Validation failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Validation passed: {len(registry)} parameters, "
        f"{len(bibliography)} bibliography entries{reagent_msg}."
    )
