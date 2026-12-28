"""A9 frozen trace, steady-state screening. Times use the card's own nominal clock."""

import argparse
import json
import struct
import math
from pathlib import Path

fmt = struct.Struct("<12I")


def delta(a, b):
    return (a - b) & 0xFFFFFFFF


def analyze(raw, side, frames, pair):
    if side not in ("tx", "rx") or frames not in (8, 10, 12) or not 0 < pair < 2**32:
        raise ValueError("invalid profile")
    if len(raw) != 2048 * fmt.size:
        raise ValueError("expected exactly 98304 bytes")
    rows = list(fmt.iter_unpack(raw))
    tx = side == "tx"
    fmtid = 0x49390000 | (int(tx) << 8) | frames
    if any(r[10:] != (fmtid, pair) for r in rows):
        raise ValueError("wrong format, role, frames or pair")
    expected = frames * 16000 / 48 if tx else 1344
    periods = [delta(r[0], p[0]) for p, r in zip(rows, rows[1:])]
    if not any(periods) or any(r[1] > r[2] for r in rows):
        raise ValueError("blank or inconsistent capture")

    def stats(y):
        a = sorted(y)
        return dict(
            min=a[0] / 16,
            p50=a[len(a) // 2] / 16,
            p99=a[math.ceil(0.99 * len(a)) - 1] / 16,
            max=a[-1] / 16,
        )

    def changes(i):
        return [delta(b[i], a[i]) for a, b in zip(rows, rows[1:])]

    slot = changes(3)
    errors = []

    def require(cond, msg):
        if not cond:
            errors.append(msg)

    require(all(abs(x - expected) <= 2 for x in periods), "boundary jump")
    require(all(0 < r[2] < expected for r in rows), "late or zero service")
    require(all(r[6] == (1 if tx else 4) for r in rows), "inactive")
    require(not any(changes(4)), "misses")
    require(not any(changes(5)), "CRC")
    require(all(x in (0, 1) for x in slot), "slot counter jump")
    d = dict(
        side=side,
        frames=frames,
        pair=pair,
        interval_us=stats(periods),
        lag_us=stats([r[1] for r in rows]),
        service_us=stats([r[2] for r in rows]),
        interval_outside_2ticks=sum(abs(x - expected) > 2 for x in periods),
        late=sum(r[2] >= expected for r in rows),
        accepted_or_armed_delta=sum(slot),
        missed_delta=sum(changes(4)),
        crc_delta=sum(changes(5)),
    )
    if tx:
        require(all(x == 1 for x in slot), "unarmed slot")
        require(all(r[7] == 1 for r in rows) and all(x == 1 for x in changes(8)), "TX incomplete")
        require(all(r[1] <= r[9] <= r[2] and 0 < r[9] < 240 for r in rows), "TX setup")
        d.update(completed=sum(r[7] == 1 for r in rows), setup_bound_us=stats(r[9] for r in rows))
    else:
        # Endpoint phase and nominal-clock uncertainty, not a latency measurement.
        count = (len(rows) - 1) * 1344 * 48 / (frames * 16000)
        require(abs(sum(slot) - count) <= 2, "RX throughput")
        require(not any(changes(8)) and not any(changes(9)), "loss, invalid or late packet")
        depth = [min(r[7] for r in rows), max(r[7] for r in rows)]
        require(52 <= depth[0] <= depth[1] <= 172, "RX depth outside operating bounds")
        d.update(depth=depth, lost_delta=sum(changes(8)), rejected_or_late_delta=sum(changes(9)))
    return dict(**d, clean_window=not errors, reasons=errors)


def test():
    total = 0
    for side in ["tx", "rx"]:
        tx = side == "tx"
        for frames in [8, 10, 12]:
            ts = frames * 16000 / 48 if tx else 1344
            rows = []
            for i in range(2048):
                inc = i if tx else int(i * 1344 * 48 / (frames * 16000))
                k = (0xFFFFFF00 + inc) & 0xFFFFFFFF
                rows.append(
                    [
                        (0xFFFFFF00 + round(i * ts)) & 0xFFFFFFFF,
                        7,
                        150,
                        k,
                        0,
                        0,
                        1 if tx else 4,
                        1 if tx else 80,
                        k if tx else 0,
                        120 if tx else 0,
                        0x49390000 | (tx << 8) | frames,
                        101,
                    ]
                )
            data = bytearray(b"".join(fmt.pack(*r) for r in rows))
            assert analyze(data, side, frames, 101)["clean_window"]
            for col, v in [
                (0, 0),
                (1, 777),
                (2, 5000),
                (3, 777),
                (4, 2),
                (5, 1),
                (6, 0),
                (7, 0),
                (8, 12),
                (9, 0 if tx else 1),
                (10, 0),
                (11, 102),
            ]:
                bad = data.copy()
                struct.pack_into("<I", bad, len(bad) - fmt.size + 4 * col, v)
                try:
                    r = analyze(bad, side, frames, 101)
                except ValueError:
                    pass
                else:
                    assert not r["clean_window"], (side, frames, col)
                total += 1
            if tx:
                bad = data.copy()
                struct.pack_into("<I", bad, 8, 260)
                struct.pack_into("<I", bad, 36, 241)
                assert analyze(bad, side, frames, 101)["reasons"] == ["TX setup"]
            for bad in [bytes(65536), data[:-1]]:
                try:
                    analyze(bad, side, frames, 101)
                except ValueError:
                    continue
                raise AssertionError()
    print(
        "PASS DMA trace regression, six complete wrapped profiles,",
        total,
        "last-row mutations, setup and legacy checks",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path, nargs="?")
    p.add_argument("--side", choices=["tx", "rx"])
    p.add_argument("--frames", type=int, choices=[8, 10, 12])
    p.add_argument("--pair", type=int)
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        test()
    elif not (a.capture and a.side and a.frames):
        p.error("capture, --side and --frames required")
    else:
        pair = a.pair if a.pair != None else int(Path("firmware/build/pair-id.txt").read_text())
        try:
            r = analyze(a.capture.read_bytes(), a.side, a.frames, pair)
        except (OSError, ValueError) as e:
            p.error(str(e))
        print(json.dumps(r, indent=2))
        raise SystemExit(0 if r["clean_window"] else 1)
