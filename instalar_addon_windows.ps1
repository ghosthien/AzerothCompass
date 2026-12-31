$ErrorActionPreference = "Stop"
$src = Join-Path $PSScriptRoot "addon\AzerothCompass"

Write-Host "=== Instalador del Addon AzerothCompass v1.0.0 (WoW: Forever) ===" -ForegroundColor Yellow

$candidates = @(
    "C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns",
    "C:\Program Files\World of Warcraft\_forever_\Interface\AddOns",
    "D:\World of Warcraft\_forever_\Interface\AddOns",
    "E:\World of Warcraft\_forever_\Interface\AddOns"
)

$destBase = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $destBase) {
    Write-Host "No se detecto automaticamente la carpeta _forever_\Interface\AddOns." -ForegroundColor Cyan
    $destBase = Read-Host "Pega aqui la ruta completa a tu carpeta Interface\AddOns de WoW Forever"
}

if (-not (Test-Path $destBase)) {
    Write-Error "La ruta indicada no existe: $destBase"
    exit 1
}

$legacyDest = Join-Path $destBase "AzerothTabletMap"
if (Test-Path $legacyDest) {
    Remove-Item -Recurse -Force $legacyDest
}

$dest = Join-Path $destBase "AzerothCompass"
if (Test-Path $dest) {
    Remove-Item -Recurse -Force $dest
}
Copy-Item -Recurse -Force $src $dest
Write-Host "Addon AzerothCompass instalado correctamente en: $dest" -ForegroundColor Green
Write-Host "Recuerda activarlo en el menu de AddOns de WoW: Forever y usar /ac connect o /ac r para sincronizar." -ForegroundColor Gray
