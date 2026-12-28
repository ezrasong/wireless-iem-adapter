"""Fit steady-state host output, allowing constant frequency error. Exclude first six seconds."""

import numpy as np
from scipy.optimize import minimize_scalar
import csv
import sys

with open(
    "simulation/fidelity10.csv" if sys.argv[1:] == ["mid"] else "simulation/fidelity.csv",
    "w",
    newline="",
) as out:
    w = csv.writer(out)
    w.writerow(
        "timestamp_jitter_us,ppm,input_hz,fit_error_hz,gain_dB,residual_20_20k_pct,peak_LSB".split(
            ","
        )
    )
    for jitter in [0, 1, 2, 3]:
        for ppm in [-100, 0, 100]:
            fs = 32000000 / 672 * (1 + ppm * 1e-6)
            raw = (
                np.fromfile(f".tools/tone{ppm}-{jitter}.raw", dtype="<i2")
                .reshape(-1, 2)
                .astype(float)
            )
            t = np.arange(round(fs * 4)) / fs
            for col, hz in enumerate([997, 19001]):
                x = raw[-len(t) :, col]

                def fit(df):
                    p = 2 * np.pi * (hz + df) * t
                    a = np.column_stack((np.cos(p), np.sin(p), np.ones_like(p)))
                    q = np.linalg.lstsq(a, x, rcond=None)[0]
                    return np.linalg.norm(q[:2]), x - a @ q

                df = minimize_scalar(
                    lambda d: np.mean(fit(d)[1] ** 2),
                    bounds=(-0.1, 0.1),
                    method="bounded",
                    options={"xatol": 1e-10},
                ).x
                gain, residual = fit(df)
                f = np.fft.rfftfreq(len(t), 1 / fs)
                r = np.fft.rfft(residual)[(f >= 20) & (f <= 20000)]
                row = [
                    ppm,
                    hz,
                    df,
                    20 * np.log10(gain / 29000),
                    200 * np.linalg.norm(r) / len(t) / gain,
                    max(abs(x)),
                ]
                us = "floor16MHz" if jitter == 3 else (0.0625 if jitter == 1 else jitter)
                print(us, *row)
                w.writerow([us] + row)
                if jitter in (0, 1, 3):
                    assert row[4] < 0.003
                assert abs(row[3]) < 0.01 and row[5] < 30000
