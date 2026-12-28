param([switch]$A10,[switch]$Bench,[string]$Bin="$pwd/.tools/k/bin")
$ErrorActionPreference="Stop"
$env:KICAD10_3DMODEL_DIR=(Resolve-Path "$Bin/../share/kicad/3dmodels").Path
$env:KICAD10_FOOTPRINT_DIR=(Resolve-Path "$Bin/../share/kicad/footprints").Path
function Invoke-KicadExport {
    & "$Bin/kicad-cli.exe" @args
    if ($LASTEXITCODE -ne 0) { throw "KiCad failed $args" }
}
$boards='receiver','transmitter'
$folder='HOLD'
if($Bench){ $boards='bench_rx','bench_tx'; $folder='A6-HOLD' }
if($A10){ $boards=@('bench_rx10'); $folder='A10-HOLD' }
foreach ($b in $boards) {
    $base="hardware/$b/$b"
    $pcb="$base.kicad_pcb"
    $out="manufacturing/$folder/$b"
    New-Item -Force -ItemType Directory "$out/fab" | Out-Null
    Invoke-KicadExport sch erc "$base.kicad_sch" -o "$base.erc" --exit-code-violations
    Invoke-KicadExport pcb drc $pcb --all-track-errors --schematic-parity -o "$base.drc" --exit-code-violations
    Invoke-KicadExport sch export pdf "$base.kicad_sch" -o "$out/schematic.pdf"
    Invoke-KicadExport pcb export gerbers $pcb -l 'F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts' -o "$out/fab/"
    Invoke-KicadExport pcb export drill $pcb --excellon-separate-th -o "$out/fab/"
    Invoke-KicadExport pcb export pos $pcb --format csv --units mm -o "$out/placement.csv"
    Invoke-KicadExport pcb export pdf $pcb --mode-single -l 'F.Fab,Edge.Cuts' --scale 3 -o "$out/fab-view.pdf"
    Invoke-KicadExport pcb export step $pcb -f --user-origin '80x50mm' -o "$out/$b.step"
    Invoke-KicadExport pcb render $pcb -w 1500 -h 1500 --quality high --rotate '0,0,0' -o "renders/$b.png"
}
