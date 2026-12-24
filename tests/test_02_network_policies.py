"""Live Zero-Trust NetworkPolicy verification tests (PRD Section 6.3)."""

from __future__ import annotations

import pytest

from conftest import APP_NS, kubectl


def _tcp_probe(namespace: str, pod: str, host: str, port: int, timeout_sec: float = 3.0) -> bool:
    code = (
        f"import socket, sys; "
        f"s = socket.socket(); s.settimeout({timeout_sec}); "
        f"res = s.connect_ex(('{host}', {port})); s.close(); "
        f"sys.exit(0 if res == 0 else 1)"
    )
    res = kubectl("exec", "-n", namespace, pod, "--", "python", "-c", code, timeout=20)
    return res.returncode == 0


def _dns_probe(namespace: str, pod: str, hostname: str) -> bool:
    code = f"import socket, sys; socket.gethostbyname('{hostname}')"
    res = kubectl("exec", "-n", namespace, pod, "--", "python", "-c", code, timeout=15)
    return res.returncode == 0


def test_allowed_frontend_to_backend(require_cluster: None) -> None:
    res = kubectl(
        "exec", "-n", APP_NS, "deploy/frontend", "--",
        "wget", "-qO-", "--timeout=4", "http://backend.app.svc.cluster.local:8000/healthz",
        timeout=20,
    )
    assert res.returncode == 0, f"Expected Frontend -> Backend ALLOW, got stderr: {res.stderr}"


def test_allowed_backend_to_database(require_cluster: None) -> None:
    assert _tcp_probe(APP_NS, "deploy/backend", "postgres.app.svc.cluster.local", 5432), (
        "Expected Backend -> PostgreSQL:5432 ALLOW"
    )


def test_allowed_backend_to_vault(require_cluster: None) -> None:
    assert _tcp_probe(APP_NS, "deploy/backend", "vault.vault.svc.cluster.local", 8200), (
        "Expected Backend -> Vault:8200 ALLOW"
    )


def test_denied_frontend_to_database(require_cluster: None) -> None:
    # Unprivileged nginx-alpine image uses wget/nc
    res = kubectl(
        "exec", "-n", APP_NS, "deploy/frontend", "--",
        "nc", "-zv", "-w", "3", "postgres.app.svc.cluster.local", "5432",
        timeout=15,
    )
    assert res.returncode != 0, "SECURITY FAILURE: Frontend reached PostgreSQL directly!"


def test_denied_frontend_to_vault(require_cluster: None) -> None:
    res = kubectl(
        "exec", "-n", APP_NS, "deploy/frontend", "--",
        "nc", "-zv", "-w", "3", "vault.vault.svc.cluster.local", "8200",
        timeout=15,
    )
    assert res.returncode != 0, "SECURITY FAILURE: Frontend reached Vault directly!"


def test_allowed_dns_for_unauthorized_pod(unauthorized_pod: str) -> None:
    assert _dns_probe(APP_NS, unauthorized_pod, "backend.app.svc.cluster.local"), (
        "Expected DNS egress ALLOW inside app namespace"
    )


@pytest.mark.parametrize(
    "host,port,label",
    [
        ("backend.app.svc.cluster.local", 8000, "Unauthorized -> Backend"),
        ("postgres.app.svc.cluster.local", 5432, "Unauthorized -> Database"),
        ("vault.vault.svc.cluster.local", 8200, "Unauthorized -> Vault"),
    ],
)
def test_denied_unauthorized_pod_connections(unauthorized_pod: str, host: str, port: int, label: str) -> None:
    assert not _tcp_probe(APP_NS, unauthorized_pod, host, port), f"SECURITY FAILURE: {label} was NOT blocked!"
