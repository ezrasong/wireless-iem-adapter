@echo off
setlocal
set PYTHONOPTIMIZE=
set PYTHONIOENCODING=utf-8
set OPENBLAS_NUM_THREADS=1
set MKL_NUM_THREADS=1
set "PATH=%PATH%;C:\Program Files (x86)\Microsoft Visual Studio\Installer"
call "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" >nul || exit /b 1
if not exist .tools mkdir .tools
python firmware\filter.py || exit /b 1
for %%i in (test stream_test fidelity_test drift_test burst_test phase_test) do (
  cl /std:c11 /O2 /nologo firmware\%%i.c firmware\audio.c /Fo.tools\ /Fe.tools\%%i.exe || exit /b 1
  .tools\%%i.exe || exit /b 1
)
cl /std:c11 /O2 /nologo /DLONG_SLOT firmware\stream_test.c firmware\audio.c /Fo.tools\ /Fe.tools\long.exe || exit /b 1
.tools\long.exe || exit /b 1
cl /std:c11 /O2 /nologo /DLONG_SLOT firmware\burst_test.c firmware\audio.c /Fo.tools\ /Fe.tools\long_burst.exe || exit /b 1
.tools\long_burst.exe || exit /b 1
cl /std:c11 /O2 /nologo /DLONG_SLOT firmware\phase_test.c firmware\audio.c /Fo.tools\ /Fe.tools\long_phase.exe || exit /b 1
.tools\long_phase.exe || exit /b 1
python simulation\fidelity.py || exit /b 1
for %%i in (test stream_test drift_test burst_test fidelity_test phase_test) do (
  cl /std:c11 /O2 /nologo /DMID_SLOT firmware\%%i.c firmware\audio.c /Fo.tools\ /Fe.tools\mid_%%i.exe || exit /b 1
  .tools\mid_%%i.exe || exit /b 1
)
python simulation\fidelity.py mid || exit /b 1
python testing\guard_capture.py --self-test || exit /b 1
python testing\test_bench.py || exit /b 1
python firmware\calibrate.py --self-test || exit /b 1
python simulation\radio_margin.py || exit /b 1
python simulation\output_path.py || exit /b 1
python simulation\output_path.py bench || exit /b 1
python simulation\output_path.py a10 || exit /b 1
python simulation\shutdown10.py || exit /b 1
python testing\power10.py || exit /b 1
python testing\return_path.py || exit /b 1
python simulation\guard.py || exit /b 1
python simulation\guard8.py || exit /b 1
python testing\dc8.py || exit /b 1
python testing\screen8.py || exit /b 1
python testing\series8.py || exit /b 1
python simulation\budget.py || exit /b 1
python simulation\power_screen.py || exit /b 1
python testing\dma_trace.py --self-test || exit /b 1
python testing\local.py --self-test || exit /b 1
python simulation\tail.py || exit /b 1
python simulation\charger.py || exit /b 1
cl /std:c11 /O2 /nologo /DMID_SLOT /DQUEUE_CONTROL firmware\phase_test.c firmware\audio.c /Fo.tools\ /Fe.tools\queue_control.exe || exit /b 1
.tools\queue_control.exe || exit /b 1
for %%i in (SHORT_SLOT MID_SLOT LONG_SLOT) do (
  cl /std:c11 /O2 /nologo /D%%i firmware\probe_test.c firmware\audio.c /Fo.tools\ /Fe.tools\probe.exe || exit /b 1
  .tools\probe.exe || exit /b 1
  cl /std:c11 /O2 /nologo /D%%i firmware\fixture_test.c firmware\audio.c /Fo.tools\ /Fe.tools\local.exe || exit /b 1
  .tools\local.exe || exit /b 1
  cl /std:c11 /O2 /nologo /D%%i firmware\erasure_test.c firmware\audio.c /Fo.tools\ /Fe.tools\loss.exe || exit /b 1
  .tools\loss.exe || exit /b 1
)
python testing\probe.py mock || exit /b 1
cl /std:c11 /O2 /nologo /DMID_SLOT /DSTRICT_HISTORY firmware\erasure_test.c firmware\audio.c /Fo.tools\ /Fe.tools\strict.exe || exit /b 1
.tools\strict.exe || exit /b 1
