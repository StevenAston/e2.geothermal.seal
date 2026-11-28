"""TTY-safe progress reporting with runtime fallback (alive-progress -> progiter -> tqdm)."""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Literal

ProgressBackend = Literal["auto", "alive_progress", "progiter", "tqdm", "none"]
AdvanceFn = Callable[[str | None], None]


def _noop_advance(_detail: str | None = None) -> None:
    return None


@contextmanager
def _alive_progress_ctx(total: int, title: str) -> Iterator[AdvanceFn]:
    from alive_progress import alive_bar

    is_tty = bool(getattr(sys.stderr, "isatty", lambda: False)())
    with alive_bar(
        total,
        title=title or None,
        enrich_print=False,
        force_tty=is_tty,
        file=sys.stderr,
    ) as bar:

        def _advance(detail: str | None = None) -> None:
            if detail:
                bar.text = detail
            bar()

        yield _advance


@contextmanager
def _progiter_ctx(total: int, title: str) -> Iterator[AdvanceFn]:
    from progiter import ProgIter

    prog = ProgIter(total=total, desc=title, stream=sys.stderr)
    prog.begin()
    try:

        def _advance(detail: str | None = None) -> None:
            if detail:
                prog.set_extra(detail)
            prog.step(1)

        yield _advance
    finally:
        prog.end()


@contextmanager
def _tqdm_ctx(total: int, title: str) -> Iterator[AdvanceFn]:
    from tqdm import tqdm

    with tqdm(total=total, desc=title or None, file=sys.stderr) as bar:

        def _advance(detail: str | None = None) -> None:
            if detail:
                bar.set_postfix_str(detail)
            bar.update(1)

        yield _advance


def _backend_factories(
    backend: ProgressBackend,
) -> tuple[Callable[[int, str], object], ...]:
    if backend == "alive_progress":
        return (_alive_progress_ctx,)
    if backend == "progiter":
        return (_progiter_ctx,)
    if backend == "tqdm":
        return (_tqdm_ctx,)
    if backend == "none":
        return ()
    return (_alive_progress_ctx, _progiter_ctx, _tqdm_ctx)


@contextmanager
def progress_bar(
    total: int,
    *,
    title: str = "",
    disable: bool = False,
    backend: ProgressBackend = "auto",
) -> Iterator[AdvanceFn]:
    """Yield an ``advance(detail=None)`` callback using the first available progress library.

    Selection order in ``"auto"`` mode (ADR 0004): ``alive_progress`` -> ``progiter`` ->
    ``tqdm`` -> silent no-op. Any explicit ``backend`` selects that backend only, falling
    back cleanly to a no-op if unavailable.
    """
    if disable or total <= 0 or backend == "none":
        yield _noop_advance
        return

    for factory in _backend_factories(backend):
        try:
            ctx = factory(total, title)
            with ctx as advance:  # type: ignore[attr-defined]
                yield advance
            return
        except ImportError:
            continue

    yield _noop_advance
