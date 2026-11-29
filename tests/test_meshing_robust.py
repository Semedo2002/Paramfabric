"""Geometry that used to hang gmsh forever, and the time limit that now stops anything that still does."""
import math
import time

import pytest

gmsh = pytest.importorskip("gmsh")

from paramfabric.meshing import isolated  # noqa: E402
from paramfabric.meshing.gmsh_mesher import MeshingFailed, MeshOptions, mesh_external  # noqa: E402


def _naca2412(chord, x0, y, points=12):
    # cosine spacing crowds points at the leading edge, so the faceted wing gets very thin strip faces there
    upper, lower = [], []
    for i in range(points + 1):
        x = 0.5 * (1 - math.cos(math.pi * i / points))
        thickness = 0.6 * (0.2969 * math.sqrt(x) - 0.126 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
        camber = 0.125 * (0.8 * x - x**2) if x < 0.4 else 0.0556 * (0.2 + 0.8 * x - x**2)
        upper.append((x0 + chord * x, y, chord * (camber + thickness)))
        lower.append((x0 + chord * x, y, chord * (camber - thickness)))
    return upper, lower


def _section(occ, chord, x0, y, smooth):
    upper, lower = _naca2412(chord, x0, y)
    trailing = occ.addPoint(x0 + chord, y, 0.0)
    if smooth == "closed":  # one spline all the way round, with a cusp at the trailing edge
        ring = [trailing] + [occ.addPoint(*p) for p in reversed(upper[1:-1])] + [occ.addPoint(*upper[0])] + [occ.addPoint(*p) for p in lower[1:-1]] + [trailing]
        return occ.addWire([occ.addSpline(ring)])
    leading = occ.addPoint(*upper[0])
    points = [leading] + [occ.addPoint(*p) for p in upper[1:-1]] + [trailing] + [occ.addPoint(*p) for p in reversed(lower[1:-1])] + [leading]
    return occ.addWire([occ.addLine(points[i], points[i + 1]) for i in range(len(points) - 1)])


def _wing(path, smooth):
    gmsh.initialize(interruptible=False)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.add("wing")  # millimetres, like the demo wing; the importer converts to metres
        occ = gmsh.model.occ
        occ.addThruSections([_section(occ, 220, 0, 0, smooth), _section(occ, 120, 60, 600, smooth)], makeSolid=True, makeRuled=True)
        occ.synchronize()
        gmsh.write(str(path))
    finally:
        gmsh.finalize()
    return path


def test_faceted_wing_meshes(tmp_path):
    # Straight-segment airfoil: thin strip faces at the leading edge. At this size gmsh used to loop forever.
    step = _wing(tmp_path / "wing.step", "faceted")
    size = 0.6 / 24
    mesh = isolated.run(mesh_external, [step], [-0.9, -0.6, -0.61], [2.02, 1.2, 0.62],
                        MeshOptions(size=size, min_size=size / 20, curvature=16, max_nodes=10_000_000), time_limit=120)
    assert sum(len(cells) for cells in mesh.cells.values()) > 10_000


def test_cusped_surface_tessellates(tmp_path):
    # One closed spline per section: curvature sizing blows up at the cusp, and gmsh's quiet
    # fallback to MeshAdapt then never finished. The display tessellation runs on every import.
    step = _wing(tmp_path / "cusp.step", "closed")
    started = time.monotonic()
    assert isolated.run(_tessellate, step, time_limit=120) > 100
    assert time.monotonic() - started < 120


def _tessellate(step):
    from paramfabric.geometry import exact
    from paramfabric.gmsh_session import GmshSession, import_shapes

    with GmshSession() as session:
        volumes = import_shapes(session, step)
        exact._surface_mesh(session, [tag for _, tag in volumes])
        return len(session.model.mesh.getNodes()[0])


def test_time_limit_stops_a_mesh_that_never_finishes():
    started = time.monotonic()
    with pytest.raises(MeshingFailed, match="didn't finish in 2 s"):
        isolated.run(time.sleep, 60, time_limit=2)
    assert time.monotonic() - started < 20


def test_cancel_stops_the_child():
    class Cancelled(Exception):
        pass

    deadline = time.monotonic() + 3

    def check():
        if time.monotonic() > deadline:
            raise Cancelled

    with pytest.raises(Cancelled):
        isolated.run(time.sleep, 60, time_limit=60, check=check)


def test_errors_come_back_from_the_child():
    with pytest.raises(ValueError):
        isolated.run(int, "not a number")
