"""Top-view XIAO alignment and point-to-point map. Pad distances are not wire cut lengths."""

from pathlib import Path
from math import hypot
import sys
import re
import csv
import json

sys.path.append(str(Path(".tools/lib").resolve()))
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor

if not __debug__:
    raise RuntimeError("Assertions required")
folder = Path("mechanical/bench")
v = json.loads((folder / "seeed-v12.json").read_text())
assert v["archive_sha256"] == "dcfce18b7fec7c8b2af312cf73e4a38df74ce6e1aab3d9c771023e356baf5afe"
x1, y1, x2, y2 = v["u9_edge_centerlines_mm"]
left = 2.15
bottom = -14.0


def pos(x, y):
    return round(left + x2 - x, 4), round(bottom + y1 - y, 4)


def box(key):
    a, b, c, d = v["footprint_extents_mm"][key]
    return (*pos(c, d), *pos(a, b))


ant = box("ANT1")


def distance(x, y):
    return hypot(max(0, ant[0] - x, x - ant[2]), max(0, ant[1] - y, y - ant[3]))


pads = {(r, str(n)): (net, *pos(x, y)) for r, n, net, x, y, face in v["points"]}
u = {n: pads["U9", str(n)] for n in range(1, 15)}
header = Path("firmware/pins.h").read_text().split("#else")[0]
pins = {k: int(v) for k, v in re.findall(r"#define[ \t]+(\w+)[ \t]+(\d+)\b", header)}


def gpio(port):
    return "P%d.%02d" % divmod(pins[port], 32)


for ref, n, port in [
    ("TP18", 1, "LED_PIN"),
    ("K2", 1, "KEY_PIN"),
    ("U10", 4, "SWITCH_PWR"),
    ("U10", 6, "SWITCH_CTL"),
]:
    assert pads[ref, str(n)][0].split("/")[0] == gpio(port)
mapping = [12, 13, 6, 13, 4, 13, 5, 13, 1, 13, 2, 3, 9, 10, 11, 13]
functions = {
    "BCLK": "BCLK_PIN",
    "LRCLK": "LRCLK_PIN",
    "SD": "DATA_PIN",
    "ARM": "ARM_PIN",
    "AMP_EN": "AMP_PIN",
    "AUDIO_EN": "VA_PIN",
    "SENSE": "SENSE_PIN",
    "LINK": "LINK_PIN",
    "XSMT": "XSMT_PIN",
}
colors = {"BCLK": "#A53817", "LRCLK": "#1555AE", "SD": "#007169"}
out = []
coords = {}
for side in ("tx", "rx"):
    pads4 = {}
    for line in Path("hardware/bench_" + side + "/pads.txt").read_text().splitlines():
        r, n, net, x, y, *_ = line.split()
        if r == "J4":
            pads4[int(n)] = net, float(x), float(y)
    assert len(pads4) == 16
    for i, num in enumerate(mapping, 1):
        net, x, y = pads4[i]
        assert (net == "-") == (side == "tx" and (i == 9 or i > 10))
        if net == "-":
            out.append([side, i, "OPEN", x, y, "", "", "", "", "", ""])
            continue
        target, a, b = u[num]
        assert target.split("/")[0] == (
            {"GND": "GND", "V33": "VSYS_3V3"}.get(net) or gpio(functions[net])
        )
        flat = hypot(x - a, y - b)
        if net in colors:
            assert flat + 1 + 6 < 30
        out.append(
            [side, i, net, x, y, num, target, a, b, round(flat, 2), round(distance(a, b), 2)]
        )
    coords[side] = pads4
assert -ant[3] - 1 >= 20
assert min(r[-1] for r in out if r[0] == "rx" and r[5]) < 4
with (folder / "A9-harness.csv").open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(
        "side J4 signal J4_x J4_y U9 XIAO_net XIAO_x XIAO_y planar_mm antenna_to_pin_mm".split()
    )
    w.writerows(out)
print(
    "A9 Seeed map, 25 connections, 7 open. Nominal antenna box to card %.2f mm, shortest pin distance %.2f mm"
    % (-ant[3], min(r[-1] for r in out if r[5]))
)
c = Canvas(str(folder / "A9-bench-map.pdf"), pagesize=A4, invariant=1)
c.setTitle("A9   |   XIAO V1.2 bench alignment and harness")
ink = "#132838"
cool = "#526574"
mint = "#006D64"
red = "#9B381F"


def label(x, y, s, size=9, col=ink, bold=False, center=False):
    c.setFillColor(HexColor(col))
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (c.drawCentredString if center else c.drawString)(x * mm, (297 - y) * mm, str(s))


def line(x, y, a, b, color=cool, width=0.45):
    c.setStrokeColor(HexColor(color))
    c.setLineWidth(width)
    c.line(x * mm, (297 - y) * mm, a * mm, (297 - b) * mm)


