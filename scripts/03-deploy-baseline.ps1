$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

Write-Host "[1/3] Creating namespaces (Pod Security Standard: restricted)..." -ForegroundColor Cyan
kubectl apply -f (Join-Path $Root "manifests\base\00-namespaces.yaml")

Write-Host "[2/3] Applying RBAC ServiceAccounts, Roles, ClusterRoles, and Bindings..." -ForegroundColor Cyan
kubectl apply -f (Join-Path $Root "manifests\security\rbac\")

Write-Host "[3/3] Deploying HashiCorp Vault (Standalone Raft, non-dev)..." -ForegroundColor Cyan
kubectl apply -f (Join-Path $Root "manifests\base\06-vault.yaml")

Write-Host "Waiting for vault-0 pod to start running (not yet Ready until initialized & unsealed)..." -ForegroundColor Cyan
kubectl wait --for=jsonpath='{.status.phase}'=Running pod/vault-0 -n vault --timeout=180s

Write-Host "`nVault pod is running. Next step: run .\scripts\04-bootstrap-vault.ps1" -ForegroundColor Green
kubectl get pods -n vault
