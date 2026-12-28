"""A8 offline shot set. Point at a dedicated directory of decimalRun-tx.bin and decimalRun-rx.bin files."""

import argparse
import json
import re
from pathlib import Path
from probe import compare, HEADER, STAMPS, MAGIC, planned


def series(files, n, pair):
    tags = set()
    for name in files:
        m = re.fullmatch(r"([1-9][0-9]{0,9})-(tx|rx)\.bin", name)
        if not m:
            raise ValueError("unexpected filename " + name)
        tags.add(int(m[1]))
    if len(tags) < 10:
        raise ValueError("need ten or more independent shots per profile")
    shots = []
    for tag in sorted(tags):
        try:
            tx, rx = (files[f"{tag}-{side}.bin"] for side in ("tx", "rx"))
        except KeyError as e:
            raise ValueError("missing peer " + str(tag)) from e
        shots.append(compare(tx, rx, n, pair, tag))
    return dict(
        all_clean=all(s["clean_window"] for s in shots),
        frames=n,
        pair=pair,
        shots=len(shots),
        failed_runs=[s["tx"]["run"] for s in shots if not s["clean_window"]],
        rx_completions=sum(s["rx"]["completed"] for s in shots),
        records=shots,
    )


def test():
    n = 10
    k = planned(n)

    def generate(tag, tx, ppm=0):
        start = 16000 if tx else 32000000
        lag = 2816 if tx else 32
        stamps = [
            start + lag + i * n * 1000 // 3 + round(i * n * 1000 / 3 * ppm / 1e6) + 1
            for i in range(k)
        ]
        return HEADER.pack(
            MAGIC,
            int(tx),
            n,
            51,
            tag,
            3,
            k,
            k,
            0,
            0,
            0,
            0,
            0,
            (4 if tx else 12) * 16000000,
            0,
            lag,
            lag,
            255,
            0,
        ) + STAMPS.pack(*(stamps + [0] * (24000 - k)))

    files = {
        f"{i}-{side}.bin": generate(i, side == "tx", 0 if side == "tx" else 40)
        for i in range(1, 11)
        for side in ("tx", "rx")
    }
    assert series(files, n, 51)["all_clean"]
    for bad in [
        dict(list(files.items())[:-2]),
        dict(list(files.items())[:-1]),
        dict(files, **{"1-tx.bin": files["2-tx.bin"]}),
        dict(files, **{"01-rx.bin": files["1-rx.bin"]}),
    ]:
        try:
            series(bad, n, 51)
        except ValueError:
            continue
        raise AssertionError("accepted incomplete or duplicate set")
    files["10-rx.bin"] = generate(10, False, -50)
    s = series(files, n, 51)
    assert s["failed_runs"] == [10] and s["records"][-1]["rx"]["reasons"] == ["relative clock span"]
    print(
        "A8 synthetic ten-shot set at +40 ppm passed. Missing, reused, misnamed and -50 ppm controls rejected."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", nargs="?", type=Path)
    p.add_argument("--frames", type=int, choices=(8, 10, 12), default=10)
    p.add_argument("--pair", type=int)
    a = p.parse_args()
    if not a.folder:
        test()
    else:
        pair = a.pair if a.pair is not None else int(Path("firmware/build/pair-id.txt").read_text())
        try:
            files = {
                f.name: f.read_bytes() for f in a.folder.iterdir() if f.suffix.lower() == ".bin"
            }
            report = series(files, a.frames, pair)
        except (ValueError, OSError) as e:
            p.error(str(e))
        print(json.dumps(report, indent=2))
        raise SystemExit(0 if report["all_clean"] else 1)
