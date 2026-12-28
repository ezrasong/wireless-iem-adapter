"""Fractional delay FIR, designed for 48 kHz -> 32 MHz/21/32. Requires NumPy."""

import numpy as np
from pathlib import Path

n = 64
phases = 256
k = np.arange(n)
h = np.array([np.sinc((k - 31 - p / phases) * 0.91) * np.kaiser(n, 7.6) for p in range(phases + 1)])
h /= h.sum(axis=1)[:, None]
f = np.fft.rfftfreq(4096, 1 / 48000)
mag = 20 * np.log10(abs(np.fft.rfft(h, 4096, axis=1)) + 1e-15)
print(
    "FIR only passband min/max dB",
    mag[:, f <= 20000].min(),
    mag[:, f <= 20000].max(),
    "stopband peak >=23810 Hz",
    mag[:, f >= 23810].max(),
)
assert np.max(abs(mag[:, f <= 20000])) < 0.01
Path(__file__).with_name("fir.inc").write_text(
    ",\n".join("{" + ",".join("%.10ef" % x for x in row) + "}" for row in h) + "\n"
)
