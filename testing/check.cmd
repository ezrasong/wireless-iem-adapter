@echo off
setlocal
set OPENBLAS_NUM_THREADS=1
set MKL_NUM_THREADS=1
set "PATH=%PATH%;C:\Program Files (x86)\Microsoft Visual Studio\Installer"
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul
if not exist .tools mkdir .tools
python firmware\filter.py || exit /b 1
for %%i in (test stream_test fidelity_test drift_test burst_test) do (
  cl /std:c11 /O2 /nologo firmware\%%i.c firmware\audio.c /Fo.tools\ /Fe.tools\%%i.exe || exit /b 1
  .tools\%%i.exe || exit /b 1
)
cl /std:c11 /O2 /nologo /DLONG_SLOT firmware\stream_test.c firmware\audio.c /Fo.tools\ /Fe.tools\long.exe || exit /b 1
.tools\long.exe || exit /b 1
cl /std:c11 /O2 /nologo /DLONG_SLOT firmware\burst_test.c firmware\audio.c /Fo.tools\ /Fe.tools\long_burst.exe || exit /b 1
.tools\long_burst.exe || exit /b 1
python simulation\fidelity.py || exit /b 1
python testing\guard_capture.py --self-test || exit /b 1
python testing\test_bench.py || exit /b 1
python firmware\calibrate.py --self-test || exit /b 1
python simulation\radio_margin.py || exit /b 1
python simulation\output_path.py || exit /b 1
python simulation\guard.py || exit /b 1
python simulation\budget.py || exit /b 1
python simulation\power_screen.py || exit /b 1
