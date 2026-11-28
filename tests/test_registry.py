"""Tests for parameter registry validation, bibliography loading, and provenance rendering."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from e2seal.cli import app
from e2seal.registry import RegistryValidationError, load_and_validate, render_provenance_table

runner = CliRunner()


def _write_bib(path: Path, keys: list[str] | None = None) -> None:
    keys = ["duan2003"] if keys is None else keys
    records = [
        {
            "id": key,
            "type": "article-journal",
            "title": f"Reference {key}",
            "author": [{"family": "Duan", "given": "Z."}, {"family": "Sun", "given": "R."}],
            "issued": {"date-parts": [[2003]]},
        }
        for key in keys
    ]
    path.write_text(json.dumps(records), encoding="utf-8")


def _write_registry(reg_dir: Path, yaml_text: str, filename: str = "params.yaml") -> None:
    reg_dir.mkdir(parents=True, exist_ok=True)
    (reg_dir / filename).write_text(yaml_text, encoding="utf-8")


def _invoke_validate(reg_dir: Path, bib_path: Path):
    return runner.invoke(
        app,
        ["validate", "--registry-dir", str(reg_dir), "--bib", str(bib_path)],
    )


def test_repo_registry_and_cli_validate() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    reg_dir = repo_root / "data" / "registry"
    bib_path = repo_root / "data" / "bib" / "references.json"

    registry, bib = load_and_validate(reg_dir, bib_path)
    assert len(registry) >= 8
    assert len(bib) >= 10

    result = _invoke_validate(reg_dir, bib_path)
    assert result.exit_code == 0
    assert "Validation passed" in result.stdout


def test_rejects_missing_unit(tmp_path: Path) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path)
    _write_registry(
        reg_dir,
        """
parameters:
  - id: temp_test
    value: 377.15
    kind: assumption
    notes: "Missing unit field."
""",
    )

    with pytest.raises(RegistryValidationError, match="unit"):
        load_and_validate(reg_dir, bib_path)

    result = _invoke_validate(reg_dir, bib_path)
    assert result.exit_code == 1
    assert "unit" in result.stderr


def test_rejects_empty_unit(tmp_path: Path) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path)
    _write_registry(
        reg_dir,
        """
parameters:
  - id: temp_test
    value: 377.15
    unit: "   "
    kind: assumption
    notes: "Blank unit string."
""",
    )

    with pytest.raises(RegistryValidationError, match="unit"):
        load_and_validate(reg_dir, bib_path)


def test_rejects_missing_kind(tmp_path: Path) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path)
    _write_registry(
        reg_dir,
        """
parameters:
  - id: depth_test
    value: 2500.0
    unit: m
    notes: "Missing kind field."
""",
    )

    with pytest.raises(RegistryValidationError, match="kind"):
        load_and_validate(reg_dir, bib_path)

    result = _invoke_validate(reg_dir, bib_path)
    assert result.exit_code == 1
    assert "kind" in result.stderr


@pytest.mark.parametrize("kind", ["sourced", "derived"])
def test_rejects_sourced_or_derived_without_source(tmp_path: Path, kind: str) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path)
    _write_registry(
        reg_dir,
        f"""
parameters:
  - id: param_missing_source
    value: 10.0
    unit: m
    kind: {kind}
    notes: "No source attached."
""",
    )

    with pytest.raises(RegistryValidationError, match="requires a 'source'"):
        load_and_validate(reg_dir, bib_path)

    result = _invoke_validate(reg_dir, bib_path)
    assert result.exit_code == 1
    assert "source" in result.stderr


def test_rejects_missing_bibliography_key(tmp_path: Path) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path, keys=["duan2003"])
    _write_registry(
        reg_dir,
        """
parameters:
  - id: unknown_ref_param
    value: 1.0
    unit: "1"
    kind: sourced
    source:
      key: nonexistent_key_2099
      locator: "Table 1"
""",
    )

    with pytest.raises(RegistryValidationError, match="nonexistent_key_2099"):
        load_and_validate(reg_dir, bib_path)

    result = _invoke_validate(reg_dir, bib_path)
    assert result.exit_code == 1
    assert "nonexistent_key_2099" in result.stderr


def test_rejects_duplicate_ids_and_invalid_numeric_values(tmp_path: Path) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path)
    _write_registry(
        reg_dir,
        """
parameters:
  - id: dup_param
    value: 1.0
    unit: m
    kind: assumption
    notes: "First entry."
  - id: dup_param
    value: 2.0
    unit: m
    kind: assumption
    notes: "Duplicate entry."
""",
    )
    with pytest.raises(RegistryValidationError, match="Duplicate parameter id 'dup_param'"):
        load_and_validate(reg_dir, bib_path)

    _write_registry(
        reg_dir,
        """
parameters:
  - id: bool_param
    value: true
    unit: "1"
    kind: assumption
    notes: "Boolean rejected."
""",
    )
    with pytest.raises(RegistryValidationError, match="not boolean"):
        load_and_validate(reg_dir, bib_path)


def test_render_provenance_table(tmp_path: Path) -> None:
    bib_path = tmp_path / "refs.json"
    reg_dir = tmp_path / "registry"
    _write_bib(bib_path, keys=["duan2003"])
    _write_registry(
        reg_dir,
        """
parameters:
  - id: p_b
    value: 25000000.0
    unit: Pa
    kind: sourced
    source:
      key: duan2003
      locator: "Table 2, p. 261"
    notes: "High pressure case."
  - id: p_a
    value: 0.005
    unit: "1"
    kind: assumption
    notes: "Assumed porosity."
""",
    )
    registry, bib = load_and_validate(reg_dir, bib_path)
    table = render_provenance_table(registry, bib)
    lines = table.splitlines()
    assert lines[0].startswith("| Parameter ID |")
    assert "| `p_a` |" in lines[2]
    assert "| `p_b` |" in lines[3]
    assert "Duan & Sun (2003), Table 2, p. 261" in lines[3]
