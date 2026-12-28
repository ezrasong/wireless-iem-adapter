"""Run via KiCad 10's bundled Python from repo root. Generates schematics, parts, copper and routing input."""

import pcbnew as k
import os
import sys
import math
import subprocess
from design import *

lib = Path(
    os.environ.get(
        "KICAD10_FOOTPRINT_DIR", Path(sys.executable).parents[1] / "share/kicad/footprints"
    )
)
a10 = "a10" in sys.argv
bench = a10 or "bench" in sys.argv
rev = "A10" if a10 else "A6" if bench else "A5"
if a10:
    from rev10 import protected_rx
local = Path("hardware/libraries", rev + ".pretty")
local.mkdir(exist_ok=True)
# KiCad library jack extends past the edge. Keep the body silk on-board.
import re

jack = next((lib / "Connector_Audio.pretty").glob("Jack_3.5mm_Korean*")).read_text(encoding="utf8")
if bench:
    jack = jack.replace("(size 1.6 1.6)", "(size 1 1)").replace("(drill 1.6)", "(drill 1)")
jack = re.sub(
    r"(?ms)^\t\(fp_line\n.*?^\t\)\n",
    lambda m: "" if "F.SilkS" in m[0] and "-8.47" in m[0] else m[0],
    jack,
)
jack = re.sub(
    r"\$\{KICAD10_3DMODEL_DIR\}/Connector_Audio.3dshapes/.*?\.step",
    "${KIPRJMOD}/../libraries/PJ320D_trim.step",
    jack,
)
(local / "PJ320D_trim.kicad_mod").write_text(
    jack.replace(
        '(footprint "Jack_3.5mm_KoreanHropartsElec_PJ-320D-4A_Horizontal"',
        '(footprint "PJ320D_trim"',
    ),
    encoding="utf8",
)
osc = (lib / "Oscillator.pretty/Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm.kicad_mod").read_text(
    encoding="utf8"
)
osc = re.sub(
    r"\$\{KICAD10_3DMODEL_DIR\}/Oscillator.3dshapes/.*?\.step",
    "${KIPRJMOD}/../libraries/ASE3225.step",
    osc,
)
(local / "ASE3225.kicad_mod").write_text(
    osc.replace('(footprint "Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm"', '(footprint "ASE3225"'),
    encoding="utf8",
)


def custom(v, pads, w, h):
    body = f'(footprint "{v}" (version 20241229) (generator "pcbnew") (layer "F.Cu") (attr smd)\n'
    body += f'(fp_rect (start {-w / 2} {-h / 2})(end {w / 2} {h / 2})(stroke(width 0.1)(type default))(fill none)(layer "F.Fab"))\n'
    for i, (x, y, a, b) in enumerate(pads, 1):
        ep = v in ("DRC0010J", "RGT0016C") and i == len(pads)
        paste = "" if ep else ' "F.Paste"'
        body += f'(pad "{i}" smd rect (at {x} {y})(size {a} {b})(layers "F.Cu" "F.Mask"{paste}))\n'
    apertures = {"RGT0016C": [(0, 1.55, 1.55)], "DRC0010J": [(-0.63, 1.5, 1.06), (0.63, 1.5, 1.06)]}
    for y, a, b in apertures.get(v, []):
        body += f'(pad "" smd rect(at 0 {y})(size {a} {b})(layers "F.Paste"))\n'
    # Clearance rectangle includes solder lands. Stock lands carry their own courtyards.
    cx = max(w / 2, max(abs(px) + a / 2 for px, py, a, b in pads)) + 0.10
    cy = max(h / 2, max(abs(py) + b / 2 for px, py, a, b in pads)) + 0.10
    body += f'(fp_rect(start {-cx:.3f} {-cy:.3f})(end {cx:.3f} {cy:.3f})(stroke(width .05)(type default))(fill none)(layer "F.CrtYd"))'
    x, y, *_ = pads[0]
    if v in ("RGT0016C", "DRC0010J"):
        body += f'(fp_circle(center {x - 1.55 if w > 10 else x - 0.9} {y - 0.4})(end {x - 1.4 if w > 10 else x - 0.75} {y - 0.4})(stroke(width .12)(type default))(fill solid)(layer "F.SilkS"))'
    else:
        body += f'(fp_circle(center {x * 0.47} {y * 0.8})(end {x * 0.47 + 0.12} {y * 0.8})(stroke(width .12)(type default))(fill solid)(layer "F.Fab"))'
    body += f'(model "${{KIPRJMOD}}/../libraries/{v}.step"(offset(xyz 0 0 0))(scale(xyz 1 1 1))(rotate(xyz 0 0 0)))'
    if v in ("DBV0005A", "DBV0006A", "DCK0006A"):
        step = (
            "SOT-23-5" if v == "DBV0005A" else "SOT-23-6" if v == "DBV0006A" else "SOT-363_SC-70-6"
        )
        body = body.replace(
            "${KIPRJMOD}/../libraries/" + v + ".step",
            "${KICAD10_3DMODEL_DIR}/Package_TO_SOT_SMD.3dshapes/" + step + ".step",
        )
    (local / (v + ".kicad_mod")).write_text(body + ")")


