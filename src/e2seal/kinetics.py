"""Resolve SI mineral kinetics and render PHREEQC reaction programs (SPEC §6.3)."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from itertools import pairwise
from pathlib import Path
from string import Template

from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, field_validator

from e2seal.reagents import ReagentSpec
from e2seal.registry import Registry, RegistryValidationError

GAS_CONSTANT = 8.31446261815324  # J/(mol K), N_A * k_B (SI defining constants)


class KineticControls(BaseModel):
    """Absolute elapsed output times from the beginning of a run.

    ``steps_per_decade`` > 0 ends the first CVODE interval at ``integration_anchor_s`` (or the
    first output, if earlier) and splits every later interval into equal-ratio sub-intervals,
    at least that many per decade of elapsed time (T0.10a).
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    output_times_s: tuple[PositiveFloat, ...] = Field(min_length=1)
    tolerance_mol: PositiveFloat = 1e-10
    # T0.10g: CVODE -tol for the nucleating new phases only (NUCLEATING_SECONDARIES). A 1e-8 mol
    # tolerance hides the first nuclei, so CVODE can clamp them to zero (T0.10a mode B); a
    # tolerance this small on every reactant is far too slow. None keeps tolerance_mol.
    nucleating_tolerance_mol: PositiveFloat | None = None
    cell: int = Field(default=1, gt=0, strict=True)
    steps_per_decade: int = Field(default=0, ge=0, strict=True)
    integration_anchor_s: PositiveFloat = 1.0

    @field_validator("output_times_s")
    @classmethod
    def _increasing(cls, times: tuple[float, ...]) -> tuple[float, ...]:
        if any(b <= a for a, b in pairwise(times)):
            raise ValueError("output_times_s must increase strictly")
        return times


@dataclass(frozen=True)
class KineticBlocks:
    """Insert rates and kinetics into the input and retain parameter IDs for the manifest.

    ``output_steps`` holds the 1-based KINETICS step at each requested output time.
    """

    rates: str
    kinetics: str
    parameter_ids: tuple[str, ...]
    output_steps: tuple[int, ...]


def integration_times(controls: KineticControls) -> tuple[tuple[float, ...], tuple[int, ...]]:
    """Return elapsed times at the end of each CVODE interval and the steps of requested outputs.

    Sub-intervals give the T0.10a clamp guard every node to inspect and shorten backward-Euler
    CVODE runs; on their own they do not prevent PHREEQC's clamp (docs/validation/t010a.md).
    """
    nodes = controls.output_times_s
    if controls.steps_per_decade and controls.integration_anchor_s < nodes[0]:
        nodes = (controls.integration_anchor_s, *nodes)
    requested = set(controls.output_times_s)
    times: list[float] = []
    steps: list[int] = []
    for start, end in pairwise((0.0, *nodes)):
        n = 1
        if start > 0 and controls.steps_per_decade:
            n = max(1, math.ceil(controls.steps_per_decade * math.log10(end / start)))
        times.extend(start * (end / start) ** (j / n) for j in range(1, n))
        times.append(end)
        if end in requested:
            steps.append(len(times))
    return tuple(times), tuple(steps)


def _positive(value: float, name: str) -> float:
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be positive and finite")
    return value


def specific_surface_area(density_kg_m3: float, diameter_m: float, roughness: float) -> float:
    """Surface area of spherical particles per unit mass (m²/kg), SPEC §6.3."""
    return (
        6
        * _positive(roughness, "roughness")
        / _positive(density_kg_m3, "density_kg_m3")
        / _positive(diameter_m, "diameter_m")
    )


