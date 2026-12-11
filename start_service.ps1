param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$ProjectRoot = $PSScriptRoot
$Port = 28963
if ($env:PORT -match '^\d+$') { $Port = [int]$env:PORT }
$Url = "http://127.0.0.1:$Port"

function Get-Health {
    try {
        $h = Invoke-RestMethod "$Url/api/system/health" -TimeoutSec 2
        if ($h.ok -eq $true -and [int]$h.port -eq $Port -and $h.pid) { return $h }
    } catch {}
    return $null
}

function Test-PythonDeps {
    param([string]$Exe)
    try {
        & $Exe -c "import flask, requests, PIL" *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Resolve-PythonRuntime {
    $candidates = New-Object System.Collections.Generic.List[string]
    $seen = @{}
    $addCandidate = {
        param([string]$Path)
        if ([string]::IsNullOrWhiteSpace($Path)) { return }
        if ($Path -like '*\WindowsApps\python.exe') { return }
        if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return }
        $key = $Path.ToLowerInvariant()
        if (-not $seen.ContainsKey($key)) {
            $seen[$key] = $true
            $candidates.Add($Path)
        }
    }

    foreach ($envPath in @($env:PYTHON, $env:PYTHON38)) { & $addCandidate $envPath }
    foreach ($rel in @('venv38\Scripts\python.exe', '.venv\Scripts\python.exe', 'venv\Scripts\python.exe')) {
        & $addCandidate (Join-Path $ProjectRoot $rel)
    }
    foreach ($cmd in (Get-Command python -All -ErrorAction SilentlyContinue)) {
        if ($cmd.CommandType -eq 'Application') { & $addCandidate $cmd.Source }
    }
    if ($env:LOCALAPPDATA) {
        $pyBase = Join-Path $env:LOCALAPPDATA 'Programs\Python'
        if (Test-Path -LiteralPath $pyBase) {
            Get-ChildItem -LiteralPath $pyBase -Directory -Filter 'Python*' -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending |
                ForEach-Object { & $addCandidate (Join-Path $_.FullName 'python.exe') }
        }
    }

    foreach ($c in $candidates) {
        if (Test-PythonDeps -Exe $c) {
            return @{ Path = $c; HasDeps = $true }
        }
    }
    if ($candidates.Count -gt 0) {
        return @{ Path = $candidates[0]; HasDeps = $false }
    }
    return @{ Path = $null; HasDeps = $false }
}

$health = Get-Health
if (-not $health) {
    $portBusy = $false
    try {
        $portBusy = [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    } catch {}
    if ($portBusy) {
        throw "Port $Port is occupied, but the service health check failed."
    }

    $runtime = Resolve-PythonRuntime
    if (-not $runtime.Path) {
        throw "未找到可用的 Python 环境。请安装 Python 3.8+ 并运行 pip install -r requirements.txt，或设置环境变量 PYTHON 指向 python.exe。"
    }
    if (-not $runtime.HasDeps) {
        throw "检测到 Python（$($runtime.Path)），但缺少运行依赖（flask / requests / Pillow）。请先执行：`"$($runtime.Path)`" -m pip install -r requirements.txt"
    }

    $Python = $runtime.Path
    $logDir = Join-Path $ProjectRoot 'logs'
    New-Item -ItemType Directory -Force -Path $logDir | Out-Null
    $stamp = Get-Date -Format yyyyMMdd_HHmmss
    $errLog = Join-Path $logDir "startup-$stamp.err.log"
    $outLog = Join-Path $logDir "startup-$stamp.out.log"
    Start-Process -FilePath $Python -ArgumentList @('-u', 'app.py') -WorkingDirectory $ProjectRoot -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        $health = Get-Health
        if ($health) { break }
    }
    if (-not $health) { throw "Startup failed. Check $errLog" }
}
Write-Host "AI image service ready: $Url (PID $($health.pid))"
if (-not $NoBrowser) { Start-Process $Url }