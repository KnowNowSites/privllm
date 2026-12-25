param(
    [string]$RepoRoot = (git rev-parse --show-toplevel),
    [switch]$KeepAnswers
)
$ErrorActionPreference = "Stop"
$py = Join-Path $RepoRoot "supervisor\.venv\Scripts\python.exe"
$out = Join-Path $RepoRoot "05_handoff\output"

Push-Location $RepoRoot
try {
    Write-Host "=== 1. Manifest verification ===" -ForegroundColor Cyan
    & $py "05_handoff\verify_manifest.py"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "BOOTSTRAP FAIL: manifest drift. Stop and report." -ForegroundColor Red
        exit 1
    }

    $answers = Join-Path $out "BOOTSTRAP_ANSWERS.json"
    if (-not (Test-Path $answers)) {
        Write-Host "=== 2. Awaiting agent answers ===" -ForegroundColor Yellow
        Write-Host "No BOOTSTRAP_ANSWERS.json yet. The fresh agent must write it, then re-run this script."
        exit 2
    }

    Write-Host "=== 2. Conformance gate ===" -ForegroundColor Cyan
    & $py "05_handoff\gate.py"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "BOOTSTRAP FAIL: gate did not pass. Fix missing items and re-run in a NEW window." -ForegroundColor Red
        exit 1
    }

    Write-Host "=== BOOTSTRAP PASS ===" -ForegroundColor Green
    if (-not $KeepAnswers) {
        Remove-Item $answers -ErrorAction SilentlyContinue
    }
    exit 0
} finally {
    Pop-Location
}
