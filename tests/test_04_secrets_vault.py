"""Live HashiCorp Vault access control & audit logging tests (FR-03)."""

from __future__ import annotations

import json

from conftest import APP_NS, REPO_ROOT, VAULT_NS, kubectl


def test_vault_initialized_and_unsealed(require_cluster: None) -> None:
    res = kubectl("exec", "-n", VAULT_NS, "vault-0", "--", "vault", "status", "-format=json", timeout=15)
    assert res.returncode == 0, f"Vault status failed: {res.stderr}"
    status = json.loads(res.stdout)
    assert status["initialized"] is True
    assert status["sealed"] is False


def test_backend_vault_secrets_rendered_to_tmpfs(require_cluster: None) -> None:
    res = kubectl(
        "exec", "-n", APP_NS, "deploy/backend", "-c", "backend", "--",
        "sh", "-c", "test -s /vault/secrets/db_password && test -s /vault/secrets/api_key && df -T /vault/secrets | tail -1",
        timeout=15,
    )
    assert res.returncode == 0, f"Expected Vault secrets present on tmpfs: {res.stderr}"
    assert "tmpfs" in res.stdout.lower(), f"Expected tmpfs mount for secrets, got: {res.stdout}"


def test_frontend_sa_rejected_by_vault(require_cluster: None) -> None:
    # Mint a short-lived token for frontend-sa with audience=vault (K8s minimum TokenRequest duration is 10m)
    tok_res = kubectl("create", "token", "frontend-sa", "-n", APP_NS, "--audience=vault", "--duration=10m", timeout=15)
    assert tok_res.returncode == 0, tok_res.stderr
    jwt = tok_res.stdout.strip()

    login_res = kubectl(
        "exec", "-n", VAULT_NS, "vault-0", "--",
        "vault", "write", "auth/kubernetes/login", "role=backend-role", f"jwt={jwt}",
        timeout=15,
    )
    assert login_res.returncode != 0, "SECURITY FAILURE: frontend-sa authenticated to Vault backend-role!"


def test_vault_audit_log_active_and_redacted(require_cluster: None) -> None:
    res = kubectl("exec", "-n", VAULT_NS, "vault-0", "--", "tail", "-n", "10", "/vault/audit/audit.log", timeout=15)
    assert res.returncode == 0 and res.stdout.strip(), "Vault audit log is missing or empty"
    for line in res.stdout.strip().splitlines():
        entry = json.loads(line)
        assert "type" in entry and "request" in entry
        # HMAC hashing must be enabled by Vault audit device (values begin with hmac-sha256:)
        raw = json.dumps(entry)
        if '"password"' in raw or '"api_key"' in raw:
            assert "hmac-sha256:" in raw, "SECURITY FAILURE: unhashed secret detected in Vault audit log!"


def test_k8s_api_audit_log_exists(require_cluster: None) -> None:
    audit_file = REPO_ROOT / "cluster" / "audit-logs" / "audit.log"
    assert audit_file.is_file() and audit_file.stat().st_size > 0, (
        f"Expected Kubernetes API audit log at {audit_file}"
    )
