"""Tests for the preprint values file and figure manifest (T0.11a, ADR 0007).

Written from T0.11a's done condition: every number the preprint shows through ``val`` comes from
``_values.yml``, the committed file is current, each value traces to a committed source, and the
figure manifest names the paper's figures with run keys a reader can look up.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import pandas as pd
import pytest
import yaml
from typer.testing import CliRunner

from e2seal.cli import app
from e2seal.preprint import (
    PreprintValuesError,
    _md_table,
    _number,
    _one_match,
    build_figure_manifest,
    build_preprint_values,
    lf_sha1,
)

ROOT = Path(".")
PAPER_DIR = Path("docs/preprint")
PAPER = PAPER_DIR / "paper.qmd"
VALUES = PAPER_DIR / "_values.yml"
MANIFEST = PAPER_DIR / "figure-provenance.json"


@pytest.fixture(scope="module")
def generated() -> dict:
    return build_preprint_values(ROOT)


def _val_keys(text: str) -> set[str]:
    return set(re.findall(r"\{\{< val (\S+) >\}\}", text))


def test_committed_values_file_is_current() -> None:
    """Regenerating gives the committed bytes: no hand edits, no stale sources."""
    # Inside the repository: the manifest's figure paths are relative, which fails across
    # drives (Windows CI keeps its temp folder on another drive from the checkout).
    with tempfile.TemporaryDirectory(dir=PAPER_DIR) as tmp:
        _check_regenerated(Path(tmp))


def _check_regenerated(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        [
            "report",
            "preprint-values",
            "--out",
            str(tmp_path / "_values.yml"),
            "--manifest-out",
            str(tmp_path / "figure-provenance.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert (tmp_path / "_values.yml").read_bytes().replace(b"\r\n", b"\n") == (
        VALUES.read_bytes().replace(b"\r\n", b"\n")
    )


def test_every_val_in_the_paper_has_exactly_one_entry(generated: dict) -> None:
    used = _val_keys(PAPER.read_text(encoding="utf-8"))
    assert used, "paper.qmd uses no val shortcodes"
    assert used - generated.keys() == set(), "val keys missing from _values.yml"
    assert generated.keys() - used == set(), "values never used in the paper"


def test_entries_follow_the_kit_schema_and_trace_to_committed_files(generated: dict) -> None:
    for key, entry in generated.items():
        assert ("digits" in entry) != ("sig" in entry), key
        source = entry["source"]
        assert source["kind"] in {"file", "registry"}, key
        path = source["ref"].split("#", 1)[0]
        assert (ROOT / path).is_file(), f"{key}: {path} missing"
        assert not path.startswith("results/"), f"{key}: results/ is not committed"
        if source["kind"] == "file":
            assert source["hash"] == lf_sha1(ROOT / path), f"{key}: stale hash"


def test_values_file_is_block_style_yaml() -> None:
    """The kit's YAML reader rejects flow style, anchors and sequences."""
    text = VALUES.read_text(encoding="utf-8")
    assert yaml.safe_load(text)
    for line in text.splitlines():
        stripped = line.split("#", 1)[0] if line.lstrip().startswith("#") else line
        assert not re.search(r":\s*[\[{]", stripped), line
        assert not stripped.lstrip().startswith(("- ", "&", "*")), line


def test_gate_values_match_the_stage0_report(generated: dict) -> None:
    """Recomputed from the CSVs, the Gate 0 scores equal those in reports/stage0.md §2.1."""
    stage0 = Path("reports/stage0.md").read_text(encoding="utf-8")
    rows = _md_table(stage0, "2.1 Uncalibrated rates (primary rate multiplier 1, main grid)", "x")
    for row in rows:
        reagent = row["Waste reagent"].split("`")[1]
        best = _number(row["Best min gain"].rstrip("%"))
        assert generated[f"gate.{reagent}.best"]["value"] == pytest.approx(best, abs=0.005)
        assert generated[f"gate.{reagent}.passing"]["value"] == int(row["Passing (within 2 yr)"])


def test_registry_values_are_converted_from_si(generated: dict) -> None:
    assert generated["ref.pore_pressure"]["value"] == pytest.approx(25.0)
    assert generated["ref.temp_b"]["value"] == pytest.approx(221.5)
    assert generated["ref.temp_b"]["source"]["kind"] == "registry"


def test_quoted_values_fail_loudly_when_text_is_missing_or_ambiguous() -> None:
    with pytest.raises(PreprintValuesError, match="found 0"):
        _one_match("no number here", r"at most (\d+) points", "doc.md")
    with pytest.raises(PreprintValuesError, match="found 2"):
        _one_match("at most 3 points; at most 4 points", r"at most (\d+) points", "doc.md")


def test_number_parsing_handles_report_notation() -> None:
    assert _number("10,999") == 10999
    assert _number("−0.06") == pytest.approx(-0.06)
    assert _number("+73.50") == pytest.approx(73.5)
    assert _number("6 × 10⁻⁶") == pytest.approx(6e-6)


def test_figure_manifest_matches_the_paper_and_run_index() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest == build_figure_manifest(ROOT, PAPER_DIR)
    paper_figs = set(re.findall(r"\{#(fig-[\w-]+)", PAPER.read_text(encoding="utf-8")))
    assert {f["figure_id"] for f in manifest["figures"]} == paper_figs
    index_keys = pd.read_csv("reports/stage0-run-index.csv")["run_key"].dropna().astype(str)
    for fig in manifest["figures"]:
        assert fig["run_keys"]
        for prefix in fig["run_keys"]:
            assert index_keys.str.startswith(prefix).sum() == 1, prefix
        for field in ("png_path", "svg_path"):
            assert (PAPER_DIR / fig[field]).is_file(), fig[field]
