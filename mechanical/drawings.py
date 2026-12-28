"""Create vector dimension sheets and coordinate-keyed board maps from the A5 database."""

from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor as col
from reportlab.lib.pagesizes import A3, landscape
from pathlib import Path
import sys

sys.path.insert(0, "hardware")
from design import parts, bench_parts

a10 = "a10" in sys.argv
if a10:
    from rev10 import protected_rx
bench = a10 or "bench" in sys.argv
W, H = landscape(A3)
ink = "#182F42"
gray = "#627987"
accent = "#06665F"
amber = "#AD4B14"


def label(x, y, s, size=10, color=ink, align="left", bold=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.setFillColor(col(color))
    {"left": c.drawString, "center": c.drawCentredString, "right": c.drawRightString}[align](
        x, y, str(s)
    )


def line(x, y, u, v, color=gray):
    c.setStrokeColor(col(color))
    c.setLineWidth(0.7)
    c.line(x, y, u, v)


def head(title):
    label(
        45,
        791,
        ("A10" if a10 else "A6" if bench else "A5")
        + "     /     WIRELESS STEREO     +     ENGINEERING REVIEW",
        11,
        accent,
        bold=True,
    )
    label(45, 747, title, 28, bold=True)
    label(W - 45, 791, "HOLD     /     UNTESTED", 11, amber, "right", True)
    line(45, 725, W - 45, 725)
    line(45, 54, W - 45, 54)
    label(
        45,
        34,
        "27 DEC 2026     /     DIMENSIONS IN MILLIMETRES     /     DO NOT SCALE     /     UNLESS INDICATED, NOMINAL GEOMETRY ONLY",
        10,
        gray,
    )


def dim(x, y, u, v, t):
    line(x, y, u, v)
    for a, b in [(x, y), (u, v)]:
        line(a - 4, b - 4, a + 4, b + 4)
    label((x + u) / 2 if y == v else x - 21, (y + v) / 2 + 6, t, 10, accent, "center", True)


if not bench:
    c = Canvas("mechanical/Dimensions.pdf", pagesize=(W, H))
    head("Enclosure interfaces   /   PA12")

    def front(x, y, s):
        c.setStrokeColor(col(ink))
        c.setLineWidth(1.3)
        c.roundRect(x, y, s * 48, s * 60.9, s * 4.1)
        for a, b, r in [(8, 43.2, 2.22), (8, 39.2, 0.91)]:
            c.circle(x + a * s, y + b * s, r * s)
        for i, h in enumerate([5, 8, 8, 5]):
            c.roundRect(x + (20 + i * 3) * s, y + 39.2 * s, 1.05 * s, h * s, 0.48 * s)
        dim(x, y - 19, x + 48 * s, y - 19, 48)
        dim(x - 19, y, x - 19, y + s * 60.9, "60.9")

    front(99, 228, 7)
    label(99, 685, "01    COVER   /   SHARED OUTLINE", 12, accent, bold=True)
    label(99, 168, "Button and diffuser centres from lower left", 11, bold=True)
    label(99, 146, "(8, 43.2) and (8, 39.2)     /     bores Ø4.44 and Ø1.82")
    label(99, 124, "Width 48   •   corner R4.1   •   wall 1.15   •   split at Z +0.25")
    label(99, 102, "Board top-left corner in this view at (3, 52.2).")
    for i, (name, h, bot) in enumerate([("RECEIVER", 15.95, 7.6), ("TRANSMITTER", 11.25, 2.9)]):
        x = 553
        y = 526 - i * 211
        s = 7
        label(
            x, y + 147, "0" + str(i + 2) + "    " + name + "   /   PORT END", 12, accent, bold=True
        )
        c.setStrokeColor(col(ink))
        c.roundRect(x, y, s * 48, h * s, 6)
        c.rect(x + 7 * s, y + (bot + 0.03) * s, 14 * s, 5.65 * s)
        c.circle(x + 35 * s, y + (bot + 4.095) * s, 3.7 * s)
        line(x, y + (bot + 0.25) * s, x + 48 * s, y + (bot + 0.25) * s)
        if not i:
            c.roundRect(x + 17.5 * s, y - 21, 13 * s, 21, 3)
        dim(x + 48 * s + 45, y, x + 48 * s + 45, y + h * s, str(h))
        label(980, y + 45, "Z = 0 at PCB underside", 10, gray)
        label(980, y + 25, "With clip 18.95" if not i else "Without clip", 11, ink, bold=True)
    label(553, 246, "04    MOUNTING   /   BOTH VARIANTS", 12, accent, bold=True)
    for i, t in enumerate(
        [
            "Connector centres from left 14 and 35. USB window 14 x 5.65 at Z +0.03. Jack Ø7.4 at Z +4.095.",
            "Rear screw XY, viewed through cover from lower left    (8, 56.3)  (40, 56.3)  (1.49, 8.7)  (46.51, 8.7)",
            "Four Ø1.62 clear holes and Ø1.10 trial pilots. Top pair also secures the detachable clip on RX.",
            "RX pack envelope 35 x 43 x 5. Separator 35.7 x 43.6 x 0.15 R1. Verify leads and cell growth.",
            "FDM variant has a 1.35 floor and 0.37 lateral clearance. Print the screw and port region as a coupon first.",
            "Full part geometry is controlled by case.py and STEP. No fastener, cable or battery approval implied.",
        ]
    ):
        label(553, 218 - 22 * i, t, 10)
    c.showPage()
    c.save()
for rx in (True,) if a10 else (True, False):
    b = "receiver" if rx else "transmitter"
    if bench:
        b = "bench_rx10" if a10 else "bench_rx" if rx else "bench_tx"
    out = (
        Path(
            "manufacturing/A10-HOLD"
            if a10
            else "manufacturing/A6-HOLD"
            if bench
            else "manufacturing/HOLD"
        )
        / b
    )
    c = Canvas(str(out / "assembly.pdf"), pagesize=(W, H))
    head(b.capitalize() + "   /   top assembly")
    x, y, s = 78, 614, 10.5
    items = protected_rx() if a10 else bench_parts(rx) if bench else parts(rx)

    def plan(start):
        c.setStrokeColor(col(ink))
        c.rect(x, y - 50 * s, 42 * s, 50 * s)
        if not bench:
            c.setFillColor(col("#E4F4EF"))
            c.rect(x + 16 * s, y - 14 * s, 10 * s, 14 * s, fill=1)
        label(
            x + 21 * s,
            y + 26,
            "J4   /   2-16 ABOVE   /   1-15 BELOW   /   NO HEADER"
            if bench
            else "RF   /   FLUSH EDGE",
            10,
            accent,
            "center",
            True,
        )
        dim(x, y - 50 * s - 15, x + 42 * s, y - 50 * s - 15, "42")
        dim(x - 15, y - 50 * s, x - 15, y, "50")
        for row in Path("hardware", b, "pads.txt").read_text().splitlines():
            r, no, n, a, d, w, h, hole = row.split()
            a, d, w, h = map(float, (a, d, w, h))
            c.setFillColor(col("#D6DBE0" if no != "1" else "#F3AA67"))
            c.rect(x + (a - w / 2) * s, y - (d + h / 2) * s, w * s, h * s, fill=1, stroke=0)
        for p in items[start : start + 80]:
            a = x + p["x"] * s
            d = y - p["y"] * s
            label(a, d - 2, p["ref"], 6 if p["ref"].startswith("TP") else 7, ink, "center", True)
        label(
            574,
            76,
            "Coordinates from top left, Y down. Orange marks numeric pad 1. Verify connector keys separately.",
            10,
            gray,
        )

    plan(0)
    for i, p in enumerate(items):
        if i == 80:
            c.showPage()
            head(b.capitalize() + "   /   protection and test points")
            plan(i)
        u = 575 + 287 * ((i % 80) // 40)
        v = 665 - 14.2 * (i % 40)
        if not i % 40:
            for offset, title in [(0, "REF"), (42, "VALUE"), (191, "X"), (222, "Y"), (256, "ROT")]:
                label(u + offset, v + 19, title, 8, accent, bold=True)
        label(u, v, p["ref"], 8, bold=True)
        label(u + 42, v, p["value"], 8)
        for j, n in enumerate(["x", "y", "angle"]):
            label(u + [191, 222, 256][j], v, round(p[n], 3), 8)
    c.showPage()
    c.save()
