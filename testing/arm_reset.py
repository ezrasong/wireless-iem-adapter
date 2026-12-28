"""Offline Cortex-M33 reset execution, with synthetic MMIO. Run from the project root."""

from pathlib import Path
from io import BytesIO
from struct import pack, unpack
import csv
import hashlib
import sys
import zipfile

sys.path.insert(0, str(Path(".tools/armcheck").resolve()))
import unicorn as u
from unicorn.arm_const import UC_CPU_ARM_CORTEX_M33, UC_ARM_REG_SP, UC_ARM_REG_PC
import capstone as cs
from elftools.elf.elffile import ELFFile

if not __debug__:
    raise RuntimeError("Assertions required")
if u.__version__ != "2.1.3":
    raise RuntimeError(
        "Use the pinned Unicorn 2.1.3 with correct conditional execution on these images"
    )
PREFIX = bytes.fromhex("4ef68850 cef20000 0168 41f47001 0160 bff34f8f bff36f8f")
CPACR = 0xE000ED88
CLK = 0x5010E000
REASON = CLK + 0x600
TIM = 0x500CA000
P0, P1, P2 = 0x5010A000, 0x500D8200, 0x50050400
RADIO = 0x5008A000
WDT = 0x50108000
ADC = 0x500D5000


def execute(raw, mode="ready", debug=False):
    e = ELFFile(BytesIO(raw))
    sym = {s.name: s["st_value"] for s in e.get_section_by_name(".symtab").iter_symbols()}
    m = u.Uc(u.UC_ARCH_ARM, u.UC_MODE_THUMB | u.UC_MODE_MCLASS)
    m.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M33)

    def put(addr, x):
        m.mem_write(addr, pack("<I", x & 0xFFFFFFFF))

    def get(addr):
        return unpack("<I", m.mem_read(addr, 4))[0]

    for base, size in [
        (0, 0x17D000),
        (0xFFC000, 0x4000),
        (0x20000000, 0x20000),
        (0x50000000, 0x200000),
        (0xE000E000, 0x2000),
    ]:
        m.mem_map(base, size)
    m.mem_write(0x20000000, b"\xa5" * 0x20000)
    for seg in e.iter_segments():
        if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
            m.mem_write(seg["p_paddr"], seg.data())
    m.mem_protect(0, 0x17D000, u.UC_PROT_EXEC | u.UC_PROT_READ)
    xiao = bool(get(sym["personality"] + 16))
    tx = bool(get(sym["personality"] + 8))
    probe = "report" in sym
    local = bool(get(sym["personality"] + 20))
    assert get(4) == sym["boot"] == e.header["e_entry"]
    assert m.mem_read(get(4) - 1, len(PREFIX)) == PREFIX, "unverified preamble or barriers"
    cause = 3 if mode == "ready" else 0
    put(REASON, cause)
    put(P0 + 12, 1)
    m.reg_write(UC_ARM_REG_SP, get(0))
    log = sym["logbook"]
    events = []
    active = mode in ("play_stop", "link_drop", "no_link")
    next_rx = None
    levels = {}
    changes = []
    seen = set()
    dma = mode in ("tx_trace", "tx_tail")
    n = get(sym["personality"] + 12)
    sys_reads = 0
    blocks = 0
    subscribed = False
    step = 0
    slot = 0
    tick = 0
    cycles = 0
    reads = 0
    iterations = 0

    def mmio(m, kind, a, size, v, user):
        nonlocal tick, cycles, reads, iterations, blocks, subscribed, step, slot, sys_reads
        nonlocal next_rx
        if active:
            ms = get(log + 12)
            if kind == u.UC_MEM_READ:
                if a == P0 + 12:
                    put(a, int(not (80 <= ms < 160 or 1460 <= ms < 1550)))
                if a == P2 + 12:
                    put(
                        a,
                        16
                        if levels.get("arm")
                        and mode != "no_link"
                        and not (mode == "link_drop" and ms >= 1440)
                        else 0,
                    )
                if a == 0x500DD114 and next_rx is not None and cycles // 4 >= next_rx:
                    put(a, 1)
                    put(TIM + 0x544, next_rx)
                    next_rx += 1344
            elif kind == u.UC_MEM_WRITE:
                if a == 0x500DD000 and v:
                    next_rx = cycles // 4
                if a == 0x500DD004 and v:
                    next_rx = None
                    put(0x500DD108, 1)
                for (port, bit), label in {
                    (P1, 32): "va",
                    (P1, 64): "amp",
                    (P2, 2): "arm",
                    (P2, 4): "xsmt",
                }.items():
                    if a in (port + 4, port + 8) and v == bit:
                        new = a == port + 4
                        if levels.get(label, False) != new:
                            changes.append((ms, label, new))
                        levels[label] = new
        if kind == u.UC_MEM_READ:
            if dma and a == P0 + 12:
                put(P0 + 12, int(get(log + 12) < 60))
            if dma and a == 0x500DD104:
                blocks += 1
                step = 0
                if subscribed:
                    put(RADIO + 0x218, int(not (mode == "tx_tail" and slot == 2048)))
                    put(RADIO + 0x220, 1)
                    subscribed = False
                put(a, 1)
                tick = blocks * n * 1000 // 3
                put(TIM + 0x544, tick)
                if get(log + 12) >= 2501 and slot == 0:
                    put(sym["trace_start"], 1)
            if a == REASON:
                reads += 1
            if a == 0xE000E018:
                if dma:
                    # Compress the initial delay, then synthesize one CC1 boundary per poll.
                    sys_reads += 1
                    if (sys_reads - 2) % 3 == 0 and get(log + 12) < 2502:
                        cycles += 64000
                    else:
                        cycles += 32
                elif active:
                    cycles += 1024
                else:
                    cycles += 12800
                put(a, -cycles & 0xFFFFFF)
        if debug:
            print(
                "w" if kind == u.UC_MEM_WRITE else "r",
                hex(a),
                hex(v),
                hex(m.reg_read(UC_ARM_REG_PC)),
            )
        if kind == u.UC_MEM_WRITE:
            events.append((a, v))
            if dma:
                if a == RADIO + 0x100 and v:
                    slot += 1
                    subscribed = True
                    assert get(TIM + 0x548) == tick + 288
                if a == TIM + 0x4C and get(sym["trace_done"]):
                    m.emu_stop()
            if a == CLK:
                put(CLK + 256, 1)
            if a == TIM + 0x4C:
                iterations += 1
                if dma:
                    step += 1
                    put(TIM + 0x54C, tick + step * 16)
                else:
                    if active:
                        tick = cycles // 4
                    else:
                        tick += 16000
                    put(TIM + 0x54C, tick)
                if probe:
                    if iterations == 2:
                        if mode != "no_permit":
                            put(sym["permit"], 0x504F4B31)
                        if mode != "no_id":
                            put(sym["run_id"], 773)
                    if iterations == 51 and mode == "change_id":
                        put(sym["run_id"], 774)
                    if (iterations == 1 and mode == "held") or iterations >= 55:
                        put(P0 + 12, 0)
                    if mode == "cancel" and get(sym["report"] + 20) == 2:
                        put(sym["permit"], 0)
                    if iterations >= 115:
                        m.emu_stop()
            if a == ADC:
                put(ADC + 256, 1)
            if a == ADC + 4:
                if mode != "adc_stuck":
                    m.mem_write(
                        sym["sense"],
                        pack("<H", 2059 if active or mode in ("held_rx", "dog_rx") else 0),
                    )
                    put(ADC + 0x104, 1)
            if a == TIM and mode == "ready":
                m.emu_stop()
            if probe and a == WDT + 0x600 and get(sym["report"] + 20) == 4:
                m.emu_stop()

    if mode in ("uv", "adc_stuck", "held_rx", "dog_rx"):
        if mode == "held_rx":
            put(P0 + 12, 0)
        if mode == "dog_rx":
            put(REASON, 3)
            cause = 3

        def reached(m, k, a, n, v, d):
            if v >= 90:
                m.emu_stop()

        m.hook_add(u.UC_HOOK_MEM_WRITE, reached, begin=log + 12, end=log + 12)
    if active:

        def progress(m, k, a, n, v, d):
            if v:
                seen.add(get(log + 64))
            if v >= (1520 if mode == "play_stop" else 1450):
                m.emu_stop()

        m.hook_add(u.UC_HOOK_MEM_WRITE, progress, begin=log + 12, end=log + 12)
    for start, end in [(0x50000000, 0x501FFFFF), (0xE000E000, 0xE000FFFF)]:
        m.hook_add(u.UC_HOOK_MEM_READ | u.UC_HOOK_MEM_WRITE, mmio, begin=start, end=end)

    def at_c(m, a, size, usr):
        assert get(CPACR) & 0xF00000 == 0xF00000
        n = sym["_edata"] - sym["_data"]
        assert m.mem_read(sym["_data"], n) == m.mem_read(sym["_load"], n)
        n = sym["_end"] - sym["_bss"]
        assert m.mem_read(sym["_bss"], n) == bytes(n)
        assert m.reg_read(UC_ARM_REG_SP) == get(0)
        events.append(("ram", 1))

    addr = sym["app_start"] & ~1
    m.hook_add(u.UC_HOOK_CODE, at_c, begin=addr, end=addr)
    try:
        addr = get(4)
        for w in range(300 if active else 140):
            m.emu_start(addr, 0x180000, count=100000000 if active else 4000000 if dma else 300000)
            addr = m.reg_read(UC_ARM_REG_PC) | 1
            if active:
                if get(log + 12) >= (1520 if mode == "play_stop" else 1450):
                    break
                if m.mem_read(addr - 3, 2) == bytes([48, 191]):
                    cycles += 64000
                continue
            if mode not in ("uv", "adc_stuck", "held_rx", "dog_rx") or get(log + 12) >= 90:
                break
            if m.mem_read(addr - 3, 2) != b"\x30\xbf":
                break
    except u.UcError:
        print(
            "PC",
            blocks,
            slot,
            cycles,
            get(log + 12),
            hex(m.reg_read(UC_ARM_REG_PC)),
            "events",
            events[-5:],
        )
        raise
    assert events[0] == (CPACR, 0xF00000) and events[1] == ("ram", 1)
    assert reads == 2 and get(log + 8) == cause and (REASON, cause) in events, (
        reads,
        cause,
        get(log + 8),
    )
    assert (CLK, 1) in events and (TIM, 1) in events
    if dma:
        from dma_trace import analyze

        assert get(sym["trace_count"]) == 2048 and get(sym["trace_done"]) == 1 and slot == 2048
        trace = analyze(m.mem_read(sym["trace_data"], 98304), "tx", n, get(sym["personality"] + 4))
        assert trace["reasons"] == ([] if mode == "tx_trace" else ["TX incomplete"]), trace
        assert trace["completed"] == 2048 - int(mode == "tx_tail")
        return
    assert all(
        a not in (RADIO, RADIO + 4, RADIO + 8) and (a != RADIO + 0x100 or v == 0) for a, v in events
    )
    if active:
        print(
            mode,
            "ms",
            get(log + 12),
            "modes",
            sorted(seen),
            "edges",
            changes,
            "blocks",
            get(log + 28),
        )
        assert (
            get(log + 28) > 14000
            and get(log + 36) == 0
            and get(log + 52) == 0
            and not any(levels.values())
        )
        assert (4 in seen) == (mode != "no_link")
        assert [k for t, k, v in changes if v] == ["va", "xsmt", "amp", "arm"]
        off = {k: t for t, k, v in changes if not v}
        assert len(changes) == 8 and off["arm"] == off["xsmt"]
        if mode == "play_stop":
            assert (
                off["amp"] == off["xsmt"] + 4 and off["va"] == off["amp"] + 1 and get(log + 64) == 0
            )
        else:
            assert len(set(off.values())) == 1 and get(log + 64) == 7
        return
    if not tx and xiao:
        assert not any((a == P1 + 4 and v & 0x60) or (a == P2 + 4 and v & 6) for a, v in events)
    if local or probe and mode != "cancel":
        assert (P2 + 4, 8) not in events
    if mode in ("uv", "adc_stuck", "held_rx", "dog_rx"):
        # nRF54L15 CH0 P1.04, internal 0.9 V, gain 2, single-ended, 12-bit.
        assert (ADC + 0x510, 0x40000104) in events and (ADC + 0x518, 0x40C80000) in events
        assert get(log + 12) >= 90 and (ADC + 4, 1) in events
        assert get(log + 64) == (0 if mode == "held_rx" else 7)
        assert get(log + 32) == (3800 if mode in ("held_rx", "dog_rx") else 0), get(log + 32)
    if probe and mode != "ready":
        state = get(sym["report"] + 20)
        assert state == (4 if mode == "cancel" else 1), (state, iterations)
        if mode == "cancel":
            assert get(sym["permit"]) == get(sym["run_id"]) == 0
            assert (P2 + 4, 8) in events and (P2 + 8, 8) in events[events.index((P2 + 4, 8)) + 1 :]
        else:
            assert iterations >= 115
    if debug:
        print(
            "stopped",
            hex(m.reg_read(UC_ARM_REG_PC)),
            events[-4:],
            unpack("<17I", m.mem_read(log, 68)),
            reads,
            w,
        )


