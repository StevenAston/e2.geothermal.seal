"""Tests for SI <-> PHREEQC unit conversions and module boundary enforcement."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from e2seal.units import (
    atm_to_pascal,
    bar_to_pascal,
    celsius_to_kelvin,
    kelvin_to_celsius,
    pascal_to_atm,
    pascal_to_bar,
)


def test_temperature_conversions() -> None:
    assert kelvin_to_celsius(273.15) == pytest.approx(0.0)
    assert kelvin_to_celsius(298.15) == pytest.approx(25.0)
    assert celsius_to_kelvin(204.0) == pytest.approx(477.15)
    assert celsius_to_kelvin(kelvin_to_celsius(494.65)) == pytest.approx(494.65)


def test_pressure_conversions() -> None:
    assert pascal_to_atm(101_325.0) == pytest.approx(1.0)
    assert atm_to_pascal(1.0) == pytest.approx(101_325.0)
    assert pascal_to_bar(25.0e6) == pytest.approx(250.0)
    assert bar_to_pascal(250.0) == pytest.approx(25.0e6)
    assert atm_to_pascal(pascal_to_atm(35.0e6)) == pytest.approx(35.0e6)


def test_units_only_imported_by_engine() -> None:
    src_pkg = Path(__file__).resolve().parents[1] / "src" / "e2seal"
    offenders: list[str] = []

    for py_file in sorted(src_pkg.glob("*.py")):
        if py_file.name in {"units.py", "engine.py"}:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "e2seal.units" or alias.name.endswith(".units"):
                        offenders.append(f"{py_file.name}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod in {"e2seal.units", "units"} or mod.endswith(".units"):
                    offenders.append(f"{py_file.name}: from {mod} import ...")
                elif node.level > 0 and mod == "":
                    for alias in node.names:
                        if alias.name == "units":
                            offenders.append(f"{py_file.name}: from . import units")

    assert offenders == [], f"e2seal.units must only be imported by engine.py: {offenders}"
