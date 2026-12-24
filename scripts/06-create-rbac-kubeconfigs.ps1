$ErrorActionPreference = "Stop"

$OutDir = Join-Path $env:USERPROFILE ".k8s-sec-lab\kubeconfigs"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$Personas = @(
    @{ Name = "lab-admin"; SA = "ns-admin-sa" },
    @{ Name = "lab-developer"; SA = "developer-sa" },
    @{ Name = "lab-auditor"; SA = "auditor-sa" }
)

$ClusterName = kubectl config view --minify -o jsonpath='{.clusters[0].name}'
$Server = kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}'
$CaData = kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}'

foreach ($p in $Personas) {
    $token = kubectl create token $p.SA -n app --duration=2h
    if ($LASTEXITCODE -ne 0) { throw "Failed to mint short-lived token for $($p.SA)." }
    $kcPath = Join-Path $OutDir "$($p.Name).kubeconfig"

    $yaml = @"
apiVersion: v1
kind: Config
clusters:
- name: $ClusterName
  cluster:
    certificate-authority-data: $CaData
    server: $Server
contexts:
- name: $($p.Name)-context
  context:
    cluster: $ClusterName
    namespace: app
    user: $($p.Name)
current-context: $($p.Name)-context
users:
- name: $($p.Name)
  user:
    token: $token
"@
    Set-Content -Path $kcPath -Value $yaml -Encoding utf8
    Write-Host "Created short-lived kubeconfig (2h TTL) outside repo: $kcPath" -ForegroundColor Green
}

Write-Host "`nTest example:" -ForegroundColor Cyan
Write-Host "  kubectl --kubeconfig `"$OutDir\lab-developer.kubeconfig`" get pods -n app      # ALLOW"
Write-Host "  kubectl --kubeconfig `"$OutDir\lab-developer.kubeconfig`" get secrets -n app   # DENY (403)"
Write-Host "  kubectl --kubeconfig `"$OutDir\lab-auditor.kubeconfig`" delete deploy backend -n app # DENY (403)"
