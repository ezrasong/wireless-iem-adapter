param(
    [switch]$Probe,
    [switch]$Xiao,
    [switch]$LocalOnly,
    [switch]$Trace,
    [switch]$MidSlot,
    [switch]$LongSlot,
    [string]$Calibration,
    [switch]$NewPair,
    [uint32]$PairId = 0,
    [string]$Zig = ".tools/compiler/ziglang/zig.exe",
    [string]$MDK = ".tools/nrfx/bsp/stable/mdk",
    [string]$CMSIS = ".tools/cmsis/CMSIS/Core/Include"
)

$ErrorActionPreference = "Stop"
if ($MidSlot -and $LongSlot) { throw "Choose one profile" }
python firmware/filter.py
if ($LASTEXITCODE -ne 0) { throw 'filter failed' }

New-Item -ItemType Directory -Force firmware/build | Out-Null
$identity = "firmware/build/pair-id.txt"
if ($NewPair -and $PairId) { throw 'Choose NewPair or PairId' }
if (!$NewPair -and !$PairId -and (Test-Path $identity)) {
    $PairId = [uint32](Get-Content $identity -Raw).Trim()
}
if (!$PairId) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 4
    do {
        $rng.GetBytes($bytes)
        $PairId = [BitConverter]::ToUInt32($bytes, 0)
    } while (!$PairId)
    $rng.Dispose()
}
$PairId | Set-Content -Encoding ascii $identity

$defines = @("-DPAIR_ID=${PairId}u")
if ($Calibration) {
    $options = @()
    if ($Xiao) { $options += '--a10' }
    $fit = python firmware/calibrate.py $Calibration @options
    if ($LASTEXITCODE -ne 0) { throw "Battery calibration rejected" }
    $defines += $fit.Split(" ")
}

$out = 'firmware/build'
if ($LocalOnly -and $Trace) { throw 'DMA trace requires RF profile' }
if ($LocalOnly -and !$Xiao) { throw 'Use LocalOnly with Xiao' }
if ($Probe) {
    if (!$Xiao -or $LocalOnly -or $Trace -or $Calibration) {
        throw 'Probe requires Xiao only, plus slot selection'
    }
    $defines += '-DBARE_PROBE'
}
if ($Xiao) {
    $defines += '-DXIAO_BENCH'
    $mode = if ($Probe) { 'probe' } elseif ($LocalOnly) { 'local' } else { 'rf' }
    $size = if ($MidSlot) { 10 } elseif ($LongSlot) { 12 } else { 8 }
    $out += "/xiao-$mode-$size"
    if ($Trace) { $out += '-trace' }
    New-Item -ItemType Directory -Force $out | Out-Null
}

if ($LocalOnly) { $defines += '-DLOCAL_ONLY' }
if ($Trace) { $defines += '-DTRACE_DMA' }
if ($MidSlot) { $defines += '-DMID_SLOT' }
if ($LongSlot) { $defines += '-DLONG_SLOT' }

foreach ($b in 'receiver', 'transmitter') {
    $desktop = [int]($b -eq 'transmitter')
    & $Zig cc @defines `
        -target thumb-freestanding-eabihf -mcpu=cortex_m33+fp_armv8d16sp `
        -O3 -ffreestanding -nostdlib -fno-builtin -ffunction-sections -fdata-sections `
        "-Wl,--gc-sections" "-Wl,-T,firmware/lab.ld" `
        "-I$MDK" "-I$MDK/nrf54l/nrf54l15" "-I$CMSIS" `
        -DNRF54L15_XXAA -DNRF_APPLICATION "-DDESKTOP=$desktop" `
        firmware/reset.S firmware/lab.c firmware/probe.c firmware/audio.c firmware/nrf54.c `
        "$MDK/nrf54l/system_nrf54l.c" -o "$out/$b.elf"
    if ($LASTEXITCODE -ne 0) { throw "Cross-build failed $b" }
}
