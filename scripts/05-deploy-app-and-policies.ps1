$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

Write-Host "[1/4] Applying Zero-Trust NetworkPolicies for namespace 'app' and 'vault'..." -ForegroundColor Cyan
kubectl apply -f (Join-Path $Root "manifests\security\network-policies\")

Write-Host "[2/4] Generating least-privilege egress policy for Vault -> Kubernetes API (TokenReview)..." -ForegroundColor Cyan
$ApiClusterIP = kubectl get svc kubernetes -n default -o jsonpath='{.spec.clusterIP}'
$ApiEndpointIP = kubectl get endpoints kubernetes -n default -o jsonpath='{.subsets[0].addresses[0].ip}'
$ApiEndpointPort = kubectl get endpoints kubernetes -n default -o jsonpath='{.subsets[0].ports[0].port}'

$VaultApiNetPol = @"
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: vault-allow-k8s-api-egress
  namespace: vault
spec:
  podSelector:
    matchLabels:
      app.kubernetes.io/name: vault
  policyTypes:
    - Egress
  egress:
    - to:
        - ipBlock:
            cidr: $ApiClusterIP/32
      ports:
        - protocol: TCP
          port: 443
    - to:
        - ipBlock:
            cidr: $ApiEndpointIP/32
      ports:
        - protocol: TCP
          port: $ApiEndpointPort
"@
$VaultApiNetPol | kubectl apply -f -

Write-Host "[3/4] Deploying PostgreSQL, Backend (with Vault Agent sidecar), Frontend, Services, and Ingress..." -ForegroundColor Cyan
kubectl apply -f (Join-Path $Root "manifests\base\01-postgres.yaml")
kubectl apply -f (Join-Path $Root "manifests\base\02-backend.yaml")
kubectl apply -f (Join-Path $Root "manifests\base\03-frontend.yaml")
kubectl apply -f (Join-Path $Root "manifests\base\04-services.yaml")
kubectl apply -f (Join-Path $Root "manifests\base\05-ingress.yaml")

Write-Host "[4/4] Waiting for workloads to become Ready..." -ForegroundColor Cyan
kubectl rollout status statefulset/postgres -n app --timeout=180s
kubectl rollout status deployment/backend -n app --timeout=180s
kubectl rollout status deployment/frontend -n app --timeout=120s

Write-Host "`nApplication & Zero-Trust NetworkPolicies deployed!" -ForegroundColor Green
Write-Host "Access UI via http://localhost:8080 (kind host port mapping -> ingress-nginx)" -ForegroundColor Cyan
kubectl get pods,svc,ingress,networkpolicy -n app
