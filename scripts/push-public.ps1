# Pushes the web/ subtree to the public mirror (IndianjobsTech/portad-dashboard).
# Run from the repo root after changes to web/ are committed and pushed to origin.
param()

$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

& "$PSScriptRoot/check-secrets.ps1"
if ($LASTEXITCODE -ne 0) {
  Write-Host "aborting: secret scan failed" -ForegroundColor Red
  exit 1
}

if (-not (git remote get-url public 2>$null)) {
  git remote add public https://github.com/IndianjobsTech/portad-dashboard.git
}

git subtree push --prefix=web public main
if ($LASTEXITCODE -eq 0) {
  Write-Host "pushed web/ to IndianjobsTech/portad-dashboard (main)" -ForegroundColor Green
}
