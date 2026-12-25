$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$AuditDir = Join-Path $Root "cluster\audit-logs"
$KindConfig = Join-Path $Root "cluster\kind-config.yaml"

Write-Host "[1/5] Ensuring Docker daemon is reachable..." -ForegroundColor Cyan
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker daemon is not running. Start Docker Desktop first, then re-run this script."
}

New-Item -ItemType Directory -Force -Path $AuditDir | Out-Null

Write-Host "[2/5] Creating kind cluster 'k8s-sec-lab' (disableDefaultCNI=true + API Audit Logging)..." -ForegroundColor Cyan
$existing = @(cmd /c "kind get clusters 2>nul") | ForEach-Object { $_.Trim() } | Where-Object { $_ }
if ($existing -contains "k8s-sec-lab") {
    Write-Host "Cluster 'k8s-sec-lab' already exists. Skipping creation." -ForegroundColor Yellow
} else {
    Push-Location (Join-Path $Root "cluster")
    try {
        kind create cluster --config $KindConfig --wait 90s
        if ($LASTEXITCODE -ne 0) { throw "kind create cluster failed." }
    } finally {
        Pop-Location
    }
}

Write-Host "[3/5] Installing Calico CNI v3.29.2 (enforces NetworkPolicy)..." -ForegroundColor Cyan
kubectl apply -f https://raw.githubusercontent.com/projectcalico/calico/v3.29.2/manifests/calico.yaml
if ($LASTEXITCODE -ne 0) { throw "Failed to install Calico manifest." }

Write-Host "Waiting for Calico node & kube-controllers..." -ForegroundColor Cyan
kubectl rollout status daemonset/calico-node -n kube-system --timeout=240s
kubectl rollout status deployment/calico-kube-controllers -n kube-system --timeout=180s

Write-Host "[4/5] Waiting for all Kubernetes nodes to become Ready..." -ForegroundColor Cyan
kubectl wait --for=condition=Ready nodes --all --timeout=180s

Write-Host "[5/5] Installing ingress-nginx controller for kind..." -ForegroundColor Cyan
kubectl apply -f https://raw.githubusercontent.com/kubernetes/ingress-nginx/controller-v1.12.0/deploy/static/provider/kind/deploy.yaml
if ($LASTEXITCODE -ne 0) { throw "Failed to install ingress-nginx." }
kubectl rollout status deployment/ingress-nginx-controller -n ingress-nginx --timeout=240s

Write-Host "`nCluster ready! Current node status:" -ForegroundColor Green
kubectl get nodes -o wide
