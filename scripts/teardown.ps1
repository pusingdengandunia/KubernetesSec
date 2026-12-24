$ErrorActionPreference = "Stop"

Write-Host "Deleting kind cluster 'k8s-sec-lab'..." -ForegroundColor Yellow
kind delete cluster --name k8s-sec-lab
Write-Host "Cluster removed. Local Vault init keys (if any) remain at $env:USERPROFILE\.k8s-sec-lab for your review." -ForegroundColor Cyan
