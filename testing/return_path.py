"""A9 shared return diagnostic. Three calibrated synchronous differential voltage channels."""

import argparse
import json
import csv
from pathlib import Path
import numpy as np

FIELDS = "time_s,left_load_V,right_load_V,sleeve_minus_ref_V".split(",")


def assess(data, side, freq, rl, rr, unc_uv):
    if (
        side not in ("L", "R")
        or not np.isfinite([freq, rl, rr, unc_uv]).all()
        or not (20 <= freq <= 20000 and min(rl, rr) >= 16 and max(rl, rr) <= 33 and unc_uv > 0)
    ):
        raise ValueError("invalid settings")
    if data.ndim != 2 or data.shape[1] != 4 or len(data) < 512 or not np.isfinite(data).all():
        raise ValueError("format")
    t = data[:, 0] - data[0, 0]
    dt = np.diff(t)
    if dt.min() <= 0 or dt.max() > dt.min() * 1.01 or t[-1] * freq < 20 or dt.max() * freq > 0.45:
        raise ValueError("timebase")
    angle = t * freq * 2 * np.pi
    mat = np.column_stack((np.cos(angle), np.sin(angle), np.ones(len(t))))
    coeff = np.linalg.lstsq(mat, data[:, 1:], rcond=None)[0]
    residual = np.std(data[:, 1:] - mat @ coeff, axis=0)
    left, right, return_v = (coeff[0] - 1j * coeff[1]) / np.sqrt(2)
    active, victim = (left, right) if side == "L" else (right, left)
    current = left / rl + right / rr
    u = unc_uv * 1e-6
    if (
        abs(active) < max(0.001, 100 * u)
        or abs(victim) >= 0.1 * abs(active)
        or abs(current) < 0.00005
    ):
        raise ValueError("bad excitation, wiring or channel identity")
    z = return_v / current
    bound = 20 * np.log10((abs(active) - u) / (abs(victim) + u))
    return dict(
        driven=side,
        frequency_Hz=freq,
        drive_mVrms=float(1e3 * abs(active)),
        victim_uVrms=float(1e6 * abs(victim)),
        return_uVrms=float(1e6 * abs(return_v)),
        victim_plus_return_uVrms=float(1e6 * abs(victim + return_v)),
        shared_real_mOhm=float(1e3 * z.real),
        shared_imag_mOhm=float(1e3 * z.imag),
        fit_residual_uVrms=(1e6 * residual).tolist(),
        separation_lower_dB=float(bound),
        observed_margin_over_80dB=float(bound - 80),
    )


def test():
    model = json.loads(Path("simulation/output-a10.json").read_text())
    l, r = [model[k]["total_ohms_typ_excluding_return_contacts_solder"] for k in ("LEFT", "RIGHT")]
    rows = []
    for name in ["L", "R"]:
        for load in (17, 18, 19, 32):
            for shared in [0.0005, 0.001, 0.0018, 0.002, 0.005, 0.010, 0.025, 0.05]:
                z = np.diag([l + load, r + load]) + shared
                src = [0.04, 0] if name == "L" else [0, 0.04]
                il, ir = np.linalg.solve(z, src)
                v = np.array([il * load, ir * load, (il + ir) * shared])
                t = np.arange(4096) / 96000
                a = np.column_stack(
                    (t, np.sqrt(2) * np.cos(t[:, None] * 2 * np.pi * 997 + 0.5) * v)
                )
                out = assess(a, name, 997, load, load, 0.25)
                assert abs(out["shared_real_mOhm"] - 1000 * shared) < 1e-8
                assert abs(out["shared_imag_mOhm"]) < 1e-8
                zz = r if name == "L" else l
                sep = 20 * np.log10((load + zz + shared) / shared)
                assert abs(20 * np.log10(abs(il / ir if name == "L" else ir / il)) - sep) < 1e-8
                assert out["separation_lower_dB"] < sep
                rows.append(
                    [name, load, 1000 * shared, round(sep, 3), round((load + zz) / 9999 * 1000, 4)]
                )
    for bad in (
        np.zeros_like(a),
        np.delete(a, 30, axis=0),
        a * np.nan,
        a[:, [0, 2, 1, 3]],
        a[:400],
    ):
        try:
            assess(bad, "R", 997, 18, 18, 0.25)
        except ValueError:
            continue
        raise AssertionError("accepted malformed input")
    with open("simulation/shared-return.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["driven", "load_ohm", "shared_mOhm", "ideal_otherwise_dB", "80dB_shared_limit_mOhm"]
        )
        w.writerows(rows)
    print("A9 shared return | 64 synthetic networks and five invalid captures passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path, nargs="?")
    p.add_argument("--drive", choices=["L", "R"])
    for key in ["hz", "left", "right", "unc-uv"]:
        p.add_argument("--" + key, type=float)
    a = p.parse_args()
    if not a.capture:
        test()
    else:
        if None in (a.hz, a.left, a.right, a.unc_uv, a.drive):
            p.error("specify drive, frequency, actual loads and amplitude uncertainty")
        with a.capture.open(encoding="utf-8-sig") as f:
            if next(csv.reader(f), None) != FIELDS:
                p.error("unexpected columns")
            print(
                json.dumps(
                    assess(np.loadtxt(f, delimiter=","), a.drive, a.hz, a.left, a.right, a.unc_uv),
                    indent=2,
                )
            )
