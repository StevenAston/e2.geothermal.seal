"""PHREEQC execution boundary for e2seal.

All PHREEQC-specific bindings and SI <-> PHREEQC unit conversions live in this module
(SPEC §5.2, AGENTS.md Rule 3). Stage 0 batch runs execute via the official USGS
IPhreeqc C API exported by the ``phreeqcrm`` compiled extension; Stage 1 stateful
transport will use ``phreeqcrm.PhreeqcRM`` (T1.4).
"""

from __future__ import annotations

import ctypes
import hashlib
import math
import multiprocessing
import os
import pickle
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata
from multiprocessing.connection import Connection, wait
from multiprocessing.process import BaseProcess
from pathlib import Path
from typing import Any

import pandas as pd
import phreeqcrm
import phreeqcrm._phreeqcrm as _phreeqcrm_ext
from CoolProp.CoolProp import PropsSI
from pydantic import BaseModel, ConfigDict

from e2seal.progress import progress_bar
from e2seal.units import (
    celsius_to_kelvin,
    cubic_metre_to_litre,
    kelvin_to_celsius,
    pascal_to_atm,
    pascal_to_bar,
)

ENGINE_SCHEMA_VERSION = "4"

_TT_EMPTY = 0
_TT_ERROR = 1
_TT_LONG = 2
_TT_DOUBLE = 3
_TT_STRING = 4

# Stagger imports of the native PHREEQC extension on Windows. Launching every
# interpreter at once can stall startup even when the solver pool has CPU headroom.
_WINDOWS_WORKER_STARTUP_LIMIT = 4


class PhreeqcExecutionError(RuntimeError):
    """Raised when IPhreeqc fails to load a database or execute an input script."""


class PhreeqcTimeoutError(PhreeqcExecutionError):
    """Raised when a spawned PHREEQC worker exceeds its per-case timeout."""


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

    lib.SetBasicCallback.argtypes = [c_int, _BasicCallback, ctypes.c_void_p]
    lib.SetBasicCallback.restype = c_int
    return lib


# IPhreeqc BASIC CALLBACK(x1, x2, str) hook: double fcn(double, double, const char*, void*).
_BasicCallback = ctypes.CFUNCTYPE(
    ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_char_p, ctypes.c_void_p
)
# RATES programs run on every CVODE right-hand-side evaluation, so a CALLBACK there sees
# integration inside a step; USER_PUNCH would only fire at output rows.
_PROGRESS_LINE = '  1 e2s_progress = CALLBACK(SIM_TIME, STEP_NO, "progress")'
# Wall-clock spacing of progress messages from a spawned worker (reporting only).
PROGRESS_INTERVAL_S = 30.0


def _with_progress_hook(input_text: str) -> str:
    """Add a read-only CALLBACK line to the first RATES program, if there is one.

    Applied at execution time, after the run key has hashed ``input_text``: the line only
    reads SIM_TIME and STEP_NO and never SAVEs, so it cannot change what a run computes.
    """
    lines = input_text.splitlines()
    in_rates = False
    for i, line in enumerate(lines):
        word = line.strip()
        if word.upper() == "RATES":
            in_rates = True
        elif in_rates and word == "-start":
            if i + 1 < len(lines) and lines[i + 1].split()[:1] == ["1"]:
                raise PhreeqcExecutionError("RATES program already uses BASIC line 1")
            return "\n".join([*lines[: i + 1], _PROGRESS_LINE, *lines[i + 1 :]]) + "\n"
    return input_text


