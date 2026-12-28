"""Check a 4096-word A6 ADC dump or local DAC tone WAV. No RF or device I/O."""

import argparse
import json
from pathlib import Path
import numpy as np
from scipy.io import wavfile


def check(x, fs):
    if x.ndim != 2 or x.shape[1] != 2 or len(x) < 4096 or fs < 44000 or not np.isfinite(x).all():
        raise ValueError("Need at least 4096 finite stereo samples at >=44 kHz")
    x = x[:4096]
    n = len(x)
    window = np.hanning(n)
    y = x - x.mean(axis=0)
    report = []
    for i, hz in enumerate((1000, 2000)):
        a = y[:, i]
        sp = abs(np.fft.rfft(a * window))
        freq = int(sp[1:].argmax() + 1) * fs / n
        level = np.sqrt(np.mean(a**2))
        ref = min(abs(np.fft.rfftfreq(n, 1 / fs) - hz).argmin(), len(sp) - 1)
        other = abs(np.fft.rfftfreq(n, 1 / fs) - (3000 - hz)).argmin()
        sep = 20 * np.log10(max(sp[ref], 1e-15) / max(sp[other], 1e-15))
        peak = float(abs(x[:, i]).max())
        ok = (
            abs(freq - hz) < 15
            and 1e-6 < level
            and peak < 0.98
            and sep > 30
            and abs(x[:, i].mean()) < level * 0.1
        )
        report.append(
            dict(
                hz=round(freq, 2),
                peak_FS=peak,
                rms_FS=float(level),
                tone_bin_ratio_dB=float(sep),
                passed=bool(ok),
            )
        )
    return report


def passed(r):
    return all(a["passed"] for a in r)


def selftest():
    t = np.arange(4096) / 48000
    x = np.sin(2 * np.pi * t[:, None] * [1000, 2000]) * 0.05
    raw = np.rint(x * 32768).astype("<i2").tobytes()
    assert passed(check(np.frombuffer(raw, "<i2").reshape(-1, 2) / 32768, 48000))
    for bad in (x[:, ::-1], x * 0, x * [1, 0], x[:, [0, 0]], x * 20, x + 0.02):
        assert not passed(check(bad, 48000))
    try:
        check(x[1:], 48000)
    except ValueError:
        pass
    else:
        raise AssertionError("short dump accepted")
    print("PASS ADC packing and local tone screen, 7 negative tests")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?", type=Path)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        selftest()
    else:
        p = args.path
        if not p:
            ap.error("specify .bin or .wav")
        if p.suffix.lower() == ".bin":
            if p.stat().st_size != 16384:
                ap.error("dump exactly 4096 stereo words")
            x = np.fromfile(p, "<i2").reshape(-1, 2) / 32768
            fs = 48000
        elif p.suffix.lower() == ".wav":
            fs, x = wavfile.read(p)
            if x.dtype.kind == "i":
                x = x.astype(float) / float(-int(np.iinfo(x.dtype).min))
            elif x.dtype.kind != "f":
                ap.error("signed PCM or float required")
        else:
            ap.error("unknown capture format")
        result = check(x, fs)
        print(json.dumps(result, indent=2))
        if not passed(result):
            raise SystemExit(1)
