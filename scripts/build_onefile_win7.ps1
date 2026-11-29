param(
  [string]$Python = "",
  [string]$Spec = "dist_clean\AI_Image_Pipeline.spec",
  [string]$DistDir = "release\win7",
  [string]$WorkDir = "build\pyinstaller-win7",
  [string]$Requirements = "requirements-win7-build.txt",
  [string]$NameState = "build_name_state.json",
  [switch]$PublishToApp
)

$ErrorActionPreference = "Stop"

$Root = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $Root

if (-not $Python) {
  if ($env:PYTHON38) {
    $Python = $env:PYTHON38
  } elseif (Test-Path ".\venv38\Scripts\python.exe") {
    $Python = ".\venv38\Scripts\python.exe"
  } else {
    $Python = "python"
  }
}

$versionJson = & $Python -c "import json, sys; print(json.dumps({'major': sys.version_info.major, 'minor': sys.version_info.minor, 'micro': sys.version_info.micro, 'exe': sys.executable}))"
$version = $versionJson | ConvertFrom-Json

if ($version.major -ne 3 -or $version.minor -ne 8) {
  throw "Win7 build requires Python 3.8.x. Current Python is $($version.major).$($version.minor).$($version.micro) at $($version.exe). Set PYTHON38 or pass -Python to a Python 3.8 executable."
}

if (-not (Test-Path $Requirements)) {
  throw "Win7 build requirements file was not found: $Requirements"
}

$specPath = Resolve-Path $Spec
$distPath = Join-Path $Root $DistDir
$workPath = Join-Path $Root $WorkDir
$requirementsPath = Resolve-Path $Requirements
$nameStatePath = Join-Path $Root $NameState
$settingsSource = Join-Path $Root "settings.json"

if (-not (Test-Path $nameStatePath)) {
  throw "Build name state file was not found: $nameStatePath"
}

$nameStateRaw = Get-Content -LiteralPath $nameStatePath -Raw -Encoding UTF8
$baseNameMatch = [regex]::Match($nameStateRaw, '"base_name"\s*:\s*"([^"]+)"')
$currentVersionMatch = [regex]::Match($nameStateRaw, '"current_version"\s*:\s*"([^"]+)"')
$baseName = $baseNameMatch.Groups[1].Value
$currentVersion = $currentVersionMatch.Groups[1].Value
if ([string]::IsNullOrWhiteSpace($baseName) -or [string]::IsNullOrWhiteSpace($currentVersion)) {
  throw "Build name state file is invalid. Expected base_name and current_version."
}

if ($currentVersion -notmatch '^(\d+)\.(\d+)$') {
  throw "Unsupported current_version format in ${nameStatePath}: $currentVersion. Expected something like 1.0"
}

$majorVersion = [int]$matches[1]
$minorVersion = [int]$matches[2]
$nextVersion = "{0}.{1}" -f $majorVersion, ($minorVersion + 1)
$exeStem = "{0}{1}" -f $baseName, $nextVersion
$exeName = "$exeStem.exe"
$expectedExe = Join-Path $distPath $exeName
$env:APP_EXE_NAME = $exeStem

New-Item -ItemType Directory -Force -Path $distPath | Out-Null
New-Item -ItemType Directory -Force -Path $workPath | Out-Null

Write-Host "Using Python 3.8 runtime: $($version.exe)"
Write-Host "Building Win7 EXE name: $exeName"
Write-Host "Installing pinned Win7 build dependencies from: $requirementsPath"
& $Python -m pip install --disable-pip-version-check -r $requirementsPath
if ($LASTEXITCODE -ne 0) {
  throw "Failed to install Win7 build dependencies."
}

& $Python -c "import PyInstaller, sys; print(PyInstaller.__version__); sys.exit(0 if PyInstaller.__version__ == '5.13.2' else 1)" *> $null
if ($LASTEXITCODE -ne 0) {
  throw "Win7 build must use PyInstaller 5.13.2. Re-run after installing requirements-win7-build.txt into the selected Python 3.8 environment."
}

& $Python -m PyInstaller --noconfirm --clean --distpath $distPath --workpath $workPath $specPath
if ($LASTEXITCODE -ne 0) {
  throw "PyInstaller build failed."
}

if (-not (Test-Path $expectedExe)) {
  throw "Expected output was not created: $expectedExe"
}

$resolvedRoot = (Resolve-Path $Root).Path
$resolvedWork = (Resolve-Path $workPath).Path
if ($resolvedWork.StartsWith($resolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
  Remove-Item -LiteralPath $resolvedWork -Recurse -Force
}

Get-ChildItem -LiteralPath $distPath | Where-Object {
  $_.Name -ne $exeName
} | Remove-Item -Recurse -Force

if (Test-Path $settingsSource) {
  Copy-Item -LiteralPath $settingsSource -Destination (Join-Path $distPath "settings.json") -Force
  Write-Host "Copied settings.json to: $distPath"
}

$updatedState = "{`n  `"base_name`": `"$baseName`",`n  `"current_version`": `"$nextVersion`"`n}"
Set-Content -LiteralPath $nameStatePath -Value $updatedState -Encoding UTF8

if ($PublishToApp) {
  $appDir = Join-Path $Root "app"
  $targetExe = Join-Path $appDir $exeName
  $targetSettings = Join-Path $appDir "settings.json"
  $backupDir = Join-Path $Root "backups"
  New-Item -ItemType Directory -Force -Path $appDir | Out-Null
  New-Item -ItemType Directory -Force -Path $backupDir | Out-Null

  $existingAppExes = Get-ChildItem -LiteralPath $appDir -Filter "*.exe" -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -like "${baseName}*.exe" -or $_.Name -eq "AI_Image_Pipeline.exe"
  }

  foreach ($existingExe in $existingAppExes) {
    $backupName = "{0}_{1}" -f [System.IO.Path]::GetFileNameWithoutExtension($existingExe.Name), (Get-Date -Format "yyyyMMdd_HHmmss")
    $backupFile = Join-Path $backupDir ($backupName + ".exe")
    Copy-Item -LiteralPath $existingExe.FullName -Destination $backupFile -Force
    Remove-Item -LiteralPath $existingExe.FullName -Force
    Write-Host "Backed up previous app EXE to: $backupFile"
  }

  Copy-Item -LiteralPath $expectedExe -Destination $targetExe -Force
  Write-Host "Published Win7 EXE to: $targetExe"

  if (Test-Path $settingsSource) {
    Copy-Item -LiteralPath $settingsSource -Destination $targetSettings -Force
    Write-Host "Published settings to: $targetSettings"
  }
}

Write-Host "Built Win7 onefile EXE: $expectedExe"
