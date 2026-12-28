"""Offline measurements. No audio-device access or automatic playback. Voltages are RMS unless noted."""

import numpy as np
from scipy import signal, optimize
from scipy.io import wavfile
import json
import argparse
from pathlib import Path


def read(path):
    fs, x = wavfile.read(path)
    if x.ndim != 2 or x.shape[1] != 2 or fs < 44100:
        raise ValueError("use two simultaneous channels, >=44.1 kHz")
    if x.dtype.kind == "i":
        x = x.astype(float) / (2 ** (x.dtype.itemsize * 8 - 1))
    elif x.dtype.kind == "f":
        x = x.astype(float)
    else:
        raise ValueError("signed PCM or floating WAV only")
    if not np.isfinite(x).all() or abs(x).max() >= 0.9999:
        raise ValueError("invalid or clipped capture")
    return fs, x


def rms(x):
    return np.sqrt(np.mean(np.square(x), axis=0))


def db(x):
    return 20 * np.log10(np.maximum(1e-15, x))


def probe(fs=96000):
    t = np.arange(fs) / fs
    s = signal.chirp(t, 40, 1, 20500, method="logarithmic") * signal.windows.tukey(fs, 0.06)
    silence = np.zeros_like(t)
    return 0.0316 * np.column_stack(
        [np.r_[silence, s, silence, silence, silence], np.r_[silence, silence, silence, s, silence]]
    )


def latency(fs, x, baseline=0.0):
    a, b = (x - x.mean(axis=0)).T
    den = np.linalg.norm(a) * np.linalg.norm(b)
    if den < 1e-12:
        raise ValueError("missing channel")
    c = signal.correlate(b, a, "full", method="fft") / den
    i = abs(c).argmax()
    lag = i - len(a) + 1
    if abs(c[i]) < 0.55 or abs(lag) > fs * 0.05:
        raise ValueError("low confidence or >50 ms")
    alt = abs(c).copy()
    alt[max(0, i - int(fs * 0.0003)) : i + int(fs * 0.0003) + 1] = 0
    if alt.max() > 0.92 * abs(c[i]):
        raise ValueError("ambiguous correlation, use the sweep")
    u, v, w = abs(c[i - 1 : i + 2])
    delta = 0.5 * (u - w) / (u - 2 * v + w) if u + w < 2 * v else 0
    return dict(
        ms=float(1000 * (lag + delta) / fs - baseline),
        correlation=float(c[i]),
        resolution_us=1e6 / fs,
    )


def band(x, fs):
    # FFT-bin measurement, use a coherent integer-second record. No weighting.
    a = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(len(x), 1 / fs)
    a[(f < 20) | (f > 20000)] = 0
    return np.fft.irfft(a, n=len(x), axis=0)


def tone(x, fs, hz):
    t = np.arange(len(x)) / fs

    def fit(f):
        m = np.column_stack((np.sin(2 * np.pi * f * t), np.cos(2 * np.pi * f * t), np.ones_like(t)))
        q = np.linalg.lstsq(m, x, rcond=None)[0]
        return m @ q, q

    idx = int(np.argmax(rms(x - x.mean(axis=0))))

    def score(e):
        z, _ = fit(hz + e)
        return np.mean((z[:, idx] - x[:, idx]) ** 2)

    span = min(1.0, fs / len(x) * 0.48)
    e = optimize.minimize_scalar(
        score, bounds=(-span, span), method="bounded", options={"xatol": 1e-10}
    ).x
    z, q = fit(hz + e)
    fund = np.hypot(*q[:2]) / np.sqrt(2)
    if fund[idx] < 1e-10:
        raise ValueError("no tone")
    residual = rms(band(x - z, fs))
    return dict(
        hz=hz + e,
        volts=fund.tolist(),
        dominant="LR"[idx],
        ratio_L_R_dB=float(db(fund[0]) - db(fund[1])),
        thdn_pct=(100 * residual / np.maximum(fund, 1e-15)).tolist(),
        residual_uV=(residual * 1e6).tolist(),
    )


