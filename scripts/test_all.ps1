param(
    [switch]$PytestOnly,
    [switch]$NodeOnly,
    [string]$PytestArgs = "-q"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$Python = $null
foreach ($candidate in @(
    $env:PYTHON,
    $env:PYTHON38,
    (Join-Path $ProjectRoot "venv38\Scripts\python.exe"),
    (Join-Path $ProjectRoot ".venv\Scripts\python.exe"),
    (Join-Path $ProjectRoot "venv\Scripts\python.exe")
)) {
    if (-not [string]::IsNullOrWhiteSpace($candidate) -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
        $Python = $candidate
        break
    }
}
if (-not $Python) {
    $Python = "python"
}

$TempDir = Join-Path $ProjectRoot ".pytest_tmp"

try {
    if (-not $NodeOnly) {
        Write-Host "==> Running Python test suite ($Python)..." -ForegroundColor Cyan
        if (Test-Path -LiteralPath $TempDir) {
            Remove-Item -Recurse -Force -LiteralPath $TempDir
        }
        $argList = @("-m", "pytest")
        if ($PytestArgs) {
            $argList += ($PytestArgs -split "\s+" | Where-Object { $_ -ne "" })
        }
        $argList += @("-o", "cache_dir=.pytest_cache", "--basetemp=$TempDir")
        & $Python @argList
        if ($LASTEXITCODE -ne 0) {
            throw "pytest failed with exit code $LASTEXITCODE"
        }
    }

    if (-not $PytestOnly) {
        Write-Host "==> Running Node frontend unit tests..." -ForegroundColor Cyan
        & node --test tests/test_translation_export.cjs tests/test_translation_files.cjs
        if ($LASTEXITCODE -ne 0) {
            throw "node tests failed with exit code $LASTEXITCODE"
        }
    }

    Write-Host "==> All checks passed." -ForegroundColor Green
} finally {
    if (Test-Path -LiteralPath $TempDir) {
        Remove-Item -Recurse -Force -LiteralPath $TempDir -ErrorAction SilentlyContinue
    }
}
