"""A10 receiver variant. A6 geometry retained as a baseline. No battery."""

from design import bench_parts, uid, Path, csv


def protected_rx():
    items = bench_parts(True)
    refs = {p["ref"]: p for p in items}
    for p in items:
        p["fp"] = p["fp"].replace("A6:", "A10:")
        p["id"] = uid("A10RX" + p["ref"])
    # No exposed supply to either U6 or SENSE before the polarity element.
    refs["J3"]["nets"]["1"] = "SIM"
    refs["U4"]["nets"]["8"] = "AMP_LOCAL"
    refs["U9"]["nets"]["6"] = "CLR_FAST"
    # XSMT goes low before the amp for normal stops. Raw CLEAR is still open drain.
    refs["R36"]["nets"]["1"] = "XSMT"
    refs["U11"]["nets"]["5"] = "NREF"
    for ref in ("R18", "R42"):
        refs[ref].update(value="158k", code="C5197509", fp=refs["R41"]["fp"])
    for ref in ["R4", "R5", "R19"]:
        refs[ref].update(value="10k", code="C95204")

    def add(ref, val, fp, x, y, net, code, labels="", angle=0):
        nets = dict(zip(map(str, range(1, 10)), net.split()))
        items.append(
            dict(
                ref=ref,
                value=val,
                x=x,
                y=y,
                angle=angle,
                fp=fp,
                code=code,
                id=uid("A10RX" + ref),
                nets=nets,
                labels=dict(zip(nets, labels.split())) if labels else {n: n for n in nets},
            )
        )

    def passive(ref, val, x, y, net, code, angle=0):
        lib = "Resistor" if ref[0] == "R" else "Capacitor"
        add(ref, val, lib + "_SMD:" + ref[0] + "_0603_1608Metric", x, y, net, code, angle=angle)

    add(
        "U12",
        "SN74LVC1G97DBVR",
        "A10:DBV0006A",
        14,
        45,
        "GND GND CLEAR CLR_FAST V33 AMP_LOCAL",
        "C128411",
        "B GND A Y VCC C",
    )
    passive("C36", "100n", 14.6, 42.5, "V33 GND", "C14663", 180)
    add(
        "U13",
        "SN74LVC1G17DBVR",
        "A10:DBV0005A",
        23.1,
        15.75,
        "- AMP_EN GND AMP_LOCAL VA",
        "C7836",
        "NC A GND Y VCC",
        180,
    )
    passive("C37", "100n", 22.4, 18.65, "VA GND", "C14663")
    passive("R49", "10k", 26.25, 15.75, "AMP_LOCAL GND", "C95204", 90)
    add(
        "U14",
        "LM66100DCKR",
        "A10:DCK0006A",
        4.5,
        15.8,
        "SIM GND CE_FB - GND BAT",
        "C2869734",
        "VIN GND nCE NC ST OUT",
    )
    passive("R50", "10k", 8, 15.6, "BAT CE_FB", "C95204", 180)
    passive("C38", "1u", 3, 13.3, "SIM GND", "C15849", 0)
    for i, x in enumerate((11.5, 14.9, 18.3)):
        add("C" + str(39 + i), "10u", refs["C10"]["fp"], x, 16.3, "BAT GND", "C15850")
    add("R51", "12k1", refs["R41"]["fp"], 15.1, 39.3, "V33 NREF", "C7273248", angle=90)
    add("R52", "100k", refs["R41"]["fp"], 16.6, 39.3, "NREF GND", "C2089944", angle=90)
    return items


def parts_list():
    out = Path("manufacturing/A10-HOLD")
    out.mkdir(exist_ok=True)
    with (out / "BOM.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "board",
                "ref",
                "value_or_MPN",
                "footprint",
                "LCSC_lead",
                "x_mm",
                "y_mm",
                "deg",
                "status",
            ]
        )
        for p in protected_rx():
            w.writerow(
                ["bench_rx10", *[p[k] for k in "ref value fp code x y angle".split()], "HOLD"]
            )


if __name__ == "__main__":
    parts_list()