# The explicit mechanism list makes a missing registry coefficient an error. Each
# waste analogue has its own parameter IDs so its uncertainty can be varied separately.
_ACID = ("acid", "neutral")
_BASE = (*_ACID, "base")
_NEUTRAL = ("neutral",)
_CARBONATE = (*_ACID, "carbonate")
_LAWS: dict[str, tuple[str, tuple[str, ...]]] = {
    "Akermanite": ("akermanite", _ACID),
    "Albite(low)": ("albite", _BASE),
    "Amorphous_silica": ("amorphous_silica", _NEUTRAL),
    "Annite": ("annite", _ACID),
    "Anorthite": ("anorthite", _ACID),
    "Boehmite": ("boehmite", _BASE),
    "C3FH6": ("hydrogarnet", _ACID),
    "Calcite": ("calcite", _CARBONATE),
    "Chalcedony": ("silica_growth", _NEUTRAL),
    "Diopside": ("diopside", _ACID),
    "Enstatite(alpha)": ("enstatite", _ACID),
    "Fayalite": ("fayalite", _ACID),
    "Forsterite": ("forsterite", _ACID),
    "Gehlenite": ("gehlenite", _ACID),
    "Gibbsite": ("gibbsite", _BASE),
    "Goethite": ("goethite", _NEUTRAL),
    "Hedenbergite": ("hedenbergite", _ACID),
    "Hematite": ("hematite", _ACID),
    "Larnite(beta)": ("larnite", _NEUTRAL),
    "Lime": ("lime", _NEUTRAL),
    "Magnesite(Natur)": ("magnesite", _CARBONATE),
    "Magnetite": ("magnetite", _ACID),
    "Microcline": ("microcline", _BASE),
    "Mullite": ("mullite", _ACID),
    "Na2O": ("sodium_oxide", _NEUTRAL),
    "Nepheline": ("nepheline", _BASE),
    "Periclase": ("periclase", _ACID),
    "Phlogopite": ("phlogopite", _NEUTRAL),
    "Portlandite": ("portlandite", _NEUTRAL),
    "Quartz(alpha)": ("quartz", ("neutral", "base")),
    "Sillimanite": ("sillimanite", _ACID),
    "Wollastonite": ("wollastonite", _ACID),
    "Wustite": ("wustite", _ACID),
}
_SECONDARIES = {
    "Calcite": "calcite",
    "Magnesite(Natur)": "magnesite",
    "Quartz(alpha)": "quartz",
    "Chalcedony": "chalcedony",
}
# Kinetic reactant name -> database phase for each newly precipitated product.
SECONDARY_REACTANTS = {f"secondary_{profile}": phase for phase, profile in _SECONDARIES.items()}
# New phases that start from nuclei alone in every case. Quartz and chalcedony are seeded by
# primary quartz where present (T0.10g per-phase tolerance, T0.10h growth seed).
NUCLEATING_SECONDARIES = frozenset({"secondary_calcite", "secondary_magnesite"})
# BASIC line for the T0.10h growth seed, after the primary seed lines (101, 102, ...).
GROWTH_SEED_LINE = 900


class _Parameters:
    """Check the units of coefficients as they enter BASIC and record their provenance."""

    def __init__(self, registry: Registry) -> None:
        self.registry = registry
        self.ids: set[str] = set()

    def get(self, name: str, unit: str, *, positive: bool = True) -> float:
        key = f"kin.{name}"
        if key not in self.registry:
            raise RegistryValidationError(f"Missing kinetic parameter '{key}'")
        entry = self.registry.get(key)
        if entry.unit != unit or (positive and entry.value <= 0):
            sign = "a positive" if positive else "a finite"
            raise RegistryValidationError(f"'{key}' requires {sign} value in {unit}")
        self.ids.add(key)
        return entry.value

    def forward(self, profile: str, mechanisms: tuple[str, ...]) -> str:
        """Sum the forward areal fluxes, in mol/(m² s)."""
        terms = []
        for mechanism in mechanisms:
            key = f"{profile}.{mechanism}"
            k25 = self.get(f"{key}.k25", "mol/(m^2 s)")
            ea = self.get(f"{key}.ea", "J/mol", positive=False)
            term = f"{k25} * EXP(({ea}) * thermal)"
            if mechanism != "neutral":
                order = self.get(f"{key}.order", "1", positive=False)
                species = "CO2" if mechanism == "carbonate" else "H+"
                term += f' * ACT("{species}")^({order})'
            terms.append(term)
        return "(" + " + ".join(terms) + ")"

    def dissolution(self, phase: str, basalt_glass: bool = False) -> str:
        profile, mechanisms = _LAWS[phase]
        if basalt_glass:
            forward = self.forward("basalt_glass", _NEUTRAL)
            k4 = self.get("basalt_glass.k4", "1")
            # Gislason & Oelkers eq. 12, rearranged to remain finite at zero Al.
            forward += f' * ACT("H+") / (ACT("Al+3") + {k4} * ACT("H+")^3)^(1/3)'
        else:
            forward = self.forward(profile, mechanisms)
        if phase == "Chalcedony":
            # The reverse silica coefficient requires the equilibrium H4SiO4 activity.
            forward += ' * 10^LK_PHASE("Chalcedony") * ACT("H2O")^2'
        specific_p = phase in ("Calcite", "Magnesite(Natur)")
        p = self.get(f"{profile}.affinity_p" if specific_p else "affinity_p", "1")
        q = self.get("affinity_q", "1")
        return f"{forward} * (1 - omega^{p})^{q}"

    def growth(self, phase: str) -> str:
        if phase == "Magnesite(Natur)":
            k = self.forward("magnesite_growth", _NEUTRAL)
            order = self.get("magnesite_growth.order", "1")
            return f"{k} * (omega - 1)^{order}"
        if phase == "Calcite":
            k = self.forward(*_LAWS[phase])
            p = self.get("calcite.affinity_p", "1")
            return f"{k} * (omega^{p} - 1)"
        # Rimstidt & Barnes: k_minus * (a_H4SiO4 - a_H4SiO4,sat).
        return self.forward("silica_growth", _NEUTRAL) + ' * ACT("H4SiO4") * (1 - 1 / omega)'


