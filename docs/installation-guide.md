# Installation Guide (Windows PowerShell)

## Prasyarat

- **Docker Desktop** aktif & berjalan (WSL2 backend).
- **Tools CLI:** `docker`, `kubectl`, `kind`, `python` (3.11+ dengan `pytest`, `PyYAML`, `requests`).
- **RAM:** Minimal ~3–4 GB RAM kosong direkomendasikan saat menjalankan cluster `kind` + Calico + Vault + Postgres + 3-tier app.

## Langkah Deployment Baseline

Jalankan seluruh perintah dari direktori root project `d:\ASPRAK\CLOUD\k8s-sec-platform\`:

### 1. Validasi Statis (Offline)
```powershell
pytest tests/test_01_static_hygiene.py -v
```

### 2. Nyalakan Docker Desktop & Buat Cluster (`kind` + Calico + `ingress-nginx`)
```powershell
.\scripts\01-create-cluster.ps1
```
Skrip ini:
- Membuat cluster `k8s-sec-lab` (`disableDefaultCNI: true` + `kube-apiserver` metadata audit logging ke `cluster\audit-logs\audit.log`).
- Memasang **Calico v3.29.2** untuk menegakkan `NetworkPolicy`.
- Memasang **ingress-nginx** khusus `kind` (host port `localhost:8080` → container port 80).

### 3. Build & Load Image Aplikasi
```powershell
.\scripts\02-build-and-load.ps1
```

### 4. Deploy Namespaces, RBAC, dan Vault
```powershell
.\scripts\03-deploy-baseline.ps1
```

### 5. Bootstrap Vault (Init, Unseal, Audit Log, K8s Auth, Random Secrets)
```powershell
.\scripts\04-bootstrap-vault.ps1
```
Kunci unseal & root token disimpan **di luar Git** pada `$env:USERPROFILE\.k8s-sec-lab\vault-init.json`.

### 6. Terapkan Zero-Trust NetworkPolicies & Deploy 3-Tier App
```powershell
.\scripts\05-deploy-app-and-policies.ps1
```

### 7. (Opsional) Buat Kubeconfig Uji untuk Role RBAC
```powershell
.\scripts\06-create-rbac-kubeconfigs.ps1
```

### 8. Jalankan Seluruh Security Test Suite
```powershell
$env:REQUIRE_LIVE_CLUSTER="1"
pytest tests/ -v
```

### 9. Demo Rotasi Credentials
```powershell
.\scripts\07-rotate-secrets.ps1
```

### 10. Cleanup Cluster
```powershell
.\scripts\teardown.ps1
```

## Troubleshooting Cepat

- **`failed to connect to dockerDesktopLinuxEngine`:** Docker Desktop belum berjalan. Jalankan aplikasi Docker Desktop sampai status *Engine running*.
- **Pod `vault-0` tetap `0/1 Running` (Not Ready):** Normal sebelum `04-bootstrap-vault.ps1` dijalankan (`init` + `unseal`). Cek via `kubectl exec -n vault vault-0 -- vault status`.
- **`vault-agent-init` crash / timeout saat startup `postgres` atau `backend`:** Periksa apakah `vault-allow-k8s-api-egress` memiliki IP `kubernetes` Endpoint yang benar (`kubectl get endpoints kubernetes`). Cek log dengan `kubectl logs -n app deploy/backend -c vault-agent-init`.
- **Semua koneksi timeout setelah `05-deploy-app-and-policies.ps1`:** Periksa label namespace `kube-system` (`kubectl get ns kube-system --show-labels`) dan pastikan pod `calico-node` sehat.
