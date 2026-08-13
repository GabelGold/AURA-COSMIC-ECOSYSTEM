Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) { throw "Python 3.11+ nicht im PATH." }
$env:NOVA_ALLOW_MULTI_SERVE = "1"
& $py.Source nova.py --serve --port 18793
if ($LASTEXITCODE -ne 0) { & $py.Source nova.py --port 18793 }
