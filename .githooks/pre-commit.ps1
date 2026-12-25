$ErrorActionPreference = "Stop"
$repoRoot = git rev-parse --show-toplevel
$python = Join-Path $repoRoot "supervisor\.venv\Scripts\python.exe"
$manifest = Join-Path $repoRoot "05_handoff\output\MANIFEST.json"

if (-not (Test-Path $manifest)) {
    Write-Host "FAIL: MANIFEST.json missing." -ForegroundColor Red
    exit 1
}

Push-Location $repoRoot
try {
    & $python "05_handoff\verify_manifest.py"
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAIL: MANIFEST.json is stale." -ForegroundColor Red
        Write-Host "Fix: cd supervisor; .\.venv\Scripts\python.exe ..\05_handoff\build_manifest.py" -ForegroundColor Yellow
        Write-Host "     cd ..; git add 05_handoff/output/MANIFEST.json; git commit" -ForegroundColor Yellow
        exit 1
    }
} finally {
    Pop-Location
}
Write-Host "OK: manifest matches the tree."
