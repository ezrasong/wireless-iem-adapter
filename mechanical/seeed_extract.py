"""Offline KiCad 10 readback of the Seeed V1.2 source ZIP. No network or project writes."""

import hashlib
import tempfile
import zipfile
import json
import re
import subprocess
import sys
from pathlib import Path
import pcbnew as k

if not __debug__:
    raise RuntimeError("Assertions required")
archive = Path(".tools/seeed-v12.zip")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
assert digest == "dcfce18b7fec7c8b2af312cf73e4a38df74ce6e1aab3d9c771023e356baf5afe"
with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive) as z:
    (name,) = [n for n in z.namelist() if n.endswith(".kicad_pcb")]
    path = Path(tmp) / Path(name).name
    for member in z.namelist():
        if member.endswith((".kicad_sch", ".kicad_pcb", ".kicad_pro")):
            (Path(tmp) / Path(member).name).write_bytes(z.read(member))
    sheet = (Path(tmp) / "04 MAIN.kicad_sch").read_text(encoding="utf8")
    for ref in ("U7", "U8", "C20"):
        i = sheet.index('(property "Reference" "' + ref + '"')
        assert "(dnp yes)" in sheet[i - 200 : i]
    dest = Path(tmp) / "review.txt"
    subprocess.run(
        [
            str(Path(sys.executable).with_name("kicad-cli.exe")),
            "pcb",
            "drc",
            "--severity-error",
            "-o",
            str(dest),
            str(path),
        ],
        check=True,
    )
    review = dest.read_text(encoding="utf8")
    types = re.findall(r"^\[([^\]]+)\]:", review, re.M)
    assert types == ["copper_edge_clearance"] * 50 and "Found 0 unconnected pads" in review
    print("Vendor board only, own rules, 50 copper-edge errors, 0 unconnected. Do not reproduce.")

    board = k.LoadBoard(str(path))
    f = {i.GetReference(): i for i in board.GetFootprints()}
    edges = [
        k.ToMM(x.GetStart()) for x in f["U9"].GraphicalItems() if x.GetLayerName() == "Edge.Cuts"
    ]
    assert len(edges) == 8
    xs, ys = zip(*edges)
    dims = [min(xs), min(ys), max(xs), max(ys)]
    assert dims == [97.9337, 63.946, 118.8887, 81.726]

    def net(p):
        return p.GetNetname().replace("{slash}", "/")

    def pin(r, n):
        names = {net(p) for p in f[r].Pads() if p.GetNumber() == str(n)}
        assert len(names) == 1, (r, n, names)
        return names.pop()

    def same(r, n, s, t):
        assert pin(r, n) == pin(s, t) and pin(r, n), (r, n, s, t)

    for n, ball in enumerate("D6 E6 D7 E7 C3 C4 D4 E4 G7 F5 F6".split(), 1):
        same("U9", n, "U6", ball)
    for n, ball in [(1, "E3"), (2, "F2"), (4, "D2"), (18, "G6")]:
        same("TP" + str(n), 1, "U6", ball)
    same("U9", 12, "TP5", 1)
    same("U9", 13, "TP3", 1)
    same("K2", 1, "U6", "G1")
    same("U10", 4, "U6", "E5")
    same("U10", 6, "U6", "G5")
    same("U10", 3, "L6", 1)
    same("L6", 2, "ANT1", 1)
    assert f["X1"].GetValue() == "32MHz-8pF-10ppm-70R"
    rows = []
    for r in ["U9", "ANT1", "U10", "K2", "L6", "U6", "TP1", "TP2", "TP3", "TP4", "TP5", "TP18"]:
        for p in f[r].Pads():
            if not p.GetNumber() or (r == "U9" and p.GetDrillSize().x != 950000):
                continue
            if (
                r == "U6"
                and p.GetNumber()
                not in "D6 E6 D7 E7 C3 C4 D4 E4 G7 F5 F6 G1 G6 E3 F2 D2 E5 G5".split()
            ):
                continue
            rows.append([r, p.GetNumber(), net(p), *k.ToMM(p.GetPosition()), f[r].GetLayerName()])
    boxes = {}
    for r in ("ANT1", "USB1", "K1", "K2"):
        box = f[r].GetBoundingBox(False, False)
        boxes[r] = [x / 1e6 for x in (box.GetX(), box.GetY(), box.GetRight(), box.GetBottom())]
    assert len([r for r in rows if r[0] == "U9"]) == 14
    result = dict(
        vendor_project_DRC_error_only={"copper_edge_clearance": len(types), "unconnected": 0},
        schematic_dnp_checked=["U7", "U8", "C20"],
        archive_sha256=digest,
        pcb_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        u9_edge_centerlines_mm=dims,
        footprint_extents_mm=boxes,
        columns="ref pin net x_mm y_mm face".split(),
        points=rows,
    )
    Path("mechanical/bench/seeed-v12.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Seeed PCB net audit, eleven GPIO, six rear pads, switch control and RF1 feed OK")
