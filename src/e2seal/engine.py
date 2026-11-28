"""PHREEQC execution boundary for e2seal.

All PHREEQC-specific bindings and SI <-> PHREEQC unit conversions live in this module
(SPEC §5.2, AGENTS.md Rule 3). Stage 0 batch runs execute via the official USGS
IPhreeqc C API exported by the ``phreeqcrm`` compiled extension; Stage 1 stateful
transport will use ``phreeqcrm.PhreeqcRM`` (T1.4).
"""

from __future__ import annotations

import ctypes
import hashlib
import os
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Any

import pandas as pd
import phreeqcrm
import phreeqcrm._phreeqcrm as _phreeqcrm_ext
from pydantic import BaseModel, ConfigDict

from e2seal.units import kelvin_to_celsius, pascal_to_atm, pascal_to_bar

ENGINE_SCHEMA_VERSION = "2"

_TT_EMPTY = 0
_TT_ERROR = 1
_TT_LONG = 2
_TT_DOUBLE = 3
_TT_STRING = 4


class PhreeqcExecutionError(RuntimeError):
    """Raised when IPhreeqc fails to load a database or execute an input script."""


class EngineVersions(BaseModel):
    """Immutable provenance metadata captured for every PHREEQC execution."""

    model_config = ConfigDict(frozen=True)

    phreeqc_version: str
    binding_name: str
    binding_version: str
    phreeqcrm_version: str
    database_name: str
    database_sha256: str
    overlay_name: str | None = None
    overlay_sha256: str | None = None
    engine_schema_version: str = ENGINE_SCHEMA_VERSION


@dataclass(frozen=True)
class PhreeqcJob:
    """Picklable job descriptor for process-pool execution under Windows spawn."""

    input_text: str
    database: Path
    overlay: Path | None = None
    capture_output: bool = False


@dataclass(frozen=True)
class EngineResult:
    """Parsed PHREEQC outputs and execution provenance."""

    tables: dict[int, pd.DataFrame]
    output_text: str | None
    warnings: str
    versions: EngineVersions

    @property
    def table(self) -> pd.DataFrame:
        """Return the single SELECTED_OUTPUT table when exactly one table is present."""
        if len(self.tables) != 1:
            raise ValueError(
                f"Expected exactly 1 SELECTED_OUTPUT table, found {len(self.tables)} "
                f"(keys: {sorted(self.tables)})"
            )
        return next(iter(self.tables.values()))


class _VarUnion(ctypes.Union):
    _fields_ = [
        ("long_value", ctypes.c_long),
        ("double_value", ctypes.c_double),
        ("string_value", ctypes.c_char_p),
        ("error_code", ctypes.c_int),
    ]


class _Var(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("value", _VarUnion),
    ]


@lru_cache(maxsize=1)
def _iphreeqc_lib() -> ctypes.CDLL:
    """Bind the USGS IPhreeqc C API from phreeqcrm's compiled shared library."""
    lib_path = Path(_phreeqcrm_ext.__file__).resolve()
    lib = ctypes.CDLL(str(lib_path))

    c_int = ctypes.c_int
    c_char_p = ctypes.c_char_p

    signatures: list[tuple[str, list[Any], Any]] = [
        ("CreateIPhreeqc", [], c_int),
        ("DestroyIPhreeqc", [c_int], c_int),
        ("GetVersionString", [], c_char_p),
        ("LoadDatabaseString", [c_int, c_char_p], c_int),
        ("RunString", [c_int, c_char_p], c_int),
        ("SetOutputStringOn", [c_int, c_int], c_int),
        ("GetOutputString", [c_int], c_char_p),
        ("GetErrorString", [c_int], c_char_p),
        ("GetWarningString", [c_int], c_char_p),
        ("GetSelectedOutputCount", [c_int], c_int),
        ("GetNthSelectedOutputUserNumber", [c_int, c_int], c_int),
        ("SetCurrentSelectedOutputUserNumber", [c_int, c_int], c_int),
        ("GetSelectedOutputRowCount", [c_int], c_int),
        ("GetSelectedOutputColumnCount", [c_int], c_int),
        ("GetSelectedOutputValue", [c_int, c_int, c_int, ctypes.POINTER(_Var)], c_int),
    ]
    for name, argtypes, restype in signatures:
        fn = getattr(lib, name)
        fn.argtypes = argtypes
        fn.restype = restype

    for optional_toggle in ("SetOutputFileOn", "SetSelectedOutputFileOn", "SetErrorStringOn"):
        if hasattr(lib, optional_toggle):
            fn = getattr(lib, optional_toggle)
            fn.argtypes = [c_int, c_int]
            fn.restype = c_int

    return lib


