"""Shared helpers and fixtures for offline and live Kubernetes security tests."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_NS = "app"
VAULT_NS = "vault"


def run_cmd(args: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def kubectl(*args: str, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return run_cmd(["kubectl", *args], timeout=timeout)


def cluster_is_reachable() -> bool:
    res = kubectl("cluster-info", timeout=10)
    return res.returncode == 0


@pytest.fixture(scope="session")
def require_cluster() -> None:
    if not cluster_is_reachable():
        if os.getenv("REQUIRE_LIVE_CLUSTER") == "1":
            pytest.fail("Kubernetes cluster is unreachable (REQUIRE_LIVE_CLUSTER=1).")
        pytest.skip("Kubernetes cluster is unreachable — start cluster before running live security tests.")


@pytest.fixture(scope="module")
def unauthorized_pod(require_cluster: None):
    """Spawns a temporary unprivileged pod using default SA to simulate an unauthorized workload."""
    pod_name = "sec-test-unauth-probe"
    manifest = f"""
apiVersion: v1
kind: Pod
metadata:
  name: {pod_name}
  namespace: {APP_NS}
  labels:
    role: unauthorized-test
spec:
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 1000
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: probe
      image: python:3.12-slim
      imagePullPolicy: IfNotPresent
      command: ["sleep", "300"]
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
"""
    apply_res = subprocess.run(
        ["kubectl", "apply", "-f", "-"],
        input=manifest,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert apply_res.returncode == 0, f"Failed to create probe pod: {apply_res.stderr}"

    wait_res = kubectl("wait", "--for=condition=Ready", f"pod/{pod_name}", "-n", APP_NS, "--timeout=90s", timeout=100)
    assert wait_res.returncode == 0, f"Probe pod failed to become Ready: {wait_res.stderr}"

    yield pod_name

    kubectl("delete", "pod", pod_name, "-n", APP_NS, "--ignore-not-found=true", "--wait=false", timeout=20)
