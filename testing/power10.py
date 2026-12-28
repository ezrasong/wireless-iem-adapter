"""Offline four-channel scope screens. Never controls equipment. Voltage, seconds."""

from pathlib import Path
import sys
import numpy as np
import json

HEAD = {
    "stop": "time_s,xsmt,link,amp_local,audio_en",
    "rails": "time_s,bat,va,amp_local,neg",
    "qualify": "time_s,amp_local,clear,clr_fast,link",
    "inhibit": "time_s,xsmt,amp_local,clr_fast,link",
    "edge": "time_s,xsmt,clear,clr_fast,link",
}


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def analyze(mode, d):
    check(d.ndim == 2 and d.shape[1] == 5 and len(d) >= 100 and np.isfinite(d).all(), "format")
    t, *v = d.T
    dt = np.diff(t)
    check(
        min(dt) > 0
        and max(dt) <= min(dt) * 1.02
        and max(dt)
        <= {
            "stop": 1.01e-6,
            "rails": 2.01e-8,
            "edge": 0.51e-9,
            "qualify": 0.51e-9,
            "inhibit": 0.51e-9,
        }[mode],
        "timebase",
    )

    def transition(x, lo, hi, fall=True):
        if not fall:
            x = -x
            lo, hi = -hi, -lo
        check(min(x[:12]) >= hi and max(x[-12:]) <= lo, "missing settled states")
        a = np.flatnonzero(x < hi)[0]
        b = np.flatnonzero(x <= lo)[0]
        check(max(x[a:]) < hi and max(x[b:]) <= lo, "recrossing")
        return t[a - 1], t[b]

    if mode == "rails":
        bat, va, en, neg = v
        check(
            min(bat[:12]) > 3.5
            and min(va[:12]) > 3.15
            and max(neg[:12]) < -2.9
            and min(en[:12]) > 2.5,
            "missing powered baseline",
        )
        check(
            max(abs(va[-12:])) < 0.1 and max(abs(en[-12:])) < 0.1 and max(abs(neg[-12:])) < 0.12,
            "missing discharge",
        )
        check(
            min(bat) > -0.1
            and max(bat) < 4.26
            and min(va) > -0.1
            and max(va) < 3.46
            and min(neg) > -3.55
            and max(neg) < 0.1,
            "rail excursion",
        )
        check(
            min(en) > -0.1 and max(en - va) < 0.35 and max(va - bat) < 0.2,
            "enable or reverse voltage",
        )
        return dict(peak_VA_minus_BAT_V=max(va - bat), peak_EN_minus_VA_V=max(en - va))
    check(np.min(v) > -0.2 and np.max(v) < 3.65, "logic excursion")
    if mode == "stop":
        x, l, a, p = [transition(y, 0.65, 2.0) for y in v]
        check(t[0] + 0.0002 < x[0] and t[-1] > p[1] + 0.0002, "insufficient coverage")
        check(
            l[0] >= x[0] - max(dt)
            and l[1] - x[0] < 0.0005
            and a[0] - x[1] >= 0.003
            and 0.0005 <= p[0] - a[1]
            and p[1] - x[0] < 0.007,
            "shutdown order or interval",
        )
        return dict(
            link_upper_us=1e6 * (l[1] - x[0]),
            hold_min_ms=1e3 * (a[0] - x[1]),
            tail_min_ms=1e3 * (p[0] - a[1]),
        )
    if mode == "inhibit":
        x = transition(v[0], 0.3, 2.8, False)
        check(x[1] - x[0] < 20e-9 and np.max(v[1:]) < 0.65, "rise or premature release")
        return dict(xsmt_rise_upper_ns=1e9 * (x[1] - x[0]))
    if mode == "qualify":
        a, c, f, l = v
        changing, other = (a, c) if np.ptp(a) > np.ptp(c) else (c, a)
        check(min(other) > 2.8, "second input not qualified")
        fall = changing[0] > 2
        source = transition(changing, 0.3, 2.8, fall)
        fast = transition(f, 0.8, 2.0, fall)
        check(fast[1] >= source[0] and fast[1] - fast[0] <= 12e-9, "qualified slew or ordering")
        if fall:
            check(transition(l, 0.65, 2)[1] >= fast[0], "early link low")
        else:
            check(max(l) < 0.65, "unexpected set")
        return dict(clr_upper_ns=1e9 * (fast[1] - fast[0]))
    fall = v[0][0] > 2.0
    x, c, f = [transition(y, 0.3, 2.8, fall) for y in v[:3]]
    fast = transition(v[2], 0.8, 2.0, fall)
    check(x[1] - x[0] < 20e-9 and fast[1] - fast[0] <= 12e-9, "slew")
    check(c[1] >= x[0] and f[1] >= c[0], "reversed propagation")
    if fall:
        l = transition(v[3], 0.65, 2)
        check(l[1] >= f[0], "premature release")
    else:
        check(max(v[3]) < 0.65, "unexpected set")
    return dict(
        falling=bool(fall),
        xsmt_upper_ns=1e9 * (x[1] - x[0]),
        clr_upper_ns=1e9 * (fast[1] - fast[0]),
    )


def selftest():
    cases = []
    t = np.arange(-500, 5600) * 1e-6
    step = lambda x: np.where(t < x, 3.3, 0.0)
    cases.append(
        (
            "stop",
            np.column_stack([t, *map(step, [0, 0.00001, 0.004, 0.005])]),
            [(2, step(0.001)), (3, step(0.002)), (4, step(0.0041))],
        )
    )
    t = np.arange(-100, 1200) * 1e-8
    z = 3.3 * np.clip(1 - t / 1e-5, 0, 1)
    cases.append(
        (
            "rails",
            np.column_stack([t, z + 0.45, z, z, -z]),
            [(1, z * 0.5), (3, z + 0.4), (4, -z - 1)],
        )
    )
    t = np.arange(-100, 800) * 0.4e-9
    drop = lambda n, w: 3.3 * np.clip(1 - (t - n * 1e-9) / (w * 1e-9), 0, 1)
    a = np.column_stack([t, drop(0, 6), drop(10, 100), drop(60, 6), drop(70, 6)])
    cases.append(("edge", a, [(1, drop(0, 50)), (3, drop(60, 55)), (4, drop(0, 6))]))
    b = a.copy()
    b[:, 1:4] = 3.3 - a[:, 1:4]
    b[:, 4] = 0
    cases.append(("edge", b, [(4, a[:, 4]), (3, 3.3 - drop(60, 55))]))
    c = b.copy()
    c[:, 2:] = 0
    cases.append(("inhibit", c, [(2, b[:, 1]), (3, b[:, 3])]))
    for j in [1, 2]:
        for k in [a, b]:
            c = k.copy()
            c[:, j] = 3.3
            cases.append(("qualify", c, [(j, 0), (3, 0)]))
    rejected = 0
    for mode, d, errors in cases:
        analyze(mode, d)
        for j, r in errors + [(0, d[:, 0] * 4), (0, np.zeros(len(d))), (1, np.nan)]:
            q = d.copy()
            q[:, j] = r
            try:
                analyze(mode, q)
            except ValueError:
                rejected += 1
            else:
                raise AssertionError((mode, j))
    print("A10 power captures | nine synthetic accepts,", rejected, "negative controls rejected")


if __name__ == "__main__":
    if not sys.argv[1:]:
        selftest()
    else:
        mode, file = sys.argv[1:]
        with Path(file).open(encoding="utf-8-sig") as f:
            check(next(f).strip() == HEAD[mode], "column order")
            print(json.dumps(analyze(mode, np.loadtxt(f, delimiter=",")), indent=2))
