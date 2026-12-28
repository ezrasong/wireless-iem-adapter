"""Summarize simultaneous DC-coupled dummy-load captures. No hardware control or safety verdict."""

from pathlib import Path
import argparse
import csv
import json
import numpy as np

FIELDS = "time_s,pre_l_v,pre_r_v,jack_l_v,jack_r_v,clear_v,link_v"


def analyze(data, ohms=18.0, level=0.1, residual=0.002, logic=1.65):
    if not np.isfinite([ohms, level, residual, logic]).all() or not (
        ohms > 0 and level > residual > 0 and logic > 0
    ):
        raise ValueError("Invalid dummy or trigger")
    a = np.asarray(data, dtype=float)
    if a.ndim != 2 or a.shape[1] != 7 or len(a) < 4 or not np.isfinite(a).all():
        raise ValueError("Expected seven finite columns")
    t, l, r, jl, jr, clear, link = a.T
    dt = np.diff(t)
    if dt.min() <= 0 or dt.max() > dt.min() * 1.05:
        raise ValueError("Non-monotonic clock or missing samples")
    events = np.flatnonzero(np.maximum(abs(l), abs(r)) >= level)
    if not len(events):
        raise ValueError("No input threshold crossing")
    k = events[0]
    if k == 0 or min(link[:k]) <= logic or min(clear[:k]) <= logic:
        raise ValueError("Capture armed pre-trigger interval")

    def usec(i):
        return float(1e6 * (t[i] - t[k]))

    result = {
        "pre_crossing_s": float(t[k]),
        "sample_interval_us": float(dt.max() * 1e6),
        "load_ohms_each": ohms,
        "post_trigger_us": usec(-1),
        "continuous_fault_to_end": bool(np.all(np.maximum(abs(l[k:]), abs(r[k:])) >= level)),
    }
    for label, v in [("clear", clear), ("link", link)]:
        low = np.flatnonzero(v[k:] < logic)
        result[label + "_fall_us"] = usec(k + low[0]) if len(low) else None
        result[label + "_reasserted"] = bool(len(low) and np.any(v[k + low[0] :] >= logic))
    for label, v in [("left", jl), ("right", jr)]:
        active = np.flatnonzero(abs(v[k:]) > residual)
        end = (
            None
            if len(active) and k + active[-1] + 1 == len(t)
            else (k + active[-1] + 1 if len(active) else k)
        )
        result[label] = {
            "peak_mV": float(max(abs(v[k:])) * 1000),
            "energy_to_end_uJ": float(np.trapezoid(v[k:] ** 2, t[k:]) * 1e6 / ohms),
            "settled_below_residual_us": usec(end) if end is not None else None,
            "quiet_tail_us": usec(-1) - usec(end) if end is not None else 0.0,
        }
    return result


def test():
    t = np.arange(-100, 801) * 1e-6
    hi = lambda us: 3.3 * (t < us * 1e-6)
    pre = 0.2 * (t >= 0)
    a = np.column_stack((t, pre, -pre, pre * (t < 120e-6), -pre * (t < 160e-6), hi(2), hi(4)))
    y = analyze(a, 20)
    assert y["continuous_fault_to_end"] and y["link_fall_us"] == 4 and y["clear_fall_us"] == 2
    assert (
        abs(y["left"]["settled_below_residual_us"] - 120) < 1.1
        and abs(y["right"]["energy_to_end_uJ"] - 0.32) < 0.003
    )
    a[:, 4] = -pre
    a[-50:, 6] = 3.3
    y = analyze(a)
    assert y["link_reasserted"] and y["right"]["settled_below_residual_us"] is None
    for bad in [a[100:], a[:80], np.delete(a, 40, axis=0), a * np.nan]:
        try:
            analyze(bad)
        except ValueError:
            continue
        raise AssertionError("Invalid capture accepted")
    print(
        "Synthetic guard pulse energy, unequal opening, stuck channel, latch bounce and invalid captures passed"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--ohms", type=float, default=18.0)
    parser.add_argument("--level", type=float, default=0.1)
    parser.add_argument("--residual", type=float, default=0.002)
    parser.add_argument("--logic", type=float, default=1.65)
    args = parser.parse_args()
    if args.self_test:
        test()
    elif args.file:
        with args.file.open(encoding="utf-8-sig") as f:
            if next(csv.reader(f)) != FIELDS.split(","):
                raise ValueError(FIELDS)
            print(
                json.dumps(
                    analyze(
                        np.loadtxt(f, delimiter=","),
                        args.ohms,
                        args.level,
                        args.residual,
                        args.logic,
                    ),
                    indent=2,
                )
            )
    else:
        parser.error("Supply capture file or --self-test")