def rect(x, y, w, h, col):
    c.setFillColor(HexColor(col))
    c.rect(x * mm, (297 - y - h) * mm, w * mm, h * mm, fill=1, stroke=0)


def draw(x, y, k, detail):
    def tr(a, b):
        return x + a * k, y + b * k

    def area(x0, y0, x1, y1, col):
        rect(*tr(x0, y0), k * (x1 - x0), k * (y1 - y0), col)

    area(0, 0, 42, 10 if detail else 50, "#DFE7EB")
    area(left, bottom - (y2 - y1), left + x2 - x1, bottom, "#C3E4DD")
    for key in ("USB1", "ANT1", "K1", "K2"):
        a, b, d, e = box(key)
        area(a, b, d, e, "#FACCB5" if key == "ANT1" else "#AAC0C9")
        if detail:
            label(
                *tr((a + d) / 2, (b + e) / 2 + 0.35), key.replace("USB1", "USB"), 6, ink, True, True
            )
    if detail:
        label(*tr(31, -28), "Keep the right end clear", 8, mint, True, True)
        label(*tr(31, -25.5), "ANT1 is on the top face", 7, cool, False, True)
        line(*tr(23.8, bottom), *tr(23.8, 0))
        for h in (bottom, 0):
            line(*tr(23.2, h), *tr(24.4, h))
        label(*tr(24.8, -6.8), "14.0 mm gap", 8, ink, True)
        label(*tr(4, 4.5), "J4", 9, ink, True)
    for n, (_, a, b) in u.items():
        px, py = tr(a, b)
        rect(px - k * 0.34, py - k * 0.34, k * 0.68, k * 0.68, ink)
        if detail:
            label(px, py + (3.8 if n < 8 else -2.2), n, 7, ink, True, True)
    for i, (net, a, b) in coords["rx"].items():
        px, py = tr(a, b)
        rect(px - k * 0.43, py - k * 0.43, k * 0.86, k * 0.86, colors.get(net, ink))
        if detail:
            label(px, py + 0.86, i, 5.5, "#FFFFFF", True, True)
        if net in colors:
            line(px, py, *tr(*u[mapping[i - 1]][1:]), colors[net], 0.8 if detail else 0.4)
    if not detail:
        label(*tr(21, 22), "42 x 50 mm", 9, ink, True, True)
        label(*tr(21, 27), "Card top", 8, ink, False, True)
        label(*tr(32, 48), "J2", 7, ink, True, True)


for side in ("tx", "rx"):
    label(
        15,
        14,
        "A9     /     BENCH " + side.upper() + "     /     XIAO nRF54L15   V1.2     /     TOP VIEW",
        9,
        mint,
        True,
    )
    label(15, 24, "Wire check and placement", 20, ink, True)
    label(184, 23, "HOLD", 12, red, True, False)
    line(15, 29, 195, 29)
    draw(19, 130, 2.95, True)
    draw(151, 79, 1, False)
    label(151, 38, "1:1 reference", 8, ink, True)
    label(151, 137, "Print at actual size", 8)
    line(151, 143, 191, 143, ink, 1)
    for a in (151, 191):
        line(a, 141, a, 145, ink, 1)
    label(171, 148, "40 mm check", 7, cool, False, True)
    label(
        16,
        166,
        "Enlarged view   /   USB left, antenna right. Colored lines show signal endpoints only.",
        8,
        cool,
    )
    rect(15, 171, 180, 7, ink)
    for x, t in zip(
        [18, 36, 70, 86, 139, 169], ["J4", "Signal", "U9", "Seeed node", "Span (mm)", "Check"]
    ):
        label(x, 176, t, 8, "#FFFFFF", True)
    for r in [i for i in out if i[0] == side]:
        y = 176 + 5.4 * r[1]
        if r[1] % 2 == 0:
            rect(15, y - 3.9, 180, 5.4, "#EFF4F6")
        for x, t in zip([18, 36, 70, 86, 139], [r[1], r[2], r[5], r[6], r[9]]):
            label(x, y, t, 8, colors.get(r[2], ink), x == 36)
        line(169, y, 190, y)
    label(
        15,
        269,
        "Planar center distances only. Fit each lead on the unpowered fixture. Check all returns and open pins.",
        8,
        cool,
    )
    label(
        15,
        274,
        "USB power through an approved isolated fixture only. Leave BAT empty. No J4 power injection.",
        8,
        red,
        True,
    )
    label(
        15,
        279,
        "No cable, clip or tool above ANT1. See A9 notes for local wire exceptions and rear debug access.",
        8,
        cool,
    )
    label(
        15,
        287,
        "Seeed Studio V1.2 PCB geometry   /   Derived alignment reference   /   CC BY-SA 4.0",
        7,
        cool,
    )
    c.showPage()
c.save()
