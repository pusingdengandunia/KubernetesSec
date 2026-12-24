$ErrorActionPreference = "Stop"

$InitFile = Join-Path $env:USERPROFILE ".k8s-sec-lab\vault-init.json"
if (-not (Test-Path $InitFile)) {
    throw "Vault init file not found at $InitFile."
}

function New-RandomSecret([int]$ByteLength = 24) {
    $bytes = New-Object byte[] $ByteLength
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([Convert]::ToBase64String($bytes) -replace '[+/=]', '')
}

$initData = Get-Content -Raw $InitFile | ConvertFrom-Json
$rootToken = $initData.root_token

Write-Host "[1/3] Rotating DB password & API key in Vault KV v2..." -ForegroundColor Cyan
$newDbPassword = New-RandomSecret -ByteLength 24
$newApiKey = New-RandomSecret -ByteLength 28

kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv put secret/app/database username=appuser password=$newDbPassword *> $null
kubectl exec -n vault vault-0 -- env VAULT_TOKEN=$rootToken vault kv put secret/app/backend db_user=appuser db_password=$newDbPassword api_key=$newApiKey *> $null

Write-Host "[2/3] Updating PostgreSQL role password via psql..." -ForegroundColor Cyan
# Uses stdin instead of CLI argument to avoid leaking the new password in process listings
$sql = "ALTER USER appuser WITH PASSWORD '$newDbPassword';"
$sql | kubectl exec -i -n app postgres-0 -- psql -U appuser -d appdb *> $null
if ($LASTEXITCODE -ne 0) { throw "Failed to update PostgreSQL password." }

$newDbPassword = $null
$newApiKey = $null
$rootToken = $null

Write-Host "[3/3] Waiting for Backend Vault Agent sidecar to render rotated secrets (up to 25s)..." -ForegroundColor Cyan
Start-Sleep -Seconds 20
kubectl rollout restart statefulset/postgres -n app
kubectl rollout status statefulset/postgres -n app --timeout=120s
kubectl rollout status deployment/backend -n app --timeout=120s

Write-Host "`nRotation complete! Verify via: pytest tests/test_05_app_e2e.py -v" -ForegroundColor Green
