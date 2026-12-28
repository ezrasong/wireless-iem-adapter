"""Windows ngspice shared API, KiCad 10. Download the unmodified vendor model to a private tool cache."""

from pathlib import Path
import os
import ctypes as C
import sys
import subprocess
import zipfile

root = Path(".tools")
base = Path(os.environ.get("KICAD_BIN", root / "k/bin")).resolve()
if not (root / "OPA1622.LIB").is_file():
    subprocess.run(
        ["curl.exe", "-fLs", "https://www.ti.com/lit/zip/sbom958", "-o", str(root / "amp.zip")],
        check=True,
    )
    zipfile.ZipFile(root / "amp.zip").extract("OPA1622.LIB", root)
dlls = os.add_dll_directory(str(base))
ng = C.CDLL(str(base / "ngspice.dll"))
cb = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)


@cb
def log(line, i, p):
    print(line.decode("utf8", "replace"))
    return 0


ng.ngSpice_Init(log, None, None, None, None, None, None)


def command(s):
    if ng.ngSpice_Command(s.encode()):
        raise RuntimeError(s)


for cm in (base.parent / "lib/ngspice").glob("*.cm"):
    command("codemodel " + cm.as_posix())
command("set ngbehavior=ps")
command("set wr_singlescale")
command("set numdgt=12")
bench = sys.argv[1:] == ["bench"]
bleed = "Rbleed pre 0 330" if bench else ""
rz, cz = sys.argv[1:] if len(sys.argv) == 3 else ("10", "100n")
for load in [18, 1e6]:
    for pf in [100, 600, 2000]:
        net = f"""A4 static split rails, one OPA1622 channel
.include .tools/OPA1622.LIB
Vp vp 0 3.30
Vm vm 0 -3.20
Vdac dac 0 DC 0 AC 1
Rf dac filt 470
Cf filt 0 2.2n
Ri filt plus 10k
Rg plus 0 330
Xamp plus out vp vm out OPA1622
Riso out pre .10
{bleed}
Rswitch pre jack .22
Vref ref 0 3.3
Rp pre ref 22.1k
Rdc pre dc 100k
Rpull dc ref 100k
Cdc dc 0 2.2u
Rz out mid {rz}
Cz mid 0 {cz}
Rload jack 0 {load}
Ccable jack 0 {pf}p
.end
"""
        (root / "run.cir").write_text(net)
        (root / f"ac{int(load)}_{pf}.txt").unlink(missing_ok=True)
        command("source .tools/run.cir")
        command("op")
        command("print v(jack) i(vp) i(vm)")
        command("ac dec 60 10 100meg")
        command(f"wrdata .tools/ac{int(load)}_{pf}.txt db(v(jack)) db(v(out)/v(plus))")
        if load == 18 and pf == 600:
            command("noise v(jack) vdac dec 80 20 20k")
            command("print onoise_total")
        command("destroy all")
        command("remcirc")
import numpy as np
import csv

with open(
    "simulation/"
    + ("ac-bench.csv" if bench else "ac.csv" if len(sys.argv) == 1 else "ac-control.csv"),
    "w",
    newline="",
) as f:
    w = csv.writer(f)
    w.writerow(["ohm", "pF", "frequency", "total_dB", "buffer_dB"])
    for load in [18, 1000000]:
        for pf in [100, 600, 2000]:
            a = np.loadtxt(root / f"ac{load}_{pf}.txt")
            assert a.shape == (421, 3) and -32 < a[120, 1] < -29
            print("sweep", load, pf, a[120, 1], a[:, 2].max(), a[a[:, 2].argmax(), 0])
            w.writerows((load, pf, *line) for line in a)
