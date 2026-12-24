# Test Evidence — Offline Static Validation (`v1.0-baseline`)

- **Tanggal:** 2026-12-24
- **Command:** `python -m pytest tests/ -v --tb=short`
- **Status Docker Daemon:** Stopped (sehingga 39 live cluster tests di-skip secara transparan — belum diklaim lulus).

## Hasil Pytest

- `tests/test_01_static_hygiene.py`: **9 PASSED** (0.38s)
  - `test_cluster_yaml_parses_cleanly` — PASSED
  - `test_kind_disables_default_cni_and_enables_audit` — PASSED
  - `test_backend_python_compiles` — PASSED
  - `test_zero_hardcoded_credentials_in_repo` — PASSED
  - `test_no_plaintext_k8s_secret_objects_in_manifests` — PASSED
  - `test_namespaces_enforce_restricted_pod_security` — PASSED
  - `test_workloads_are_hardened` — PASSED
  - `test_default_deny_network_policies_exist` — PASSED
  - `test_rbac_least_privilege_for_developer_and_auditor` — PASSED
- `tests/test_02_network_policies.py` (9 tests) — **SKIPPED** (cluster unreachable)
- `tests/test_03_rbac.py` (21 tests) — **SKIPPED** (cluster unreachable)
- `tests/test_04_secrets_vault.py` (5 tests) — **SKIPPED** (cluster unreachable)
- `tests/test_05_app_e2e.py` (4 tests) — **SKIPPED** (cluster unreachable)

**Total:** `9 passed, 39 skipped in 1.48s`

## Hasil Syntax Check Skrip PowerShell (`[System.Management.Automation.Language.Parser]::ParseFile`)

- `01-create-cluster.ps1` — `[OK]`
- `02-build-and-load.ps1` — `[OK]`
- `03-deploy-baseline.ps1` — `[OK]`
- `04-bootstrap-vault.ps1` — `[OK]`
- `05-deploy-app-and-policies.ps1` — `[OK]`
- `06-create-rbac-kubeconfigs.ps1` — `[OK]`
- `07-rotate-secrets.ps1` — `[OK]`
- `teardown.ps1` — `[OK]`

## Langkah Berikutnya untuk Mengubah Status Live Tests

1. Jalankan **Docker Desktop** hingga daemon berstatus *running* (perhatikan sisa RAM host — tutup aplikasi berat bila diperlukan karena total RAM ~11.7 GB).
2. Eksekusi `.\scripts\01-create-cluster.ps1` s/d `.\scripts\05-deploy-app-and-policies.ps1`.
3. Jalankan `$env:REQUIRE_LIVE_CLUSTER="1"; python -m pytest tests/ -v`.
