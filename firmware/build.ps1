param([switch]$LongSlot,[string]$Zig=".tools/compiler/ziglang/zig.exe",[string]$MDK=".tools/nrfx/bsp/stable/mdk",[string]$CMSIS=".tools/cmsis/CMSIS/Core/Include")
$ErrorActionPreference="Stop"
python firmware/filter.py
if ($LASTEXITCODE -ne 0) {throw 'filter failed'}
New-Item -ItemType Directory -Force firmware/build | Out-Null
$defines=@()
if($LongSlot){$defines+='-DLONG_SLOT'}
foreach($b in 'receiver','transmitter'){
    $desktop=[int]($b -eq 'transmitter')
    & $Zig cc @defines -target thumb-freestanding-eabihf -mcpu=cortex_m33+fp_armv8d16sp -O3 -ffreestanding -nostdlib -fno-builtin -ffunction-sections -fdata-sections "-Wl,--gc-sections" "-Wl,-T,firmware/lab.ld" "-I$MDK" "-I$MDK/nrf54l/nrf54l15" "-I$CMSIS" -DNRF54L15_XXAA -DNRF_APPLICATION "-DDESKTOP=$desktop" firmware/lab.c firmware/audio.c firmware/nrf54.c "$MDK/nrf54l/system_nrf54l.c" -o "firmware/build/$b.elf"
    if ($LASTEXITCODE -ne 0) {throw "Cross-build failed $b"}
}