def default_worker_count() -> int:
    """Return capped worker count: max(1, floor(0.5 * logical CPUs)) (SPEC §5.5)."""
    logical = os.cpu_count() or 2
    return max(1, logical // 2)


def temp_k_to_phreeqc_c(temp_k: float) -> float:
    """Convert SI temperature (K) to PHREEQC temperature (°C) at the engine boundary."""
    return kelvin_to_celsius(temp_k)


def phreeqc_c_to_temp_k(temp_c: float) -> float:
    """Convert PHREEQC temperature (°C) back to SI temperature (K) at the engine boundary."""
    return celsius_to_kelvin(temp_c)


def pressure_pa_to_phreeqc_atm(pressure_pa: float) -> float:
    """Convert SI pressure (Pa) to PHREEQC pressure (atm) at the engine boundary."""
    return pascal_to_atm(pressure_pa)


def pressure_pa_to_bar(pressure_pa: float) -> float:
    """Convert SI pressure (Pa) to bar at the engine/EOS boundary."""
    return pascal_to_bar(pressure_pa)


def volume_m3_to_phreeqc_l(volume_m3: float) -> float:
    """Convert SI volume (m^3) to PHREEQC volume (L) at the engine boundary."""
    return cubic_metre_to_litre(volume_m3)


def co2_h2o_gas_pressures_atm(temp_k: float, total_pressure_pa: float) -> tuple[float, float]:
    """Return ``(p_co2_atm, p_h2o_atm)`` partitioning total pressure via IF97 saturation."""
    if temp_k <= 273.16 or temp_k >= 647.0:
        raise ValueError(
            f"temp_k must lie within liquid-vapour saturation range (273.16, 647.0) K, got {temp_k}"
        )
    if total_pressure_pa <= 0.0:
        raise ValueError(f"total_pressure_pa must be > 0 Pa, got {total_pressure_pa}")
    p_sat_pa = float(PropsSI("P", "T", temp_k, "Q", 1, "IF97::Water"))
    p_h2o_pa = min(p_sat_pa, 0.8 * total_pressure_pa)
    p_co2_pa = total_pressure_pa - p_h2o_pa
    return pressure_pa_to_phreeqc_atm(p_co2_pa), pressure_pa_to_phreeqc_atm(p_h2o_pa)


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
    on_progress: Callable[[float, int], None] | None = None,
) -> EngineResult:
    """Execute a PHREEQC input string against a database (+ optional overlay) via IPhreeqc.

    ``on_progress(sim_time_s, step_no)`` is called from inside kinetic integration on every
    rate evaluation; it must be cheap and must not raise.
    """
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

        run_text = input_text
        if on_progress is not None:

            def _hook(x1: float, x2: float, _tag: bytes | None, _cookie: int | None) -> float:
                on_progress(x1, int(x2))
                return 0.0

            hook = _BasicCallback(_hook)  # kept referenced until RunString returns
            lib.SetBasicCallback(instance_id, hook, None)
            run_text = _with_progress_hook(input_text)

        run_errors = lib.RunString(instance_id, run_text.encode("utf-8"))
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


def run_phreeqc_worker(
    job: PhreeqcJob, on_progress: Callable[[float, int], None] | None = None
) -> EngineResult:
    """Top-level picklable worker for process-pool execution under Windows spawn."""
    return run_phreeqc(
        job.input_text,
        job.database,
        overlay=job.overlay,
        capture_output=job.capture_output,
        on_progress=on_progress,
    )


