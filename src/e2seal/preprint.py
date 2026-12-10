"""Values file for the Stage 0 preprint (T0.11a, ADR 0007).

Writes ``docs/preprint/_values.yml`` for the sci.pub.kit ``val`` shortcode. Every value comes
from a committed source, so the preprint renders in CI without ``results/``:

- ``file`` sources are recomputed from the committed Stage 0 CSVs with the same Gate 0 code as
  ``reports/stage0.md`` (``evaluate_gate0``, ``pair_e02_cases``), or parsed from a named line or
  table row of a committed report. Parsing fails loudly if the text is missing or ambiguous.
- ``registry`` sources read ``data/registry/`` through the validated registry.

Each ``file`` source carries the SHA-1 of the file with CRLF converted to LF, so the kit fails the
render once a source changes and this command has not been rerun.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from e2seal.engine import resolve_thermo_database
from e2seal.reagents import load_and_validate_reagents
from e2seal.registry import Registry, load_and_validate
from e2seal.report import (
    CALIBRATED_RATE_MULTIPLIERS,
    GATE0_MIN_DELTA_SOLID_VOLUME_FRAC,
    GATE0_TEMP_MAX_K,
    GATE0_TEMP_MIN_K,
    ZERO_CELSIUS_OFFSET_K,
    evaluate_gate0,
    pair_e02_cases,
)

WASTES = ("bof_slag", "fly_ash_c", "fly_ash_f", "bayer_red_mud")
E01_REAGENTS = (*WASTES, "lime", "basalt", "olivine", "host_granitoid")
SWEEPS = {
    "E0.1": "e01_equilibrium_grid",
    "E0.2": "e02_kinetic_grid",
    "E0.3": "e03_thermal_step_grid",
    "E0.4": "e04_cooling_step_grid",
}
PORE_LITRE_M3 = 1.0e-3

STAGE0_REPORT = "reports/stage0.md"
REPORT_MODULE = "src/e2seal/report.py"


class PreprintValuesError(ValueError):
    """Raised when a preprint value cannot be traced to its source."""


def lf_sha1(path: Path) -> str:
    """SHA-1 of a file with CRLF converted to LF (sci.pub.kit hash rule)."""
    return hashlib.sha1(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@dataclass
class _Values:
    """Collects ``_values.yml`` entries, hashing each ``file`` source once."""

    root: Path

    def __post_init__(self) -> None:
        self.entries: dict[str, dict[str, Any]] = {}
        self._hashes: dict[str, str] = {}

    def _add(self, key: str, value: float, source: dict[str, str], **fmt: Any) -> None:
        if key in self.entries:
            raise PreprintValuesError(f"duplicate preprint value key: {key}")
        if not math.isfinite(value):
            raise PreprintValuesError(f"{key}: non-finite value {value!r}")
        entry: dict[str, Any] = {"value": float(value)}
        for name in ("unit", "digits", "sig", "sign", "imp"):
            if fmt.get(name) is not None:
                entry[name] = fmt[name]
        if ("digits" in entry) == ("sig" in entry):
            raise PreprintValuesError(f"{key}: set exactly one of digits and sig")
        entry["source"] = source
        if fmt.get("note"):
            entry["note"] = fmt["note"]
        self.entries[key] = entry

    def file(self, key: str, value: float, path: str, locator: str, **fmt: Any) -> None:
        if path not in self._hashes:
            self._hashes[path] = lf_sha1(self.root / path)
        # Spaces after commas let the appendix wrap long locators in a narrow column.
        ref = f"{path}#{locator.replace(',', ', ')}"
        source = {"kind": "file", "ref": ref, "hash": self._hashes[path]}
        self._add(key, value, source, **fmt)

    def registry(self, key: str, value: float, path: str, param_id: str, **fmt: Any) -> None:
        self._add(key, value, {"kind": "registry", "ref": f"{path}#{param_id}"}, **fmt)


def _one_match(text: str, pattern: str, where: str) -> re.Match[str]:
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise PreprintValuesError(
            f"{where}: expected one match for {pattern!r}, found {len(matches)}"
        )
    return matches[0]


_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-")


def _number(text: str) -> float:
    """Parse a quoted number: thousands commas, Unicode minus, or ``a × 10⁻ⁿ`` notation."""
    text = text.replace(",", "").replace("−", "-").replace("+", "").strip()
    if "× 10" in text:
        mantissa, exponent = text.split("× 10")
        return float(mantissa) * 10.0 ** int(exponent.strip().translate(_SUPERSCRIPTS))
    return float(text)


def _md_table(text: str, heading: str, where: str) -> list[dict[str, str]]:
    """Rows of the first Markdown table after ``heading``, keyed by header cell."""
    start = _one_match(text, rf"(?m)^#+ {re.escape(heading)}\s*$", where).end()
    block: list[str] = []
    for ln in text[start:].splitlines():
        if ln.startswith("|"):
            block.append(ln)
        elif block:
            break
    if len(block) < 3:
        raise PreprintValuesError(f"{where}: no table under heading {heading!r}")

    def cells(line: str) -> list[str]:
        return [c.strip() for c in line.strip().strip("|").split("|")]

    header = cells(block[0])
    return [dict(zip(header, cells(row), strict=True)) for row in block[2:]]


def kelvin_to_celsius(temp_k: float) -> float:
    """Display conversion, as reports/stage0.md does (e2seal.units is reserved for the engine)."""
    return temp_k - ZERO_CELSIUS_OFFSET_K


def _pct(frac: float) -> float:
    return 100.0 * frac


def _celsius_digits(temp_c: float) -> int:
    return 0 if math.isclose(temp_c, round(temp_c), abs_tol=1e-9) else 1


def build_preprint_values(root: Path) -> dict[str, dict[str, Any]]:
    """Compute every ``val`` used by ``docs/preprint/paper.qmd`` from committed sources."""
    v = _Values(root)
    registry, bib = load_and_validate(root / "data/registry", root / "data/bib/references.json")
    index_path = "reports/stage0-run-index.csv"
    index = pd.read_csv(root / index_path)
    frames = {exp: pd.read_csv(root / f"reports/stage0-{exp}.csv") for exp in SWEEPS}
    main = index.loc[index["sweep_id"].isin(SWEEPS.values())]
    reagents = load_and_validate_reagents(
        root / "data/reagents",
        bib,
        resolve_thermo_database(str(main["database_name"].iloc[0])),
        resolve_thermo_database(str(main["overlay_name"].iloc[0])),
    )

    _run_counts(v, main, frames, index_path)
    _reference_case(v, registry)
    _gate(v, registry, reagents, frames)
    _equilibrium_and_thermal(v, registry, frames)
    _trace_metals(v, frames)
    _quoted_findings(v, root)
    return v.entries


def _run_counts(
    v: _Values, main: pd.DataFrame, frames: dict[str, pd.DataFrame], index_path: str
) -> None:
    for exp, sweep in SWEEPS.items():
        rows = main.loc[main["sweep_id"] == sweep]
        tag = exp.replace(".", "").lower()
        locator = f"{sweep}, status"
        v.file(f"runs.{tag}.total", len(rows), index_path, f"{locator} (rows)", digits=0)
        completed = int((rows["status"] == "completed").sum())
        v.file(f"runs.{tag}.completed", completed, index_path, f"{locator}=completed", digits=0)
    for exp in ("E0.1", "E0.2", "E0.3"):
        n = frames[exp]["reagent_id"].nunique()
        tag = exp.replace(".", "").lower()
        path = f"reports/stage0-{exp}.csv"
        v.file(f"grid.{tag}.reagents", n, path, "reagent_id (distinct)", digits=0)
    e02 = frames["E0.2"]
    kinetic_red_mud = (e02["reagent_id"] == "bayer_red_mud") & (
        e02["precipitation_model"] == "kinetic"
    )
    v.file(
        "e02.bayer_red_mud.high_i_runs",
        int((kinetic_red_mud & e02["high_ionic_strength_warning"]).sum()),
        "reports/stage0-E0.2.csv",
        "bayer_red_mud, kinetic, high_ionic_strength_warning (rows)",
        digits=0,
        note="Kinetic E0.2 runs, as counted in reports/stage0.md §4.",
    )


def _reference_case(v: _Values, registry: Registry) -> None:
    path = "data/registry/reference_case.yaml"
    v.registry(
        "ref.level_a_depth",
        registry.value("level_a_depth") / 1000.0,
        path,
        "level_a_depth",
        unit="km",
        digits=1,
        imp="ft",
        note="Registry value in metres, shown in kilometres.",
    )
    v.registry(
        "ref.offset", registry.value("offset_a_to_b"), path, "offset_a_to_b", unit="m", digits=0
    )
    v.registry(
        "ref.gradient",
        registry.value("geothermal_gradient") * 1000.0,
        path,
        "geothermal_gradient",
        unit="K/km",
        digits=0,
        note="Registry value in K/m, shown per kilometre.",
    )
    for key, param in (
        ("ref.temp_a", "temp_a_initial"),
        ("ref.temp_b", "temp_b_initial"),
        ("ref.temp_a_cooled", "temp_a_cooled"),
    ):
        temp_c = kelvin_to_celsius(registry.value(param))
        v.registry(key, temp_c, path, param, unit="°C", digits=_celsius_digits(temp_c))
    v.registry(
        "ref.pore_pressure",
        registry.value("pore_pressure_base") / 1.0e6,
        path,
        "pore_pressure_base",
        unit="MPa",
        digits=0,
    )
    v.registry(
        "kin.carbonate_growth_seed",
        registry.value("kin.carbonate_growth_seed"),
        "data/registry/kinetics.yaml",
        "kin.carbonate_growth_seed",
        unit="mol/kg",
        sig=1,
        note="Per kilogram of water.",
    )


def _gate(v: _Values, registry: Registry, reagents: Any, frames: dict[str, pd.DataFrame]) -> None:
    v.file(
        "gate.threshold",
        _pct(GATE0_MIN_DELTA_SOLID_VOLUME_FRAC),
        REPORT_MODULE,
        "GATE0_MIN_DELTA_SOLID_VOLUME_FRAC",
        unit="%",
        digits=0,
        note="SPEC §7.4 screening threshold (confirmed by Steve at G0).",
    )
    for key, const, name in (
        ("gate.temp_min", GATE0_TEMP_MIN_K, "GATE0_TEMP_MIN_K"),
        ("gate.temp_max", GATE0_TEMP_MAX_K, "GATE0_TEMP_MAX_K"),
    ):
        v.file(key, kelvin_to_celsius(const), REPORT_MODULE, name, unit="°C", digits=0)
    for i, mult in enumerate(sorted(CALIBRATED_RATE_MULTIPLIERS, reverse=True)):
        key = ("calib.multiplier", "calib.multiplier_basalt")[i]
        v.file(key, mult, REPORT_MODULE, "CALIBRATED_RATE_MULTIPLIERS", sig=3 if i else 2)

    e02_path = "reports/stage0-E0.2.csv"
    gate = evaluate_gate0(frames["E0.1"], frames["E0.2"], frames["E0.3"], registry, reagents)
    for w in gate.waste_summaries:
        loc = f"{w.reagent_id}, evaluate_gate0"
        r = w.reagent_id
        v.file(f"gate.{r}.cases", w.window_case_count, e02_path, f"{loc},cases in window", digits=0)
        v.file(f"gate.{r}.passing", w.passing_case_count, e02_path, f"{loc},passing", digits=0)
        best = _pct(w.best_min_gain or math.nan)
        at_2yr = _pct(w.best_min_gain_at_2yr or math.nan)
        v.file(
            f"gate.{r}.best",
            best,
            e02_path,
            f"{loc},best min gain",
            unit="%",
            digits=2,
            sign="always",
        )
        v.file(
            f"gate.{r}.best_at_2yr",
            at_2yr,
            e02_path,
            f"{loc},its min at 2 yr",
            unit="%",
            digits=2,
            sign="always",
        )
        temp_c = kelvin_to_celsius(w.best_temperature_k or math.nan)
        v.file(
            f"gate.{r}.best_temp",
            temp_c,
            e02_path,
            f"{loc},best case temperature",
            unit="°C",
            digits=_celsius_digits(temp_c),
        )
        size_um = (w.best_particle_diameter_m or math.nan) * 1.0e6
        v.file(
            f"gate.{r}.best_size",
            size_um,
            e02_path,
            f"{loc},best case particle diameter",
            unit="µm",
            digits=0,
        )
        if r in ("bof_slag", "fly_ash_c"):
            v.file(
                f"abstract.{r}.best",
                best,
                e02_path,
                f"{loc},best min gain",
                unit="%",
                digits=1,
                sign="always",
            )

    pairs = pair_e02_cases(frames["E0.2"], registry.value("kin.carbonate_growth_seed"))
    evaluated = pairs.loc[pairs["status"] == "evaluated"]
    best_any = evaluated.groupby("reagent_id")["min_gain"].max()
    for r in E01_REAGENTS:
        if r in best_any:
            v.file(
                f"e02.{r}.best_any_temp",
                _pct(best_any[r]),
                e02_path,
                f"{r}, pair_e02_cases, max min_gain (any temperature)",
                unit="%",
                digits=1,
                sign="always",
            )


def _equilibrium_and_thermal(
    v: _Values, registry: Registry, frames: dict[str, pd.DataFrame]
) -> None:
    e01 = frames["E0.1"]
    path = "reports/stage0-E0.1.csv"
    base = e01.loc[
        (e01["pressure_pa"] == registry.value("pore_pressure_base"))
        & (e01["solid_water_ratio"] == 1.0)
    ]
    for r in E01_REAGENTS:
        rows = base.loc[base["reagent_id"] == r]
        loc = f"{r}, pore_pressure_base, solid:water 1, "
        uptake = float(rows["final_co2_mineralised_t_per_t"].max())
        dv = _pct(float(rows["final_delta_solid_volume_frac"].max()))
        v.file(
            f"e01.{r}.max_uptake",
            uptake,
            path,
            f"{loc}max final_co2_mineralised_t_per_t",
            digits=3,
        )
        v.file(
            f"e01.{r}.max_dv",
            dv,
            path,
            f"{loc}max final_delta_solid_volume_frac",
            unit="%",
            digits=1,
            sign="always",
        )

    e03 = frames["E0.3"]
    path = "reports/stage0-E0.3.csv"
    for r in ("lime", "fly_ash_c", "bof_slag"):
        vol = float(
            e03.loc[e03["reagent_id"] == r, "precipitated_carbonate_volume_m3_per_kgw"].max()
        )
        v.file(
            f"e03.{r}.kgw_per_litre",
            PORE_LITRE_M3 / vol,
            path,
            f"{r}, 1e-3 m3 / max precipitated_carbonate_volume_m3_per_kgw",
            unit="kg",
            digits=0,
            note="Kilograms of water whose heating deposits one litre of carbonate.",
        )
    e04 = frames["E0.4"]
    path = "reports/stage0-E0.4.csv"
    silica = e04["precipitated_silica_volume_m3_per_kgw"]
    v.file(
        "e04.silica_cases",
        int((silica > 0).sum()),
        path,
        "precipitated_silica_volume_m3_per_kgw>0 (rows)",
        digits=0,
    )
    v.file(
        "e04.kgw_per_litre_min",
        PORE_LITRE_M3 / float(silica.max()),
        path,
        "1e-3 m3 / max precipitated_silica_volume_m3_per_kgw",
        unit="kg",
        sig=3,
    )
    v.file(
        "e04.kgw_per_litre_max",
        PORE_LITRE_M3 / float(silica.min()),
        path,
        "1e-3 m3 / min precipitated_silica_volume_m3_per_kgw",
        unit="kg",
        sig=3,
    )


def _trace_metals(v: _Values, frames: dict[str, pd.DataFrame]) -> None:
    e02 = frames["E0.2"]
    e02 = e02.loc[e02["precipitation_model"] == "kinetic"]  # as reports/stage0.md §6, Figure 4
    path = "reports/stage0-E0.2.csv"
    rows = [
        ("bof_slag", "anoxic", ("cr", "v", "ni")),
        ("bof_slag", "oxic", ("cr6",)),
        ("bof_slag", "anoxic", ("cr6",)),
        ("bayer_red_mud", None, ("v", "ni", "as")),
        ("fly_ash_f", None, ("v", "as")),
        ("fly_ash_c", None, ("v", "as")),
    ]
    for r, redox, metals in rows:
        sel = e02["reagent_id"] == r
        if redox:
            sel &= e02["redox"] == redox
        for metal in metals:
            col = f"max_{metal}_mol_per_kgw"
            key = f"trace.{r}.{redox or 'any'}.{metal}"
            loc = f"{r}, kinetic" + (f",redox={redox}" if redox else "") + f",max {col}"
            v.file(
                key,
                float(e02.loc[sel, col].max()),
                path,
                loc,
                unit="mol/kg",
                sig=1 if metal == "cr6" and redox == "anoxic" else 2,
                note="Per kilogram of water.",
            )


def _quoted_findings(v: _Values, root: Path) -> None:
    """Values quoted from committed validation reports; each locator must match exactly once."""
    stage0 = (root / STAGE0_REPORT).read_text(encoding="utf-8")

    calib = _md_table(stage0, "2.2 Calibrated rates (T0.10g and T0.10h sweeps)", STAGE0_REPORT)
    for row in calib:
        r, temp, mult = row["Waste reagent"].strip("`"), row["°C"], row["Multiplier"]
        tag = f"calib.{r}.m{mult.replace('0.', '')}.t{temp}"
        loc = f"§2.2 table,{r},{temp} °C,multiplier {mult}"
        v.file(
            f"{tag}.min",
            _number(row["Min within 2 yr"].rstrip("%")),
            STAGE0_REPORT,
            f"{loc},Min within 2 yr",
            unit="%",
            digits=2,
            sign="always",
        )
        if tag == "calib.bof_slag.m027.t150":  # the unseeded kinetic arm quoted in the text
            v.file(
                f"{tag}.kinetic",
                _number(row["Kinetic"].rstrip("%")),
                STAGE0_REPORT,
                f"{loc},Kinetic",
                unit="%",
                digits=2,
                sign="always",
            )
    abstract_calib = (
        ("abstract.calib.bof_slag", "calib.bof_slag.m027.t150.min", 0),
        ("abstract.calib.fly_ash_c", "calib.fly_ash_c.m027.t150.min", 0),
        ("abstract.calib.fly_ash_c_basalt_lo", "calib.fly_ash_c.m0111.t150.min", 1),
        ("abstract.calib.fly_ash_c_basalt_hi", "calib.fly_ash_c.m0111.t204.min", 1),
    )
    for key, src, digits in abstract_calib:
        e = v.entries[src]
        v.file(
            key,
            e["value"],
            STAGE0_REPORT,
            e["source"]["ref"].split("#", 1)[1],
            unit="%",
            digits=digits,
            sign="always",
        )

    def quote(key: str, path: str, pattern: str, group: int = 1, **fmt: Any) -> None:
        text = (root / path).read_text(encoding="utf-8")
        m = _one_match(text, pattern, path)
        v.file(key, _number(m.group(group)), path, f"text: {m.group(0)[:80]}", **fmt)

    t04 = "docs/validation/t04.md"
    quote(
        "sol.err_to_150c",
        t04,
        r"Duan & Sun \(2003\) within \*\*\$\\le (\d+\.\d)\\%\$\*\*",
        unit="%",
        digits=1,
    )
    quote("sol.under_200c_lo", t04, r"\(\$-(\d+\.\d)\\%\$ to \$-\d+\.\d\\%\$ at \$200", sig=3)
    quote(
        "sol.under_200c_hi",
        t04,
        r"\(\$-\d+\.\d\\%\$ to \$-(\d+\.\d)\\%\$ at \$200",
        unit="%",
        sig=3,
    )
    quote("sol.under_250c_lo", t04, r"by \$-(\d+\.\d)\\%\$ \(\$10", sig=3)
    quote("sol.under_250c_hi", t04, r"to \$-(\d+\.\d)\\%\$ \(\$35", unit="%", sig=3)

    t010b = "docs/validation/t010b.md"
    quote("lab.basalt.model", t010b, r"\| Basalt, 60 days \| (\d\.\d+) \|", digits=3)
    quote(
        "lab.basalt.measured_lo",
        t010b,
        r"\| Basalt, 60 days \| [\d.]+ \| (\d\.\d)–\d\.\d wt%",
        digits=1,
    )
    quote(
        "lab.basalt.measured_hi",
        t010b,
        r"\| Basalt, 60 days \| [\d.]+ \| \d\.\d–(\d\.\d) wt%",
        unit="%",
        digits=1,
    )
    quote("lab.olivine.model", t010b, r"\| Olivine, 14 days \| (\d\.\d+) \|", digits=3)
    quote(
        "lab.olivine.measured_lo",
        t010b,
        r"\| Olivine, 14 days \| [\d.]+ \| (\d\.\d+)–\d\.\d+ t/t",
        digits=3,
    )
    quote(
        "lab.olivine.measured_hi",
        t010b,
        r"\| Olivine, 14 days \| [\d.]+ \| \d\.\d+–(\d\.\d+) t/t",
        digits=3,
    )
    quote("nuc.perturbations", t010b, r"Across the (\d+) nucleation perturbations", digits=0)
    quote(
        "nuc.max_uptake",
        t010b,
        r"the largest change in two-year CO₂ uptake was (\d\.\d+) t/t",
        sig=3,
    )

    s3 = "reports/stage0.md"
    quote(
        "nuc.max_vol_204c",
        s3,
        r"every volume gain stayed within (\d\.\d+) percentage points",
        sig=2,
    )
    quote("nuc.max_vol_150c_olivine", s3, r"moved it by up to (\d\.\d+) points \(olivine", digits=2)
    quote("nuc.max_vol_150c_bof", s3, r"\(olivine; BOF slag (\d\.\d+)\)", digits=2)
    quote(
        "calib.basalt_ratio",
        s3,
        r"basalt gives a multiplier of 0\.0111, (\d\.\d) times below",
        digits=1,
    )
    quote(
        "seed.max_gain_change",
        s3,
        r"it moved 2-year gain by at most (\d\.\d+) percentage points",
        sig=2,
    )
    quote(
        "sorption.max_gain_change",
        s3,
        r"Sorption moved 2-year volume gain by at most (\d\.\d+) points",
        digits=2,
    )
    quote("e02.timeout", s3, r"exceeded timeout of (\d+\.\d) s", unit="s", digits=0)

    t010c = "docs/validation/t010c.md"
    quote(
        "trace.bof_slag.oxic.cr6_mg_lo",
        t010c,
        r"\((\d+)–\d+ mg/kgw\) in \d+ of the \d+ BOF slag cases",
        digits=0,
    )
    quote(
        "trace.bof_slag.oxic.cr6_mg_hi",
        t010c,
        r"\(\d+–(\d+) mg/kgw\) in \d+ of the \d+ BOF slag cases",
        unit="mg/kg",
        digits=0,
    )
    quote(
        "trace.bof_slag.oxic.cr6_cases",
        t010c,
        r"mg/kgw\) in (\d+) of the \d+ BOF slag cases",
        digits=0,
    )
    quote(
        "trace.bof_slag.oxic.cr6_total",
        t010c,
        r"mg/kgw\) in \d+ of the (\d+) BOF slag cases",
        digits=0,
    )

    t010g = "docs/validation/t010g.md"
    quote(
        "phases.cr_mg",
        t010g,
        r"Cr at about [^(]+\((\d+ × 10⁻[⁰¹²³⁴⁵⁶⁷⁸⁹]+) mg/kgw\) throughout",
        unit="mg/kg",
        sig=1,
    )
    quote("phases.v_mg", t010g, r"V₂O₄ caps vanadium at (\d\.\d+) mg/kgw", unit="mg/kg", sig=1)
    quote("phases.v_peak_lo", t010g, r"The sampled V peak \((\d+)–\d+ mg/kgw\)", digits=0)
    quote(
        "phases.v_peak_hi",
        t010g,
        r"The sampled V peak \(\d+–(\d+) mg/kgw\)",
        unit="mg/kg",
        digits=0,
    )


FIGURE_MANIFEST = "reports/stage0_figure_manifests.json"
RUN_KEY_PREFIX = 12  # as reports/stage0.md quotes run keys; unique within the run index


def build_figure_manifest(root: Path, paper_dir: Path) -> dict[str, Any]:
    """Figure manifest for the kit's provenance appendix, with run keys shortened to prefixes.

    Each prefix must stay unique in ``reports/stage0-run-index.csv``, so a reader can look it up.
    """
    source = json.loads((root / FIGURE_MANIFEST).read_text(encoding="utf-8"))
    index_keys = pd.read_csv(root / "reports/stage0-run-index.csv")["run_key"].dropna().astype(str)
    prefix_counts = index_keys.str[:RUN_KEY_PREFIX].value_counts()
    reports = Path(os.path.relpath(root / "reports", root / paper_dir)).as_posix()
    figures = []
    for fig in source["figures"]:
        keys = sorted({key[:RUN_KEY_PREFIX] for key in fig["run_keys"]})
        ambiguous = [k for k in keys if prefix_counts.get(k, 0) != 1]
        if ambiguous:
            raise PreprintValuesError(
                f"{fig['figure_id']}: run key prefixes not unique in the run index: {ambiguous}"
            )
        figures.append(
            {
                "figure_id": f"fig-{fig['figure_id']}",
                "png_path": f"{reports}/{fig['png_path']}",
                "svg_path": f"{reports}/{fig['svg_path']}",
                "run_keys": keys,
            }
        )
    return {
        "note": (
            f"Generated by `e2seal report preprint-values` from {FIGURE_MANIFEST}; run keys are "
            f"their first {RUN_KEY_PREFIX} characters, as in reports/stage0-run-index.csv."
        ),
        "figures": figures,
    }


def write_preprint_values(root: Path, out_path: Path) -> int:
    """Write the values file; returns the number of entries."""
    entries = build_preprint_values(root)
    header = (
        "# Generated by `e2seal report preprint-values` (T0.11a, ADR 0007). Do not edit by hand.\n"
    )
    body = yaml.safe_dump(
        entries, sort_keys=False, allow_unicode=True, default_flow_style=False, width=1000
    )
    out_path.write_text(header + body, encoding="utf-8", newline="\n")
    return len(entries)


def write_figure_manifest(root: Path, out_path: Path) -> int:
    """Write the preprint figure manifest beside the paper; returns the number of figures."""
    paper_dir = Path(os.path.relpath(out_path.parent.resolve(), root.resolve()))
    manifest = build_figure_manifest(root, paper_dir)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return len(manifest["figures"])
