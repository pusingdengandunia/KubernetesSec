$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$VaultPolicyDir = Join-Path $Root "manifests\security\vault"
$LabSecretsDir = Join-Path $env:USERPROFILE ".k8s-sec-lab"
$InitFile = Join-Path $LabSecretsDir "vault-init.json"

function New-RandomSecret([int]$ByteLength = 24) {
    $bytes = New-Object byte[] $ByteLength
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([Convert]::ToBase64String($bytes) -replace '[+/=]', '')
}

New-Item -ItemType Directory -Force -Path $LabSecretsDir | Out-Null

Write-Host "[1/6] Checking Vault initialization status..." -ForegroundColor Cyan
$statusRaw = kubectl exec -n vault vault-0 -- vault status -format=json 2>$null
$statusJson = $null
if ($statusRaw) { $statusJson = $statusRaw | ConvertFrom-Json }

if (-not $statusJson -or -not $statusJson.initialized) {
    Write-Host "Initializing Vault (Shamir 3 shares, threshold 2) -> saving outside repo at $InitFile" -ForegroundColor Cyan
    $initOutput = kubectl exec -n vault vault-0 -- vault operator init -key-shares=3 -key-threshold=2 -format=json
    if ($LASTEXITCODE -ne 0) { throw "Vault initialization failed." }
    Set-Content -Path $InitFile -Value $initOutput -Encoding utf8
} else {
    Write-Host "Vault already initialized." -ForegroundColor Yellow
}

if (-not (Test-Path $InitFile)) {
    throw "Vault init file missing at $InitFile. Cannot unseal automatically."
}

$initData = Get-Content -Raw $InitFile | ConvertFrom-Json
$rootToken = $initData.root_token

Write-Host "[2/6] Unsealing Vault (if sealed)..." -ForegroundColor Cyan
$statusRaw = kubectl exec -n vault vault-0 -- vault status -format=json 2>$null
$statusJson = $statusRaw | ConvertFrom-Json
if ($statusJson.sealed) {
    kubectl exec -n vault vault-0 -- vault operator unseal $initData.unseal_keys_b64[0] *> $null
    kubectl exec -n vault vault-0 -- vault operator unseal $initData.unseal_keys_b64[1] *> $null
}

kubectl wait --for=condition=Ready pod/vault-0 -n vault --timeout=90s

Write-Host "[3/6] Enabling Vault file audit device & KV v2 engine..." -ForegroundColor Cyan
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault audit list | grep -q '^file/' || vault audit enable file file_path=/vault/audit/audit.log"
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault secrets list | grep -q '^secret/' || vault secrets enable -path=secret kv-v2"

Write-Host "[4/6] Configuring Kubernetes Auth Method..." -ForegroundColor Cyan
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault auth list | grep -q '^kubernetes/' || vault auth enable kubernetes"
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c 'vault write auth/kubernetes/config kubernetes_host="https://kubernetes.default.svc.cluster.local:443"'

Write-Host "[5/6] Uploading least-privilege HCL policies & creating auth roles..." -ForegroundColor Cyan
kubectl cp (Join-Path $VaultPolicyDir "backend-policy.hcl") vault/vault-0:/tmp/backend-policy.hcl
kubectl cp (Join-Path $VaultPolicyDir "database-policy.hcl") vault/vault-0:/tmp/database-policy.hcl
kubectl cp (Join-Path $VaultPolicyDir "denied-policy.hcl") vault/vault-0:/tmp/denied-policy.hcl

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault policy write backend-policy /tmp/backend-policy.hcl && vault policy write database-policy /tmp/database-policy.hcl && vault policy write denied-policy /tmp/denied-policy.hcl && rm -f /tmp/*-policy.hcl"

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault write auth/kubernetes/role/backend-role `
    bound_service_account_names=backend-sa `
    bound_service_account_namespaces=app `
    audience=vault `
    token_policies=backend-policy `
    ttl=10m

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault write auth/kubernetes/role/database-role `
    bound_service_account_names=db-sa `
    bound_service_account_namespaces=app `
    audience=vault `
    token_policies=database-policy `
    ttl=10m

Write-Host "[6/6] Seeding cryptographically random credentials in Vault KV (never printed or stored in Git)..." -ForegroundColor Cyan
$dbPassword = New-RandomSecret -ByteLength 24
$apiKey = New-RandomSecret -ByteLength 28

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv put secret/app/database username=appuser password=$dbPassword *> $null
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv put secret/app/backend db_user=appuser db_password=$dbPassword api_key=$apiKey *> $null

# Clear sensitive variables from PowerShell session scope
$dbPassword = $null
$apiKey = $null
$rootToken = $null

Write-Host "`nVault bootstrap complete! Audit log active at /vault/audit/audit.log." -ForegroundColor Green
Write-Host "REMINDER: Keep $InitFile outside Git and restrict local file permissions." -ForegroundColor Yellow
