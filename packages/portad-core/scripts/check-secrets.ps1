# Scans staged changes and unpushed commits for credential patterns.
# Prints ONLY file names and pattern labels — never the matched content.
# Usage: pwsh scripts/check-secrets.ps1   (exit code 0 = clean, 1 = findings)

param()

$patterns = @(
  @{ name = "private key block"; re = "BEGIN [A-Z ]*PRIVATE KEY" },
  @{ name = "vercel token"; re = "vcp_[A-Za-z0-9]" },
  @{ name = "firebase adminsdk ref"; re = "firebase-adminsdk" },
  @{ name = "google api key"; re = "AIza[0-9A-Za-z_\-]{35}" },
  @{ name = "github token"; re = "ghp_[A-Za-z0-9]{20,}" },
  @{ name = "github fine-grained token"; re = "github_pat_[A-Za-z0-9_]{20,}" },
  @{ name = "openai-style key"; re = "sk-[A-Za-z0-9]{20,}" },
  @{ name = "service account json key field"; re = '"private_key"\s*:' },
  @{ name = "credential in database url"; re = "postgres(ql)?://[^:\s]+:[^@\s]+@" },
  @{ name = "inline postgres password"; re = "POSTGRES_PASSWORD=\S+" }
)

$skipFiles = @("scripts/check-secrets.ps1", ".gitignore")

function Get-DiffLines([string[]]$raw) {
  if (-not $raw) { return @() }
  return $raw
}

$batches = @()
$staged = @(git diff --cached -U0 2>$null)
if ($staged.Count -gt 0) { $batches += , @("staged", $staged) }
$unpushed = @(git diff origin/main..HEAD -U0 2>$null)
if ($unpushed.Count -gt 0) { $batches += , @("unpushed commits", $unpushed) }

$findings = @()
foreach ($batch in $batches) {
  $label = $batch[0]
  $current = ""
  foreach ($line in $batch[1]) {
    if ($line -match '^\+\+\+ b/(.+)$') { $current = $Matches[1]; continue }
    if ($line -match '^(diff --git|index |--- |@@)') { continue }
    if ($skipFiles -contains $current) { continue }
    foreach ($p in $patterns) {
      if ($line -match $p.re) {
        $findings += "$label :: $($p.name) :: $current"
      }
    }
  }
}

$findings = @($findings | Sort-Object -Unique)
if ($findings.Count -gt 0) {
  Write-Host "POSSIBLE SECRETS FOUND (content withheld):" -ForegroundColor Red
  $findings | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
  exit 1
}
Write-Host "secret scan clean (staged + unpushed)" -ForegroundColor Green
exit 0
