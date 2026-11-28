"""Smoke tests for the e2seal CLI entrypoint."""

from typer.testing import CliRunner

from e2seal import __version__
from e2seal.cli import app

runner = CliRunner()


def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "e2seal" in result.stdout


def test_cli_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout
