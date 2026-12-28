"""A5 design database. mm, top view, origin upper left. '-' means deliberately open."""

from pathlib import Path
import uuid
import csv
import json


def uid(s):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "wireless-iem/A5/" + s))


def parts(rx):
    items = []

    def add(r, v, x, y, lib, conn, names="", angle=0, code=""):
        pins = conn if isinstance(conn, dict) else dict(zip(map(str, range(1, 100)), conn.split()))
        labels = dict(zip(pins, names.split())) if names else {n: n for n in pins}
        assert len(labels) == len(pins), r
        items.append(
            dict(
                ref=r,
                value=v,
                x=x,
                y=y,
                fp=lib,
                nets=pins,
                labels=labels,
                angle=angle,
                code=code,
                id=uid(r + str(rx)),
            )
        )

    def rc(r, v, x, y, n1, n2="GND", angle=0, big=False):
        size = "0805_2012Metric" if big else "0603_1608Metric"
        lib = ("Resistor" if r[0] == "R" else "Capacitor") + "_SMD:" + r[0] + "_" + size
        add(r, v, x, y, lib, n1 + " " + n2, angle=angle)

    def d(r, x, y, n, high=False, a=0):
        add(
            r,
            "PESD12VL1BA" if high else "PESD5V0S1BA",
            x,
            y,
            "Diode_SMD:D_SOD-323",
            n + " GND",
            "K A",
            a,
            "C2827689" if high else "C552564",
        )

    def ldo(r, x, y, vin, en, out):
        add(
            r,
            "TPS7A2033PDBVR",
            x,
            y,
            "Package_TO_SOT_SMD:SOT-23-5",
            f"{vin} GND {en} - {out}",
            "IN GND EN NC OUT",
        )

    def tp(i, x, y, n):
        add("TP" + str(i), n, x, y, "TestPoint:TestPoint_Pad_D1.0mm", n)

    # Ezurio 453-00001. Pin order follows module table, not Nordic QFN.
    names = "GND P2.09 P2.08 P2.07 SWDIO SWDCLK nRESET P2.02 P2.00 P2.01 P2.04 P2.05 P2.03 P1.03 P1.02 GND P0.00 P0.01 P0.02 P1.07 P1.06 P1.05 P1.04 P1.01 P1.00 VCC GND P1.10 P1.09 P1.08 P0.04 P1.14 P1.13 P1.12 P1.11 P0.03 P2.10 P2.06 GND"
    use = {
        "GND": "GND",
        "SWDIO": "SWDIO",
        "SWDCLK": "SWCLK",
        "nRESET": "RESET",
        "P1.04": "LED",
        "VCC": "V33",
        "P1.10": "SD",
        "P1.09": "KEY",
        "P1.12": "LRCLK",
        "P1.11": "BCLK",
    }
    if rx:
        use.update(
            {
                "P1.03": "LINK",
                "P1.02": "ARM",
                "P1.06": "AMP_EN",
                "P1.05": "AUDIO_EN",
                "P1.14": "SENSE",
                "P1.13": "XSMT",
            }
        )
    assert len(names.split()) == 39
    add(
        "U1",
        "453-00001",
        21,
        7,
        "A5:BL54L15",
        " ".join(use.get(k, "-") for k in names.split()),
        names,
    )
    rc("C1", "100n", 18.05, 15.45, "V33", "GND", 180)
    rc("C2", "10u", 14.4, 15.45, "V33", "GND", 0, True)
    add(
        "J1",
        "USB4125-GF-A",
        11,
        46.6,
        "Connector_USB:USB_C_Receptacle_GCT_USB4125-xx-x_6P_TopMnt_Horizontal",
        dict(A5="CC1", B5="CC2", A9="VBUS", B9="VBUS", A12="GND", B12="GND", SH="GND"),
        "CC1 CC2 VBUS VBUS GND GND SHELL",
    )
    rc("R1", "5k1", 10, 40.45, "CC1", "GND", 90)
    rc("R2", "5k1", 12, 40.45, "CC2", "GND", 90)
    d("D1", 14.6, 40.6, "VBUS", False, 90)
    d("D2", 7.8, 40.6, "CC1", False, 90)
    d("D3", 5.4, 40.6, "CC2", False, 90)
    add(
        "J2",
        "PJ-320D-4A",
        32,
        43.28,
        "A5:PJ320D_trim",
        dict(T="LEFT", R1="RIGHT", R2="-", S="GND"),
        "TIP RING RING2 SLEEVE",
        90,
        "C95562",
    )
    d("D4", 25.90 if rx else 25.5, 47 if rx else 40, "LEFT", not rx, 90)
    d("D5", 23.8 if rx else 25.5, 46.8 if rx else 44.5, "RIGHT", not rx, 90)
    add("SW1", "KMR221GLFS", 5, 9, "Button_Switch_SMD:SW_Push_1P1T_NO_CK_KMR2", "KEY GND")
    add("D6", "Amber", 5, 13, "LED_SMD:LED_0603_1608Metric", "GND LIGHT", "K A")
    rc("R3", "10k", 5, 15, "LED", "LIGHT")
    for i, n in enumerate("V33 SWDIO SWCLK RESET GND".split()):
        tp(i + 1, 29.1, 5.9 + i * 2, n)
    for i, n in enumerate(
        ("BCLK LRCLK SD VBUS " + ("BAT SYS VA NEG" if rx else "MCLK VREF")).split()
    ):
        tp(
            i + 6,
            *(
                [
                    (12.3, 6.2),
                    (12.3, 8.2),
                    (12.3, 10.2),
                    (3.6, 43),
                    (5.9, 26),
                    (2.7, 40.8),
                    (10.1, 21.9),
                    (26.55, 32.1),
                ]
                if rx
                else [
                    (12.3, 6.2),
                    (12.3, 8.2),
                    (12.3, 10.2),
                    (17.8, 42),
                    (28.9, 24.2),
                    (30.5, 34.5),
                ]
            )[i],
            n,
        )
    vin = "SYS" if rx else "VBUS"
    ldo("U2", 5, 20, vin, vin, "V33")
    rc("C3", "2u2", 2, 20, vin, "GND", -90)
    rc("C4", "2u2", 8, 20, "V33", "GND", -90)
    if not rx:
        add(
            "U3",
            "PCM1808PWR",
            22,
            29,
            "Package_SO:TSSOP-14_4.4x5mm_P0.65mm",
            "VREF GND VBUS V33 GND MCLK LRCLK BCLK SD V33 V33 GND AL AR",
            "VREF AGND VCC VDD DGND SCKI LRCK BCK DOUT MD0 MD1 FMT VINL VINR",
            180,
            "C55513",
        )
        add("Y1", "ASE-12.288MHZ-LC-T", 36, 32.9, "A5:ASE3225", "V33 GND XO V33", "OE GND OUT VDD")
        rc("R4", "33", 35.75, 29.8, "MCLK", "XO")
        rc("C5", "100n", 32.7, 32.65, "V33", "GND", -90)
        for i, (x, y, v, n) in enumerate(
            [
                (28, 31, "100n", "VREF"),
                (30, 31, "10u", "VREF"),
                (28, 27, "100n", "VBUS"),
                (31, 27, "4u7", "VBUS"),
                (24, 24, "100n", "V33"),
                (21, 24, "4u7", "V33"),
            ]
        ):
            rc("C" + str(6 + i), v, x, y, n, "GND", 90, v != "100n")
        for i, (ch, n, x) in enumerate([("L", "LEFT", 16.8), ("R", "RIGHT", 21)]):
            rc("R" + str(5 + i), "6k81", x, 38, n, "IN" + ch, 90)
            rc("R" + str(7 + i), "1k20", x + 2.2, 37, "IN" + ch, "GND", 90)
            rc("C" + str(12 + i), "4u7", x, 34, "IN" + ch, "A" + ch, 90, True)
            rc("C" + str(14 + i), "680p", 14 + i * 2.2, 30, "A" + ch, "GND", 90)
    else:
        add(
            "U3",
            "PCM5102APWR",
            20,
            25,
            "Package_SO:TSSOP-20_4.4x6.5mm_P0.65mm",
            "VA CP GND CM VN DL DR VA GND GND VA GND BCLK SD LRCLK GND XSMT LDOO GND VA",
            "CPVDD CAPP CPGND CAPM VNEG OUTL OUTR AVDD AGND DEMP FLT SCK BCK DIN LRCK FMT XSMT LDOO DGND DVDD",
            180,
            "C107671",
        )
        for i, (x, y, v, n, a) in enumerate(
            [
                (25, 29.15, "100n", "VA", 0),
                (27.6, 26.5, "2u2", "VN", 90),
                (25.5, 23.3, "100n", "VA", 0),
                (16, 29.55, "100n", "VA", 0),
                (14.4, 26.2, "100n", "LDOO", 90),
                (20, 29.75, "10u", "VA", 0),
            ]
        ):
            rc("C" + str(5 + i), v, x, y, n, "GND", -a if n == "LDOO" else a, v == "10u")
        rc("C27", "10u", 12.25, 24.4, "LDOO", "GND", 90, True)
        rc("C28", "10u", 28.1, 22.95, "VA", "GND", 90, True)
        rc("C29", "10u", 23.4, 30.9, "VA", "GND", 0, True)
        rc("C11", "2u2", 25.45, 26.5, "CP", "CM", 90)
        rc("R4", "47k", 14, 23, "XSMT", "GND", 90)
        add(
            "U4",
            "OPA1622IDRCR",
            32,
            32,
            "A5:DRC0010J",
            "PL VA GND NEG PR BR BR AMP_EN BL BL NEG",
            "IN+A V+ GND V- IN+B IN-B OUTB EN OUTA IN-A EP",
            0,
            "C2876559",
        )
        rc("R5", "47k", 36, 32, "AMP_EN", "GND", 90)
        for i, (ch, n, x) in enumerate([("L", "LEFT", 30.5), ("R", "RIGHT", 34.5)]):
            rc("R" + str(6 + i), "470", x, 22.6, "D" + ch, "F" + ch, 90)
            rc("C" + str(12 + i), "2n2", x + 1.7, 22.65, "F" + ch, "GND", 90)
            rc("R" + str(8 + i), "10k0", x + 0.4, 25.35, "F" + ch, "P" + ch, 180)
            rc("R" + str(10 + i), "330", x, 27.75, "P" + ch, "GND", 90)
            rc("R" + str(12 + i), "0R10", x, 35.38, "B" + ch, "PRE" + n, -90)
        for i, ch in enumerate("LR"):
            rc("R" + str(20 + i), "10R", 37.9, 31 + 3.8 * i, "B" + ch, "Z" + ch, -90)
            rc("C" + str(25 + i), "100n", 39.7, 31 + 3.8 * i, "Z" + ch, "GND", 90)
        rc("C14", "100n", 28, 30, "VA")
        rc("C15", "100n", 28, 34, "NEG")
        add(
            "U5",
            "LM2776DBVR",
            21,
            34,
            "Package_TO_SOT_SMD:SOT-23-6",
            "NEG GND VA VA FLYP FLYM",
            "OUT GND IN EN C+ C-",
            0,
            "C69527",
        )
        rc("C16", "1u", 24.2, 33.9, "FLYM", "FLYP", -90)
        rc("C17", "4u7", 17.6, 33, "NEG", "GND", -90, True)
        rc("C18", "2u2", 21, 36.8, "VA")
        ldo("U6", 11.5, 28, "SYS", "AUDIO_EN", "VA")
        rc("C19", "4u7", 8.3, 28, "SYS", "GND", -90, True)
        rc("C20", "4u7", 14.8, 31.4, "VA", "GND", 0, True)
        rc("R14", "100k", 8.5, 24, "AUDIO_EN")
        add(
            "U7",
            "BQ24072TRGTR",
            10,
            35,
            "A5:RGT0016C",
            "TS BAT BAT GND GND GND - GND - SYS SYS ILIM VBUS TMR GND ISET GND",
            "TS BAT BAT nCE EN2 EN1 nPG VSS nCHG OUT OUT ILIM IN TMR TD ISET EP",
        )
        rc("R15", "2k94", 7, 31.8, "ISET")
        rc("R16", "4k02", 13.8, 34, "ILIM", "GND", 90)
        rc("R17", "68k", 10.5, 31.8, "TMR")
        rc("C21", "2u2", 13.8, 37.3, "VBUS")
        rc("C22", "10u", 9.8, 37.85, "SYS", "GND", 0, True)
        rc("C23", "10u", 5.7, 35, "BAT", "GND", 90, True)
        add(
            "J3",
            "GH inline pigtail",
            2.5,
            24,
            "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
            "BAT THERM GND",
            "PACK+ NTC RETURN",
        )
        rc("R18", "1M", 4, 32, "BAT", "SENSE")
        rc("R19", "1M", 3, 35, "SENSE", "GND", 90)
        rc("C24", "10n", 2, 38, "SENSE")

        # Two independent sense paths. Keep monitoring upstream of the disconnect.
        def sm(r, v, x, y, n1, n2="GND", a=0):
            add(
                r,
                v,
                x,
                y,
                ("Capacitor" if r[0] == "C" else "Resistor") + "_SMD:" + r[0] + "_0402_1005Metric",
                n1 + " " + n2,
                angle=a,
            )

        # TI BQ24072T voltage-ratio TS. R45 is required for R43 < 100k.
        sm("R43", "39k2", 5.45, 27.55, "VBUS", "THERM")
        sm("R44", "39k2", 5.45, 28.95, "THERM")
        sm("R45", "100k", 5.45, 30.35, "THERM", "TS")
        for j, (u, x, y, t) in enumerate([("U8", 36.9, 6.1, "P"), ("U10", 36.2, 17.7, "D")]):
            add(
                u,
                "TLV9024DYYR",
                x,
                y,
                "A5:DYY0014A",
                f"CLEAR CLEAR V33 {t}SL {t}HI {t}LO {t}SL {t}LO {t}SR {t}SR {t}HI GND CLEAR CLEAR",
                "OD2 OD1 V+ IN1- IN1+ IN2- IN2+ IN3- IN3+ IN4- IN4+ V- OD4 OD3",
            )
            sm(
                "C" + str(30 + j),
                "100n",
                32.65 if j else 36.45,
                17.4 if j else 3.15,
                "V33",
                a=90 if j else 0,
            )
            for i, ch in enumerate("LR"):
                n = t + "S" + ch
                for k, (v, net) in enumerate(
                    [(("12k1", "100k")[j], ("PRELEFT", "PRERIGHT")[i]), (("10k", "100k")[j], "V33")]
                ):
                    sm(
                        "R" + str(22 + 7 * j + 2 * i + k),
                        v,
                        (38.05 + i * 1.65 if j else 34.8 + i * 3.1),
                        9.9 + 11.95 * j,
                        net,
                        n,
                        90,
                    ) if k == 0 else sm(
                        "R" + str(22 + 7 * j + 2 * i + k),
                        v,
                        34.8 + i * 3.1,
                        1.55 + 11.65 * j,
                        net,
                        n,
                        90,
                    )
            for i, (v, hi, lo) in enumerate(
                [
                    ("10k", "V33", t + "HI"),
                    (("820", "200")[j], t + "HI", t + "LO"),
                    (("12k1", "10k")[j], t + "LO", "GND"),
                ]
            ):
                sm("R" + str(26 + 7 * j + i), v, 40.35, 4.4 + j * 11.6 + i * 1.5, hi, lo)
        rc("C32", "2u2", 38.5, 25.5, "DSL", "GND", 90)
        rc("C33", "2u2", 40, 25.5, "DSR", "GND", 90)
        add(
            "U9",
            "SN74LVC1G74DCUR",
            20.6,
            46,
            "A5:DCU0008A",
            "ARM V33 - GND LINK CLEAR V33 V33",
            "CLK D nQ GND Q nCLR nPRE VCC",
        )
        sm("C34", "100n", 21, 43.85, "V33")
        sm("R36", "4k7", 17.55, 43.4, "AMP_EN", "CLEAR")
        sm("R37", "47k", 17.65, 46, "ARM", a=90)
        sm("R38", "47k", 21.65, 48.2, "LINK")
        add(
            "U11",
            "TLV9022DGKR",
            21.15,
            40.4,
            "Package_SO:VSSOP-8_3x3mm_P0.65mm",
            "CLEAR PLO POSOK GND PHI NEGOK CLEAR V33",
            "OD1 IN1- IN1+ V- IN2+ IN2- OD2 V+",
        )
        sm("C35", "100n", 23.8, 37.5, "V33")
        sm("R39", "10k", 18.1, 36.75, "VA", "POSOK")
        sm("R40", "15k8", 17.7, 35.55, "POSOK")
        sm("R41", "10k", 25.65, 34.95, "V33", "NEGOK", 90)
        sm("R42", "31k6", 26.95, 35.9, "NEGOK", "NEG", 90)
        for i, (n, x, y) in enumerate([("LEFT", 25.75, 39.25), ("RIGHT", 25.75, 41.7)]):
            add(
                "K" + str(i + 1),
                "AQY2C1R6PX",
                x,
                y,
                "A5:TSON4",
                f"LINK GND {n} PRE{n}",
                "IN+ IN- OUT IN",
                -90,
            )
        tp(14, 18, 48.55, "LINK")
        tp(15, 23.4, 43.85, "CLEAR")
    # Sourcing leads apply only to exact nominal value plus designator(s) or footprint prefix.
    with open("procurement/shortlist.csv", encoding="utf8") as source:
        for lead in csv.DictReader(source):
            if lead["scope"] not in ("both", "receiver" if rx else "transmitter"):
                continue
            tag = lead["match"]
            matched = [
                p
                for p in items
                if p["value"] == lead["value"]
                and (
                    p["ref"] in tag.split(",")
                    or ("_" in tag and p["fp"].split(":")[-1].startswith(tag + "_"))
                )
            ]
            assert matched and ("_" in tag or len(matched) == len(tag.split(","))), lead
            for p in matched:
                assert not p["code"]
                p["code"] = lead["LCSC"]
    return items


