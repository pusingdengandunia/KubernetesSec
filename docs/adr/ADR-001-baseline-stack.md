# ADR-001: Baseline Technology Stack & Security Architecture Decisions

- **Status:** Accepted (Baseline v1.0)
- **Date:** 2026-12-24
- **Context:** PRD [Kubernetes_Security_Secrets_Management_PRD.pdf](file:///d:/ASPRAK/CLOUD/SecuringK8s/Kubernetes_Security_Secrets_Management_PRD.pdf) v1.0, host Windows dengan RAM ~11.7 GB (WSL2 dialokasikan ~5.6 GiB), `docker`, `kubectl v1.34.1`, `kind v0.33.0`, dan `python 3.13` (`pytest`, `PyYAML`, `requests`) sudah terpasang; `helm`, `k3d`, dan `minikube` belum terpasang.

## Keputusan Utama

| Area | Pilihan Baseline | Alternatif | Alasan Pemilihan |
| :--- | :--- | :--- | :--- |
| **Cluster Runtime** | **`kind` (1 control-plane + 1 worker)** | `k3s` (WSL2), `Minikube` | `kind v0.33.0` sudah terpasang di mesin host, mendukung `disableDefaultCNI: true`, konfigurasi deklaratif `kube-apiserver` Audit Log via `extraMounts`, dan isolasi multi-node untuk pengujian NetworkPolicy antar-node. *Catatan:* k3s tetap opsi alternatif ringan (~500 MB) jika ingin berpindah dari Docker Desktop di iterasi berikutnya. |
| **CNI Plugin** | **Calico (v3.29.x)** | Cilium, Flannel+kube-router | `kindnet` bawaan `kind` **tidak** menegakkan `NetworkPolicy`. Calico stabil pada berbagai versi kernel WSL2, relatif hemat RAM dibanding Cilium+Hubble, dan dapat dipasang via manifest YAML resmi tanpa `helm`. |
| **Secrets Management** | **HashiCorp Vault 1.18 (Standalone Raft, bukan `-dev`)** | Sealed Secrets, Vault `-dev` | PRD menuntut akses berbasis identitas, audit akses, dan dukungan rotasi kredensial (`FR-03`). Mode `-dev` sengaja dihindari karena auto-unseal in-memory dan root token statis menyembunyikan risiko operasional nyata. |
| **Secret Delivery ke Pod** | **Vault Agent Sidecar + Projected SA Token → `tmpfs` (`emptyDir: Memory`)** | Vault Agent Injector (webhook), Secrets Store CSI | Tidak membutuhkan mutating webhook tambahan maupun `helm`, mengurangi failure domain & konsumsi RAM, serta tidak membuat objek Kubernetes `Secret` statis di namespace `app`. Aplikasi tetap agnostic terhadap SDK Vault. |
| **Aplikasi 3-Tier** | **Nginx Unprivileged → Python FastAPI (`psycopg3`) → PostgreSQL 16 Alpine** | Flask, Node.js | Minimal, mudah dibaca, mendukung non-root secara native, dan Postgres mendukung `POSTGRES_PASSWORD_FILE` sehingga password DB tidak perlu masuk environment variable container. |
| **Monitoring & Audit** | **Core: K8s API Audit Log + Vault File Audit Device**; **Deferred: Prometheus & Grafana** | Full `kube-prometheus-stack` sejak awal | Host hanya memiliki ~11.7 GB RAM total (~1.3 GB free saat pengecekan awal). Memaksakan Prometheus + Grafana + Alertmanager berisiko menyebabkan OOM/eviction. Observabilitas metrik dicatat sebagai kandidat optimasi Stage 4 (Level 3). |

## Utang Teknis (Known Baseline Limitations)

1. **TLS Internal Vault (HTTP pada Lab Network):** Baseline Vault menggunakan HTTP (`tls_disable = 1`) di dalam jaringan cluster agar setup bootstrap tidak rumit dengan self-signed CA. Trafik antara Pod → Vault hanya dilindungi isolasi NetworkPolicy + Projected JWT token. **Kandidat upgrade Stage 4 Level 2:** aktifkan TLS dengan internal CA/cert-manager.
2. **Database Credentials Statis di KV v2 (siap untuk Dynamic):** Baseline menggunakan KV v2 (`secret/data/app/database` & `secret/data/app/backend`) dengan skrip rotasi (`07-rotate-secrets.ps1`). **Kandidat upgrade Stage 4 Level 2:** aktifkan Vault **Database Secrets Engine** untuk kredensial dinamis ber-TTL pendek per lease.
3. **Unseal Keys di Disk Lokal (Luar Git):** Untuk lab single-user, `04-bootstrap-vault.ps1` menyimpan kunci init di `~/.k8s-sec-lab/` (di luar repo Git). Di produksi wajib memakai KMS auto-unseal atau split key custody (Shamir).
4. **Encryption at Rest untuk etcd:** Tidak diaktifkan pada lab `kind` baseline; karena kredensial aplikasi tidak disimpan sebagai objek Kubernetes `Secret`, dampaknya berkurang namun token bootstrap & metadata tetap bergantung pada akses API server dan node host.
5. **Single-Replica Vault & Postgres:** Bukan desain High Availability (sesuai *Out of Scope* PRD).
