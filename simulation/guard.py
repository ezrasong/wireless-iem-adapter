"""A4 static guard and single-pole stress model. No physical protection rating."""

from math import pi, sqrt, exp, log1p
from itertools import product
from pathlib import Path
import json
import csv

bom = {
    r["ref"]: r["value_or_MPN"]
    for r in csv.DictReader(open("BOM.csv", encoding="utf-8-sig"))
    if r["board"] == "receiver"
}


def ohms(n):
    v = bom["R" + str(n)]
    return float(v.replace("k", ".")) * (1000 if "k" in v else 1)


def bounds(seq):
    s = list(seq)
    return [min(s), max(s)]


def model(index, v, errors, vos):
    a, b, c, d, e = (
        ohms(k) * q for k, q in zip([index, index + 1, index + 4, index + 5, index + 6], errors)
    )
    lo, hi = v * e / (c + d + e), v * (d + e) / (c + d + e)
    # a from PRE, b from V33. Independent offsets enumerated per edge.
    return [(z + vos) * (a + b) / b - v * a / b for z in (lo, hi)] + [lo, hi, a * b / (a + b)]


out = {}
for i, key in [(22, "peak"), (29, "dc")]:
    assert ohms(i) == ohms(i + 2) and ohms(i + 1) == ohms(i + 3)
    nominal = model(i, 3.3, [1] * 5, 0)
    tol = 0.001 if i == 22 else 0.0005
    corners = [
        model(i, v, t, err)
        for v, t, err in product([3.2, 3.4], product([1 - tol, 1 + tol], repeat=5), [-0.002, 0.002])
    ]
    lo, hi = [bounds(x[k] * 1000 for x in corners) for k in [0, 1]]
    out[key] = dict(
        nominal_mV=[1000 * q for q in nominal[:2]], low_mV=lo, high_mV=hi, corners=len(corners)
    )
    if i == 22:
        assert lo[1] < -100 and hi[0] > 100

        def rails():
            for v, a, b, c, d, e, f, offset in product(
                [3.2, 3.4], *[[0.999, 1.001]] * 6, [-0.002, 0.002]
            ):
                # V33 reference ladders and independent rail ratios
                for g in [0.999, 1.001]:
                    pl, ph = model(22, v, [1, 1, a, b, c], 0)[2:4]
                    yield (
                        (pl + offset) * (1 + ohms(39) * d / (ohms(40) * e)),
                        (ph + offset) + (ph + offset - v) * ohms(42) * g / (ohms(41) * f),
                    )

        out["rail_trips_V"] = [bounds(r) for r in zip(*rails())]
    else:
        tau = bounds(x[4] * cap for x in corners for cap in (1.5e-6, 2.64e-6))
        # Worst initial error up to one full V33 referred to PRE. C starts discharged.
        settling = 3.4 * 2.01 * exp(-1.22 / tau[1])
        sine = 0.1 / sqrt(1 + (2 * pi * 20 * tau[0]) ** 2)
        small = min(abs(lo[1]), hi[0]) / 1000
        # Conservative sudden sine onset: additive decaying image of steady-state response.
        assert settling + 2 * sine + 0.0015 < small
        assert max(-lo[0], hi[1]) < 45
        out["dc"].update(
            tau_ms=[1000 * t for t in tau],
            startup_error_mV_max=1000 * settling,
            steady_20Hz_100mVpk_mV_max=1000 * sine,
            fast_V33_step_at_zero_mV_approx=small * 1000,
        )
        out["dc"]["step_from_zero_ms"] = {}
        for mv in [50, 60, 100]:
            for sign, edges in [("+", hi), ("-", lo)]:
                trip = [
                    -t * 1000 * log1p(-abs(x) / mv) if abs(x) < mv else None
                    for t, x in product(tau, edges)
                ]
                out["dc"]["step_from_zero_ms"][sign + str(mv)] = (
                    bounds(trip) if None not in trip else "not guaranteed in model"
                )
# Array currents, including approximate negative pump conversion of negative monitor current.
out["guard_mA_proxy"] = (
    2 * 3.3 / 22.1
    + 2 * 3.3 / 200
    + 3.3 / 22.92
    + 3.3 / 20.2
    + 3.3 / 25.8
    + 6.5 / 41.6 * (1 + 1 / 0.85)
    + 0.16
    + 0.08
    + 2 * 3.3 / 47
)
out["ideal_3V3_hard_fault_17ohm_uJ"] = {str(us): 3.3**2 / 17 * us for us in [60, 200, 500]}
out["assumptions"] = (
    "Static 0.1% peak/rail, 0.05% DC R, +/-2 mV offset, C effective 1.5..2.64 uF. No contact fault, parasitics, leakage, offset drift, rail slew, comparator delay or amplifier limit. Energy is sensitivity vs total delay in us."
)
data = json.dumps(out, indent=2)
Path("simulation/guard.json").write_text(data + "\n")
print(data)
