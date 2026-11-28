"""Pytest configuration hooks for e2seal."""

from __future__ import annotations

import pytest

from e2seal.engine import default_worker_count


def pytest_xdist_auto_num_workers(config: pytest.Config) -> int:
    """Cap pytest-xdist `-n auto` workers at max(1, floor(0.5 * logical CPUs))."""
    del config
    return default_worker_count()
