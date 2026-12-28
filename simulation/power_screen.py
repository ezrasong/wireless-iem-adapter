"""Design-space sweep, no calibration. Assumptions from the A4 power study."""

from pathlib import Path
from math import exp, log, sqrt
from itertools import product
import csv
import json

out = Path("simulation")


def life(cap, usable, current, soh=1.0):
    return cap * usable * soh / current


def trip(R, r25, beta):
    return 1 / (1 / 298.15 + log(R / r25) / beta) - 273.15


def envelope(r25, beta):
    # Independent 1% NTC R25 and B assumptions. TI p13 TS limits.
    corners = list(product([r25 * 0.99, r25 * 1.01], [beta * 0.99, beta * 1.01], [72e-6, 78e-6]))

    def band(limits):
        t = [trip(v / i, r, b) for r, b, i in corners for v in limits]
        return [min(t), max(t)]

    cold = band([2.0, 2.2])
    hot = band([0.27, 0.33])
    return dict(
        ntc_ohm=r25, beta_K=beta, cold_C=cold, hot_C=hot, inside_0_45=cold[0] > 0 and hot[1] < 45
    )


currents = [40, 55.5, 59.5, 72]
with (out / "capacity.csv").open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["nominal_mAh", "usable", "health", "current_mA", "runtime_h", "exceeds_10_h"])
    for c, u, h, i in product([500, 600, 700], [0.75, 0.8, 0.85, 0.9], [1.0, 0.8], currents):
        hours = life(c, u, i, h)
        w.writerow([c, u, h, i, round(hours, 4), hours >= 10])
# Table 3-19. Conditions: 44.1 kHz external clock, 32 ohm test. Other rails estimated.
# Replace DAC, amp and pump budget by integrated path + 2 mA translator/clock allowance.
other = 15 + 1.9 + 1.5 + 2
cs = {}
for case, mw in [("idle", 26.074), ("0.1mW", 40.199)]:
    ma = other + mw / (3.7 * 0.85)
    cs[case] = dict(battery_mA=ma, hours500=life(500, 0.85, ma), hours700=life(700, 0.85, ma))
delays = [float(x["with_filters_ms"]) for x in csv.DictReader(open(out / "timing.csv"))]
extra = (6.3 - 3.5) / 47.619047619
cs["idealized_delay_ms"] = [min(delays) + extra, max(delays) + extra]
cs["fullscale_16ohm_rms"] = 1.41 / sqrt(8)
cs["passive_limit_divider_max_load_ohm_for_Z_0p5"] = 0.5 / (
    (0.063 / cs["fullscale_16ohm_rms"]) * (1 - 0.063 / cs["fullscale_16ohm_rms"])
)
r = dict(
    thermal=[envelope(10000, 3435), envelope(10000, 3950), envelope(8200, 4500)],
    ts_ohms_strictly_above_at_0C=2.2 / 72e-6,
    ts_ohms_strictly_below_at_45C=0.27 / 78e-6,
    hours_new=life(700, 0.85, 55.5),
    hours_80pct_health=life(700, 0.85, 55.5, 0.8),
    minimum_usable_fraction=555 / 700,
    max_mA_for_10h=700 * 0.85 / 10,
    hours_before_taper_at_95mA=700 / (95 - 55.5),
    cs43131_sensitivity_only=cs,
)
assert not any(x["inside_0_45"] for x in r["thermal"][:2])
assert (
    r["hours_new"] > 10 > r["hours_80pct_health"]
    and cs["passive_limit_divider_max_load_ohm_for_Z_0p5"] < 16
)
(out / "power-screen.json").write_text(json.dumps(r, indent=2) + "\n")
print("PASS battery sensitivity and TS screens. No pack approval.")
