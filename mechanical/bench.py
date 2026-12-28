"""FreeCAD command line. Open dielectric cradle, no clips over metrology surfaces."""

from pathlib import Path
from itertools import product
import sys

a10 = "a10" in sys.argv
import json
import FreeCAD as F
import Part
import MeshPart


def box(x, y, z, w, d, h):
    return Part.makeBox(w, d, h, F.Vector(x, y, z))


out = Path("mechanical/bench")
out.mkdir(exist_ok=True)
w, d, gap = 42, 50, 0.65
# Bottom of the PCB is z=0. Board rests on two rails that avoid all through holes.
floor = box(-8, -55, -5, 58, 60, 2)
cradle = floor
for x in (0, w - 1.0):
    cradle = cradle.fuse(box(x, -49, -3, 1.0, 48, 3))
for x in (-gap - 2, w + gap):
    for y in (-49, -11):
        cradle = cradle.fuse(box(x, y, -3, 2, 10, 4.3))
for y in (-d - gap - 2, gap):
    for x in (0, 38):
        cradle = cradle.fuse(box(x, y, -3, 4, 2, 4.3))
# Four pairs of slots take soft lacing tape to strain-relieve flying leads off the sides.
for x in (-6.8, 45.2):
    for y in (-34, -26, -20, -12):
        cradle = cradle.cut(box(x, y, -6, 3.6, 2, 5))
cradle = cradle.removeSplitter()
assert cradle.isValid() and len(cradle.Solids) == 1
if not a10:
    cradle.exportStep(str(out / "cradle.step"))
if not a10:
    MeshPart.meshFromShape(
        Shape=cradle, LinearDeflection=0.04, AngularDeflection=0.15, Relative=False
    ).write(str(out / "cradle.stl"))
checks = {}
for board in ["bench_rx10"] if a10 else ["bench_rx", "bench_tx"]:
    pcb = Part.read(
        str(
            Path(
                "manufacturing/A10-HOLD" if a10 else "manufacturing/A6-HOLD", board, board + ".step"
            )
        )
    )
    assert pcb.isValid() and len(pcb.Solids) > 20
    # Bound clipped leads and meniscus below the laminate, nominal assembly datum.
    joints = []
    for l in Path("hardware", board, "pads.txt").read_text().splitlines():
        r, p, n, x, y, a, b, h = l.split()
        if h == "1" and p != "_":
            x, y = float(x), float(y)
            joints.append(Part.makeCylinder(0.95, 1.5, F.Vector(x, -y, -1.5)))
    assert len(joints) == 18
    overlap = sum(
        abs(o.common(cradle).Volume) for o in list(pcb.Solids) + joints if o.BoundBox.ZMin < 1.31
    )
    assert overlap < 0.00001, (board, overlap)
    Part.makeCompound([cradle, pcb]).exportStep(str(out / (board + ".step")))
    checks[board] = {
        "solids": len(pcb.Solids),
        "overlap_mm3": overlap,
        "underside_leads_modeled": len(joints),
    }
# Assembly centred to +/-0.2, rail width error +/-0.15. Assumed board span +/-0.20
# and individual wall location +/-0.25. Check both axes and limit side travel with tape.
residual = [gap + c + q / 2 + a for c, q, a in product([-0.25, 0.25], [-0.2, 0.2], [-0.2, 0.2])]
assert min(residual) > 0
checks["centered_min_side_clearance_mm"] = round(min(residual), 3)
checks["J3_min_rail_clearance_mm"] = round(2.5 - 1.0 - 0.95 - 0.15 - 0.2, 3)
assert checks["J3_min_rail_clearance_mm"] > 0
(out / ("fit10.json" if a10 else "fit.json")).write_text(json.dumps(checks, indent=2))
print(checks)
