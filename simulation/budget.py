"""Linear frequency-domain model and link arithmetic. No silicon, acoustic or RF measurements."""

import numpy as np
import json
from pathlib import Path

out = Path(__file__).parent


def db(a):
    return 20 * np.log10(abs(a))


def par(*z):
    return 1 / sum(1 / x for x in z)


def hp(s, t):
    return s * t / (1 + s * t)


def ac(f, top=6810, sh=1200, c=4.7e-6, cf=680e-12, rs=470, rin=10000, low=330, co=2.2e-9):
    s = 2j * np.pi * f
    z = par(60000, 1 / (s * cf))
    zc = 1 / (s * c)
    a = par(sh, z + zc)
    tx = a / (a + top) * z / (z + zc) * hp(s, 1 / (2 * np.pi * 0.912))
    b = par(rin + low, 1 / (s * co))
    rx = b / (rs + b) * low / (rin + low)
    return tx, rx


f = np.geomspace(10, 40000, 1001)
tx, rx = ac(f)
a1 = hp(2j * np.pi * f, 0.022)
np.savetxt(
    out / "transfer.csv",
    np.c_[f, db(a1), db(tx), db(rx), db(tx * rx / np.prod(ac(1000)))],
    delimiter=",",
    header="Hz,A1_dB,TX_pad_dB,RX_pad_dB,A4_relative_dB",
    comments="",
)
t, r = np.abs(ac(1000))
fs = 2.1 * r * 18 / 18.32
noise = [
    fs * 10 ** (-99 / 20),
    fs * 10 ** (-98.09 / 20),
    fs * 10 ** (-112 / 20),
    2.8e-9 * np.sqrt(19980),
    np.sqrt(4 * 1.380649e-23 * 300 * par(330, 10470) * 19980),
    0.8e-12 * 320 * np.sqrt(19980),
]
# independent continuous uniform stress factors, no yield interpretation
rng = np.random.default_rng(54)


def rand(a, b):
    return rng.uniform(a, b, (2, 10000))


def resistor(x):
    return x * rand(0.999, 1.001)


p = [
    resistor(6810),
    resistor(1200),
    rand(2.2e-6, 5.64e-6),
    rand(646e-12, 714e-12),
    resistor(470),
    resistor(10000),
    resistor(330),
    rand(2.09e-9, 2.31e-9),
]
mid = np.prod(ac(1000, *p), axis=0)
results = dict(
    A1_20Hz_dB=db(hp(2j * np.pi * 20, 0.022)),
    TX_gain=t,
    ADC_fullscale_Vrms_input=3 / np.sqrt(8) / t,
    RX_gain=r,
    loaded_mV=fs * 1000,
    peak_current_mA=fs * np.sqrt(2) * 1000 / 18,
    SPL_if_dB_mW=101 + 10 * np.log10(fs**2 * 1000 / 18),
    SPL_if_dB_V=101 + db(fs),
    noise_terms_uV=(1e6 * np.array(noise)).tolist(),
    mixed_noise_proxy_uV=1e6 * np.linalg.norm(noise),
    noise_proxy_dB=db(fs / np.linalg.norm(noise)),
    converter_thdn_rss_pct=100 * np.sqrt(2) * 10 ** (-93 / 20),
    resistor_mismatch_max_dB=np.max(abs(db(mid[0] / mid[1]))),
    edge_stress_dB={
        str(h): [float(g.min()), float(g.max())]
        for h in [20, 20000]
        for g in [db(np.prod(ac(h, *p), axis=0) / mid)]
    },
    source_variation_dB={
        str(z): db(9 / (9 + z) / (35 / (35 + z))) for z in [0.22, 0.32, 0.38, 0.50, 1]
    },
    # correlated scheduling: depth is pre-read, not additional to full packet age
    wire_us={str(bits): 8 * (10 + 8 + 8 * 2 * bits / 8) / 4 for bits in (16, 24)},
    latency_ms={
        str(n): 17.4 / 48 + 0.100 + (n - 32.5) / 48 + 3.5 / 47.619 + 0.084 + 0.075 + 0.08333
        for n in [74, 82, 90]
    },
    runtime_h={
        str(ma): {str(cap): cap * 0.85 / ma for cap in (500, 600, 650, 700, 900, 1200)}
        for ma in [40, 55.5, 72]
    },
    thermal_W_charger_max_scenario=(5.25 - 3) * 0.100,
)
(out / "predictions.json").write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
