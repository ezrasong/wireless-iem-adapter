"""No device or programmer access. Strict review of the literal OpenOCD template and ELF load segments."""

from pathlib import Path
import csv
import struct
import hashlib

if not __debug__:
    raise RuntimeError("Assertions required")
cfg = Path("firmware/inspect-only.cfg").read_text()
lines = [s.strip() for s in cfg.splitlines() if s.strip() and not s.strip().startswith("#")]
assert lines[:3] == [f"{n}_port disabled" for n in ("gdb", "tcl", "telnet")]
assert lines[3:6] == [
    "if {![info exists REVIEWED_PROBE_SERIAL] || [string length $REVIEWED_PROBE_SERIAL] == 0} {",
    'error "Stop: missing reviewed probe serial"',
    "}",
]
assert lines[6:] == [
    "adapter driver cmsis-dap",
    "adapter serial $REVIEWED_PROBE_SERIAL",
    "transport select swd",
    "adapter speed 1000",
    "swd newdap nrf54l cpu -expected-id 0x6ba02477",
    "dap create nrf54l.dap -chain-position nrf54l.cpu",
    "target create nrf54l.cpu cortex_m -dap nrf54l.dap -ap-num 0",
    "init",
    "targets",
    "shutdown",
]
print("Inspection template literal command inventory passed. No OpenOCD or hardware invoked.")


def verify(data):
    def u(fmt, i):
        return struct.unpack_from("<" + fmt, data, i)

    ph = u("I", 28)[0]
    step, num = u("HH", 42)
    regions = []
    ram = []
    image = []
    for i in range(num):
        off = ph + i * step
        kind, file, virt, phys, n, size, flags, align = u("8I", off)
        if kind != 1:
            continue
        assert n <= size and file + n <= len(data)
        if virt >= 0x20000000:
            assert virt + size <= 0x2001E000 and flags & 1 == 0
            ram.append((virt, virt + size))
        else:
            assert virt == phys and n == size
        if n:
            assert phys + n <= 0x17D000 and phys % 2 == 0
            regions.append((phys, phys + n))
            image.append((phys, data[file : file + n]))
    for group in [regions, ram]:
        assert group and all(x[1] <= y[0] for x, y in zip(sorted(group), sorted(group)[1:]))
    assert min(regions)[0] == 0 and min(ram)[0] == 0x20000000
    span = max(regions)[1]
    buf = bytearray([255]) * span
    for a, b in image:
        buf[a : a + len(b)] = b
    return (
        span,
        sum(map(lambda r: r[1] - r[0], regions)),
        0x20020000 - max(ram)[1],
        hashlib.sha256(buf).hexdigest(),
    )


files = sorted(Path("firmware/build").rglob("*.elf"))
assert len(files) == 22
rows = []
for elf in files:
    data = elf.read_bytes()
    rows.append((elf.as_posix(), *verify(data)))
    bad = bytearray(data)
    struct.pack_into("<I", bad, struct.unpack_from("<I", data, 28)[0] + 12, 0xFFD000)
    try:
        verify(bad)
    except AssertionError:
        pass
    else:
        raise RuntimeError("malformed physical address accepted")
with open("firmware/build/load-map.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(
        [
            "ELF",
            "RRAM_end_exclusive",
            "file_backed_bytes",
            "RAM_headroom_bytes",
            "physical_span_gaps_ff_sha256",
        ]
    )
    w.writerows(rows)
print(
    "22 linked image ranges checked, 22 invalid-address controls rejected, minimum RAM headroom",
    min(r[3] for r in rows),
    "bytes",
)
