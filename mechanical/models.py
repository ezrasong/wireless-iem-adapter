"""Dimensional substitutes where KiCad lacks a solid. Local +Y toward top of footprint."""

import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import FreeCAD as F
import Part

V = F.Vector
root = Path("hardware/libraries")

# Only the export time in the known FreeCAD header may vary. Compare every
# other byte, including the schema, translator version and PRODUCT metadata.
export_time = re.compile(
    rb"\AISO-10303-21;\nHEADER;\nFILE_DESCRIPTION\([^\n]+\);\n"
    rb"FILE_NAME\('Open CASCADE Shape Model','(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)',"
)


def same_export(saved, fresh):
    if saved == fresh:
        return True
    a, b = export_time.match(saved), export_time.match(fresh)
    if not a or not b:
        return False
    return saved[: a.start(1)] == fresh[: b.start(1)] and saved[a.end(1) :] == fresh[b.end(1) :]


def save(name, shape, *aliases):
    with TemporaryDirectory() as tmp:
        candidate = Path(tmp) / (name + ".step")
        shape.exportStep(str(candidate))
        fresh = candidate.read_bytes()
    if not export_time.match(fresh) or not fresh.rstrip().endswith(b"END-ISO-10303-21;"):
        raise ValueError(f"Unexpected STEP export for {name}")
    for stem in (name, *aliases):
        target = root / (stem + ".step")
        if target.is_file() and same_export(target.read_bytes(), fresh):
            continue
        if "--check" in sys.argv:
            raise RuntimeError(f"Missing or changed model: {target}")
        target.write_bytes(fresh)


def box(w, d, h):
    return Part.makeBox(w, d, h, V(-w / 2, -d / 2, 0))


save("BL54L15", box(10, 14, 1.6))
for name in ["DRC0010J", "RGT0016C"]:
    save(name, box(3, 3, 1))
for name, w, d, h in [
    ("DYY0014A", 3.26, 4.2, 1.1),
    ("DCU0008A", 3.95, 2.1, 0.9),
    ("TSON4", 1.95, 1.8, 0.8),
]:
    save(name, box(w, d, h))


def bore(r):
    return Part.makeCylinder(r, 16, V(-9, 0, 2.5), V(1, 0, 0))


jack = (
    Part.makeBox(12.1, 6.1, 5, V(-6.35, -3.05, 0))
    .fuse(Part.makeCylinder(2.5, 2, V(-8.35, 0, 2.5), V(1, 0, 0)))
    .cut(bore(1.8))
)
save("PJ320D_trim", jack)
# Both use the same clearance proxy. A second export increments OCC's product ID.
save("ASE3225", box(3.2, 2.5, 1.2), "ECS3225")