def response(fs, x):
    # Simultaneous one-channel input/output capture. Smooth by 1/12 octave energy bands.
    a, b = np.fft.rfft(x, axis=0).T
    f = np.fft.rfftfreq(len(x), 1 / fs)

    def ratio(hz):
        use = (f >= hz * 2 ** (-1 / 24)) & (f <= hz * 2 ** (1 / 24))
        if not use.any() or np.max(abs(a[use])) < max(abs(a)) * 0.001:
            raise ValueError("insufficient reference energy near " + str(hz))
        return float(db(np.linalg.norm(b[use]) / np.linalg.norm(a[use])))

    ref = ratio(1000)
    return {str(round(h, 2)): ratio(h) - ref for h in np.geomspace(20, 20000, 121)}


def events(fs, x):
    # One continuous tone. Use 1 ms sliding windows, stride approximately 125 us.
    n = round(fs * 0.001)
    stride = max(1, n // 8)
    s = np.cumsum(np.vstack(([0.0, 0.0], x * x)), axis=0)
    env = np.sqrt(np.maximum(0, (s[n:] - s[:-n])[::stride] / n))
    med = np.median(env, axis=0)
    if min(med) < 1e-10:
        raise ValueError("supply a continuous stereo tone")
    low = np.any(env < med * 0.60, axis=1)
    edges = np.diff(np.r_[0, low.astype(int), 0])
    return [
        [round(i * stride / fs, 6), round(j * stride / fs, 6)]
        for i, j in zip(*[np.where(edges == k)[0] for k in (1, -1)])
    ]


def battery(path):
    t, v, i = np.loadtxt(path, delimiter=",", skiprows=1, unpack=True)
    if len(t) < 2 or np.any(np.diff(t) <= 0) or not np.isfinite([t, v, i]).all():
        raise ValueError("invalid battery log")
    return dict(
        hours=(t[-1] - t[0]) / 3600,
        Wh=np.trapezoid(v * i, t) / 3.6e6,
        mAh=np.trapezoid(i, t) / 3600,
        min_V=v.min(),
    )


def summary(fs, x):
    return dict(
        dc_mV=(1000 * x.mean(axis=0)).tolist(),
        peak_mV=(1000 * abs(x).max(axis=0)).tolist(),
        noise_20_20k_uV=(1e6 * rms(band(x, fs))).tolist(),
        peak_time_s=(abs(x).argmax(axis=0) / fs).tolist(),
    )


def impedance(vopen, vload, ohm):
    if min(vload, vopen, ohm) <= 0:
        raise ValueError("positive magnitudes only")
    return ohm * (vopen / vload - 1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "mode", choices="generate delay tone response events summary battery zout".split()
    )
    p.add_argument("file", nargs="?")
    p.add_argument("--scale", nargs=2, type=float, metavar=("VpkL", "VpkR"))
    p.add_argument("--hz", type=float, default=997)
    p.add_argument("--baseline", type=float, default=0)
    p.add_argument("--load", nargs=3, type=float, metavar=("open", "loaded", "ohms"))
    a = p.parse_args()
    if a.mode == "generate":
        fs = 96000
        t = np.arange(fs) / fs
        y = 0.0316 * np.sin(2 * np.pi * 997 * t)
        dst = Path(a.file or "testing/stimuli")
        dst.mkdir(exist_ok=True, parents=True)
        sweep = (
            0.0316
            * signal.chirp(t, 10, 1, 22000, method="logarithmic")
            * signal.windows.tukey(fs, 0.02)
        )
        for name, x in [
            ("delay", probe(fs)),
            ("left", np.outer(y, [1, 0])),
            ("right", np.outer(y, [0, 1])),
            ("both", np.outer(y, [1, 1])),
            ("sweep", np.outer(sweep, [1, 1])),
        ]:
            wavfile.write(dst / (name + ".wav"), fs, x.astype("float32"))
        return
    if a.mode == "battery":
        result = battery(a.file)
    elif a.mode == "zout":
        result = impedance(*a.load)
    else:
        fs, x = read(a.file)
        if a.mode in ["tone", "summary"] and not a.scale:
            p.error("supply calibrated peak volts per digital unity for each channel")
        x *= a.scale or [1, 1]
        result = {
            "delay": lambda: latency(fs, x, a.baseline),
            "tone": lambda: tone(x, fs, a.hz),
            "response": lambda: response(fs, x),
            "events": lambda: events(fs, x),
            "summary": lambda: summary(fs, x),
        }[a.mode]()
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
