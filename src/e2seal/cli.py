"""Command-line interface for e2seal."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from e2seal import __version__
from e2seal.registry import RegistryValidationError, load_and_validate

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
) -> None:
    """Validate parameter registry entries against the CSL-JSON bibliography."""
    try:
        registry, bibliography = load_and_validate(registry_dir, bib)
    except RegistryValidationError as exc:
        typer.echo(f"Validation failed:\n{exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Validation passed: {len(registry)} parameters, {len(bibliography)} bibliography entries."
    )
