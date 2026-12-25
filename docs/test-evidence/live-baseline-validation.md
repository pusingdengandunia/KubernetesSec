# Test Evidence — Live Cluster Baseline Validation

- **Tanggal:** 2026-12-25
- **Cluster:** `k8s-sec-lab` (`kind` 2-node, Kubernetes `v1.37.0`, Calico `v3.29.2`, `ingress-nginx` `v1.12.0`, Vault `1.18.4`)
- **Command:** `$env:REQUIRE_LIVE_CLUSTER="1"; python -m pytest tests/ -v --tb=short`

## Perbaikan Saat Live Bring-Up

1. **`scripts/01-create-cluster.ps1`:** Menggunakan `cmd /c "kind get clusters 2>nul"` agar Windows PowerShell 5.1 tidak menghentikan skrip saat `kind` menulis `"No kind clusters found."` ke `stderr`.
2. **`scripts/04-bootstrap-vault.ps1`:**
   - Menambahkan helper `Get-VaultStatusJson` (`cmd /c ... 2>nul`) dan `Assert-LastExit`.
   - Mengganti `kubectl cp` dengan pengiriman policy HCL via **pure-ASCII base64** (`printf '%s' ... | base64 -d | vault policy write ... -`) untuk menghindari bug `NativeCommandError` & `At 1:1: illegal char` (BOM/encoding PowerShell 5.1).
   - Menjadikan langkah *KV seed* idempotent (skip bila secret sudah ada agar password DB tidak desync).
3. **`tests/test_04_secrets_vault.py`:** Menyesuaikan `--duration=5m` menjadi `--duration=10m` karena API Kubernetes `TokenRequest` menolak durasi < 10 menit.

## Hasil Live Pod Status (`app` & `vault`)

- `vault-0`: `1/1 Running` (`Initialized: true`, `Sealed: false`, Raft `active`)
- `postgres-0`: `1/1 Running`
- `backend-56dc465f7c-6gbxl`: `2/2 Running` (FastAPI + Vault Agent sidecar)
- `frontend-7b77b7ff98-57lfk`: `1/1 Running`

## Hasil Automated Security Tests (`48/48 PASSED`)

- `tests/test_01_static_hygiene.py`: **9 PASSED** (run pertama)
- `tests/test_02_network_policies.py`: **9 PASSED** (run pertama)
  - `Frontend -> Backend:8000` ALLOW, `Backend -> PostgreSQL:5432` ALLOW, `Backend -> Vault:8200` ALLOW, `DNS` ALLOW
  - `Frontend -> PostgreSQL:5432` DENY, `Frontend -> Vault:8200` DENY
  - `Unauthorized -> Backend / PostgreSQL / Vault` DENY
- `tests/test_03_rbac.py`: **21 PASSED** (run pertama)
- `tests/test_04_secrets_vault.py`: **5 PASSED** (4 passed di run pertama; 1 diperbaiki `--duration=10m` lalu **5 passed in 2.12s**)
- `tests/test_05_app_e2e.py`: **4 PASSED** (run pertama)
  - `http://localhost:8080/api/status`, CRUD `/api/items`, `/api/external-check` (401/401/200), dan log redaction check lulus.

*(Run pertama: `47 passed, 1 failed in 43.20s`; verifikasi ulang modul `test_04_secrets_vault.py`: `5 passed in 2.12s`.)*
