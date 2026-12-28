"""Verify the compiled firmware matrix and write its image manifest."""

from pathlib import Path
from struct import unpack_from
from hashlib import sha256
import csv
from local import selftest
from probe import test

if not __debug__:
    raise RuntimeError("Run without -O")
selftest()
test()
root = Path("firmware/build")
identity = int((root / "pair-id.txt").read_text().strip())
assert 0 < identity < 2**32
images = [
    [
        "file",
        "sha256",
        "pair",
        "frames",
        "board",
        "transport",
        "trace",
        "swd_address_hex",
        "bytes",
        "symbol",
    ]
]
for card in ["receiver", "transmitter"]:
    for variant in (
        [".", "xiao-local-10"]
        + [f"xiao-probe-{n}" for n in (8, 10, 12)]
        + ["xiao-rf-" + str(n) + suffix for n in (8, 10, 12) for suffix in ("", "-trace")]
    ):
        path = root / variant / (card + ".elf")
        probe = "probe" in variant
        xiao = variant != "."
        local = "local" in variant
        trace = "trace" in variant
        tx = card == "transmitter"
        frames = int(variant.split("-")[2]) if xiao else 8
        raw = path.read_bytes()
        assert raw[:6] == b"\x7fELF\x01\x01" and unpack_from("<H", raw, 18)[0] == 40
        sh = unpack_from("<I", raw, 32)[0]
        size, n, idx = unpack_from("<HHH", raw, 46)

        def section(i):
            return unpack_from("<10I", raw, sh + i * size)

        def body(i):
            a = section(i)
            return raw[a[4] : a[4] + a[5]]

        def string(buf, i):
            return buf[i : buf.index(b"\0", i)].decode()

        sections = {string(body(idx), section(i)[0]): i for i in range(n)}
        v = sections[".vectors"]
        assert section(v)[3] == 0 and len(body(v)) == 1024
        stack, entry = unpack_from("<II", body(v))
        assert stack == 0x20020000 and entry == unpack_from("<I", raw, 24)[0] and entry & 1
        pins = (
            [42, 43, 39, 36, 65, 68, 38, 66, 37] if xiao else [42, 43, 44, 46, 34, 35, 38, 45, 37]
        )
        assert list(unpack_from("<16I", body(sections[".identity"]))) == [
            0x49454D38 if probe else 0x49454D36,
            identity,
            tx,
            frames,
            xiao,
            local,
            trace,
            *pins,
        ]
        table = sections[".symtab"]
        symbols = {}
        for o in range(0, len(body(table)), 16):
            name, addr, count = unpack_from("<III", body(table), o)
            symbols[string(body(section(table)[6]), name)] = (addr, count)
        assert ("configure_radio" in symbols) == ("arm_slot" in symbols) == (not local)
        assert ("trace_data" in symbols) == trace and ("capture" in symbols) == (local and tx)
        if probe:
            assert all(
                s not in symbols for s in ("apply_rx", "configure_i2s", "next_dma", "render_frame")
            )
            assert (
                symbols["report"][1] == 96076 and symbols["permit"][1] == symbols["run_id"][1] == 4
            )
        for sym in (
            (["permit", "run_id", "report"] if probe else [])
            + ["logbook"]
            + (["capture", "captured"] if local and tx else [])
            + (["trace_data", "trace_start", "trace_done", "trace_count"] if trace else [])
        ):
            addr, count = symbols[sym]
            assert 0x20000000 <= addr and addr + count <= 0x2001E000
            if sym == "trace_data":
                assert count == 98304
            if sym == "capture":
                assert count == 16384
            images.append(
                [
                    path.as_posix(),
                    sha256(raw).hexdigest(),
                    identity,
                    frames,
                    "XIAO" if xiao else "A5",
                    "probe" if probe else "local" if local else "RF",
                    trace,
                    hex(addr),
                    count,
                    sym,
                ]
            )
with open(root / "images.csv", "w", newline="") as f:
    csv.writer(f).writerows(images)
print(
    "22 ARM images, reset and personality, matched pair, capture symbols, RF functions absent from local pair"
)