# Host board coordinates rotated anticlockwise from vendor top view.
pads = [(4.497, 7 - (11.8 - 0.75 * j), 0.60, 0.45) for j in range(16)]
pads += [(3.75 - 0.75 * j, 6.5, 0.45, 0.60) for j in range(11)]
pads += [(-4.497, 7 - (0.55 + 0.75 * j), 0.60, 0.45) for j in range(12)]
# Vendor dimension chain puts pin 39 25 um inside the hatched region.
# Move this ground land 50 um inward, retaining land size and 25 um margin.
pads[-1] = (-4.497, -1.75, 0.60, 0.45)
custom("BL54L15", pads, 10, 14)
custom(
    "RGT0016C",
    [(-1.4, j * 0.5 - 0.75, 0.6, 0.24) for j in range(4)]
    + [(j * 0.5 - 0.75, 1.4, 0.24, 0.6) for j in range(4)]
    + [(1.4, 0.75 - j * 0.5, 0.6, 0.24) for j in range(4)]
    + [(0.75 - j * 0.5, -1.4, 0.24, 0.6) for j in range(4)]
    + [(0, 0, 1.68, 1.68)],
    3,
    3,
)
custom(
    "DYY0014A",
    [
        (x * 1.5, j * 0.5, 1.05, 0.30)
        for x in [-1, 1]
        for j in (range(-3, 4) if x < 0 else range(3, -4, -1))
    ],
    3.26,
    4.2,
)
custom(
    "DCU0008A",
    [
        (x * 1.55, j * 0.5, 0.85, 0.30)
        for x in [-1, 1]
        for j in ([-1.5, -0.5, 0.5, 1.5] if x < 0 else [1.5, 0.5, -0.5, -1.5])
    ],
    2.3,
    2,
)
custom(
    "TSON4",
    [
        (-0.75, 0.75, 0.4, 0.6),
        (0.75, 0.75, 0.4, 0.6),
        (0.5125, -0.575, 0.6, 0.95),
        (-0.5125, -0.575, 0.6, 0.95),
    ],
    1.95,
    1.8,
)
custom(
    "DRC0010J",
    [
        (s * 1.4, j * 0.5, 0.6, 0.24)
        for s in [-1, 1]
        for j in (range(-2, 3) if s < 0 else range(2, -3, -1))
    ]
    + [(0, 0, 1.65, 2.4)],
    3,
    3,
)
if bench:
    custom(
        "ECS3225",
        [(x * 1.365, y * 0.895, 0.85, 1.09) for x, y in [(-1, 1), (1, 1), (1, -1), (-1, -1)]],
        3.2,
        2.5,
    )
