"""Live Kubernetes RBAC Allow/Deny matrix tests (FR-04)."""

from __future__ import annotations

import pytest

from conftest import APP_NS, VAULT_NS, kubectl


def _can_i(sa: str, verb: str, resource: str, namespace: str | None = APP_NS) -> bool:
    cmd = ["auth", "can-i", verb, resource, f"--as=system:serviceaccount:{APP_NS}:{sa}"]
    if namespace:
        cmd.extend(["-n", namespace])
    res = kubectl(*cmd, timeout=15)
    return res.stdout.strip().lower() == "yes"


@pytest.mark.parametrize(
    "sa,verb,resource,namespace,expected",
    [
        # Namespace Admin (scoped to app, NOT cluster-admin / vault)
        ("ns-admin-sa", "create", "deployments", APP_NS, True),
        ("ns-admin-sa", "get", "secrets", APP_NS, True),
        ("ns-admin-sa", "get", "secrets", VAULT_NS, False),
        ("ns-admin-sa", "create", "clusterroles", None, False),
        # Developer
        ("developer-sa", "get", "pods", APP_NS, True),
        ("developer-sa", "get", "pods/log", APP_NS, True),
        ("developer-sa", "patch", "deployments", APP_NS, True),
        ("developer-sa", "get", "secrets", APP_NS, False),
        ("developer-sa", "delete", "deployments", APP_NS, False),
        ("developer-sa", "create", "networkpolicies", APP_NS, False),
        ("developer-sa", "create", "rolebindings", APP_NS, False),
        ("developer-sa", "create", "pods/exec", APP_NS, False),
        # Read-Only Auditor
        ("auditor-sa", "list", "pods", APP_NS, True),
        ("auditor-sa", "list", "networkpolicies", APP_NS, True),
        ("auditor-sa", "list", "namespaces", None, True),
        ("auditor-sa", "get", "secrets", APP_NS, False),
        ("auditor-sa", "delete", "pods", APP_NS, False),
        ("auditor-sa", "create", "deployments", APP_NS, False),
        # Workload ServiceAccounts
        ("frontend-sa", "get", "secrets", APP_NS, False),
        ("backend-sa", "get", "secrets", APP_NS, False),
        ("db-sa", "delete", "pods", APP_NS, False),
    ],
)
def test_rbac_matrix(
    require_cluster: None,
    sa: str,
    verb: str,
    resource: str,
    namespace: str | None,
    expected: bool,
) -> None:
    actual = _can_i(sa, verb, resource, namespace)
    assert actual is expected, (
        f"RBAC mismatch for {sa}: {verb} {resource} (ns={namespace}) expected={expected}, actual={actual}"
    )