def default_worker_count() -> int:
    """Return capped worker count: max(1, floor(0.5 * logical CPUs)) (SPEC §5.5)."""
    logical = os.cpu_count() or 2
    return max(1, logical // 2)


def temp_k_to_phreeqc_c(temp_k: float) -> float:
    """Convert SI temperature (K) to PHREEQC temperature (°C) at the engine boundary."""
    return kelvin_to_celsius(temp_k)


def pressure_pa_to_phreeqc_atm(pressure_pa: float) -> float:
    """Convert SI pressure (Pa) to PHREEQC pressure (atm) at the engine boundary."""
    return pascal_to_atm(pressure_pa)


def pressure_pa_to_bar(pressure_pa: float) -> float:
    """Convert SI pressure (Pa) to bar at the engine/EOS boundary."""
    return pascal_to_bar(pressure_pa)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file's raw bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_thermo_database(name: str, thermo_dir: Path | None = None) -> Path:
    """Resolve a thermodynamic database or overlay file under data/thermo/."""
    base_dir = (
        thermo_dir
        if thermo_dir is not None
        else Path(__file__).resolve().parents[2] / "data" / "thermo"
    )
    candidate = base_dir / name
    if not candidate.is_file():
        raise FileNotFoundError(f"Thermodynamic database file not found: {candidate}")
    return candidate


def _decode_c_str(raw: bytes | None) -> str:
    if not raw:
        return ""
    return raw.decode("utf-8", errors="replace")


def _extract_var(var: _Var, row: int, col: int) -> Any:
    vtype = var.type
    if vtype == _TT_DOUBLE:
        return float(var.value.double_value)
    if vtype == _TT_LONG:
        return int(var.value.long_value)
    if vtype == _TT_STRING:
        return _decode_c_str(var.value.string_value)
    if vtype == _TT_EMPTY:
        return None
    if vtype == _TT_ERROR:
        raise PhreeqcExecutionError(
            f"IPhreeqc SELECTED_OUTPUT returned TT_ERROR ({var.value.error_code}) "
            f"at row={row}, col={col}"
        )
    raise PhreeqcExecutionError(f"Unknown IPhreeqc VAR type {vtype} at row={row}, col={col}")


def _read_selected_outputs(lib: ctypes.CDLL, instance_id: int) -> dict[int, pd.DataFrame]:
    tables: dict[int, pd.DataFrame] = {}
    count = lib.GetSelectedOutputCount(instance_id)
    var = _Var()

    for idx in range(count):
        user_num = lib.GetNthSelectedOutputUserNumber(instance_id, idx)
        if user_num < 0:
            raise PhreeqcExecutionError(
                f"Failed to query SELECTED_OUTPUT user number at index {idx}"
            )
        rc = lib.SetCurrentSelectedOutputUserNumber(instance_id, user_num)
        if rc != 0:
            raise PhreeqcExecutionError(
                f"Failed to select SELECTED_OUTPUT user number {user_num} (rc={rc})"
            )

        nrows = lib.GetSelectedOutputRowCount(instance_id)
        ncols = lib.GetSelectedOutputColumnCount(instance_id)
        if nrows <= 0 or ncols <= 0:
            tables[user_num] = pd.DataFrame()
            continue

        headers: list[str] = []
        for col in range(ncols):
            rc = lib.GetSelectedOutputValue(instance_id, 0, col, ctypes.byref(var))
            if rc != 0:
                raise PhreeqcExecutionError(
                    f"GetSelectedOutputValue failed at header col={col} (rc={rc})"
                )
            header_val = _extract_var(var, 0, col)
            headers.append(str(header_val).strip() if header_val is not None else f"col_{col}")

        rows: list[list[Any]] = []
        for row in range(1, nrows):
            record: list[Any] = []
            for col in range(ncols):
                rc = lib.GetSelectedOutputValue(instance_id, row, col, ctypes.byref(var))
                if rc != 0:
                    raise PhreeqcExecutionError(
                        f"GetSelectedOutputValue failed at row={row}, col={col} (rc={rc})"
                    )
                record.append(_extract_var(var, row, col))
            rows.append(record)

        tables[user_num] = pd.DataFrame(rows, columns=headers)

    return tables


def _combine_database_and_overlay(db_bytes: bytes, overlay_bytes: bytes) -> bytes:
    """Append an overlay after stripping trailing END and comment lines."""
    lines = db_bytes.splitlines()
    while lines:
        stripped = lines[-1].strip()
        code_part = stripped.split(b"#", 1)[0].strip().rstrip(b";")
        if not code_part or code_part.upper() == b"END":
            lines.pop()
            continue
        break
    base_clean = b"\n".join(lines) + b"\n"
    return base_clean + overlay_bytes + b"\n"


def run_phreeqc(
    input_text: str,
    database: Path,
    overlay: Path | None = None,
    *,
    capture_output: bool = False,
) -> EngineResult:
    """Execute a PHREEQC input string against a database (+ optional overlay) via IPhreeqc."""
    if not database.is_file():
        raise FileNotFoundError(f"Database file not found: {database}")
    db_bytes = database.read_bytes()
    db_sha = hashlib.sha256(db_bytes).hexdigest()

    overlay_sha: str | None = None
    overlay_name: str | None = None
    if overlay is not None:
        if not overlay.is_file():
            raise FileNotFoundError(f"Database overlay file not found: {overlay}")
        overlay_bytes = overlay.read_bytes()
        overlay_sha = hashlib.sha256(overlay_bytes).hexdigest()
        overlay_name = overlay.name
        combined_db_bytes = _combine_database_and_overlay(db_bytes, overlay_bytes)
    else:
        combined_db_bytes = db_bytes

    lib = _iphreeqc_lib()
    instance_id = lib.CreateIPhreeqc()
    if instance_id < 0:
        raise PhreeqcExecutionError(f"CreateIPhreeqc failed with code {instance_id}")

    try:
        if hasattr(lib, "SetOutputFileOn"):
            lib.SetOutputFileOn(instance_id, 0)
        if hasattr(lib, "SetSelectedOutputFileOn"):
            lib.SetSelectedOutputFileOn(instance_id, 0)
        if hasattr(lib, "SetErrorStringOn"):
            lib.SetErrorStringOn(instance_id, 1)
        if capture_output:
            lib.SetOutputStringOn(instance_id, 1)

        db_errors = lib.LoadDatabaseString(instance_id, combined_db_bytes)
        if db_errors != 0:
            err_msg = _decode_c_str(lib.GetErrorString(instance_id))
            raise PhreeqcExecutionError(
                f"LoadDatabaseString reported {db_errors} error(s) for '{database.name}':\n"
                f"{err_msg}"
            )

        run_errors = lib.RunString(instance_id, input_text.encode("utf-8"))
        if run_errors != 0:
            err_msg = _decode_c_str(lib.GetErrorString(instance_id))
            raise PhreeqcExecutionError(
                f"PHREEQC RunString failed with {run_errors} error(s):\n{err_msg}"
            )

        tables = _read_selected_outputs(lib, instance_id)
        output_text = _decode_c_str(lib.GetOutputString(instance_id)) if capture_output else None
        warnings = _decode_c_str(lib.GetWarningString(instance_id))
        phreeqc_ver = _decode_c_str(lib.GetVersionString())
    finally:
        lib.DestroyIPhreeqc(instance_id)

    rm_version = metadata.version("phreeqcrm")
    versions = EngineVersions(
        phreeqc_version=phreeqc_ver,
        binding_name="phreeqcrm.iphreeqc",
        binding_version=rm_version,
        phreeqcrm_version=rm_version,
        database_name=database.name,
        database_sha256=db_sha,
        overlay_name=overlay_name,
        overlay_sha256=overlay_sha,
    )
    return EngineResult(
        tables=tables, output_text=output_text, warnings=warnings, versions=versions
    )


def run_phreeqc_worker(job: PhreeqcJob) -> EngineResult:
    """Top-level picklable worker for process-pool execution under Windows spawn."""
    return run_phreeqc(
        job.input_text,
        job.database,
        overlay=job.overlay,
        capture_output=job.capture_output,
    )


def create_phreeqcrm_module(n_grid: int, n_threads: int | None = None) -> phreeqcrm.PhreeqcRM:
    """Create a PhreeqcRM instance with threads capped per SPEC §5.5 / AGENTS.md Rule 6."""
    threads = default_worker_count() if n_threads is None else max(1, n_threads)
    return phreeqcrm.PhreeqcRM(n_grid, threads)
