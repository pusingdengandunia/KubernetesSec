"""Offline static hygiene & security policy tests (run anytime without a live cluster)."""

from __future__ import annotations

import py_compile
import re
from pathlib import Path

import yaml

from conftest import REPO_ROOT

SECRET_PATTERNS = [
    re.compile(r"-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----"),
    re.compile(r"hvs\.[A-Za-z0-9]{20,}"),  # Vault service token format
    re.compile(r"s\.[A-Za-z0-9]{24}"),  # Legacy Vault token format
    re.compile(r"(?i)(password|api_key|secret_key)\s*=\s*['\"][^'\"$\{]{6,}['\"]"),
]


def load_all_manifests() -> list[tuple[Path, dict]]:
    docs: list[tuple[Path, dict]] = []
    for path in sorted((REPO_ROOT / "manifests").rglob("*.yaml")):
        raw = path.read_text(encoding="utf-8")
        for doc in yaml.safe_load_all(raw):
            if isinstance(doc, dict) and doc.get("kind"):
                docs.append((path, doc))
    return docs


def test_cluster_yaml_parses_cleanly() -> None:
    for name in ("kind-config.yaml", "audit-policy.yaml"):
        path = REPO_ROOT / "cluster" / name
        assert path.is_file(), f"Missing {path}"
        parsed = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(parsed, dict)


def test_kind_disables_default_cni_and_enables_audit() -> None:
    cfg = yaml.safe_load((REPO_ROOT / "cluster" / "kind-config.yaml").read_text(encoding="utf-8"))
    assert cfg["networking"]["disableDefaultCNI"] is True, "Default kindnet must be disabled for Calico NetworkPolicy!"
    raw = (REPO_ROOT / "cluster" / "kind-config.yaml").read_text(encoding="utf-8")
    assert "audit-policy-file" in raw
    assert "audit-log-path" in raw


def test_backend_python_compiles() -> None:
    main_py = REPO_ROOT / "app" / "backend" / "main.py"
    py_compile.compile(str(main_py), doraise=True)


def test_zero_hardcoded_credentials_in_repo() -> None:
    scan_dirs = [REPO_ROOT / "app", REPO_ROOT / "manifests", REPO_ROOT / "scripts", REPO_ROOT / "cluster"]
    findings: list[str] = []
    for scan_dir in scan_dirs:
        for file_path in scan_dir.rglob("*"):
            if not file_path.is_file() or file_path.suffix in {".log", ".pyc"}:
                continue
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            for pattern in SECRET_PATTERNS:
                for match in pattern.finditer(text):
                    snippet = match.group(0)
                    # Exclude safe test/example placeholders if none exist — flag everything real
                    findings.append(f"{file_path.relative_to(REPO_ROOT)}: {snippet[:40]}")
    assert not findings, "Potential hardcoded credentials detected:\n" + "\n".join(findings)


def test_no_plaintext_k8s_secret_objects_in_manifests() -> None:
    secret_docs = [
        str(path.relative_to(REPO_ROOT))
        for path, doc in load_all_manifests()
        if doc.get("kind") == "Secret"
    ]
    assert not secret_docs, f"Unexpected static Kubernetes Secret manifests found: {secret_docs}"


def test_namespaces_enforce_restricted_pod_security() -> None:
    ns_docs = {
        doc["metadata"]["name"]: doc
        for _, doc in load_all_manifests()
        if doc.get("kind") == "Namespace"
    }
    for ns in ("app", "vault"):
        assert ns in ns_docs, f"Namespace '{ns}' missing"
        labels = ns_docs[ns]["metadata"].get("labels", {})
        assert labels.get("pod-security.kubernetes.io/enforce") == "restricted", f"{ns} must enforce restricted PSS"


def test_workloads_are_hardened() -> None:
    workload_kinds = {"Deployment", "StatefulSet"}
    checked = 0
    for path, doc in load_all_manifests():
        if doc.get("kind") not in workload_kinds:
            continue
        checked += 1
        pod_spec = doc["spec"]["template"]["spec"]
        pod_sc = pod_spec.get("securityContext", {})
        assert pod_sc.get("runAsNonRoot") is True, f"{path}: must set runAsNonRoot: true"
        assert pod_sc.get("seccompProfile", {}).get("type") == "RuntimeDefault", f"{path}: must set RuntimeDefault seccomp"

        ns = doc["metadata"].get("namespace")
        if ns == "app":
            assert pod_spec.get("automountServiceAccountToken") is False, f"{path}: app workload must disable automountServiceAccountToken"

        for container in pod_spec.get("initContainers", []) + pod_spec.get("containers", []):
            csc = container.get("securityContext", {})
            assert csc.get("allowPrivilegeEscalation") is False, f"{path}/{container['name']}: allowPrivilegeEscalation must be false"
            assert csc.get("readOnlyRootFilesystem") is True, f"{path}/{container['name']}: readOnlyRootFilesystem must be true"
            assert "ALL" in csc.get("capabilities", {}).get("drop", []), f"{path}/{container['name']}: must drop ALL capabilities"

    assert checked >= 4, "Expected at least vault, postgres, backend, and frontend workloads"


def test_default_deny_network_policies_exist() -> None:
    netpols = [doc for _, doc in load_all_manifests() if doc.get("kind") == "NetworkPolicy"]
    for ns in ("app", "vault"):
        default_denies = [
            np for np in netpols
            if np["metadata"].get("namespace") == ns
            and np["spec"].get("podSelector") == {}
            and set(np["spec"].get("policyTypes", [])) == {"Ingress", "Egress"}
            and "ingress" not in np["spec"]
            and "egress" not in np["spec"]
        ]
        assert default_denies, f"Namespace '{ns}' must have a default-deny Ingress+Egress NetworkPolicy"


def test_rbac_least_privilege_for_developer_and_auditor() -> None:
    roles = {
        doc["metadata"]["name"]: doc
        for _, doc in load_all_manifests()
        if doc.get("kind") in {"Role", "ClusterRole"}
    }
    for role_name in ("developer", "readonly-auditor", "readonly-cluster-auditor"):
        assert role_name in roles
        for rule in roles[role_name].get("rules", []):
            resources = set(rule.get("resources", []))
            verbs = set(rule.get("verbs", []))
            assert "secrets" not in resources, f"{role_name} must NOT access secrets"
            assert "*" not in resources, f"{role_name} must NOT use wildcard resources"
            assert "*" not in verbs, f"{role_name} must NOT use wildcard verbs"
            if role_name.startswith("readonly"):
                forbidden_verbs = {"create", "update", "patch", "delete", "deletecollection"}
                assert not (verbs & forbidden_verbs), f"{role_name} must be strictly read-only"