if a10:
    custom(
        "DBV0006A",
        [
            (x * 1.3, y * 0.95, 1.1, 0.6)
            for x, y in [(-1, -1), (-1, 0), (-1, 1), (1, 1), (1, 0), (1, -1)]
        ],
        1.75,
        3.05,
    )
    custom(
        "DBV0005A",
        [(x * 1.3, y * 0.95, 1.1, 0.6) for x, y in [(-1, -1), (-1, 0), (-1, 1), (1, 1), (1, -1)]],
        1.75,
        3.05,
    )
    custom(
        "DCK0006A",
        [
            (x * 1.1, y * 0.65, 0.9, 0.4)
            for x, y in [(-1, -1), (-1, 0), (-1, 1), (1, 1), (1, 0), (1, -1)]
        ],
        1.4,
        2.2,
    )


def symbol(p):
    ref = p["ref"]
    pins = list(p["nets"])
    n = len(pins)
    simple = ref[0] in "RC"
    name = "A5:" + ref
    # 1.27 mm grid, electrical pins face outward.
    hw = 2.54 if simple else 10.16
    half = (n + 1) // 2
    hh = half * 1.27 if not simple else 1.27
    body = f'(symbol "{name}" (in_bom yes)(on_board yes)'
    if simple:
        body += "(pin_numbers hide)(pin_names hide)"
    else:
        body += "(pin_names(offset 0.7))"
    for j, (key, value) in enumerate(
        [("Reference", ref.rstrip("0123456789")), ("Value", p["value"]), ("Footprint", p["fp"])]
    ):
        body += (
            f'(property "{key}" "{value}" (at 0 {hh + 2.54 + j * 2.54} 0)(effects(font(size 1.27 1.27))'
            + (" hide" if j == 2 else "")
            + "))"
        )
    body += f'(symbol "{ref}_0_1"'
    if ref.startswith("C"):
        for side in [-1, 1]:
            body += f"(polyline(pts(xy {side * hw} 0)(xy {side * 0.508} 0))(stroke(width .254)(type default))(fill(type none)))(polyline(pts(xy {side * 0.508} -1.8)(xy {side * 0.508} 1.8))(stroke(width .3)(type default))(fill(type none)))"
    else:
        body += f"(rectangle(start {-hw} {hh})(end {hw} {-hh})(stroke(width .254)(type default))(fill(type background)))"
    body += f')(symbol "{ref}_1_1"'
    ends = []
    for j, pin in enumerate(pins):
        s = -1 if j < half else 1
        y = (half - 1) * 1.27 - 2.54 * (j % half)
        x = s * (hw + 2.54)
        label = p["labels"][pin]
        kind = "passive"
        if ref.startswith("U") or ref.startswith("Y"):
            if (
                label
                in "IN+X IN+A IN+B IN-A IN-B EN nCE EN1 EN2 SCKI FMT MD0 MD1 VINL VINR DIN SCK XSMT DEMP FLT OE".split()
            ):
                kind = "input"
            if label in "OUTA OUTB OUTL OUTR DOUT".split():
                kind = "output"
            if label in "IN V+ V- VSS AGND DGND AVDD VCC VDD CPVDD CPGND DVDD".split():
                kind = "power_in"
            # TI LM66100 pin table explicitly straps unused open drain ST to GND.
            if a10 and ref in ("U12", "U13", "U14") and label in ("A", "Y", "VIN", "ST"):
                kind = {"A": "input", "Y": "output", "VIN": "power_in", "ST": "passive"}[label]
            if a10 and ref == "U12" and label in ("B", "C"):
                kind = "input"
            if label == "OUT":
                kind = "power_out" if ref not in ["Y1", "U7"] else "passive"
        body += f'(pin {kind} line(at {x} {y} {0 if s < 0 else 180})(length 2.54)(name "{label}"(effects(font(size 1 1))))(number "{pin}"(effects(font(size .9 .9)))))'
        ends.append((x, -y, s, p["nets"][pin]))
    return body + "))", ends, hh


