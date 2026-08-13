# AURA COSMIC ECOSYSTEM – Windows Setup
# Copies THIS blueprint to a target. Does not rescan C:–I: and does not
# overwrite C:\Users\cschm\NOVA or the live memory database.
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$BlueprintRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "AURA COSMIC ECOSYSTEM – Windows Installer" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "Quelle: $BlueprintRoot"

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) {
    Write-Host "Python nicht gefunden. Installieren Sie Python 3.11+ von python.org" -ForegroundColor Red
    exit 1
}
$verText = & $py.Source --version 2>&1
Write-Host "Python: $verText"

$defaultPath = Join-Path $env:USERPROFILE "AURA_ECO"
$targetPath = Read-Host "Zielpfad (Enter fuer $defaultPath)"
if (-not $targetPath) { $targetPath = $defaultPath }
$targetPath = $targetPath.Trim('"')

if ($targetPath -eq $BlueprintRoot) {
    Write-Host "Ziel ist die Blaupause selbst. Nichts zu kopieren." -ForegroundColor Yellow
    exit 0
}

$protected = @(
    (Join-Path $env:USERPROFILE "NOVA"),
    (Join-Path $env:USERPROFILE "AI_SYSTEM")
)
foreach ($p in $protected) {
    if ($targetPath.TrimEnd('\') -eq $p) {
        Write-Host "Abbruch: Ziel darf nicht die Live-Nova sein ($p)." -ForegroundColor Red
        exit 1
    }
}

New-Item -ItemType Directory -Force -Path $targetPath | Out-Null
Write-Host "Kopiere nach $targetPath ..."
robocopy $BlueprintRoot $targetPath /E /XD .git __pycache__ /NFL /NDL /NJH /NJS /nc /ns /np | Out-Null
$rc = $LASTEXITCODE
if ($rc -ge 8) {
    Write-Host "robocopy Fehlercode $rc" -ForegroundColor Red
    exit 1
}

$logDir = Join-Path $targetPath "LOGS"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
@"
$stamp  installed from $BlueprintRoot
$stamp  target $targetPath
$stamp  python $verText
"@ | Add-Content -Path (Join-Path $logDir "install.log") -Encoding UTF8

$sysCfg = @"
blueprint: AURA_BLAUPAUSE_20260813
installed_at: '$stamp'
source: '$BlueprintRoot'
target: '$targetPath'
python: '$verText'
"@
Set-Content -Path (Join-Path $targetPath "CONFIG\system_config.yaml") -Value $sysCfg -Encoding UTF8

Write-Host ""
Write-Host "Installation abgeschlossen." -ForegroundColor Green
Write-Host "Pruefung:  python `"$targetPath\TOOLS\live_check.py`""
Write-Host "Start:     `"$targetPath\NOVA\start_nova.bat`""
exit 0
