$ErrorActionPreference='Stop'
foreach($n in 8,12,10){
    ./firmware/build.ps1 -Xiao -Probe -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
    ./firmware/build.ps1 -Xiao -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
    ./firmware/build.ps1 -Xiao -Trace -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)
}
./firmware/build.ps1 -Xiao -MidSlot -LocalOnly
foreach ($flag in @($true,$false)){foreach ($n in 12,10,8){./firmware/build.ps1 -Trace:$flag -MidSlot:($n -eq 10) -LongSlot:($n -eq 12)}}
'Matrix OK'