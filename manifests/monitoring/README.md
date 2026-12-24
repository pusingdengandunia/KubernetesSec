# Monitoring (Prometheus & Grafana) — Deferred to Stage 4 (Level 3)

Baseline v1.0 mengutamakan **Kubernetes API Audit Logging** (`cluster/audit-policy.yaml`) dan **Vault File Audit Device** (`/vault/audit/audit.log`) agar tetap memenuhi kebutuhan auditabilitas PRD tanpa memicu tekanan RAM pada host lab (~11.7 GB total RAM).

Saat host memiliki RAM memadai atau di Stage 4 (Level 3 Engineering Optimization), direktori ini akan menampung:
- Namespace `monitoring` dengan `default-deny` NetworkPolicy.
- Konfigurasi Prometheus ringan (retention pendek) yang hanya diizinkan melakukan scrape metrik tertentu.
- Dashboard Grafana untuk kesehatan Pod, Vault seal status, dan metrik HTTP Backend.
