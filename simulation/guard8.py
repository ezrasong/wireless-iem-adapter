"""P0 RX DC window. Static corners and independent worst RC bounds, never a safety rating."""

from math import log1p, exp, pi, hypot
from itertools import product
from pathlib import Path
import json


def sweep(sense, middle, cap_hi, error):
    def edges(x):
        return (1 - x, 1 + x)

    limits = []
    res = []
    for v, a, b, c, d, e, os in product(
        (3.2, 3.4),
        edges(sense),
        edges(sense),
        edges(0.0005),
        edges(middle),
        edges(0.0005),
        (-error, error),
    ):
        a *= 100000
        b *= 100000
        c *= 10000
        d *= 200
        e *= 10000
        res.append(a * b / (a + b))
        limits.append(
            tuple(1000 * ((v * w / (c + d + e) + os) * (1 + a / b) - v * a / b) for w in (e, e + d))
        )
    lo, hi = zip(*limits)
    low = min(-max(lo), min(hi))
    high = max(-min(lo), max(hi))
    tmin = min(res) * 1.50e-6
    tmax = max(res) * cap_hi * 1e-6
    # sudden 20 Hz 100 mVpk onset, 1.5 mV other PRE error, charged/discharged step
    margin = low - 6834 * exp(-1.22 / tmax) - 200 / hypot(1, 2 * pi * 20 * tmin) - 1.5
    delay = -1000 * tmax * log1p(-high / 50) if high < 50 else None
    fixture = -1000 * tmax * log1p(-(high + 0.3) / (49.55 + 0.3)) if high < 49.55 else None
    return dict(
        fixture_49_55mV_opposing_0_30mV_ms=fixture,
        corners=len(limits),
        sense_ppm=round(1e6 * sense),
        middle_ppm=round(1e6 * middle),
        ladder_ends_ppm=500,
        combined_error_mV=1000 * error,
        C_effective_uF=[1.5, cap_hi],
        low_mV=[min(lo), max(lo)],
        high_mV=[min(hi), max(hi)],
        tau_ms=[tmin * 1000, tmax * 1000],
        onset_margin_mV=margin,
        step_50mV_from_zero_max_ms=delay,
        model_screen=delay is not None and delay < 230 and high < 45 and margin > 0,
    )


if __name__ == "__main__":
    out = {
        "A6_reference": sweep(0.0005, 0.0005, 2.64, 0.002),
        "unscreened_example": sweep(0.0015, 0.0015, 2.64, 0.002),
        "alternate_loose_error": sweep(0.0005, 0.0015, 2.64, 0.00225),
        "leakage_stress_40nA": sweep(0.0005, 0.0015, 2.45, 0.00401),
        "A8_screen": sweep(0.0005, 0.0015, 2.45, 0.00225),
    }
    for k, v in out.items():
        print(
            k,
            v["model_screen"],
            v["high_mV"],
            v["onset_margin_mV"],
            v["step_50mV_from_zero_max_ms"],
        )
    assert [v["model_screen"] for v in out.values()] == [True, False, False, False, True]
    assert out["A8_screen"]["fixture_49_55mV_opposing_0_30mV_ms"] < 230
    Path("simulation/guard8.json").write_text(json.dumps(out, indent=2) + "\n")
