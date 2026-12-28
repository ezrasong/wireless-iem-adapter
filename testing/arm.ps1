# Run from the repository root after building all profiles.
$ErrorActionPreference = 'Stop'
foreach ($script in 'p0', 'access', 'arm_reset') {
    & python "testing/$script.py"
    if ($LASTEXITCODE -ne 0) { throw "Failed $script" }
}
