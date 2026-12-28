"""Offline A8 isolated DC detector test. No device control, audio output or contact qualification."""

import argparse
import csv
import json
import numpy as np
from pathlib import Path

FIELDS = "time_s,stim_l_v,stim_r_v,clear_v,link_v,v33_v"


def check(a, case, error_mv):
    if case not in ("L+", "L-", "R+", "R-") or not 0 < error_mv < 0.225:
        raise ValueError("invalid case or stimulus uncertainty")
    if a.ndim != 2 or a.shape[1] != 6 or len(a) < 4 or not np.isfinite(a).all():
        raise ValueError("capture format")
    t, l, r, clear, link, v = a.T
    dt = np.diff(t)
    if dt.min() <= 0 or dt.max() > 1.05 * dt.min() or dt.max() > 10.01e-6:
        raise ValueError("timebase")
    stim, other = (l, r) if case[0] == "L" else (r, l)
    stim = stim * (1000 if case[1] == "+" else -1000)
    if np.any((v < 3.20) | (v > 3.40)) or np.max(abs(other)) * 1000 + error_mv > 1:
        raise ValueError("rail or idle channel")
    edge = np.flatnonzero(stim > 0.3 - error_mv)
    if not edge.size:
        raise ValueError("missing stimulus")
    i = edge[0]
    if (
        i == 0
        or t[i - 1] - t[0] < 0.010
        or t[-1] - t[i] < 0.250
        or np.max(abs(stim[:i])) + error_mv > 0.3
    ):
        raise ValueError("incomplete baseline or post-trigger")
    j = np.searchsorted(t, t[i] + 0.0001)
    if stim.min() < -1 or stim.max() + error_mv > 50 or np.min(stim[j:]) - error_mv < 49.55:
        raise ValueError("incorrect step, slew, overshoot or interrupted stimulus")
    result = {
        "case": case,
        "step_min_mV_lower_bound": float(min(stim[j:]) - error_mv),
        "sample_period_us": float(dt.max() * 1e6),
        "failures": [],
    }
    for name, y in [("clear", clear), ("link", link)]:
        if np.any(y < -0.1) or np.any(y > v + 0.1) or np.any(y[:j] < 0.7 * v[:j]):
            raise ValueError("invalid or unarmed " + name)
        low = np.flatnonzero(y <= 0.3 * v)
        if not low.size:
            result["failures"].append(name + " never low")
            continue
        k = low[0]
        bound = float((t[k] - t[i - 1]) * 1000)
        result[name + "_fall_upper_ms"] = bound
        if bound > 230:
            result["failures"].append(name + " late")
        if np.any(y[k:] > 0.3 * v[k:]):
            result["failures"].append(name + " lost low")
        if np.any(y[j : k - 1] < 0.7 * v[j : k - 1]):
            result["failures"].append(name + " ambiguous edge")
    result["timing_screen_only"] = not result["failures"]
    return result


def test():
    t = np.arange(-2000, 27001) / 1e5
    active = 0.04975 * (t >= 0)
    clear = 3.3 * (t < 0.219)
    a = np.column_stack((t, active, active * 0, clear, clear, clear * 0 + 3.3))
    for case in ("L+", "L-", "R+", "R-"):
        b = a.copy()
        b[:, 1] = 0
        b[:, 1 + (case[0] == "R")] = active * (1 if case[1] == "+" else -1)
        assert check(b, case, 0.1)["timing_screen_only"]
    for col, y in [(3, 3.3 * (t < 0.231)), (4, 3.3), (4, 3.3 * (t > 0.25) + clear)]:
        b = a.copy()
        b[:, col] = y
        assert not check(b, "L+", 0.1)["timing_screen_only"]
    for col, y in [
        (1, active * 1.03),
        (1, -active),
        (2, active),
        (5, 3.1),
        (0, t * 2),
        (3, 0),
        (1, np.nan),
    ]:
        b = a.copy()
        b[:, col] = y
        try:
            check(b, "L+", 0.1)
        except ValueError:
            continue
        raise AssertionError("invalid DC stimulus accepted")
    print("A8 DC timing: four synthetic polarities/sides and ten negative controls passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv_file", type=Path, nargs="?")
    p.add_argument("--case", choices=["L+", "L-", "R+", "R-"])
    p.add_argument("--error-mv", type=float)
    args = p.parse_args()
    if args.csv_file:
        if not args.case or args.error_mv is None:
            p.error("specify case and measured amplitude uncertainty in mV")
        with args.csv_file.open(encoding="utf-8-sig") as f:
            if next(csv.reader(f), None) != FIELDS.split(","):
                p.error("wrong header")
            result = check(np.loadtxt(f, delimiter=","), args.case, args.error_mv)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["timing_screen_only"] else 1)
    else:
        test()
