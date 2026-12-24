"""Live end-to-end application & secret redaction tests."""

from __future__ import annotations

import uuid

import requests

from conftest import APP_NS, kubectl

BASE_URL = "http://localhost:8080"


def test_frontend_to_backend_status_and_db_ready(require_cluster: None) -> None:
    res = requests.get(f"{BASE_URL}/api/status", timeout=10)
    assert res.status_code == 200, f"Unexpected status {res.status_code}: {res.text}"
    data = res.json()
    assert data["database_connected"] is True
    assert all(data["secrets_present"].values()) is True


def test_items_crud_through_ingress(require_cluster: None) -> None:
    item_name = f"sec-check-{uuid.uuid4().hex[:8]}"
    post_res = requests.post(f"{BASE_URL}/api/items", json={"name": item_name}, timeout=10)
    assert post_res.status_code == 201, post_res.text

    get_res = requests.get(f"{BASE_URL}/api/items", timeout=10)
    assert get_res.status_code == 200, get_res.text
    names = [item["name"] for item in get_res.json()["items"]]
    assert item_name in names


def test_api_key_endpoint_enforces_vault_secret(require_cluster: None) -> None:
    # Missing & wrong key must return 401
    assert requests.get(f"{BASE_URL}/api/external-check", timeout=10).status_code == 401
    assert requests.get(f"{BASE_URL}/api/external-check", headers={"X-API-Key": "wrong-key"}, timeout=10).status_code == 401

    # Valid key retrieved safely in-memory (never logged/printed)
    key_res = kubectl("exec", "-n", APP_NS, "deploy/backend", "-c", "backend", "--", "cat", "/vault/secrets/api_key", timeout=15)
    assert key_res.returncode == 0
    real_key = key_res.stdout.strip()

    ok_res = requests.get(f"{BASE_URL}/api/external-check", headers={"X-API-Key": real_key}, timeout=10)
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "authorized"


def test_backend_logs_do_not_expose_secrets(require_cluster: None) -> None:
    logs_res = kubectl("logs", "-n", APP_NS, "deploy/backend", "-c", "backend", "--tail=200", timeout=15)
    assert logs_res.returncode == 0
    logs = logs_res.stdout

    for fname in ("db_password", "api_key"):
        val_res = kubectl("exec", "-n", APP_NS, "deploy/backend", "-c", "backend", "--", "cat", f"/vault/secrets/{fname}", timeout=15)
        assert val_res.returncode == 0
        secret_val = val_res.stdout.strip()
        assert secret_val not in logs, f"SECURITY FAILURE: {fname} leaked into backend container logs!"
