"""Build the T0.10c run index, report tables and figure from the three trace-sink sweeps.

From the project root, after the sweeps and ``t010c_summary.py`` have run:
    pixi run python docs/validation/t010c_report.py [RESULTS_DIR]

Writes ``docs/validation/t010c-run-index.csv`` and ``t010c-sinks.{png,svg}``, and prints the
Markdown tables quoted in ``t010c.md``.
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

OUT = Path("docs/validation")
PAIRED = "e05_trace_sinks"
BRACKET = {"hem90": "e05_trace_sinks_bof_hematite_90", "hem2": "e05_trace_sinks_bof_hematite_2"}
CASE = ["temperature_k", "particle_diameter_m", "redox"]
ELEMENTS = ("Cr", "Cr(6)", "V", "Ni", "As", "Se")
WASTES = {
    "bof_slag": "BOF slag",
    "bayer_red_mud": "Bayer red mud",
    "fly_ash_c": "Class C fly ash",
    "fly_ash_f": "Class F fly ash",
}
# Sink/no-sink ratios are reported only above 1 µmol/kgw; below it they are solver noise.
RATIO_FLOOR_MOL_PER_KGW = 1e-6


def _celsius(kelvin: float) -> str:
    return f"{kelvin - 273.15:g}"


def _fmt(x: float) -> str:
    return "—" if pd.isna(x) else (f"{x:.3g}" if abs(x) >= 1e-3 or x == 0 else f"{x:.2e}")


def run_index(results: Path) -> pd.DataFrame:
    frames = []
    for sweep in (PAIRED, *BRACKET.values()):
        df = pd.read_csv(results / "t010c" / f"{sweep}-cases.csv")
        df.insert(0, "sweep_id", sweep)
        frames.append(df)
    keep = [
        "sweep_id",
        "scenario_id",
        "run_key",
        "git_commit",
        "git_dirty",
        "trace_sorption",
        "sorption_site_basis",
        "registry_overrides",
        "reagent_id",
        *CASE,
        "clamp_warning",
        "delta_volume_2yr",
        "co2_t_per_t_final",
        "max_host_mol_per_kgw",
    ]
    peaks = [f"peak_{e}_{u}" for e in ELEMENTS for u in ("mol_per_kgw", "mg_per_kgw")]
    return pd.concat(frames)[keep + peaks].sort_values(["sweep_id", "scenario_id"])


def peak_table(paired: pd.DataFrame) -> str:
    """Median peak without and with sinks (mol/kgw and mg/kgw) and median on/off ratio."""
    lines = [
        "| Waste | Redox | Element | No sink (mol/kgw) | No sink (mg/kgw) "
        "| Sink (mol/kgw) | Sink (mg/kgw) | Sink / no sink |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for waste, label in WASTES.items():
        for redox in ("anoxic", "oxic"):
            g = paired[(paired.reagent_id == waste) & (paired.redox == redox)]
            for e in ELEMENTS:
                p = f"peak_{e}_"
                off = g[p + "mol_per_kgw_off"]
                ok = off >= RATIO_FLOOR_MOL_PER_KGW
                ratio = (g[p + "mol_per_kgw_on"][ok] / off[ok]).median()
                cells = [
                    g[p + c].median()
                    for c in (
                        "mol_per_kgw_off",
                        "mg_per_kgw_off",
                        "mol_per_kgw_on",
                        "mg_per_kgw_on",
                    )
                ]
                lines.append(
                    f"| {label} | {redox} | {e} | "
                    + " | ".join(_fmt(x) for x in [*cells, ratio])
                    + " |"
                )
    return "\n".join(lines)


def bof_cr6_table(paired: pd.DataFrame) -> str:
    """BOF slag peak Cr(VI) per case, oxic vs anoxic, both arms (mol/kgw and mg/kgw)."""
    b = paired[paired.reagent_id == "bof_slag"]
    lines = [
        "| °C | Diameter (µm) | Oxic, no sink (mol/kgw) | Oxic, no sink (mg/kgw) "
        "| Oxic, sink | Anoxic, no sink (mol/kgw) | Anoxic, sink | Oxic/anoxic, no sink "
        "| Oxic peak day, no sink / sink | Oxic at 10 years, no sink |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    ox = b[b.redox == "oxic"].set_index(["temperature_k", "particle_diameter_m"])
    an = b[b.redox == "anoxic"].set_index(["temperature_k", "particle_diameter_m"])
    for key in ox.index.intersection(an.index):
        o, a = ox.loc[key], an.loc[key]
        lines.append(
            f"| {_celsius(key[0])} | {key[1] * 1e6:g} "
            f"| {_fmt(o['peak_Cr(6)_mol_per_kgw_off'])} | {_fmt(o['peak_Cr(6)_mg_per_kgw_off'])} "
            f"| {_fmt(o['peak_Cr(6)_mol_per_kgw_on'])} "
            f"| {_fmt(a['peak_Cr(6)_mol_per_kgw_off'])} | {_fmt(a['peak_Cr(6)_mol_per_kgw_on'])} "
            f"| {o['peak_Cr(6)_mol_per_kgw_off'] / a['peak_Cr(6)_mol_per_kgw_off']:.1e} "
            f"| {o['peak_Cr(6)_time_s_off'] / 86400:g} / {o['peak_Cr(6)_time_s_on'] / 86400:g} "
            f"| {_fmt(o['final_Cr(6)_mol_per_kgw_off'])} |"
        )
    return "\n".join(lines)


def bracket_table(paired: pd.DataFrame, results: Path) -> str:
    """Median BOF slag peak with sinks / without, for the three site bases."""
    b = paired[paired.reagent_id == "bof_slag"].set_index(CASE)
    arms = {
        k: pd.read_csv(results / "t010c" / f"{s}-cases.csv").set_index(CASE)
        for k, s in BRACKET.items()
    }
    lines = [
        "| Element | Redox | HFO density (upper bound) | Hematite 90 m²/g | Hematite 2 m²/g |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for e in ELEMENTS:
        col = f"peak_{e}_mol_per_kgw"
        for redox in ("anoxic", "oxic"):
            sub = b.xs(redox, level="redox", drop_level=False)
            off = sub[col + "_off"]
            off = off[off >= RATIO_FLOOR_MOL_PER_KGW]
            if off.empty:
                continue
            cells = [_fmt((sub[col + "_on"].reindex(off.index) / off).median())]
            for k in BRACKET:
                cells.append(_fmt((arms[k][col].reindex(off.index) / off).median()))
            lines.append(f"| {e} | {redox} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def figure(paired: pd.DataFrame, results: Path) -> None:
    b = paired[paired.reagent_id == "bof_slag"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
    for redox, marker in (("oxic", "o"), ("anoxic", "s")):
        g = b[b.redox == redox]
        ax1.scatter(
            g.temperature_k - 273.15,
            g["peak_Cr(6)_mol_per_kgw_off"],
            marker=marker,
            label=f"{redox}, no sink",
            facecolors="none",
            edgecolors="C0" if redox == "oxic" else "C1",
        )
        ax1.scatter(
            g.temperature_k - 273.15,
            g["peak_Cr(6)_mol_per_kgw_on"],
            marker=marker,
            label=f"{redox}, HFO sink",
            color="C0" if redox == "oxic" else "C1",
            s=12,
        )
    ax1.set_yscale("log")
    ax1.set_xlabel("Temperature (°C)")
    ax1.set_ylabel("Peak Cr(VI) (mol/kgw)")
    ax1.set_title("BOF slag: oxic vs anoxic Cr(VI)")
    ax1.legend(fontsize=8)
    bx = b.set_index(CASE)
    arms = {
        k: pd.read_csv(results / "t010c" / f"{s}-cases.csv").set_index(CASE)
        for k, s in BRACKET.items()
    }
    labels, series = ["HFO density", "Hematite 90 m²/g", "Hematite 2 m²/g"], []
    for e in ("As", "V", "Cr", "Ni"):
        col = f"peak_{e}_mol_per_kgw"
        off = bx[col + "_off"]
        series.append(
            [
                (bx[col + "_on"] / off).median(),
                *[(arms[k][col].reindex(off.index) / off).median() for k in BRACKET],
            ]
        )
    width = 0.25
    for i, label in enumerate(labels):
        ax2.bar([j + (i - 1) * width for j in range(4)], [s[i] for s in series], width, label=label)
    ax2.set_xticks(range(4), ["As", "V", "Cr", "Ni"])
    ax2.axhline(1.0, color="grey", lw=0.8)
    ax2.set_ylabel("Median peak with sink / without")
    ax2.set_title("BOF slag sink bracket (all cases)")
    ax2.legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(OUT / f"t010c-sinks.{ext}", dpi=150)


if __name__ == "__main__":
    results = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("results")
    paired = pd.read_csv(results / "t010c" / f"{PAIRED}-paired.csv")
    index = run_index(results)
    index.to_csv(OUT / "t010c-run-index.csv", index=False)
    figure(paired, results)
    complete = paired.dropna(subset=["run_key_on"])
    print(f"runs={len(index)} paired_cases={len(paired)} complete_pairs={len(complete)}")
    dv = (complete.delta_volume_2yr_on - complete.delta_volume_2yr_off).abs()
    dc = (complete.co2_t_per_t_final_on - complete.co2_t_per_t_final_off).abs()
    print(
        f"sink effect on carbonation: max |d volume gain| {dv.max():.4g} "
        f"({complete.scenario_id_off[dv.idxmax()]}), max |d CO2| {dc.max():.4g} t/t "
        f"({complete.scenario_id_off[dc.idxmax()]})\n"
    )
    print(peak_table(paired), "\n")
    print(bof_cr6_table(paired), "\n")
    print(bracket_table(paired, results))
