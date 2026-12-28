"""Read the saved KiCad projects and inspect temporary plots. No production outputs."""

import csv
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

if not __debug__:
    raise RuntimeError("Turn Python assertions on")

bin_dir = os.environ.get("KICAD_BIN")
cli = Path(bin_dir) / "kicad-cli.exe" if bin_dir else "kicad-cli"
if bin_dir:
    share = Path(bin_dir).resolve().parent / "share/kicad"
    os.environ.setdefault("KICAD10_FOOTPRINT_DIR", str(share / "footprints"))


def check_lands(board, fab):
    a10 = board == "bench_rx10"
    rx = board != "bench_tx"
    drl = (fab / (board + "-PTH.drl")).read_text()
    assert "T2C1.000" in drl
    holes = [
        (round(float(x) - 80, 2), round(-float(y) - 50, 2))
        for x, y in re.findall(r"X([.0-9]+)Y(-[.0-9]+)", drl.split("\nT2\n")[1])
    ]
    expected = [(round(10.15 + 2.54 * i, 2), y) for i in range(8) for y in (2.41, 4.95)]
    expected += [(2.5, 24), (2.5, 26.54)] if rx else [(3.5, 15), (6.04, 15)]
    assert sorted(holes) == sorted(expected)
    # Independent nominal land dimensions. KiCad positive plot, no mirror, 4.6 mm format.
    lands = []
    if not rx:
        lands = [(x, y, 0.85, 1.09) for x in (34.635, 37.365) for y in (32.005, 33.795)]
    else:
        for yc in (39.25, 41.7):
            for sign in (-1, 1):
                lands.extend(
                    [(25, yc + sign * 0.75, 0.6, 0.4), (26.325, yc + sign * 0.5125, 0.95, 0.6)]
                )
        lands.extend([(x, y, 0.6, 0.24) for x in (30.6, 33.4) for y in (31, 31.5, 32, 32.5, 33)])
    if a10:
        lands.append((15.3, 45, 1.1, 0.6))
        for x, y, s in ((14, 45, 1), (23.1, 15.75, -1)):
            lands.extend(
                [
                    (x + s * i * 1.3, y + s * j * 0.95, 1.1, 0.6)
                    for i, j in ((-1, -1), (-1, 0), (-1, 1), (1, 1), (1, -1))
                ]
            )
        lands.extend([(x, y, 0.9, 0.4) for x in (3.4, 5.6) for y in (15.15, 15.8, 16.45)])
    for ext in ("gtl", "gtp", "gts"):
        layer = next(fab.glob("*." + ext)).read_text()
        assert "%FSLAX46Y46*%" in layer and "%LPC*%" not in layer
        shapes = {
            int(k): (float(w), float(h))
            for k, w, h in re.findall(r"%ADD(\d+)R,([.0-9]+)X([.0-9]+)\*%", layer)
        }
        rects = set()
        for l in layer.splitlines():
            m = re.fullmatch(r"D(\d+)\*", l)
            if m:
                active = int(m[1])
            m = re.fullmatch(r"X(\d+)Y(-\d+)D03\*", l)
            if m and active in shapes:
                rects.add((int(m[1]), int(m[2]), *shapes[active]))
        add = (
            (
                [(32, 31.37, 1.5, 1.06), (32, 32.63, 1.5, 1.06)]
                if ext == "gtp"
                else [(32, 32, 1.65, 2.4)]
            )
            if rx
            else []
        )
        for x, y, w, h in lands + add:
            assert (round((x + 80) * 1e6), -round((y + 50) * 1e6), w, h) in rects, (
                board,
                ext,
                x,
                y,
                w,
                h,
            )
    print(
        board,
        "18 plated holes and",
        len(lands),
        "peripheral lands in copper, paste and mask checked",
    )


