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

function Get-VaultStatusJson {
    # Vault status exits 0 (unsealed) or 2 (sealed) and may write to stderr; avoid PowerShell 5.1 NativeCommandError
    $raw = (cmd /c "kubectl exec -n vault vault-0 -- vault status -format=json 2>nul") -join "`n"
    if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
    return ($raw | ConvertFrom-Json)
}

function Assert-LastExit([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}

New-Item -ItemType Directory -Force -Path $LabSecretsDir | Out-Null

Write-Host "[1/6] Checking Vault initialization status..." -ForegroundColor Cyan
$statusJson = Get-VaultStatusJson

if (-not $statusJson -or -not $statusJson.initialized) {
    Write-Host "Initializing Vault (Shamir 3 shares, threshold 2) -> saving outside repo at $InitFile" -ForegroundColor Cyan
    $initOutput = kubectl exec -n vault vault-0 -- vault operator init -key-shares=3 -key-threshold=2 -format=json
    Assert-LastExit "Vault initialization failed."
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
$statusJson = Get-VaultStatusJson
if ($null -eq $statusJson) { throw "Unable to read Vault status." }
if ($statusJson.sealed) {
    kubectl exec -n vault vault-0 -- vault operator unseal $initData.unseal_keys_b64[0] *> $null
    Assert-LastExit "Vault unseal key 1 failed."
    kubectl exec -n vault vault-0 -- vault operator unseal $initData.unseal_keys_b64[1] *> $null
    Assert-LastExit "Vault unseal key 2 failed."
}

kubectl wait --for=condition=Ready pod/vault-0 -n vault --timeout=90s
Assert-LastExit "Vault pod did not become Ready."

Write-Host "[3/6] Enabling Vault file audit device & KV v2 engine..." -ForegroundColor Cyan
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault audit list | grep -q '^file/' || vault audit enable file file_path=/vault/audit/audit.log"
Assert-LastExit "Failed to enable Vault file audit device."
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault secrets list | grep -q '^secret/' || vault secrets enable -path=secret kv-v2"
Assert-LastExit "Failed to enable KV v2 secrets engine."

Write-Host "[4/6] Configuring Kubernetes Auth Method..." -ForegroundColor Cyan
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "vault auth list | grep -q '^kubernetes/' || vault auth enable kubernetes"
Assert-LastExit "Failed to enable Kubernetes auth method."
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c 'vault write auth/kubernetes/config kubernetes_host="https://kubernetes.default.svc.cluster.local:443"'
Assert-LastExit "Failed to configure Kubernetes auth host."

Write-Host "[5/6] Uploading least-privilege HCL policies via stdin & creating auth roles..." -ForegroundColor Cyan
$Policies = @(
    @{ Name = "backend-policy"; File = "backend-policy.hcl" },
    @{ Name = "database-policy"; File = "database-policy.hcl" },
    @{ Name = "denied-policy"; File = "denied-policy.hcl" }
)
# Pass HCL via pure-ASCII base64 to avoid Windows PowerShell 5.1 stdin BOM/encoding issues
foreach ($p in $Policies) {
    $policyPath = Join-Path $VaultPolicyDir $p.File
    $policyText = ([System.IO.File]::ReadAllText($policyPath) -replace "`r`n", "`n").TrimStart([char]0xFEFF)
    $policyB64 = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($policyText))
    kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken sh -c "printf '%s' '$policyB64' | base64 -d | vault policy write $($p.Name) -"
    Assert-LastExit "Failed to write Vault policy '$($p.Name)'."
}

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault write auth/kubernetes/role/backend-role `
    bound_service_account_names=backend-sa `
    bound_service_account_namespaces=app `
    audience=vault `
    token_policies=backend-policy `
    ttl=10m
Assert-LastExit "Failed to configure Vault role 'backend-role'."

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault write auth/kubernetes/role/database-role `
    bound_service_account_names=db-sa `
    bound_service_account_namespaces=app `
    audience=vault `
    token_policies=database-policy `
    ttl=10m
Assert-LastExit "Failed to configure Vault role 'database-role'."

Write-Host "[6/6] Seeding cryptographically random credentials in Vault KV (only if absent)..." -ForegroundColor Cyan
cmd /c "kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv get secret/app/database >nul 2>nul"
$hasDbSecret = ($LASTEXITCODE -eq 0)
cmd /c "kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv get secret/app/backend >nul 2>nul"
$hasBackendSecret = ($LASTEXITCODE -eq 0)

if (-not $hasDbSecret -or -not $hasBackendSecret) {
    $dbPassword = New-RandomSecret -ByteLength 24
    $apiKey = New-RandomSecret -ByteLength 28

    kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv put secret/app/database username=appuser password=$dbPassword *> $null
    Assert-LastExit "Failed to seed secret/app/database."
    kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv put secret/app/backend db_user=appuser db_password=$dbPassword api_key=$apiKey *> $null
    Assert-LastExit "Failed to seed secret/app/backend."

    $dbPassword = $null
    $apiKey = $null
} else {
    Write-Host "Vault KV secrets already exist. Skipping re-seed to avoid DB password drift (use 07-rotate-secrets.ps1 to rotate)." -ForegroundColor Yellow
}

# Clear sensitive variable from PowerShell session scope
$rootToken = $null

Write-Host "`nVault bootstrap complete! Audit log active at /vault/audit/audit.log." -ForegroundColor Green
Write-Host "REMINDER: Keep $InitFile outside Git and restrict local file permissions." -ForegroundColor Yellow
