"""Command-line interface for e2seal."""

from __future__ import annotations

from typing import Annotated

import typer

from e2seal import __version__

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
