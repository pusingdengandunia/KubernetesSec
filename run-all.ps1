# Berhenti otomatis jika ada perintah yang error
$ErrorActionPreference = "Stop"

Write-Host "=== [1/7] Static Hygiene Test ===" -ForegroundColor Cyan
pytest tests/test_01_static_hygiene.py -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== [2/7] Create Cluster ===" -ForegroundColor Cyan
.\scripts\01-create-cluster.ps1

Write-Host "=== [3/7] Build & Load Images ===" -ForegroundColor Cyan
.\scripts\02-build-and-load.ps1

Write-Host "=== [4/7] Deploy Baseline (Namespaces, RBAC, Vault) ===" -ForegroundColor Cyan
.\scripts\03-deploy-baseline.ps1

Write-Host "=== [5/7] Bootstrap Vault ===" -ForegroundColor Cyan
.\scripts\04-bootstrap-vault.ps1

Write-Host "=== [6/7] Deploy App & NetworkPolicies ===" -ForegroundColor Cyan
.\scripts\05-deploy-app-and-policies.ps1

Write-Host "=== [7/7] Run Full Security Test Suite ===" -ForegroundColor Cyan
pytest tests/ -v
