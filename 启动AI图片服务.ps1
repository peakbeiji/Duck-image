param([switch]$NoBrowser)
& (Join-Path $PSScriptRoot 'start_service.ps1') -NoBrowser:$NoBrowser

