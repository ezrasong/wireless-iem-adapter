param([string]$Tools = '.tools')
$ErrorActionPreference = 'Stop'
$paths = @{
    Zig = Join-Path $Tools 'compiler/ziglang/zig.exe'
    MDK = Join-Path $Tools 'nrfx/bsp/stable/mdk'
    CMSIS = Join-Path $Tools 'cmsis/CMSIS/Core/Include'
}
foreach ($path in $paths.Values) {
    if (!(Test-Path -LiteralPath $path)) { throw "Missing build dependency at $path" }
}

foreach ($n in 8, 12, 10) {
    ./firmware/build.ps1 @paths -Xiao -Probe -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
    ./firmware/build.ps1 @paths -Xiao -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
    ./firmware/build.ps1 @paths -Xiao -Trace -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
}
./firmware/build.ps1 @paths -Xiao -MidSlot -LocalOnly
foreach ($flag in @($true, $false)) {
    foreach ($n in 12, 10, 8) {
        ./firmware/build.ps1 @paths -Trace:$flag -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
    }
}
'Matrix OK'
