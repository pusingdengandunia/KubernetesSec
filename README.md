# Kubernetes Security & Secrets Management Platform

Platform lab Kubernetes berbasis prinsip **Zero-Trust Networking**, **Secrets Management (HashiCorp Vault)**, dan **Role-Based Access Control (RBAC)** yang dapat diuji dan diaudit secara terukur.

> **Status:** Stage 1 Baseline (`v1.0-baseline`) — seluruh manifest, aplikasi, skrip bootstrap, dokumentasi, dan suite pengujian otomatis telah disiapkan. Lihat [baseline-record.md](docs/baseline-record.md) untuk status validasi aktual di mesin lokal.

## Pilar Keamanan Utama

1. **Zero-Trust Networking (`FR-02`)** — Default-deny ingress & egress pada namespace `app` dan `vault`, ditambah explicit allow berbasis label & port (ditegakkan oleh **Calico CNI**).
2. **Secrets Management (`FR-03`)** — **HashiCorp Vault** (standalone Raft, bukan mode `-dev`), `init`/`unseal` manual, audit device aktif, Kubernetes Auth dengan Projected ServiceAccount Token, dan **Vault Agent Sidecar** yang merender kredensial ke `tmpfs` (`emptyDir: { medium: Memory }`). Nol hardcoded credentials dan nol static app `Secret` di repository.
3. **Kubernetes RBAC (`FR-04`)** — `ServiceAccount` khusus per workload (`automountServiceAccountToken: false` default) dan pemisahan role `namespace-admin`, `developer`, serta `readonly-auditor`.
4. **Automated Security Validation (`FR-05`)** — Suite `pytest` untuk static hygiene (offline) serta live tests NetworkPolicy, RBAC, Vault access control, dan end-to-end app.

## Struktur Direktori

```text
k8s-sec-platform/
├── cluster/          # kind config + kube-apiserver audit policy
├── app/
│   ├── frontend/     # Nginx unprivileged reverse proxy + UI
│   └── backend/      # Python FastAPI + psycopg3 + log redaction
├── manifests/
│   ├── base/         # Namespaces, Postgres, Backend, Frontend, Services, Ingress, Vault
│   ├── security/
│   │   ├── network-policies/
│   │   ├── rbac/
│   │   └── vault/    # HCL policies & Vault Agent config (tanpa secrets)
│   └── monitoring/   # Rencana observabilitas opsional (Level 3)
├── scripts/          # Bootstrap, Vault init/unseal, RBAC kubeconfigs, rotation, teardown
├── tests/            # Automated pytest suite (offline + live)
└── docs/             # Architecture, ADR, baseline record, guides, test evidence
```

## Quick Start

Lihat panduan lengkap di [docs/installation-guide.md](docs/installation-guide.md). Ringkasan urutan eksekusi (PowerShell):

```powershell
# 1. Jalankan pengujian statis (offline, sebelum cluster aktif)
pytest tests/test_01_static_hygiene.py -v

# 2. Pastikan Docker Desktop berjalan, lalu bootstrap cluster + Calico + Ingress
.\scripts\01-create-cluster.ps1

# 3. Build dan load image Frontend & Backend ke kind
.\scripts\02-build-and-load.ps1

# 4. Deploy Namespaces, RBAC, Vault
.\scripts\03-deploy-baseline.ps1

# 5. Init/unseal Vault, aktifkan audit log & Kubernetes Auth, isi secret acak (di luar Git)
.\scripts\04-bootstrap-vault.ps1

# 6. Deploy Database, Backend, Frontend, Ingress, dan NetworkPolicies
.\scripts\05-deploy-app-and-policies.ps1

# 7. Jalankan seluruh automated security test suite
pytest tests/ -v

# Jalankan otomasi keseluruhan
cd <root project>
.\run-all.ps1
```

## Dokumentasi

- [Architecture Documentation](docs/architecture.md)
- [ADR-001: Baseline Stack Decisions](docs/adr/ADR-001-baseline-stack.md)
- [Baseline Record](docs/baseline-record.md)
- [Installation Guide](docs/installation-guide.md)
- [Configuration Guide](docs/configuration-guide.md)
- [Static Validation Evidence](docs/test-evidence/static-validation.md)
- [Testing Guide](tests/README.md)

## Referensi Resmi

- [Kubernetes Network Policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Kubernetes RBAC Authorization](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)
- [Kubernetes Auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)
- [HashiCorp Vault Kubernetes Auth](https://developer.hashicorp.com/vault/docs/auth/kubernetes)
- [HashiCorp Vault Agent](https://developer.hashicorp.com/vault/docs/agent-and-proxy/agent)
- [Calico Network Policy](https://docs.tigera.io/calico/latest/network-policy/)