def gerber(folder):
    data = next((folder / "fab").glob("*.gtl")).read_text()
    pads = {}
    n = r = None
    for line in data.splitlines():
        if line == "%TD*%":
            n = None
        if line.startswith("%TO.N,"):
            n = line[6:-2]
        if line.startswith("%TO.P,"):
            r, i = line[6:-2].split(",")
        m = re.fullmatch("X([0-9]+)Y-([0-9]+)D03[*]", line)
        if not m or not r:
            continue
        assert n
        x, y = m.groups()
        assert (r, i) not in pads
        pads[r, i] = ("-" if n.startswith("unconnected-") else n, int(x), int(y))
        r = None
    assert len(pads) == data.count("%TO.P,"), (len(pads), data.count("%TO.P,"))
    return pads


def check_receiver(old, pads):
    nets = {p: s[0] for p, s in old.items()}
    for pin, n in {
        "J3.1": "SIM",
        "U4.8": "AMP_LOCAL",
        "U9.6": "CLR_FAST",
        "U11.5": "NREF",
        "R36.1": "XSMT",
    }.items():
        nets[tuple(pin.split("."))] = n
    extra = dict(
        U12="GND GND CLEAR CLR_FAST V33 AMP_LOCAL",
        U13="- AMP_EN GND AMP_LOCAL VA",
        U14="SIM GND CE_FB - GND BAT",
        R49="AMP_LOCAL GND",
        R50="BAT CE_FB",
        R51="V33 NREF",
        R52="NREF GND",
        C36="V33 GND",
        C37="VA GND",
        C38="SIM GND",
        C39="BAT GND",
        C40="BAT GND",
        C41="BAT GND",
    )
    for r, n in extra.items():
        for i, s in enumerate(n.split(), 1):
            nets[r, str(i)] = s
    assert nets == {p: s[0] for p, s in pads.items()}
    for k, (n, x, y) in old.items():
        if k[0] != "R18":
            assert pads[k][1:] == (x, y), k
    assert {k for k, v in pads.items() if v[0] == "SIM"} == {
        ("J3", "1"),
        ("C38", "1"),
        ("U14", "1"),
    }

    print(f"RX pin assignment check passed for {len(pads)} pads")


def check_card(board, out):
    name = Path("hardware", board, board)
    sch = name.with_suffix(".kicad_sch")
    pcb = name.with_suffix(".kicad_pcb")
    fab = out / "fab"
    fab.mkdir(parents=True)

    def run(*args):
        subprocess.run([cli, *args], check=True)

    run("sch", "erc", sch, "-o", out / "report.erc", "--exit-code-violations")
    run(
        "pcb",
        "drc",
        pcb,
        "-o",
        out / "report.drc",
        "--schematic-parity",
        "--all-track-errors",
        "--exit-code-violations",
    )
    run("pcb", "export", "gerbers", pcb, "-l", "F.Cu,F.Paste,F.Mask", "-o", str(fab) + "/")
    run("pcb", "export", "drill", pcb, "--excellon-separate-th", "-o", str(fab) + "/")
    check_lands(board, fab)
    return gerber(out) if board.startswith("bench_rx") else None


def check_parts():
    def rows(path):
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    populated = {}
    for rev, board in (("A6", "bench_tx"), ("A10", "bench_rx10")):
        bom = rows(f"manufacturing/{rev}-HOLD/BOM.csv")
        for row in bom:
            ref = row["ref"]
            if row["board"] != board or ref.startswith("TP") or ref in {"J1", "J3", "J4"}:
                continue
            assert row["status"] == "HOLD"
            key = board, ref
            assert key not in populated
            populated[key] = row["value_or_MPN"]
    review = rows("procurement/A10-review.csv")
    assert len(review) == len(populated) == 118
    for row in review:
        key = row["card"], row["ref"]
        assert populated.pop(key) == row["value"], key
        assert row["review_MPN"] and row["source"] and "HOLD" in row["disposition"]
    print("118 candidate parts matched against TX and RX design BOMs")


if __name__ == "__main__":
    check_parts()
    with TemporaryDirectory(prefix="iem-") as tmp:
        check_card("bench_tx", Path(tmp, "tx"))
        baseline = check_card("bench_rx", Path(tmp, "old"))
        current = check_card("bench_rx10", Path(tmp, "rx"))
        check_receiver(baseline, current)
