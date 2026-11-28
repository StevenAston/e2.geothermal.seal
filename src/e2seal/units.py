"""SI <-> PHREEQC unit conversions.

Mandatory boundary rule (AGENTS.md Rule 3, SPEC §5.4):
only ``e2seal.engine`` may import this module. All other modules operate in SI units
(K, Pa, kg, mol, m, s).
"""

from __future__ import annotations

ZERO_CELSIUS_K: float = 273.15
STD_ATM_PA: float = 101_325.0
BAR_PA: float = 100_000.0


def kelvin_to_celsius(temp_k: float) -> float:
    """Convert temperature from Kelvin (SI) to degrees Celsius (PHREEQC)."""
    return temp_k - ZERO_CELSIUS_K


def celsius_to_kelvin(temp_c: float) -> float:
    """Convert temperature from degrees Celsius (PHREEQC) to Kelvin (SI)."""
    return temp_c + ZERO_CELSIUS_K


def pascal_to_atm(pressure_pa: float) -> float:
    """Convert pressure from Pascals (SI) to standard atmospheres (PHREEQC)."""
    return pressure_pa / STD_ATM_PA


def atm_to_pascal(pressure_atm: float) -> float:
    """Convert pressure from standard atmospheres (PHREEQC) to Pascals (SI)."""
    return pressure_atm * STD_ATM_PA


def pascal_to_bar(pressure_pa: float) -> float:
    """Convert pressure from Pascals (SI) to bar (EOS reference comparisons)."""
    return pressure_pa / BAR_PA


def bar_to_pascal(pressure_bar: float) -> float:
    """Convert pressure from bar to Pascals (SI)."""
    return pressure_bar * BAR_PA


def cubic_metre_to_litre(volume_m3: float) -> float:
    """Convert volume from cubic metres (SI) to litres (PHREEQC GAS_PHASE)."""
    return volume_m3 * 1000.0
