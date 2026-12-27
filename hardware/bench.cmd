@echo off
if not exist .tools mkdir .tools
if not defined KICAD_BIN set "KICAD_BIN=%CD%\.tools\k\bin"
set "PATH=%PATH%;C:\Program Files (x86)\Microsoft Visual Studio\Installer"
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
cl /EHsc /std:c++17 /O2 /nologo hardware\router.cpp /Fo.tools\router.obj /Fe.tools\router.exe || exit /b 1
"%KICAD_BIN%\python.exe" hardware\design.py bench || exit /b 1
"%KICAD_BIN%\python.exe" hardware\eda.py route bench || exit /b 1
for %%b in (bench_rx bench_tx) do (
 "%KICAD_BIN%\kicad-cli.exe" sch erc hardware\%%b\%%b.kicad_sch -o hardware\%%b\%%b.erc --exit-code-violations || exit /b 1
 "%KICAD_BIN%\kicad-cli.exe" pcb drc hardware\%%b\%%b.kicad_pcb --schematic-parity --all-track-errors -o hardware\%%b\%%b.drc --exit-code-violations || exit /b 1
)
