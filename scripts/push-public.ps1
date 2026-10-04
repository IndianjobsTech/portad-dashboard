# Pushes the web/ subtree to the public mirror (IndianjobsTech/portad-dashboard).
# Run from the repo root after changes to web/ are committed and pushed to origin.
#
# The public mirror may receive direct commits (e.g. a merged PR). Those are
# fetched and merged into the subtree split before pushing, so the push is a
# fast-forward instead of being rejected with "fetch first".
#
# NOTE: keep this file ASCII-only; Windows PowerShell 5.1 reads it as cp1252.
# NOTE: keep $ErrorActionPreference at Continue - with Stop, the "2>$null"
#       redirections below raise NativeCommandError from git's stderr.
param()

$ErrorActionPreference = "Continue"
Set-Location (Join-Path $PSScriptRoot "..")

& "$PSScriptRoot\check-secrets.ps1"
if ($LASTEXITCODE -ne 0) {
  Write-Host "aborting: secret scan failed" -ForegroundColor Red
  exit 1
}

if (git status --porcelain) {
  Write-Host "aborting: working tree has uncommitted changes" -ForegroundColor Red
  exit 1
}

if (-not (git remote get-url public 2>$null)) {
  git remote add public https://github.com/IndianjobsTech/portad-dashboard.git
}

$splitBranch = "public-split"
git branch -D $splitBranch 2>$null | Out-Null
git subtree split --prefix=web -b $splitBranch
if ($LASTEXITCODE -ne 0) {
  Write-Host "aborting: git subtree split failed" -ForegroundColor Red
  exit 1
}
$split = (git rev-parse $splitBranch).Trim()

git fetch public main
if ($LASTEXITCODE -ne 0) {
  git branch -D $splitBranch 2>$null | Out-Null
  Write-Host "aborting: could not fetch public/main" -ForegroundColor Red
  exit 1
}

$remoteTree = git rev-parse "public/main^{tree}"
$splitTree = git rev-parse "$split^{tree}"
if ($remoteTree -eq $splitTree) {
  git branch -D $splitBranch 2>$null | Out-Null
  Write-Host "public mirror already up to date" -ForegroundColor Green
  exit 0
}

$original = git rev-parse --abbrev-ref HEAD
$temp = "public-sync"
git branch -D $temp 2>$null | Out-Null

git checkout -q -B $temp public/main
if ($LASTEXITCODE -ne 0) {
  git branch -D $splitBranch 2>$null | Out-Null
  Write-Host "aborting: could not check out public/main" -ForegroundColor Red
  exit 1
}

git merge --no-edit $split 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
  git merge --abort 2>$null | Out-Null
  git checkout -q $original
  git branch -D $splitBranch 2>$null | Out-Null
  Write-Host "merge conflict between web/ and public/main - resolve it manually," -ForegroundColor Red
  Write-Host "then run: git push public public-sync:main" -ForegroundColor Red
  exit 1
}

git push public "${temp}:main"
$pushed = $LASTEXITCODE

git checkout -q $original
git branch -D $temp 2>$null | Out-Null
git branch -D $splitBranch 2>$null | Out-Null

if ($pushed -ne 0) {
  Write-Host "push failed" -ForegroundColor Red
  exit 1
}
Write-Host "pushed web/ to IndianjobsTech/portad-dashboard (main)" -ForegroundColor Green
exit 0
