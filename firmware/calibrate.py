"""Fit battery sense from a battery simulator log. No cell. Synthetic self-test never writes a calibration."""

from pathlib import Path
import csv
import sys
import statistics


def fit(rows, nominal=86400):
    groups = {}
    for r in rows:
        mv = int(r["meter_mv"])
        count = int(r["raw_code"])
        if not (3000 <= mv <= 4250 and 1 <= count < 4095):
            raise ValueError("out of bounds")
        groups.setdefault(mv, []).append(count)
    volts = sorted(groups)
    if (
        len(volts) < 3
        or volts[0] > 3300
        or volts[-1] < 4100
        or not any(3550 <= v <= 3900 for v in volts[1:-1])
    ):
        raise ValueError("need low, midpoint and high references")
    if any(len(g) < 8 or max(g) - min(g) > 12 for g in groups.values()):
        raise ValueError("unstable or insufficient samples")
    codes = [statistics.median(groups[v]) for v in volts]
    if sorted(set(codes)) != codes:
        raise ValueError("nonmonotonic")
    # Fixed-point gain, signed offset, both in Q16 mV. Verify all captures including held-out midpoint.
    a = round(65536 * (volts[-1] - volts[0]) / (codes[-1] - codes[0]))
    b = round(volts[0] * 65536 - codes[0] * a)
    if abs(a / nominal - 1) > 0.04 or abs(b) > 65536 * 80:
        raise ValueError("unexpected gain or offset")
    err = max(abs(((raw * a + b + 32768) >> 16) - mv) for mv, seq in groups.items() for raw in seq)
    if err > 15:
        raise ValueError("error exceeds 15 mV screen")
    return a, b, err


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        rows = [
            dict(meter_mv=v, raw_code=round((v - 8) / 1.32) + e)
            for v in (3200, 3700, 4200)
            for e in [-1, 1] * 4
        ]
        a, b, e = fit(rows)
        assert e <= 3
        for bad in [
            rows[:16],
            rows + [dict(meter_mv=3700, raw_code=4095)],
            [
                dict(
                    meter_mv=r["meter_mv"],
                    raw_code=r["raw_code"] + (30 if r["meter_mv"] == 3700 else 0),
                )
                for r in rows
            ],
        ]:
            try:
                fit(bad)
            except ValueError:
                continue
            raise AssertionError("bad input accepted")
        scaled = [
            dict(meter_mv=v, raw_code=round(v * 65536 / 120960) + e)
            for v in (3200, 3700, 4200)
            for e in [-1, 1] * 4
        ]
        assert fit(scaled, 120960)[2] <= 4
        for samples, nominal in [(scaled, 86400), (rows, 120960)]:
            try:
                fit(samples, nominal)
            except ValueError:
                continue
            raise AssertionError("accepted wrong divider")
        print("A10 gain and both wrong-divider refusals passed")
        print("Battery Q16 synthetic calibration and three rejection tests passed")
    else:
        with open(sys.argv[1], encoding="utf-8-sig") as f:
            a, b, e = fit(csv.DictReader(f), 120960 if sys.argv[2:] == ["--a10"] else 86400)
        print(f"-DBAT_GAIN_Q16={a} -DBAT_OFFSET_Q16={b}")
        print(f"max calibration residual {e} mV", file=sys.stderr)
