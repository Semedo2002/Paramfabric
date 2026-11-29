"""Runs a gmsh meshing call in a child process, so a mesh that never finishes can be stopped.

gmsh can't be interrupted from another thread, and its mesher can loop forever on bad
geometry. In a child process it can always be killed: on a time limit, or on cancel.
"""
from __future__ import annotations

import inspect
import multiprocessing
import time
from typing import Any, Callable

DEFAULT_TIME_LIMIT = 600.0  # seconds, mesh_options.time_limit overrides it


def _child(connection: Any, function: Callable[..., Any], args: tuple, kwargs: dict) -> None:
    try:
        if "log" in inspect.signature(function).parameters:
            kwargs["log"] = lambda message: connection.send(("log", message))
        connection.send(("done", function(*args, **kwargs)))
    except BaseException as exc:  # noqa: BLE001 - handed back to the parent to raise there
        connection.send(("error", exc))
    finally:
        connection.close()


def run(
    function: Callable[..., Any], *args: Any, time_limit: float = DEFAULT_TIME_LIMIT,
    log: Callable[[str], None] | None = None, check: Callable[[], None] | None = None, **kwargs: Any,
) -> Any:
    """`function(*args, **kwargs)` in a child process. `check` is called while it runs and may raise to cancel."""
    from paramfabric.meshing.gmsh_mesher import MeshingFailed

    context = multiprocessing.get_context("spawn")  # never fork a process that has gmsh threads
    parent, child = context.Pipe(duplex=False)
    process = context.Process(target=_child, args=(child, function, args, kwargs), daemon=True)
    process.start()
    child.close()
    deadline = time.monotonic() + time_limit
    try:
        while True:
            if check:
                check()
            if parent.poll(0.25):
                try:
                    kind, value = parent.recv()
                except EOFError:
                    raise MeshingFailed(f"the meshing process stopped unexpectedly (exit code {process.exitcode})") from None
                if kind == "log":
                    if log:
                        log(value)
                    continue
                if kind == "error":
                    raise value
                return value
            if not process.is_alive() and not parent.poll():
                raise MeshingFailed(f"the meshing process stopped unexpectedly (exit code {process.exitcode})")
            if time.monotonic() > deadline:
                raise MeshingFailed(
                    f"meshing didn't finish in {time_limit:.0f} s, so it was stopped. Very thin faces or sharp "
                    "cusps in the geometry are the usual cause. Try a coarser mesh, or raise mesh_options.time_limit."
                )
    finally:
        if process.is_alive():
            process.kill()
        process.join(5)
        parent.close()
