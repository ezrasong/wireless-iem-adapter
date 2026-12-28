"""Static corners and conditional charge bounds, no semiconductor transient models."""

from pathlib import Path
from itertools import product
import json
import math

if not __debug__:
    raise RuntimeError("Run without -O")


# Require 0.15% installed incl drift on the new divider resistances.
def corner(v):
    return [v * 0.9985, v * 1.0015]


neg = []
off = []
sense = []
adc = []
for supply, r41, r42, r51, r52, e in product(
    [3.2, 3.4], corner(10), corner(158), corner(12.1), corner(100), [-0.003, 0.003]
):
    ref = supply * r52 / (r51 + r52)
    neg.append((ref + e) * (1 + r42 / r41) - supply * r42 / r41)
    off.append(-3.45 * r41 / (r41 + r42))
for a, b, leak in product(corner(158), corner(10), [-0.0001, 0.0001]):  # kOhm, mA
    pin = lambda v: v * b / (a + b) + leak * a * b / (a + b)
    sense.append(pin(4.25))
    adc.append(round(pin(3.8) * 2 / 0.9 * 4096) * 120960 / 65536)


def span(a):
    return [min(a), max(a)]


assert min(off) > -0.22 and max(sense) < 0.26 and min(neg) > -3 and max(neg) < -2.4
# No assumed minimum capacitance. These are sensitivity points for a reverse current pulse.
rev = []
for uf, us, amps in product([4, 12, 20, 36.9], [2, 5, 10], [0.5, 1]):
    dv = amps * us / uf
    rev.append(
        dict(
            effective_uF=uf,
            pulse_us=us,
            pulse_A=amps,
            sag_V=dv,
            margin_if_BAT_starts_3V75_VA_3V40=0.35 + 0.30 - dv,
            margin_if_initially_equal=0.30 - dv,
        )
    )
assert any(x["margin_if_initially_equal"] < 0 for x in rev) and any(
    x["margin_if_initially_equal"] > 0 for x in rev
)
data = dict(
    model="conditional sensitivities only, not measured",
    neg_trip_V=span(neg),
    unpowered_bias_at_minus3V45=span(off),
    max_sense_V=max(sense),
    indicated_mV_at_3800_before_ADC_errors=span(adc),
    old_clear_ns_per_V_at_10pF=4700 * 0.01 * math.log(2) / 1.2,
    old_max_C_pF_for_10ns_per_V=10 * 1.2 * 1000 / 4700 / math.log(2),
    sense_tau_us=(158 * 10 / 168) * 10,
    protected_cap_nominal_uF=36.9,
    discharge_seconds_to_point1V_via_divider_only_4V25=168000 * 36.9e-6 * math.log(42.5),
    SIM_10mA_ideal_ramp_ms_at_3V8=37.9 * 3.8 / 10,
    DAC_softmute_ms=104 * 21 / 1000,
    pulses=rev,
)
print(
    "A10 DC model, NEG trip %.3f..%.3f V, sense <= %.4f V, 24 reverse pulse scenarios (failures retained)"
    % (*span(neg), max(sense))
)
Path("simulation/shutdown10.json").write_text(json.dumps(data, indent=2) + "\n")