def bench_parts(rx):
    # A6 bench analog cards. No module footprint, charger, USB receptacle or lithium cell.
    omit = set("U1 U2 C1 C2 SW1 D6 R3 J1 R1 R2 D1 D2 D3 TP2 TP3 TP4".split())
    if rx:
        omit.update("U7 R15 R16 R17 R43 R44 R45 C21 C22 C23 TP9 TP11".split())
    items = [p for p in parts(rx) if p["ref"] not in omit]
    for p in items:
        p["fp"] = p["fp"].replace("A5:", "A6:")
        p["id"] = uid("A6" + p["ref"] + str(rx))
        for pin, n in p["nets"].items():
            if n == "SYS":
                p["nets"][pin] = "BAT"
        if p["ref"] in ["TP6", "TP7", "TP8"]:
            p["y"] += 2.5
        if p["ref"] == "TP1":
            p["y"] = 8.8
        if p["ref"] == "J3":
            p.update(
                value="SIM ONLY",
                fp="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
                nets={"1": "BAT", "2": "GND"},
                labels={"1": "SIM+", "2": "RETURN"},
            )
        if p["ref"] == "Y1":
            p.update(value="ECS-TXO-3225-122.8-TR", fp="A6:ECS3225")
            p["labels"]["1"] = "NC"
            p["nets"]["1"] = "-"
    if rx:
        # A live V33 guard must not bias floating outputs or NEG while VA is off.
        for ref, net, x, y in [
            ("R46", "PRELEFT", 32.45, 35.45),
            ("R47", "PRERIGHT", 36.2, 35.45),
            ("R48", "NEG", 15.0, 34.6),
        ]:
            neg = net == "NEG"
            items.append(
                dict(
                    ref=ref,
                    value="1k20" if neg else "330",
                    x=x,
                    y=y,
                    angle=90,
                    fp="Resistor_SMD:R_0603_1608Metric",
                    code="C860190" if neg else "C860333",
                    id=uid(ref + "A6"),
                    nets={"1": net, "2": "GND"},
                    labels={"1": "1", "2": "2"},
                )
            )
    if not rx:
        items.append(
            dict(
                ref="J1",
                value="LAB 5V IN",
                x=3.5,
                y=15,
                angle=90,
                fp="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
                code="",
                id=uid("J1A6TX"),
                nets={"1": "VBUS", "2": "GND"},
                labels={"1": "+5V", "2": "RETURN"},
            )
        )
    # Paired ground returns for the three serial lines. J4 is a soldered harness, not XIAO lands.
    nets = "V33 GND BCLK GND LRCLK GND SD GND "
    nets += "SENSE GND AUDIO_EN AMP_EN ARM LINK XSMT GND" if rx else "- GND - - - - - -"
    names = "3V3 GND D5 GND D3 GND D4 GND " + (
        "D0 GND D1 D2 D8 D9 D10 GND" if rx else "NC GND NC NC NC NC NC NC"
    )
    items.append(
        dict(
            ref="J4",
            value="XIAO V1.2 HARNESS",
            x=10.15,
            y=4.95,
            angle=90,
            fp="Connector_PinHeader_2.54mm:PinHeader_2x08_P2.54mm_Vertical",
            code="",
            id=uid("J4A6" + str(rx)),
            nets=dict(zip(map(str, range(1, 17)), nets.split())),
            labels=dict(zip(map(str, range(1, 17)), names.split())),
        )
    )
    return items


if __name__ == "__main__" and "bench" in __import__("sys").argv:
    with open("manufacturing/A6-HOLD/BOM.csv", "w", newline="") as out:
        w = csv.writer(out)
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
        for b in ["bench_rx", "bench_tx"]:
            for p in bench_parts(b == "bench_rx"):
                w.writerow([b, *[p[k] for k in "ref value fp code x y angle".split()], "HOLD"])
elif __name__ == "__main__":
    with open("BOM.csv", "w", newline="") as out:
        w = csv.writer(out)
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
        for b in ["receiver", "transmitter"]:
            for p in parts(b == "receiver"):
                w.writerow([b, *[p[k] for k in "ref value fp code x y angle".split()], "HOLD"])
        for v in [
            "1S 700mAh protected pouch + 103AP-2 curve NTC (TBD)",
            "Insulating separator 35.7x43.6x0.15 R1",
            "GH 3-wire harness",
            "PA12 shell set",
            "Clip and fasteners",
            "LED guide and button",
            "3.5mm TRS patch",
        ]:
            w.writerow(["system", "", v, "", "", "", "", "", "TBD"])