def schematic(board, items, path):
    root = uid(board)
    syms = ""
    content = ""
    y = 25.4
    x = 38.1

    def note(x, y, s, size=1.6):
        return f'(text "{s}" (exclude_from_sim no)(at {x} {y} 0)(effects(font(size {size} {size}))(justify left bottom)))'

    rx = a10 or board in ("receiver", "bench_rx")
    groups = [
        ("01   RADIO + CONTROL", "U1 C1 C2 SW1 D6 R3"),
        ("02   TYPE C + ESD", "J1 R1 R2 D1 D2 D3 U2 C3 C4"),
        ("03   POWER PATH", "U7 J3 R15 R16 R17 C21 C22 C23 R18 R19 C24 R43 R44 R45")
        if rx
        else ("03   CLOCK", "Y1 R4 C5"),
        ("04   D/A + FILTER", "U3 C5 C6 C7 C8 C9 C10 C11 R4 C27 C28 C29")
        if rx
        else ("04   A/D", "U3 C6 C7 C8 C9 C10 C11"),
        ("05   BUFFER", "U4 C14 C15 R5 R6 R7 C12 C13 R8 R9 R10 R11 R12 R13")
        if rx
        else ("05   INPUT PAD", "R5 R6 R7 R8 C12 C13 C14 C15"),
        (
            "06   JACK + RAILS",
            "J2 D4 D5 U6 R14 C19 C20 U5 C16 C17 C18 R20 C25 R21 C26" if rx else "J2 D4 D5",
        ),
        ("07   TEST", " ".join(p["ref"] for p in items if p["ref"].startswith("TP"))),
    ]
    if rx:
        groups += [
            (
                "08   PEAK + DC TRIP",
                "U8 U10 C30 C31 C32 C33 R22 R23 R24 R25 R26 R27 R28 R29 R30 R31 R32 R33 R34 R35",
            ),
            ("09   INTERLOCK", "U9 U11 C34 C35 R36 R37 R38 R39 R40 R41 R42 K1 K2"),
        ]
    if bench:
        groups[0] = ("01   XIAO HARNESS", "J4")
        groups[1] = ("02   DECOUPLING", "C3 C4") if rx else ("02   LAB INPUT", "J1 C3 C4")
        if rx:
            groups[2] = ("03   SIMULATOR", "J3 R18 R19 C24")
            groups[1] = ("02   CAPS + BLEEDS", "C3 C4 R46 R47 R48")
    if a10:
        groups[8] = (groups[8][0], groups[8][1] + " R51 R52")
        groups[0] = ("01   XIAO + CONTROL", "J4 U12 C36 U13 C37 R49")
        groups[2] = ("03   SIMULATOR", "J3 U14 R50 C38 C39 C40 C41 R18 R19 C24")
    order = []
    for i, (title, refs) in enumerate(groups):
        content += note(17 + i * 62.23, 29, title, 2.2)
        for r in refs.split():
            order.append((i, next(p for p in items if p["ref"] == r)))
    assert len(order) == len(items)
    content += note(
        17,
        19,
        "A5     /     " + board.upper() + "     +     48 kHz STEREO     /     LAB REVIEW ONLY",
        3,
    )
    content += note(
        17,
        378,
        "U1 Ezurio host land geometry. Verify module, mating TRS contacts, clocking and RF approval before use.",
        1.8,
    )
    content += note(
        17,
        386,
        "External source flags below. AGND and DGND share one uninterrupted reference. Values in ohms and farads.",
        1.6,
    )
    content += note(
        17,
        394,
        "Use noninductive dummy loads only. No cell or earphones until the safety gates in TEST_PLAN pass.",
        1.8,
    )
    for col, p in order:
        if x != round(44.45 + col * 62.23, 3):
            x = round(44.45 + col * 62.23, 3)
            y = 38.1
        libsym, ends, h = symbol(p)
        syms += libsym + "\n"
        assert y + 2 * h + 14 < 370
        y += h + 5.08
        ref = p["ref"]
        assert x < 570
        content += f'(symbol(lib_id "A5:{ref}")(at {x} {y} 0)(unit 1)(in_bom yes)(on_board yes)(uuid "{p["id"]}")'
        for j, (key, value) in enumerate(
            [("Reference", ref), ("Value", p["value"]), ("Footprint", p["fp"])]
        ):
            content += (
                f'(property "{key}" "{value}"(at {x} {y - h - 2.54 - j * 2.54} 0)(effects(font(size 1.1 1.1))'
                + (" hide" if j == 2 else "")
                + "))"
            )
        content += f'(instances(project "{board}"(path "/{root}"(reference "{ref}")(unit 1)))))\n'
        for dx, dy, s, net in ends:
            a, b = round(x + dx, 4), round(y + dy, 4)
            if net == "-":
                content += f"(no_connect(at {a} {b}))"
                continue
            c = round(a + 3.81 * s, 4)
            content += f"(wire(pts(xy {a} {b})(xy {c} {b}))(stroke(width 0)(type default)))"
            content += f'(global_label "{net}"(shape bidirectional)(at {c} {b} {180 if s < 0 else 0})(effects(font(size 1 1))(justify {"right" if s < 0 else "left"})))\n'
        y += h + (6.35 if col == 7 else 8.89)
    # Physical supply sources at connectors and U7. Mark net drivers explicitly.
    power = ["GND", "VBUS"] + (["SYS", "BAT"] if board == "receiver" else [])
    if bench:
        power = ["GND", "V33", "SIM" if a10 else "BAT" if rx else "VBUS"]
    syms += '(symbol "A5:FEED"(pin_numbers hide)(pin_names hide)(in_bom no)(on_board no)(property "Reference" "#FLG"(at 0 0 0)(effects(font(size 1 1)) hide))(property "Value" "FEED"(at 0 2.54 0)(effects(font(size 1 1))))(symbol "FEED_1_1"(pin power_out line(at 0 0 0)(length 2.54)(name "feed"(effects(font(size 1 1))))(number "1"(effects(font(size 1 1)))))))'
    for i, n in enumerate(power):
        fx = 304.8 + i * 38.1
        content += f'(symbol(lib_id "A5:FEED")(at {fx} 389.89 0)(unit 1)(in_bom no)(on_board no)(uuid "{uid(board + n)}")(property "Reference" "#FLG0{i}"(at {fx} 389.89 0)(effects(font(size 1 1)) hide))(property "Value" "FEED"(at {fx} 387.35 0)(effects(font(size 1 1))))(instances(project "{board}"(path "/{root}"(reference "#FLG0{i}")(unit 1)))))(global_label "{n}"(shape input)(at {fx} 389.89 180)(effects(font(size 1 1))(justify right)))'
    for p in items:
        if p["ref"].startswith("TP"):
            tag = '(symbol(lib_id "A5:' + p["ref"] + '")'
            i = content.index(tag)
            content = content[:i] + content[i:].replace("(in_bom yes)", "(in_bom no)", 1)
    (path / "A5.kicad_sym").write_text(
        '(kicad_symbol_lib(version 20241209)(generator "kicad_symbol_editor")'
        + syms.replace('(symbol "A5:', '(symbol "')
        + ")"
    )
    (path / "sym-lib-table").write_text(
        '(sym_lib_table\n (version 7)\n (lib (name "A5")(type "KiCad")(uri "${KIPRJMOD}/A5.kicad_sym")(options "")(descr ""))\n)\n'
    )
    (path / (board + ".kicad_sch")).write_text(
        f'(kicad_sch(version 20250114)(generator "eeschema")(uuid "{root}")(paper "A2")(title_block(title "A5   /   {board.upper()}     •     ENGINEERING HOLD")(rev "A5.0"))(lib_symbols {syms})'
        + content
        + f'(sheet_instances(path "/"(page "1"))))',
        encoding="utf8",
    )
    if bench:
        for file in ["A5.kicad_sym", "sym-lib-table", board + ".kicad_sch"]:
            q = path / file
            s = (
                q.read_text(encoding="utf8")
                .replace("A5", rev)
                .replace(
                    "U1 Ezurio host land geometry. Verify module, mating TRS contacts, clocking and RF approval before use.",
                    "External XIAO V1.2 via J4. Lab supplies only. No cell or earphones. See A6 wiring.",
                )
            )
            (path / file.replace("A5", rev)).write_text(s, encoding="utf8")
            if file == "A5.kicad_sym":
                q.unlink()


