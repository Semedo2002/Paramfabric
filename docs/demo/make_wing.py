"""Regenerates demo_workspace/drone_wing.step: a tapered NACA 2412 half wing, 600 mm root to tip.

Only needed if you want a different wing. The STEP file is already in the repo.

Each surface is one smooth spline. Don't swap them for straight segments: they rebuild faster,
and the thin strips near the leading edge give poor cells, so the CFD run can diverge.

    python docs/demo/make_wing.py
"""
import math
from pathlib import Path

import gmsh

SEMI_SPAN = 600.0
ROOT_CHORD = 220.0
TIP_CHORD = 120.0
SWEEP = 60.0  # leading edge shift at the tip
POINTS = 12


def naca2412(chord, x0, y):
    m, p, t = 0.02, 0.4, 0.12
    upper, lower = [], []
    for i in range(POINTS + 1):
        x = 0.5 * (1 - math.cos(math.pi * i / POINTS))
        yt = 5 * t * (0.2969 * math.sqrt(x) - 0.126 * x - 0.3516 * x**2 + 0.2843 * x**3 - 0.1036 * x**4)
        yc = m / p**2 * (2 * p * x - x**2) if x < p else m / (1 - p)**2 * (1 - 2 * p + 2 * p * x - x**2)
        upper.append((x0 + chord * x, y, chord * (yc + yt)))
        lower.append((x0 + chord * x, y, chord * (yc - yt)))
    return upper, lower


def section(chord, x0, y):
    occ = gmsh.model.occ
    upper, lower = naca2412(chord, x0, y)
    # both surfaces share one sharp trailing edge point
    trailing = occ.addPoint(x0 + chord, y, 0.0)
    leading = occ.addPoint(*upper[0])
    top = occ.addSpline([leading] + [occ.addPoint(*p) for p in upper[1:-1]] + [trailing])
    bottom = occ.addSpline([trailing] + [occ.addPoint(*p) for p in reversed(lower[1:-1])] + [leading])
    return occ.addWire([top, bottom])


def main():
    out = Path(__file__).parent / "demo_workspace" / "drone_wing.step"
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("drone_wing")
    root = section(ROOT_CHORD, 0.0, 0.0)
    tip = section(TIP_CHORD, SWEEP, SEMI_SPAN)
    gmsh.model.occ.addThruSections([root, tip], makeSolid=True, makeRuled=True)
    gmsh.model.occ.synchronize()
    gmsh.write(str(out))
    gmsh.finalize()
    print(f"{out} written")


if __name__ == "__main__":
    main()
