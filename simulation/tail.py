"""Upper bound on new FIR edge extension alone, without modelling the later missing packet."""

import numpy as np
import csv
import re
from pathlib import Path

table = np.array(
    [
        [float(v.removesuffix("f")) for v in row.strip("{},").split(",")]
        for row in Path("firmware/fir.inc").read_text().splitlines()
    ]
)
assert table.shape == (257, 64)
audio = Path("firmware/audio.c").read_text()
assert re.search(r"\bif\s*\(\s*n\s*>=\s*56\s*&&\s*n\s*<\s*64\s*\)", audio)
# For unobserved audio x[i], contribution error is sum h[i]*(x[depth-1]-x[i]).
# Linear interpolation of phases cannot exceed endpoint maxima by convexity.
with open("simulation/tail.csv", "w", newline="") as out:
    w = csv.writer(out)
    w.writerow(
        [
            "depth",
            "missing",
            "fullscale_absolute_bound",
            "997Hz_peak_fraction",
            "19001Hz_peak_fraction",
        ]
    )
    for n in range(56, 64):
        h = table[:, n:]
        err = np.max(abs(h.sum(axis=1)) + abs(h).sum(axis=1))
        tones = [
            np.max(abs(h @ (1 - np.exp(2j * np.pi * hz * np.arange(1, 65 - n) / 48000))))
            for hz in [997, 19001]
        ]
        assert max(tones) <= err + 1e-12
        w.writerow([n, 64 - n, err, *tones])
        if n in (56, 60, 63):
            print("FIR extension", n, "bound", err, "sines", tones)
