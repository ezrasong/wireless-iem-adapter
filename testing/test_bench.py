import unittest
import tempfile
from bench import *


class Bench(unittest.TestCase):
    def setUp(self):
        self.fs = 48000
        self.t = np.arange(self.fs) / self.fs
        self.y = 0.1 * np.sin(2 * np.pi * 997 * self.t)

    def test_sequence(self):
        from characterize import packets

        m = packets(dict(seq=i, crc_ok=i != 65535) for i in [65533, 65534, 65535, 0, 0, 65534, 3])
        self.assertEqual(
            (
                m["valid"],
                m["crc_errors"],
                m["unobserved"],
                m["duplicate"],
                m["late"],
                m["longest_gap"],
            ),
            (4, 1, 3, 1, 1, 2),
        )

    def test_complex_z(self):
        import characterize

        x = np.random.default_rng(8).normal(size=2 * self.fs)
        f = np.fft.rfftfreq(len(x), 1 / self.fs)
        z = 18 + 2j * np.pi * f * 100e-6
        y = np.fft.irfft(np.fft.rfft(x) * z / (z + 33))
        m = np.array(
            list(characterize.impedance(self.fs, np.c_[x, 0.92 * y], np.c_[x, 0.92 * x], 33))
        )
        self.assertLess(max(abs(m[:, 1] - 18)), 0.002)
        self.assertLess(max(abs(m[:, 2] - 2 * np.pi * m[:, 0] * 100e-6)), 0.01)

    def test_latency(self):
        a = probe(self.fs)[:, 0]
        b = np.r_[np.zeros(72), -a[:-72]]
        m = latency(self.fs, np.column_stack((a, b)), 0.25)
        self.assertAlmostEqual(m["ms"], 1.25, 5)
        self.assertLess(m["correlation"], -0.99)
        with self.assertRaises(ValueError):
            latency(self.fs, np.outer(self.y, [1, 1]))
        with self.assertRaises(ValueError):
            latency(self.fs, np.outer(self.y, [0, 1]))

    def test_tone(self):
        a = self.y + 1e-5 * np.sin(2 * np.pi * 1994 * self.t)
        m = tone(np.column_stack((a, self.y * 1e-5)), self.fs, 997)
        self.assertAlmostEqual(m["thdn_pct"][0], 0.01, 5)
        self.assertAlmostEqual(m["ratio_L_R_dB"], 100, 4)
        self.assertEqual(m["dominant"], "L")
        self.assertAlmostEqual(
            tone(np.outer(self.y, [1, 1.01]), self.fs, 997)["ratio_L_R_dB"], -0.08643, 4
        )

    def test_events(self):
        a = np.outer(self.y, [1, 1])
        a[12000:12240, 0] = 0
        gaps = events(self.fs, a)
        self.assertEqual(len(gaps), 1)
        self.assertAlmostEqual(gaps[0][0], 0.25, places=3)

    def test_noise(self):
        a = np.outer(self.y, [1e-5, 1e-5]) + 0.001
        m = summary(self.fs, a)
        self.assertAlmostEqual(m["dc_mV"][0], 1.0, 6)
        self.assertAlmostEqual(m["noise_20_20k_uV"][0], 2**-0.5, 5)
        a[123, 0] = 0.02
        self.assertEqual(summary(self.fs, a)["peak_mV"][0], 20)

    def test_response(self):
        a = np.random.default_rng(41).normal(size=self.fs)
        self.assertLess(
            max(abs(v) for v in response(self.fs, np.outer(a, [1, 0.8])).values()), 1e-6
        )

    def test_load(self):
        self.assertAlmostEqual(impedance(0.1, 0.1 * 18 / 18.35, 18), 0.35)

    def test_power(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "run.csv"
            f.write_text("s,V,mA\n0,4,50\n36000,3.4,50\n")
            self.assertAlmostEqual(battery(f)["Wh"], 1.85)


if __name__ == "__main__":
    unittest.main(verbosity=2)
