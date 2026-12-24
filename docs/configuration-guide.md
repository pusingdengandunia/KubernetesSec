# Configuration Guide

Penjelasan konfigurasi penting dan alasan keamanannya agar mudah direview dan dimodifikasi.

## 1. Cluster & Audit Logging ([kind-config.yaml](../cluster/kind-config.yaml), [audit-policy.yaml](../cluster/audit-policy.yaml))
- `disableDefaultCNI: true`: Wajib di `kind` karena `kindnet` tidak menegakkan `NetworkPolicy`.
- `audit-policy-file`: Menggunakan level **`Metadata`** untuk `secrets` dan `configmaps`. Jika memakai `RequestResponse`, isi secret (base64) justru ikut bocor ke file audit log!
- `extraPortMappings`: Port `80` control-plane dipetakan ke `localhost:8080` agar tidak butuh privilege port 80 di Windows.

## 2. Hardening Workload (`manifests/base/*.yaml`)
- **Pod Security Admission `restricted`**: Ditegakkan pada namespace `app` dan `vault` (`pod-security.kubernetes.io/enforce: restricted`).
- **`runAsNonRoot: true` + `readOnlyRootFilesystem: true` + `capabilities.drop: ["ALL"]`**: Membatasi dampak jika container berhasil dieksploitasi (RCE tidak mendapat root atau write ke filesystem sistem).
- **`automountServiceAccountToken: false`**: Menonaktifkan auto-mount token K8s API pada Pod yang tidak membutuhkannya (`frontend`), serta menggantinya dengan **Projected ServiceAccount Token** ber-audience `vault` & TTL 10 menit pada `backend` dan `postgres`.

## 3. Vault Agent Sidecar & `tmpfs`
- `emptyDir: { medium: Memory }`: Secret ditulis ke RAM (`tmpfs`), bukan disk container.
- `perms = "0440"` dengan `fsGroup: 1000`: Hanya proses pemilik (`vault` UID `100`) dan grup bersama (`1000`, termasuk `backend` UID `10001` & `postgres` UID `999`) yang bisa membaca file.
- `static_secret_render_interval = "15s"`: Sidecar `backend` memantau perubahan KV v2 setiap 15 detik.
- **Catatan rotasi PostgreSQL:** `POSTGRES_PASSWORD_FILE` hanya dibaca saat inisialisasi pertama `PGDATA`. Oleh karena itu, `07-rotate-secrets.ps1` juga menjalankan `ALTER USER appuser WITH PASSWORD ...` melalui `stdin` `psql` agar password live di DB ikut sinkron dengan Vault.

## 4. NetworkPolicy (`manifests/security/network-policies/`)
- **Default-Deny dulu, baru Explicit Allow:** `NetworkPolicy` bersifat *additive* (OR logic). Tanpa `default-deny-all`, seluruh trafik diizinkan secara implisit.
- **DNS Egress (`allow-dns-egress`):** Dibatasi ketat hanya ke namespace `kube-system` dan pod `k8s-app: kube-dns` pada port 53 UDP/TCP.
- **Vault TokenReview Egress:** Dibuat dinamis oleh `05-deploy-app-and-policies.ps1` untuk mencocokkan *pre-DNAT* (`Service ClusterIP:443`) dan *post-DNAT* (`control-plane IP:6443`) tanpa membuka `0.0.0.0/0`.

## 5. Security Note pada Skrip Bootstrap
- `04-bootstrap-vault.ps1` dan `07-rotate-secrets.ps1` mengoper `$rootToken` melalui `env VAULT_TOKEN=...` pada `kubectl exec` untuk kesederhanaan lab. Di lingkungan kerja, hindari pemakaian root token berkelanjutan: buat admin/CI token berumur pendek dan cabut (`revoke-self`) root token setelah bootstrap selesai.