@cache
def _template(filename: str) -> Template:
    return Template((Path(__file__).with_name("templates") / filename).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class _Solid:
    name: str
    phase: str
    moles: float
    area: float  # primary: m² initially, secondary: m²/mol of new crystals
    seed_coefficients: tuple[float, ...] = ()

    def inventory(self, tolerance: float) -> str:
        return _template("kinetic_reactant.pqi").substitute(
            name=self.name,
            phase=self.phase,
            moles=self.moles,
            parameters=" ".join(map(str, (self.area, *self.seed_coefficients))),
            tolerance=tolerance,
        )


def build_kinetics(
    registry: Registry,
    loadings: Sequence[tuple[ReagentSpec, float]],
    diameter_m: float,
    controls: KineticControls,
    *,
    kinetic_secondaries: bool = True,
    primary_rate_multiplier: float = 1.0,
    growth_seed_mol: float = 0.0,
) -> KineticBlocks:
    """Build reactions for (reagent, kg) loads. An empty load permits fluid-only precipitation.

    ``growth_seed_mol`` (T0.10h) gives NUCLEATING_SECONDARIES the growth area of that many moles
    of new crystals while supersaturated, without adding solid: at M = 0 PHREEQC's CVODE clamp
    can otherwise hold them at zero (T0.10a mode B). Dissolution still uses M alone.
    """
    _positive(diameter_m, "diameter_m")
    params = _Parameters(registry)
    common = {
        "reference_k": params.get("reference_temperature", "K"),
        "gas_constant": GAS_CONSTANT,
    }
    solids: dict[str, _Solid] = {}
    programs: list[str] = []
    for reagent, mass_kg in sorted(loadings, key=lambda item: item[0].id):
        _positive(mass_kg, "mass_kg")
        area_per_kg = specific_surface_area(
            reagent.density.value, diameter_m, params.get("roughness", "1")
        )
        for component in reagent.phases:
            phase = component.db_phase
            name = f"primary_{reagent.id}_{component.name}"
            if name in solids or not re.fullmatch(r"[a-z0-9_]+", name):
                raise ValueError(f"Duplicate or invalid kinetic reactant name: {name}")
            if phase not in _LAWS:
                raise RegistryValidationError(f"No dissolution law for '{name}' ({phase})")
            mass = mass_kg * component.mass_fraction.value
            # The multiplier scales reactive area only; seed areas below use the unscaled area.
            solids[name] = _Solid(
                name,
                phase,
                mass / component.molar_mass.value,
                mass * area_per_kg * primary_rate_multiplier,
            )
            glass = (reagent.id, component.name, phase) == ("basalt", "basaltic_glass", "Diopside")
            programs.append(
                _template("primary_rate.bas").substitute(
                    **common, name=name, phase=phase, dissolution=params.dissolution(phase, glass)
                )
            )

    if kinetic_secondaries:
        crystal_d = params.get("crystallite_diameter", "m")
        for phase, profile in _SECONDARIES.items():
            name = f"secondary_{profile}"
            seeds = [s for s in solids.values() if s.phase == phase and s.moles > 0]
            lines = [
                _template("seed_area.bas")
                .substitute(line=101 + i, name=s.name, index=2 + i)
                .rstrip()
                for i, s in enumerate(seeds)
            ]
            if growth_seed_mol > 0 and name in NUCLEATING_SECONDARIES:
                lines.append(f"  {GROWTH_SEED_LINE} area = area + {growth_seed_mol} * PARM(1)")
            seed_lines = "\n".join(lines)
            volume = params.get(f"{profile}.molar_volume", "m^3/mol")
            solids[name] = _Solid(
                name,
                phase,
                0,
                6 * volume / crystal_d,
                tuple(s.area / primary_rate_multiplier / s.moles ** (2 / 3) for s in seeds),
            )
            programs.append(
                _template("secondary_rate.bas").substitute(
                    **common,
                    name=name,
                    phase=phase,
                    dissolution=params.dissolution(phase),
                    seed_lines=seed_lines,
                    growth=params.growth(phase),
                    barrier=params.get(f"{profile}.nucleation_barrier", "K^3"),
                    prefactor=params.get(f"{profile}.nucleation_prefactor", "mol/(kg s)"),
                )
            )

    if not solids:
        raise ValueError("KINETICS needs a primary or secondary reactant")
    times, output_steps = integration_times(controls)
    durations = [str(b - a) for a, b in pairwise((0.0, *times))]
    return KineticBlocks(
        rates=_template("rates.pqi").substitute(programs="\n".join(programs)),
        kinetics=_template("kinetics.pqi").substitute(
            cell=controls.cell,
            reactants="\n".join(
                s.inventory(
                    controls.nucleating_tolerance_mol
                    if controls.nucleating_tolerance_mol and s.name in NUCLEATING_SECONDARIES
                    else controls.tolerance_mol
                )
                for s in solids.values()
            ),
            durations=" ".join(durations),
        ),
        parameter_ids=tuple(sorted(params.ids)),
        output_steps=output_steps,
    )
