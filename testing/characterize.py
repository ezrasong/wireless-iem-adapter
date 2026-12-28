"""CSV sequence capture and synchronous two-input impedance fixture analysis."""

import numpy as np
from bench import read, db
import csv
import json
import argparse


def packets(rows):
    stats = dict(valid=0, crc_errors=0, duplicate=0, late=0, unobserved=0, longest_gap=0)
    last = None
    for r in rows:
        crc = int(r["crc_ok"])
        if crc not in (0, 1):
            raise ValueError("CRC must be 0/1")
        if not crc:
            stats["crc_errors"] += 1
            continue
        n = int(r["seq"])
        if not 0 <= n <= 65535:
            raise ValueError("invalid sequence")
        if last is not None:
            diff = (n - last) & 65535
            if diff == 0:
                stats["duplicate"] += 1
                continue
            if diff >= 32768:
                stats["late"] += 1
                continue
            stats["unobserved"] += diff - 1
            stats["longest_gap"] = max(stats["longest_gap"], diff - 1)
        stats["valid"] += 1
        last = n
    if stats["valid"] < 2:
        raise ValueError("no valid sequence interval")
    stats["gap_fraction"] = stats["unobserved"] / (stats["valid"] + stats["unobserved"])
    return stats


def impedance(fs, fixture, cal, series):
    # Fixture = upstream and downstream voltages of known series R. Cal = both upstream.
    if series <= 0 or fs < 48000 or fixture.shape != cal.shape:
        raise ValueError("invalid fixture")
    hz = np.fft.rfftfreq(len(cal), 1 / fs)

    def transfer(x):
        a, b = np.fft.rfft(x, axis=0).T
        chosen = (hz >= 19) & (hz <= 20700)
        if not chosen.any() or min(abs(a[chosen])) < max(abs(a)) * 0.0001 or max(abs(a)) < 1e-9:
            raise ValueError("use a broadband sweep with adequate energy")
        return b[chosen] / a[chosen]

    h = transfer(fixture)
    c = transfer(cal)
    if min(abs(c)) < 0.01:
        raise ValueError("check channel calibration")
    h = h / c
    hz = hz[(hz >= 19) & (hz <= 20700)]
    for f in np.geomspace(20, 20000, 121):
        mask = abs(np.log2(hz / f)) < 1 / 24
        if not mask.any():
            raise ValueError("longer record needed")
        g = np.mean(h[mask])
        if abs(1 - g) < 0.001:
            raise ValueError("open load or series resistor too low")
        z = series * g / (1 - g)
        yield [f, z.real, z.imag, abs(z), np.angle(z, deg=True), db(abs(z / (z + 0.22)))]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="mode", required=True)
    sub = s.add_parser("packets")
    sub.add_argument("log")
    sub = s.add_parser("impedance")
    sub.add_argument("fixture")
    sub.add_argument("calibration")
    sub.add_argument("ohms", type=float)
    sub.add_argument("out")
    a = p.parse_args()
    if a.mode == "packets":
        with open(a.log, encoding="utf-8-sig") as file:
            print(json.dumps(packets(csv.DictReader(file)), indent=2))
    else:
        fs, x = read(a.fixture)
        fc, c = read(a.calibration)
        if fs != fc:
            raise ValueError("record rates must match")
        result = list(impedance(fs, x, c, a.ohms))
        with open(a.out, "w", newline="") as file:
            w = csv.writer(file)
            w.writerow(
                ["Hz", "real_ohm", "imag_ohm", "magnitude_ohm", "phase_deg", "gain_0.22ohm_dB"]
            )
            w.writerows(result)
