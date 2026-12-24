# System Architecture Documentation

**Platform:** Kubernetes Security & Secrets Management Platform (`v1.0-baseline`)

## 1. High-Level Architecture

```mermaid
flowchart LR
    User["External User (localhost:8080)"] --> Ingress["ingress-nginx Controller"]

    subgraph Cluster["kind Cluster (k8s-sec-lab) + Calico CNI"]
        subgraph AppNS["Namespace: app (PSS: restricted, Default-Deny NetPol)"]
            FE["Frontend Pod (nginx-unprivileged:8080, SA: frontend-sa)"]
            BE["Backend Pod (FastAPI:8000 + Vault Agent, SA: backend-sa)"]
            DB["PostgreSQL 16 (5432 + Vault Agent init, SA: db-sa)"]
            Probe["Unauthorized Test Pod (Test Only)"]
        end

        subgraph VaultNS["Namespace: vault (PSS: restricted, Default-Deny NetPol)"]
            Vault["HashiCorp Vault 1.18 (Raft + Audit Log, SA: vault-sa)"]
        end

        KubeAPI["kube-apiserver (RBAC + Metadata Audit Log)"]
        DNS["CoreDNS (kube-system:53)"]
    end

    Ingress -->|"ALLOW TCP 8080"| FE
    FE -->|"ALLOW TCP 8000"| BE
    BE -->|"ALLOW TCP 5432"| DB
    BE -->|"ALLOW TCP 8200 (K8s Auth)"| Vault
    DB -->|"ALLOW TCP 8200 (K8s Auth init)"| Vault
    Vault -->|"ALLOW TCP 443/6443 (TokenReview)"| KubeAPI
    AppNS -->|"ALLOW UDP/TCP 53"| DNS
    VaultNS -->|"ALLOW UDP/TCP 53"| DNS

    FE -.->|"DENY"| DB
    FE -.->|"DENY"| Vault
    Probe -.->|"DENY"| BE
    Probe -.->|"DENY"| DB
    Probe -.->|"DENY"| Vault
```

## 2. Alur Komunikasi & Data

### A. Request Aplikasi (External User → Database)
1. User mengakses `http://localhost:8080` → dipetakan `kind` ke `ingress-nginx` (port 80).
2. `ingress-nginx` meneruskan trafik ke `frontend:8080` (diizinkan oleh `02-ingress-to-frontend.yaml`).
3. Browser memuat SPA statis (`index.html`, `app.js`). Saat memanggil `/api/*`, Nginx mem-proxy request ke `backend.app.svc.cluster.local:8000` (diizinkan oleh `03-frontend-to-backend.yaml`).
4. Backend membaca `db_user` dan `db_password` dari `/vault/secrets/` (`tmpfs`), membuka koneksi PostgreSQL ke `postgres.app.svc.cluster.local:5432` (diizinkan oleh `04-backend-to-db.yaml`), lalu menjalankan parameterized SQL query.

### B. Alur Autentikasi & Distribusi Secrets (Vault Agent Sidecar)
1. Pod (`backend` atau `postgres`) menerima **Projected ServiceAccount Token** berumur pendek (`expirationSeconds: 600`, `audience: vault`) di `/var/run/secrets/vault-token/token`.
2. `vault-agent-init` mengirim JWT tersebut ke Vault (`auth/kubernetes/login`) dengan role masing-masing (`backend-role` / `database-role`).
3. Vault memanggil Kubernetes `TokenReview` API menggunakan `vault-sa` (`system:auth-delegator`).
4. Jika identitas cocok (`namespace=app`, `sa=backend-sa` atau `db-sa`, `audience=vault`), Vault mengeluarkan short-lived client token dengan policy *least-privilege*.
5. Vault Agent merender secret ke `emptyDir: { medium: Memory }` (`tmpfs`) dengan permission `0440` (shared GID `1000`). Aplikasi utama membaca file tersebut tanpa SDK Vault maupun objek Kubernetes `Secret`.
6. Pada `backend`, sidecar `vault-agent` terus me-refresh secret setiap 15 detik (`static_secret_render_interval = "15s"`).

## 3. Matriks Kontrol Keamanan (PRD Section 6.3 & FR-01..FR-05)

| Source | Destination | Port | Keputusan | Mekanisme Penegak |
| :--- | :--- | :--- | :--- | :--- |
| `ingress-nginx` | `frontend` | 8080/TCP | **ALLOW** | `02-ingress-to-frontend.yaml` |
| `frontend` | `backend` | 8000/TCP | **ALLOW** | `03-frontend-to-backend.yaml` |
| `backend` | `postgres` | 5432/TCP | **ALLOW** | `04-backend-to-db.yaml` |
| `backend`, `postgres` (`vault-access=true`) | `vault` | 8200/TCP | **ALLOW** | `05-workload-to-vault.yaml` + `06-vault-default-deny-allow.yaml` |
| `app`, `vault` | `kube-dns` | 53/UDP,TCP | **ALLOW** | `01-app-allow-dns.yaml`, `06-vault-default-deny-allow.yaml` |
| `vault` | `kube-apiserver` | 443,6443/TCP | **ALLOW** | `vault-allow-k8s-api-egress` (dibuat dinamis di script 05) |
| `frontend` | `postgres` | 5432/TCP | **DENY** | `00-app-default-deny.yaml` |
| `frontend` | `vault` | 8200/TCP | **DENY** | `00-app-default-deny.yaml` + `06-vault-default-deny-allow.yaml` |
| `Unauthorized Pod` | `backend`, `postgres`, `vault` | All | **DENY** | Default-deny + label isolation |

## 4. Matriks RBAC (Least Privilege)

| Identitas | Pods / Logs (`app`) | Patch Deploy (`app`) | Secrets (`app`) | NetPol / RBAC (`app`) | Secrets (`vault`) | ClusterRoles |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `ns-admin-sa` / `lab-admin` | CRUD | CRUD | CRUD | RW | **DENY** | **DENY** |
| `developer-sa` / `lab-developer` | Read | Update/Patch | **DENY** | **DENY** | **DENY** | **DENY** |
| `auditor-sa` / `lab-auditor` | Read | **DENY** | **DENY** | Read | **DENY** | Read |
| `frontend-sa` / `backend-sa` / `db-sa` | **DENY** | **DENY** | **DENY** | **DENY** | **DENY** | **DENY** |
| `vault-sa` (`vault`) | — | — | — | — | — | `system:auth-delegator` (TokenReview only) |
