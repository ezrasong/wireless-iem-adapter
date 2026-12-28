"""A8 offline report decoder. No SWD, device or RF operations."""

from pathlib import Path
from hashlib import sha256
import argparse
import struct
import json

HEADER = struct.Struct("<19I")
STAMPS = struct.Struct("<24000I")
SIZE = HEADER.size + STAMPS.size
MAGIC = 0x384D4549


def planned(n):
    return (3999 * 48 - 1) // n


def analyze(raw, tx, n, pair, run=None):
    if len(raw) != SIZE:
        raise ValueError(f"expected {SIZE} bytes from an A8 probe")
    (
        magic,
        role,
        frames,
        identity,
        tag,
        state,
        armed,
        total,
        skips,
        crc,
        bad,
        holes,
        relocks,
        end,
        start,
        shortest,
        longest,
        channels,
        late,
    ) = HEADER.unpack_from(raw)
    if (
        (magic, role, frames, identity) != (MAGIC, int(tx), n, pair)
        or not pair
        or not tag
        or run not in (None, tag)
    ):
        raise ValueError("wrong format, side, profile, pair or run")
    if state != 3 or total > armed or late > skips:
        raise ValueError("incomplete or corrupt shot")
    k = planned(n)
    stamps = STAMPS.unpack_from(raw, HEADER.size)
    rows = [(i, t - 1) for i, t in enumerate(stamps) if t]
    duration = (end - start) & 0xFFFFFFFF
    if len(rows) != total or any(t >= duration or i >= k for i, t in rows):
        raise ValueError("slot count, number or time outside shot")
    if any(b[1] <= a[1] for a, b in zip(rows, rows[1:])):
        raise ValueError("nonmonotonic capture")
    first = rows[0][0] if total else None
    last = rows[-1][0] if total else None
    lost = (last - first + 1 - total) if total else None
    tail = k - last - 1 if total else k
    expected_mask = 0
    for i, t in rows:
        expected_mask |= 1 << (((i >> 4) ^ pair) & 7)
    if expected_mask != channels or (not tx and total and lost != holes):
        raise ValueError("channel or missing count inconsistent")
    residual = [
        abs((b - a) - (j - i) * n * 1000 / 3) / 16 for (i, a), (j, b) in zip(rows, rows[1:])
    ]
    worst = max(residual, default=None)
    ms = duration / 16000
    reasons = []

    def require(cond, msg):
        if not cond:
            reasons.append(msg)

    require(first != None and first <= (0 if tx else 256), "acquisition")
    require(not (crc or bad or holes or relocks or late or lost), "in-stream fault")
    require(tail == 0, "lost tail")
    require(channels == 255, "incomplete hop coverage")
    require(worst is not None and worst <= 4, "interval jitter")
    require(0 <= shortest <= longest < n * 1000 / 3, "service overrun")
    if tx:
        actual = [t - (16000 + i * n * 1000 // 3) for i, t in rows]
        require(armed == total == k and not skips, "TX count")
        require(3999 <= ms <= 4002, "TX duration")
        require(
            shortest >= (18 + 2 * (8 + 4 * n + 10)) * 16
            and actual
            and (min(actual), max(actual)) == (shortest, longest),
            "TX deadline or timestamp",
        )
    else:
        require(11999 <= ms <= 12002, "RX duration")
    ppm = None
    if not tx and total >= 2:
        # RX hardware END span against rational TX cadence. Neither clock is calibrated here.
        expected = last * n * 1000 // 3 - first * n * 1000 // 3
        ppm = 1e6 * ((rows[-1][1] - rows[0][1]) / expected - 1)
        require(abs(ppm) <= 42, "relative clock span")
    return dict(
        side="TX" if tx else "RX",
        frames=n,
        pair=pair,
        run=tag,
        clean_window=not reasons,
        relative_span_ppm=ppm,
        reasons=reasons,
        duration_ms=ms,
        armed=armed,
        completed=total,
        planned_tx=k,
        timeouts_or_skips=skips,
        interior_timeouts=late,
        crc=crc,
        bad=bad,
        missing_inside=lost,
        missing_tail=tail,
        reacquisitions=relocks,
        max_interval_error_us=worst,
        max_elapsed_us=longest / 16,
        first_sequence=first,
        last_sequence=last,
        sha256=sha256(raw).hexdigest(),
    )


def compare(tx, rx, n, pair, run=None):
    a = analyze(tx, True, n, pair, run)
    b = analyze(rx, False, n, pair, a["run"])
    return dict(clean_window=a["clean_window"] and b["clean_window"], tx=a, rx=b)


def mock_bridge():
    for n in (8, 10, 12):

        def read(side):
            return Path(f".tools/probe-{n}-{side}.bin").read_bytes()

        def joined(s):
            return compare(read("tx"), read(s), n, 0xDEDA883B, 103)

        clean = joined("full")
        assert clean["clean_window"], clean
        assert joined("tail")["rx"]["reasons"] == ["lost tail"]
        short = joined("rx")
        assert not short["clean_window"] and short["rx"]["completed"] == 5999
    print("PASS A8 C bridge, 3 full pairs, 3 tail losses and 3 truncated shots")


def test():
    count = 0
    for n in (8, 10, 12):
        k = planned(n)
        start = 0xFFFDA000

        def sample(tx, first=0, tail=0):
            lag = 16 * (96 + 8 * n) if tx else 32
            stamps = [0] * 24000
            total = k - tail - first
            for i in range(first, k - tail):
                stamps[i] = (16000 if tx else 32000000) + lag + i * n * 1000 // 3 + 1
            return bytearray(
                HEADER.pack(
                    MAGIC,
                    int(tx),
                    n,
                    501,
                    20,
                    3,
                    total,
                    total,
                    0,
                    0,
                    0,
                    0,
                    0,
                    (start + 16000000 * (4 if tx else 12)) & 0xFFFFFFFF,
                    start,
                    lag,
                    lag,
                    255,
                    0,
                )
                + STAMPS.pack(*stamps)
            )

        a, b = sample(True), sample(False, 256)
        assert compare(a, b, n, 501, 20)["clean_window"]
        assert not compare(a, sample(False, 257), n, 501)["clean_window"]
        assert not compare(a, sample(False, 0, 1), n, 501)["clean_window"]
        for tx, raw in ((True, a), (False, b)):
            for index in (
                0,
                1,
                2,
                3,
                4,
                5,
                7,
                9,
                10,
                11,
                12,
                13,
                16,
                17,
                18,
                19 + 9000,
                19 + k,
                -1,
            ):
                bad = bytearray(raw)
                if index < 0:
                    bad.pop()
                elif index == 19 + 9000:
                    bad[4 * index] ^= 128
                else:
                    bad[4 * index] ^= 8 if index == 3 else 1
                if index == 13:
                    bad[4 * index + 3] ^= 1
                if index == 16:
                    bad[4 * index + 1] ^= 64
                try:
                    r = compare(bad, b, n, 501, 20) if tx else compare(a, bad, n, 501, 20)
                except ValueError:
                    pass
                else:
                    assert not r["clean_window"], (n, tx, index)
                count += 1
    print("PASS A8 parser, 3 full pairs, 6 boundary failures and", count, "corruption controls")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("side", choices=["tx", "rx", "pair", "test", "mock"])
    p.add_argument("file", type=Path, nargs="?")
    p.add_argument("rxfile", type=Path, nargs="?")
    p.add_argument("--frames", type=int, choices=(8, 10, 12), default=10)
    p.add_argument("--pair", type=int)
    p.add_argument("--run", type=int)
    a = p.parse_args()
    if a.side == "test":
        test()
    elif a.side == "mock":
        mock_bridge()
    else:
        if not a.file or (a.side == "pair") != bool(a.rxfile):
            p.error("supply one file or a TX RX pair")
        pair = a.pair if a.pair != None else int(Path("firmware/build/pair-id.txt").read_text())
        try:
            data = a.file.read_bytes()
            result = (
                compare(data, a.rxfile.read_bytes(), a.frames, pair, a.run)
                if a.side == "pair"
                else analyze(data, a.side == "tx", a.frames, pair, a.run)
            )
        except (ValueError, OSError) as e:
            p.error(str(e))
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["clean_window"] else 1)
