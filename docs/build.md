# Building and testing

Run from the repository root in Windows PowerShell. The host tests, firmware build and KiCad checks run independently. None of these commands opens a serial port or connects to a target.

## Host tests

Use 64-bit Python 3.13 and Visual Studio 2022 Build Tools with the C++ workload. The batch file expects the default BuildTools installation path.

```powershell
python -m pip install numpy==2.5.2 scipy==1.18.1
.\testing\check.cmd
```

This generates the finite impulse response (FIR) filter coefficients, builds the native test programs and exercises the audio path, packet loss, clock drift, power models and measurement tools. The final `STRICT_HISTORY` run deliberately disables the short history extension. Interruptions in 24 of 24 runs are the expected negative control. Compare with the normal 8, 10 and 12 frame runs.

For a quick check of the capture parser alone, run `python testing/power10.py`. It uses synthetic scope traces.

## ARM firmware

Install NumPy as above. The build uses [Zig](https://ziglang.org/download/), [nrfx](https://github.com/NordicSemiconductor/nrfx/tree/5822caf07442042310103c391dd91cbcaaaa1beb) and [CMSIS](https://github.com/ARM-software/CMSIS_6/tree/v6.1.0).

```powershell
python -m pip install --target .tools/compiler ziglang==0.14.1
python -m pip install --only-binary=:all: --target .tools/armcheck -r testing/arm-requirements.txt
git clone https://github.com/NordicSemiconductor/nrfx.git .tools/nrfx
git -C .tools/nrfx checkout 5822caf07442042310103c391dd91cbcaaaa1beb
git clone --depth 1 --branch v6.1.0 https://github.com/ARM-software/CMSIS_6.git .tools/cmsis
.\firmware\matrix.ps1
.\testing\arm.ps1
```

The first build creates a local pair ID. Both ends must use the same ID. The ID does not authenticate the link. Each firmware image uses the Executable and Linkable Format (ELF). Record the SHA-256 checksum of the exact image in the test record's `ELF_SHA256` field. A fresh pair ID changes the checksums.

The matrix builds 22 images, including historical profiles used for regression tests. Only `firmware/build/xiao-local-10/receiver.elf` is a candidate for the first standalone check. The top-level images target the old wearable board. The local pair omits radio setup. The bare probe omits audio streaming.

The tests write image hashes, load ranges and emulation results to `firmware/build/`. The emulator simulates timers, general-purpose input/output (GPIO) pins and the analogue-to-digital converter (ADC). Trace builds also record direct memory access (DMA) timing. Emulation cannot establish radio or analogue performance.

## Boards

Open the saved projects in KiCad 10. To check them from the command line, set `KICAD_BIN` to the directory containing `kicad-cli.exe` or put it on PATH. Use KiCad's matching footprint libraries.

```powershell
python testing/boards.py
```

This checks the parts list, runs electrical rules checks (ERC) on the schematics and design rules checks (DRC) on the boards, and compares each layout with its schematic. It checks the transmitter and both receiver revisions. It plots copper, paste, mask and drills into a temporary directory and checks the receiver pin assignments against the previous revision and specified circuit changes.

The board generators overwrite the saved CAD files. Run them only in a disposable checkout. The archived engineering package is still needed to reproduce the original report, manufacturer file checks and enclosure fit analysis.

## STEP component models

From the repository root, check the nine clearance models with FreeCAD's bundled Python. The saved files were verified with FreeCAD 1.1.3 and Open CASCADE 7.8.1.

~~~powershell
& 'C:\Program Files\FreeCAD 1.1\bin\python.exe' mechanical/models.py --check
~~~

The check exports to temporary files and exits with an error for a missing or changed model. It ignores only the export time in the FreeCAD header. The two 3225 oscillators share one clearance model.

Omit `--check` to update the library in a disposable checkout. Unchanged models keep their original bytes. Fresh exports carry their actual export time, so independent builds can have different file hashes.

## Source formatting

The project uses Ruff 0.17.8 for Python and clang-format 19.1.5 for C and C++. With both programs on PATH, run these checks from the repository root. They leave archived snapshots and generated board files alone.

```powershell
ruff format --check firmware hardware mechanical simulation testing
$sources = git ls-files 'firmware/*.c' 'firmware/*.h' 'hardware/*.cpp'
clang-format --dry-run -Werror @sources
```
