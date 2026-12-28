"""A5 BQ24072T ratiometric TS model. Ohms, volts, Celsius. No physical qualification."""

from pathlib import Path
from itertools import product
from math import log
import csv
import json


def read(f):
    with open(f, encoding="utf-8-sig") as inp:
        return list(csv.DictReader(inp))


parts = {r["ref"]: r["value_or_MPN"] for r in read("BOM.csv") if r["board"] == "receiver"}


def R(n):
    v = parts["R" + str(n)]
    return round(1000 * float(v.replace("k", ".")), 6)


assert parts["U7"] == "BQ24072TRGTR"
assert [R(i) for i in (43, 44, 45, 15, 16, 17)] == [39200, 39200, 100000, 2940, 4020, 68000]
# SEMITEC AP table, page 11, 103AP-2 (not the -A curve).
table = [
    (-10, 42390),
    (0, 27250),
    (10, 17950),
    (20, 12090),
    (25, 10000),
    (30, 8314),
    (40, 5829),
    (50, 4162),
    (60, 3022),
]


def temp(r):
    for (t, x), (u, y) in zip(table, table[1:]):
        if y <= r <= x:
            return t + (u - t) * log(r / x) / log(y / x)
    raise ValueError(r)


def ratio(ntc, vin, a, b, c, leak):
    # Positive current sinks into TS. KCL at THERM, then series resistor to TS.
    return (
        (vin / a - leak) / (1 / a + 1 / b + (0 if ntc == float("inf") else 1 / ntc)) - leak * c
    ) / vin


def trip(f, vin, a, b, c, leak):
    node = vin * f + leak * c
    r = node / ((vin - node) / a - node / b - leak)
    assert abs(ratio(r, vin, a, b, c, leak) - f) < 1e-9
    return r


def span(v):
    return [round(min(v), 5), round(max(v), 5)]


def sweep(leak_nA, record=False):
    cases = []
    for v, da, db, dc, ntol, i, cold, hot in product(
        [4.35, 6.4],
        *[[0.9975, 1.0025]] * 3,
        [0.99, 1.01],
        [-leak_nA, leak_nA],
        [0.245, 0.255],
        [0.12, 0.13],
    ):
        args = (v, R(43) * da, R(44) * db, R(45) * dc, i * 1e-9)
        rc, rh = trip(cold, *args), trip(hot, *args)
        # ±1% resistance allowance includes installed curve and interpolation assumptions.
        tc, th = temp(rc / ntol), temp(rh / ntol)
        op = ratio(float("inf"), *args)
        short = ratio(0.01, *args)
        assert op > 0.255 and short < 0.12
        cases.append([v, da, db, dc, ntol, i, cold, hot, rc, rh, tc, th, op, short])
    if record:
        with open("simulation/ts-corners.csv", "w", newline="") as out:
            w = csv.writer(out)
            w.writerow(
                "vin VBUS_R_factor shunt_factor series_factor sensor_factor leakage_nA cold_ratio hot_ratio cold_ohm hot_ohm cold_C hot_C open_ratio short_ratio".split()
            )
            w.writerows(cases)
    keys = "cold_ohm hot_ohm cold_C hot_C open_ratio short_ratio".split()
    return dict(
        cases=len(cases), **{k: span([row[n] for row in cases]) for n, k in enumerate(keys, 8)}
    )


s = {str(i): sweep(i, i == 100) for i in [0, 50, 100, 250, 500]}
x = s["100"]
assert x["cold_C"][0] > 4 and x["hot_C"][1] < 41
# Divider Thevenin bound, maximum over any sensor resistance. Does not cover IC leakage under faults.
s["sensor_mW_bound_nom_R_at_5V25"] = (5.25 / 2) ** 2 / (4 * 19600) * 1e3
s["Iset_mA"] = [797000 / (R(15) * 1.0025), 975000 / (R(15) * 0.9975)]
s["termination_USB100_mA_unlimited"] = [s["Iset_mA"][0] * 0.027, s["Iset_mA"][1] * 0.040]
s["fast_timer_h"] = [10 * k * R(17) * f / 3.6e6 for k, f in [(35, 0.9975), (55, 1.0025)]]
s["nominal_effective_timer_h_700mAh"] = 700 / (890000 / R(15))
s["estimated_play_charge_h_before_taper"] = [700 / (limit - 55.5) for limit in [100, 95, 90]]
s["warning"] = (
    "Leakage is an assumed sensitivity variable. No TS pin leakage guarantee, hysteresis, self heating, wiring, thermal lag or cell approval."
)
Path("simulation/charger.json").write_text(json.dumps(s, indent=2) + "\n")
print("TS +/-100 nA scenario", x, "sensitivity at +/-500 nA", s["500"])
