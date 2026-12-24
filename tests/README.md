# Automated Security Testing Suite

Suite ini menggunakan `pytest` untuk memvalidasi postur keamanan secara repeatable sesuai KPI PRD (`FR-05`).

## Cara Menjalankan

```powershell
# 1. Static hygiene & manifest audit (OFFLINE — selalu bisa dijalankan tanpa cluster)
pytest tests/test_01_static_hygiene.py -v

# 2. Live cluster tests (WAJIB setelah cluster, Vault, aplikasi, dan NetworkPolicy aktif)
pytest tests/ -v
```

Test live (`test_02` s/d `test_05`) akan otomatis di-`skip` jika cluster Kubernetes `k8s-sec-lab` tidak dapat dijangkau, atau gagal secara eksplisit bila Anda mengatur `$env:REQUIRE_LIVE_CLUSTER="1"`.