def _phreeqc_pipe_worker(in_conn: Connection, out_conn: Connection) -> None:
    """Persistent spawned worker processing tiny IPC tokens referencing pickled job files."""
    if os.name == "nt":
        # Keep the desktop responsive and respect an inherited Idle or Below Normal class.
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.GetPriorityClass.argtypes = [wintypes.HANDLE]
        kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        handle = kernel.GetCurrentProcess()
        if kernel.GetPriorityClass(handle) == subprocess.NORMAL_PRIORITY_CLASS:
            kernel.SetPriorityClass(handle, subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    while True:
        try:
            payload = in_conn.recv()
        except EOFError:
            break
        if payload is None:
            break
        idx, job_path_str, res_path_str = payload
        try:
            out_conn.send(("started", idx))
        except (BrokenPipeError, EOFError, OSError):
            break
        last_sent = -math.inf

        def _send_progress(sim_time_s: float, step_no: int, job_idx: int = idx) -> None:
            nonlocal last_sent
            now = time.monotonic()
            if now - last_sent >= PROGRESS_INTERVAL_S:
                last_sent = now
                try:
                    out_conn.send(("progress", job_idx, sim_time_s, step_no))
                except (BrokenPipeError, EOFError, OSError):
                    pass

        try:
            job = pickle.loads(Path(job_path_str).read_bytes())
            res: EngineResult | PhreeqcExecutionError = run_phreeqc_worker(job, _send_progress)
        except PhreeqcExecutionError as exc:
            res = exc
        except Exception as exc:  # pragma: no cover - defensive conversion
            res = PhreeqcExecutionError(str(exc))
        Path(res_path_str).write_bytes(pickle.dumps(res, protocol=pickle.HIGHEST_PROTOCOL))
        try:
            out_conn.send(("done", idx))
        except (BrokenPipeError, EOFError, OSError):
            break


@dataclass
class _WorkerSlot:
    proc: BaseProcess
    in_send: Connection
    out_recv: Connection
    job_idx: int
    dispatched_at: float
    started_at: float | None = None


def _terminate_slot(slot: _WorkerSlot) -> None:
    for conn in (slot.in_send, slot.out_recv):
        try:
            conn.close()
        except OSError:
            pass
    if slot.proc.is_alive():
        slot.proc.terminate()
        slot.proc.join(timeout=2.0)
    if slot.proc.is_alive():
        slot.proc.kill()
        slot.proc.join(timeout=2.0)


def _close_slot_gracefully(slot: _WorkerSlot) -> None:
    try:
        slot.in_send.send(None)
    except (BrokenPipeError, EOFError, OSError):
        pass
    for conn in (slot.in_send, slot.out_recv):
        try:
            conn.close()
        except OSError:
            pass
    slot.proc.join(timeout=5.0)
    if slot.proc.is_alive():
        slot.proc.terminate()
        slot.proc.join(timeout=2.0)


def run_phreeqc_parallel(
    jobs: Sequence[PhreeqcJob],
    *,
    max_workers: int | None = None,
    timeout_s: float | None = 120.0,
    title: str = "PHREEQC runs",
    show_progress: bool = True,
    on_success: Callable[[int, EngineResult], None] | None = None,
    on_complete: Callable[[int, EngineResult | PhreeqcExecutionError, float], None] | None = None,
    on_progress: Callable[[int, float, int], None] | None = None,
) -> list[EngineResult | PhreeqcExecutionError]:
    """Execute PHREEQC jobs in parallel (capped per AGENTS.md Rule 6) with per-case timeouts.

    Uses dedicated spawned processes managed via pipes rather than ``ProcessPoolExecutor``
    so stalled C-level ``IPhreeqc.RunString`` calls are terminated immediately upon timeout.
    ``on_success`` receives the input index and result in the coordinator before reuse
    of the worker slot. ``on_complete`` receives the input index, the final outcome (success,
    failure or timeout) and the job's elapsed wall time in seconds, once per job.
    ``on_progress`` receives the input index, simulated time (s) and kinetic step number from
    a running kinetic job, at most every ``PROGRESS_INTERVAL_S`` per worker (not on the
    single-job in-process path).
    """
    if timeout_s is not None and (not math.isfinite(timeout_s) or timeout_s <= 0.0):
        raise ValueError(f"timeout_s must be finite and > 0 s, got {timeout_s}")

    n_jobs = len(jobs)
    if n_jobs == 0:
        return []

    workers = default_worker_count() if max_workers is None else max(1, int(max_workers))
    workers = min(workers, n_jobs)

    if workers == 1 and n_jobs == 1 and timeout_s is None:
        with progress_bar(1, title=title, disable=not show_progress) as advance:
            began = time.monotonic()
            try:
                single: EngineResult | PhreeqcExecutionError = run_phreeqc_worker(jobs[0])
            except PhreeqcExecutionError as exc:
                single = exc
            if on_success is not None and isinstance(single, EngineResult):
                on_success(0, single)
            if on_complete is not None:
                on_complete(0, single, time.monotonic() - began)
            advance("1/1")
            return [single]

    ctx = multiprocessing.get_context("spawn")
    results: list[EngineResult | PhreeqcExecutionError | None] = [None] * n_jobs
    slots: dict[Connection, _WorkerSlot] = {}
    next_idx = 0
    boot_timeout_s = max(30.0, float(timeout_s or 30.0))
    startup_limit = _WINDOWS_WORKER_STARTUP_LIMIT if os.name == "nt" else workers

    with tempfile.TemporaryDirectory(prefix="e2seal_par_") as ipc_dir_str:
        ipc_dir = Path(ipc_dir_str)
        job_paths: list[str] = []
        res_paths: list[Path] = []
        for idx, job in enumerate(jobs):
            jp = ipc_dir / f"job_{idx}.pkl"
            rp = ipc_dir / f"res_{idx}.pkl"
            jp.write_bytes(pickle.dumps(job, protocol=pickle.HIGHEST_PROTOCOL))
            job_paths.append(str(jp))
            res_paths.append(rp)

        def _spawn_and_dispatch(idx: int) -> None:
            in_recv, in_send = ctx.Pipe(duplex=False)
            out_recv, out_send = ctx.Pipe(duplex=False)
            proc = ctx.Process(target=_phreeqc_pipe_worker, args=(in_recv, out_send))
            proc.start()
            in_recv.close()
            out_send.close()
            slot = _WorkerSlot(
                proc=proc,
                in_send=in_send,
                out_recv=out_recv,
                job_idx=idx,
                dispatched_at=time.monotonic(),
            )
            try:
                in_send.send((idx, job_paths[idx], str(res_paths[idx])))
            except (BrokenPipeError, EOFError, OSError):
                pass
            slots[out_recv] = slot

        try:
            with progress_bar(n_jobs, title=title, disable=not show_progress) as advance:
                completed = 0

                def _finish(
                    slot: _WorkerSlot, outcome: EngineResult | PhreeqcExecutionError
                ) -> None:
                    nonlocal completed
                    results[slot.job_idx] = outcome
                    completed += 1
                    if on_complete is not None:
                        began = slot.started_at or slot.dispatched_at
                        on_complete(slot.job_idx, outcome, time.monotonic() - began)
                    advance(f"{completed}/{n_jobs}")

                while slots or next_idx < n_jobs:
                    starting = sum(slot.started_at is None for slot in slots.values())
                    while next_idx < n_jobs and len(slots) < workers and starting < startup_limit:
                        _spawn_and_dispatch(next_idx)
                        next_idx += 1
                        starting += 1

                    now = time.monotonic()
                    if timeout_s is not None:
                        rem_times = [
                            max(
                                0.0,
                                (timeout_s - (now - s.started_at))
                                if s.started_at is not None
                                else (boot_timeout_s - (now - s.dispatched_at)),
                            )
                            for s in slots.values()
                        ]
                        wait_dt = min(0.05, min(rem_times))
                    else:
                        wait_dt = 0.05

                    ready = wait(list(slots), timeout=wait_dt)
                    for conn in ready:
                        if conn not in slots:
                            continue
                        slot = slots[conn]
                        try:
                            msg_kind, *payload = conn.recv()
                        except EOFError:
                            slots.pop(conn)
                            _finish(
                                slot,
                                PhreeqcExecutionError(
                                    f"PHREEQC worker exited unexpectedly on job {slot.job_idx} "
                                    f"(exitcode={slot.proc.exitcode})"
                                ),
                            )
                            _close_slot_gracefully(slot)
                            continue

                        if msg_kind == "started":
                            slot.started_at = time.monotonic()
                            continue
                        if msg_kind == "progress":
                            if on_progress is not None and payload[0] == slot.job_idx:
                                on_progress(slot.job_idx, payload[1], payload[2])
                            continue

                        res_file = res_paths[slot.job_idx]
                        if res_file.is_file():
                            res: EngineResult | PhreeqcExecutionError = pickle.loads(
                                res_file.read_bytes()
                            )
                        else:  # pragma: no cover - defensive
                            res = PhreeqcExecutionError(
                                f"PHREEQC worker finished job {slot.job_idx} without output file"
                            )
                        if on_success is not None and isinstance(res, EngineResult):
                            on_success(slot.job_idx, res)
                        slots.pop(conn)
                        _finish(slot, res)

                        if next_idx < n_jobs and slot.proc.is_alive():
                            slot.job_idx = next_idx
                            slot.dispatched_at = time.monotonic()
                            slot.started_at = None
                            try:
                                slot.in_send.send(
                                    (next_idx, job_paths[next_idx], str(res_paths[next_idx]))
                                )
                                slots[conn] = slot
                                next_idx += 1
                            except (BrokenPipeError, EOFError, OSError):
                                _terminate_slot(slot)
                        else:
                            _close_slot_gracefully(slot)

                    now = time.monotonic()
                    for conn, slot in list(slots.items()):
                        exec_timed_out = (
                            timeout_s is not None
                            and slot.started_at is not None
                            and (now - slot.started_at) >= timeout_s
                        )
                        boot_timed_out = (
                            slot.started_at is None and (now - slot.dispatched_at) >= boot_timeout_s
                        )
                        dead_unexpected = (not slot.proc.is_alive()) and (not conn.poll())
                        if exec_timed_out or boot_timed_out or dead_unexpected:
                            slots.pop(conn)
                            job_idx = slot.job_idx
                            exitcode = slot.proc.exitcode
                            _terminate_slot(slot)
                            failure: PhreeqcExecutionError
                            if exec_timed_out and timeout_s is not None:
                                failure = PhreeqcTimeoutError(
                                    f"PHREEQC job {job_idx} exceeded timeout of {timeout_s:.1f} s"
                                )
                            elif boot_timed_out:
                                failure = PhreeqcTimeoutError(
                                    f"PHREEQC worker for job {job_idx} stalled during startup"
                                )
                            else:
                                failure = PhreeqcExecutionError(
                                    f"PHREEQC worker died unexpectedly on job {job_idx} "
                                    f"(exitcode={exitcode})"
                                )
                            _finish(slot, failure)
        finally:
            for slot in list(slots.values()):
                _terminate_slot(slot)

    return [
        res if res is not None else PhreeqcExecutionError(f"Missing result for job {i}")
        for i, res in enumerate(results)
    ]


def create_phreeqcrm_module(n_grid: int, n_threads: int | None = None) -> phreeqcrm.PhreeqcRM:
    """Create a PhreeqcRM instance with threads capped per SPEC §5.5 / AGENTS.md Rule 6."""
    threads = default_worker_count() if n_threads is None else max(1, n_threads)
    return phreeqcrm.PhreeqcRM(n_grid, threads)