def build(board):
    path = Path("hardware") / board
    items = (
        protected_rx()
        if a10
        else bench_parts(board == "bench_rx")
        if bench
        else parts(board == "receiver")
    )
    schematic(board, items, path)
    rules = dict(
        min_clearance=0.13,
        min_track_width=0.13,
        min_via_diameter=0.45,
        min_through_hole_diameter=0.2,
        min_hole_clearance=0.2,
        min_copper_edge_clearance=0.3,
    )
    (path / (board + ".kicad_pro")).write_text(
        json.dumps(
            dict(
                board=dict(design_settings=dict(rules=rules)),
                net_settings=dict(
                    classes=[
                        dict(
                            name="Default",
                            clearance=0.13,
                            track_width=0.2,
                            via_diameter=0.45,
                            via_drill=0.2,
                        )
                    ]
                ),
            ),
            indent=2,
        )
    )
    (path / "fp-lib-table").write_text(
        '(fp_lib_table\n (version 7)\n (lib (name "A5")(type "KiCad")(uri "${KIPRJMOD}/../libraries/A5.pretty")(options "")(descr ""))\n)\n'
    )
    tbl = path / "fp-lib-table"
    entries = "".join(
        '(lib (name "'
        + l
        + '") (type "KiCad") (uri "${KICAD10_FOOTPRINT_DIR}/'
        + l
        + '.pretty") (options "") (descr ""))\n'
        for l in sorted({p["fp"].split(":")[0] for p in items} - {rev})
    )
    tbl.write_text(tbl.read_text().rstrip()[:-1] + "\n" + entries + ")\n")
    if bench:
        tbl.write_text(tbl.read_text().replace("A5", rev))
    b = k.BOARD()
    b.SetCopperLayerCount(4)
    mm = k.FromMM

    def v(x, y):
        return k.VECTOR2I(mm(x + 80), mm(y + 50))

    nets = {}
    for name in sorted({n for p in items for n in p["nets"].values()} - {"-"}):
        n = k.NETINFO_ITEM(b, name)
        b.Add(n)
        nets[name] = n
    padfile = open(path / "pads.txt", "w")
    for p in items:
        l, key = p["fp"].split(":")
        f = k.FootprintLoad(str(local if l == rev else lib / (l + ".pretty")), key)
        assert f, key
        f.SetFPIDAsString(p["fp"])
        f.SetReference(p["ref"])
        f.SetValue(p["value"])
        f.SetPosition(v(p["x"], p["y"]))
        f.SetOrientationDegrees(p["angle"])
        if bench and p["ref"] in ["J1", "J3", "J4"]:
            f.Models().clear()
        f.Reference().SetVisible(False)
        f.Value().SetVisible(False)
        ids = k.KIID_PATH()
        ids.push_back(k.KIID(uid(board)))
        ids.push_back(k.KIID(p["id"]))
        f.SetPath(ids)
        b.Add(f)
        for pad in f.Pads():
            no = pad.GetNumber()
            n = p["nets"].get(no, "-")
            if not no and pad.GetAttribute() != k.PAD_ATTRIB_NPTH:
                continue
            if n != "-":
                pad.SetNet(nets[n])
            elif no:
                nc = "unconnected-(" + p["ref"] + "-" + p["labels"][no] + "-Pad" + no + ")"
                obj = k.NETINFO_ITEM(b, nc)
                b.Add(obj)
                pad.SetNet(obj)
            pos = pad.GetPosition()
            size = pad.GetSize()
            w, h = size.x / 1e6, size.y / 1e6
            if round(pad.GetOrientationDegrees()) % 180:
                w, h = h, w
            print(
                p["ref"],
                no or "_",
                n,
                round(pos.x / 1e6 - 80, 5),
                round(pos.y / 1e6 - 50, 5),
                w,
                h,
                int(bool(pad.GetDrillSize().x)),
                file=padfile,
            )
    padfile.close()
    e = k.PCB_SHAPE(b)
    e.SetShape(k.SHAPE_T_RECT)
    e.SetStart(v(0, 0))
    e.SetEnd(v(42, 50))
    e.SetLayer(k.Edge_Cuts)
    e.SetWidth(mm(0.05))
    b.Add(e)
    for l in [k.In1_Cu, k.In2_Cu]:
        z = k.ZONE(b)
        z.SetNet(nets["GND" if l == k.In1_Cu else "V33"])
        z.SetLayer(l)
        z.SetLocalClearance(mm(0.18))
        z.SetPadConnection(k.ZONE_CONNECTION_FULL)
        z.Outline().NewOutline()
        for x, y in [(0, 0), (42, 0), (42, 50), (0, 50)]:
            z.Outline().Append(v(x, y))
        b.Add(z)
    for l in [] if bench else [k.F_Cu, k.In1_Cu, k.In2_Cu, k.B_Cu]:
        z = k.ZONE(b)
        z.SetLayer(l)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowPads(True)
        z.SetDoNotAllowFootprints(False)
        z.Outline().NewOutline()
        extra = 0.15 if l in [k.In1_Cu, k.In2_Cu] else 0.0
        for x, y in [(-1, -1), (24.5 + extra, -1), (24.5 + extra, 5 + extra), (-1, 5 + extra)]:
            z.Outline().Append(v(x, y))
        b.Add(z)
    t = k.PCB_TEXT(b)
    t.SetText(rev + "  /  " + board.upper() + "     LAB ONLY")
    t.SetTextSize(k.VECTOR2I(mm(0.85), mm(0.85)))
    t.SetTextThickness(mm(0.13))
    t.SetMirrored(True)
    t.SetLayer(k.B_SilkS)
    t.SetPosition(v(21, 15 if bench else 20))
    b.Add(t)
    if bench:
        for x, y, label in [
            (7.6, 4.95, "1"),
            (7.6, 2.41, "2"),
            (30.9, 4.95, "15"),
            (30.9, 2.41, "16"),
            (4.8, 6.3, "J4"),
            (21, 10, "DUMMY LOAD ONLY"),
        ] + (
            [(5.5, 24, "SIM+"), (5.5, 28, "GND")]
            if a10 or board == "bench_rx"
            else [(3.5, 12.5, "+5V"), (6.04, 17.6, "GND")]
        ):
            m = k.PCB_TEXT(b)
            m.SetText(label)
            m.SetLayer(k.F_SilkS)
            m.SetTextSize(k.VECTOR2I(mm(0.82), mm(0.82)))
            m.SetTextThickness(mm(0.12))
            m.SetPosition(v(x, y))
            b.Add(m)
    if "route" in sys.argv:
        subprocess.run([str(Path(".tools/router.exe").resolve()), str(path)], check=True)
        for row in (path / "routes.txt").read_text().splitlines():
            name, layer, *coords = row.split()
            x, y, X, Y, width = map(float, coords)
            if layer == "2":
                o = k.PCB_VIA(b)
                o.SetPosition(v(x, y))
                o.SetWidth(mm(0.45))
                o.SetDrill(mm(0.20))
            else:
                o = k.PCB_TRACK(b)
                o.SetStart(v(x, y))
                o.SetEnd(v(X, Y))
                o.SetLayer(k.F_Cu if layer == "0" else k.In2_Cu if layer == "3" else k.B_Cu)
                o.SetWidth(mm(width))
            o.SetNet(nets[name])
            b.Add(o)
    k.ZONE_FILLER(b).Fill(b.Zones())
    k.SaveBoard(str(path / (board + ".kicad_pcb")), b)


for name in (
    ["bench_rx10"] if a10 else ["bench_rx", "bench_tx"] if bench else ["receiver", "transmitter"]
):
    build(name)
