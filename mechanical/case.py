"""Run with FreeCAD 1.1 bin/python.exe, project root. Coordinates follow STEP export."""

import FreeCAD as F
import Part
import MeshPart
import json
import itertools
import sys
from pathlib import Path

V = F.Vector


def box(x, y, z, w, d, h):
    return Part.makeBox(w, d, h, V(x, y, z))


def cyl(x, y, z, r, h):
    return Part.makeCylinder(r, h, V(x, y, z))


def rounded(x, y, z, w, d, h, r):
    s = box(x, y, z, w, d, h)
    return s.makeFillet(r, [e for e in s.Edges if e.BoundBox.ZLength > h - 0.01])


def copy(s, z):
    t = s.copy()
    t.translate(V(0, 0, z))
    return t


def write(s, f):
    assert s.isValid() and len(s.Solids) == 1, (f, len(s.Solids))
    s.exportStep(str(f) + ".step")
    MeshPart.meshFromShape(
        Shape=s, LinearDeflection=0.045, AngularDeflection=0.16, Relative=False
    ).write(str(f) + ".stl")


def make(name, fdm):
    rx = name == "receiver"
    out = Path("mechanical") / ("FDM" if fdm else "PA12") / name
    out.mkdir(parents=True, exist_ok=True)
    pcb = Part.read("manufacturing/HOLD/" + name + "/" + name + ".step")
    # PCB at z=0, antenna over y=0..-5. 5 mm pack, no screws over cell.
    wall = 1.35 if fdm else 1.15
    gap = 0.37 if fdm else 0.22
    top = 8.35
    bot = -7.6 if rx else -2.9
    seam = 0.25
    skin = rounded(-3, -52.2, bot, 48, 60.9, top - bot, 4.1)
    skin = skin.makeFillet(0.85, [e for e in skin.Edges if e.BoundBox.ZLength < 0.001])
    inner = rounded(
        -gap, -52.2 + wall, bot + wall, 42 + 2 * gap, 60.9 - 2 * wall, top - bot - 2 * wall, 1.65
    )
    shell = skin.cut(inner)
    # Recessed ears around ports clear cable boots. Face at -50 and -51.63.
    shell = shell.cut(box(4, -53, 0.03, 14, 4, 5.65))
    shell = shell.cut(Part.makeCylinder(3.7, 5, V(32, -54, 4.095), V(0, 1, 0)))
    # shallow chamfered channel in cover, leaves solid material below
    for x in [17, 20, 23, 26]:
        shell = shell.cut(rounded(x, -13, top - 0.21, 1.05, 5 if x in [17, 26] else 8, 0.8, 0.49))
    shell = shell.cut(cyl(5, -9, 5, 2 + gap, 5)).cut(cyl(5, -13, 5, 0.69 + gap, 5))
    # internal rails and transverse stops locate board and take insertion loads
    for x in [-0.6, 40.9]:
        for y in [-46, -29, -9]:
            shell = shell.fuse(box(x, y, -1.4, 1.7, 5, 1.39))
            shell = shell.fuse(box(x, y, 1.68, 1.7, 5, top - wall - 1.66))
    for x in [2, 36]:
        shell = shell.fuse(box(x, 0.15, -1, 4, 3, top - wall + 1.1))
    for x in [19, 37]:
        shell = shell.fuse(box(x, -51.2, -1.3, 3, 1.05, top - wall + 1.35))
    # bosses for M1.4 thread-forming screws, back access. Clip shares top pair.
    holes = [(5, 4.1), (37, 4.1), (-1.51, -43.5), (43.51, -43.5)]
    for x, y in holes:
        if y > 0:
            shell = shell.fuse(cyl(x, y, bot + 0.6, 2.38, top - bot - 1.3))
        shell = shell.cut(cyl(x, y, bot - 1, 0.81, seam - bot + 1.01)).cut(
            cyl(x, y, seam - 0.1, 0.55, 5.9)
        )
        if y < 0 or not rx:
            shell = shell.cut(cyl(x, y, bot - 1, 1.34, 1.86))
    lid = shell.common(box(-10, -60, seam, 65, 80, 15))
    rear = shell.common(box(-10, -60, bot - 1, 65, 80, seam - bot + 1))
    # edge stops formed from floor for a DNK 503540 maximum listed length proxy
    if rx:
        for x in [3.15, 40.15]:
            for y in [-41, -17]:
                rear = rear.fuse(box(x, y, bot + wall - 0.1, 1.1, 6, 2.35))
        for y in [-51.35, -6.45]:
            for x in [11, 28]:
                rear = rear.fuse(box(x, y, bot + wall - 0.1, 6, 1.1, 2.35))
    # opening through the floor of the button guide. Plunger captive under roof
    plunger = (
        cyl(5, -9, 3.6, 1.27, 2.55)
        .fuse(cyl(5, -9, 6.05, 2.42, 0.62))
        .fuse(cyl(5, -9, 6.55, 1.92, 1.4))
    )
    pipe = cyl(5, -13, 2.92, 0.65, top - 2.94).fuse(cyl(5, -13, 6.1, 1.05, 0.55))
    parts = dict(
        rear=rear.removeSplitter(),
        cover=lid.removeSplitter(),
        button=plunger.removeSplitter(),
        lightpipe=pipe.removeSplitter(),
    )
    if rx:
        clip = rounded(1.7, 1, bot - 1.7, 38.6, 6.1, 1.7, 2.65)
        clip = clip.fuse(rounded(14.5, -2, bot - 3, 13, 8, 3, 2.2))
        clip = clip.fuse(rounded(14.5, -40.5, bot - 3, 13, 42.5, 1.45, 3.5))
        clip = clip.fuse(rounded(15, -38, bot - 1.75, 12, 3.6, 1.45, 1.7))
        for x, y in holes[:2]:
            clip = clip.cut(cyl(x, y, bot - 4, 0.83, 5)).cut(cyl(x, y, bot - 2.1, 1.53, 1.25))
        parts["clip"] = clip.removeSplitter()
    # Die-cut insulation study. No rigid pressure pad on the cell.
    if rx:
        parts["separator"] = rounded(4.35, -50.15, -0.45, 35.7, 43.6, 0.15, 1.0)
    for key, s in parts.items():
        write(s, out / key)
    if rx:
        parts["pack-envelope"] = box(4.7, -49.85, -6.08, 35, 43, 5)
    parts["board"] = pcb
    delta = {
        "rear": -11,
        "cover": 20,
        "button": 9,
        "lightpipe": 9,
        "clip": -19,
        "pack-envelope": -4,
        "separator": -1,
        "board": 1,
    }
    # Check solids individually to avoid compound Boolean errors in vendor models.
    clashes = {}
    vol = {}
    for a, b in itertools.combinations(parts, 2):
        t = 0
        for s in parts[a].Solids:
            for q in parts[b].Solids:
                if s.BoundBox.intersect(q.BoundBox):
                    t += abs(s.common(q).Volume)
        if t > 0.001:
            clashes[a + " x " + b] = round(t, 4)
    for key, s in parts.items():
        vol[key] = round(s.Volume, 2)
    stats = dict(
        intersections_mm3=clashes,
        volume_mm3=vol,
        wall_mm=wall,
        board_bounds=str(pcb.BoundBox),
        clearance_mm=gap,
    )
    (out / "fit.json").write_text(json.dumps(stats, indent=2))
    print(out, stats, flush=True)
    if not fdm:
        MeshPart.meshFromShape(
            Shape=pcb, LinearDeflection=0.08, AngularDeflection=0.25, Relative=False
        ).write(str(out / "board.stl"))
        if rx:
            write(parts["pack-envelope"], out / "pack-envelope")
        for exploding in [False, True]:
            shapes = [copy(s, delta[key] if exploding else 0) for key, s in parts.items()]
            Part.makeCompound(shapes).exportStep(
                str(out / ("exploded.step" if exploding else "assembly.step"))
            )


for n in ["receiver", "transmitter"]:
    for mode in [False, True]:
        make(n, mode)
