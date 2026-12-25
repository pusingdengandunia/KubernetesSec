# Baseline Record (`v1.0-baseline`)

Dokumen ini menjadi titik acuan (*snapshot baseline*) sebelum masuk ke Stage 3 (Simulation) dan Stage 4 (Optimization) agar setiap perubahan dapat dibandingkan dan di-rollback.

- **Tanggal:** 2026-12-24
- **Tag/Versi:** `v1.0-baseline`
- **Host Baseline:** Windows, ~11.7 GB RAM total (~1.3 GB free saat pengecekan awal), WSL2 kernel `6.6.87.1-microsoft-standard-WSL2` (`5.6 GiB` cap).
- **Tools Terdeteksi:** `docker` (Docker Desktop, daemon **stopped** saat build baseline), `kubectl v1.34.1`, `kind v0.33.0`, `git`, `python 3.13` (`pytest 9.0.2`, `PyYAML 6.0.3`, `requests 2.32.4`).

## Inventaris Komponen Baseline

| Komponen | Lokasi | Versi / Image |
| :--- | :--- | :--- |
| Cluster Config | `cluster/kind-config.yaml`, `cluster/audit-policy.yaml` | `kind` 2-node (`control-plane` + `worker`) |
| CNI | `scripts/01-create-cluster.ps1` | Calico `v3.29.2` |
| Ingress Controller | `scripts/01-create-cluster.ps1` | `ingress-nginx` `v1.12.0` (`kind` static) |
| Secrets Manager | `manifests/base/06-vault.yaml` | `hashicorp/vault:1.18.4` (Standalone Raft) |
| Database | `manifests/base/01-postgres.yaml` | `postgres:16-alpine` |
| Backend API | `app/backend/`, `manifests/base/02-backend.yaml` | `k8s-sec-lab/backend:1.0.0` (`python:3.12-slim`) |
| Frontend UI | `app/frontend/`, `manifests/base/03-frontend.yaml` | `k8s-sec-lab/frontend:1.0.0` (`nginxinc/nginx-unprivileged:1.27-alpine`) |
| Network Policies | `manifests/security/network-policies/` | 7 YAML files + dynamic `vault-allow-k8s-api-egress` |
| RBAC | `manifests/security/rbac/` | 7 SAs, 3 Roles, 1 ClusterRole, 4 Bindings + `system:auth-delegator` |

## Status Validasi Baseline

| Kategori Test | Status | Evidence |
| :--- | :--- | :--- |
| Offline Static Hygiene (`test_01_static_hygiene.py`) | **9/9 PASSED** | [static-validation.md](test-evidence/static-validation.md) |
| Live Cluster & CNI (`test_02_network_policies.py`) | **9/9 PASSED** | [live-baseline-validation.md](test-evidence/live-baseline-validation.md) |
| Live RBAC Matrix (`test_03_rbac.py`) | **21/21 PASSED** | [live-baseline-validation.md](test-evidence/live-baseline-validation.md) |
| Live Vault Secrets & Audit (`test_04_secrets_vault.py`) | **5/5 PASSED** | [live-baseline-validation.md](test-evidence/live-baseline-validation.md) |
| Live E2E & Log Redaction (`test_05_app_e2e.py`) | **4/4 PASSED** | [live-baseline-validation.md](test-evidence/live-baseline-validation.md) |

## Known Limitations / Backlog Optimasi Stage 4

1. Vault memakai HTTP internal (`tls_disable = 1`) — upgrade ke TLS CA internal di Level 2.
2. Kredensial DB masih KV v2 statis dengan rotasi script — upgrade ke Vault Dynamic Database Secrets Engine di Level 2.
3. Root token Vault belum di-revoke pasca-bootstrap — buat admin policy token + revoke root di Level 2.
4. Prometheus + Grafana ditunda ke Level 3 karena batasan RAM host saat ini.