def inspect(raw):
    e = ELFFile(BytesIO(raw))
    entry = e.header["e_entry"] - 1
    text = e.get_section_by_name(".text")
    data = text.data()[entry - text["sh_addr"] :][:512]
    decoder = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    if data.startswith(PREFIX):
        code = list(decoder.disasm(data[: len(PREFIX)], entry))
        assert [i.mnemonic for i in code] == ["movw", "movt", "ldr", "orr", "str", "dsb", "isb"]
        return "CPACR then DSB ISB"
    for i in decoder.disasm(data, entry):
        if i.mnemonic.startswith("v") or i.mnemonic == "bl":
            return f"0x{i.address:x} {i.mnemonic} {i.op_str}"
    raise AssertionError("unrecognized entry")


def main():
    paths = sorted(Path("firmware/build").rglob("*.elf"))
    assert len(paths) == 22
    rows = []
    count = 0
    old = Path("archive/A8/A8-Engineering-HOLD.zip")
    if old.exists():
        with zipfile.ZipFile(old) as z:
            records = [(p.as_posix(), inspect(z.read(p.as_posix()))) for p in paths]
        assert sum("vpush" in i for p, i in records) == 8
        with Path("firmware/build/A8-entry-review.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["original_A8_file", "first_FP_or_call_linear_scan"])
            w.writerows(records)
        print("Original A8: eight reset prologues with VPUSH before first call")
    for p in paths:
        raw = p.read_bytes()
        signature = inspect(raw)
        assert signature == "CPACR then DSB ISB"
        modes = ["ready"]
        if "probe" in str(p):
            modes += ["no_id", "no_permit", "held", "change_id", "cancel"]
        if "local" in str(p) and p.stem == "receiver":
            modes += ["uv", "adc_stuck", "held_rx", "dog_rx"]
        if "xiao-local-10" in str(p) and p.stem == "receiver":
            modes += ["play_stop", "link_drop", "no_link"]
        if "xiao-rf" in str(p) and "trace" in str(p) and p.stem == "transmitter":
            modes += ["tx_trace", "tx_tail"]
        for mode in modes:
            execute(raw, mode)
        count += len(modes)
        rows.append([p.as_posix(), hashlib.sha256(raw).hexdigest(), signature, " ".join(modes)])
    assert count == 65
    with Path("firmware/build/arm-reset.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ELF", "SHA256", "entry", "synthetic_modes_passed"])
        w.writerows(rows)
    print(
        "A10 reset | 22 ELF entry paths, poisoned RAM, reset reasons, four local RX and 30 probe controls | six TX trace runs | three linked RX sequencing tests | 65 synthetic runs passed"
    )


if __name__ == "__main__":
    main()
