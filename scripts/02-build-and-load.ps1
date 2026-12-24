$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$ClusterName = "k8s-sec-lab"

Write-Host "[1/2] Building Frontend & Backend container images..." -ForegroundColor Cyan
docker build -t k8s-sec-lab/frontend:1.0.0 (Join-Path $Root "app\frontend")
if ($LASTEXITCODE -ne 0) { throw "Frontend image build failed." }

docker build -t k8s-sec-lab/backend:1.0.0 (Join-Path $Root "app\backend")
if ($LASTEXITCODE -ne 0) { throw "Backend image build failed." }

Write-Host "[2/2] Loading images into kind cluster '$ClusterName'..." -ForegroundColor Cyan
kind load docker-image k8s-sec-lab/frontend:1.0.0 --name $ClusterName
if ($LASTEXITCODE -ne 0) { throw "Failed to load frontend image into kind." }

kind load docker-image k8s-sec-lab/backend:1.0.0 --name $ClusterName
if ($LASTEXITCODE -ne 0) { throw "Failed to load backend image into kind." }

Write-Host "`nImages built and loaded into '$ClusterName'." -ForegroundColor Green
