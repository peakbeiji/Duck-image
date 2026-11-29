param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$ProjectRoot = $PSScriptRoot
$Python = Join-Path $ProjectRoot 'venv38\Scripts\python.exe'
$Url = 'http://127.0.0.1:28963'
function Get-Health {
    try {
        $h = Invoke-RestMethod "$Url/api/system/health" -TimeoutSec 2
        if ($h.ok -eq $true -and $h.port -eq 28963 -and $h.pid) { return $h }
    } catch {}
}
$health = Get-Health
if (-not $health) {
    if (Get-NetTCPConnection -LocalPort 28963 -State Listen -ErrorAction SilentlyContinue) {
        throw 'Port 28963 is occupied, but the service health check failed.'
    }
    if (-not (Test-Path -LiteralPath $Python)) { throw "Python runtime missing: $Python" }
    $logDir = Join-Path $ProjectRoot 'logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $stamp = Get-Date -Format yyyyMMdd_HHmmss
    $errLog = Join-Path $logDir "startup-$stamp.err.log"
    $outLog = Join-Path $logDir "startup-$stamp.out.log"
    Start-Process $Python -ArgumentList '-u app.py' -WorkingDirectory $ProjectRoot -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    for ($i=0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        $health = Get-Health
        if ($health) { break }
    }
    if (-not $health) { throw "Startup failed. Check $errLog" }
}
Write-Host "AI image service ready: $Url (PID $($health.pid))"
if (-not $NoBrowser) { Start-Process $Url }