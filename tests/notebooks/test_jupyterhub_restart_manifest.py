"""Runtime import and diagnostic permissions for the singleton Hub restart."""

from __future__ import annotations

import ast
import os
from pathlib import Path
import shutil
import subprocess
import sys

import yaml

from k8s.failure_logging.k8s_failure_capture import capture_workload_bundle
from k8s.runtime.k8s_service_account import KubernetesApiError


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "notebooks/k8s/jhub-hub-restart.yaml"


def _document(kind: str) -> dict:
    """Read one resource from the Hub restart manifest."""

    return next(
        item for item in yaml.safe_load_all(MANIFEST.read_text()) if item["kind"] == kind
    )


def test_restart_import_resolves_in_the_mounted_runtime(tmp_path: Path) -> None:
    """Import the inline restart dependency without the checkout on the search path."""

    cronjob = _document("CronJob")
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    script = pod["containers"][0]["args"][0]
    imports = [
        node
        for node in ast.parse(script).body
        if isinstance(node, ast.ImportFrom)
        and any(name.name == "build_service_account_ssl_context" for name in node.names)
    ]
    assert len(imports) == 1
    runtime = tmp_path / "runtime"
    (runtime / "k8s/runtime").mkdir(parents=True)
    shutil.copyfile(
        ROOT / "k8s/runtime/k8s_service_account.py",
        runtime / "k8s/runtime/k8s_service_account.py",
    )
    result = subprocess.run(
        [sys.executable, "-c", ast.unparse(imports[0])],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(runtime), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr


def test_restart_role_can_capture_hub_diagnostics(tmp_path: Path) -> None:
    """Traverse the real collector using only reads allowed by the restart Role."""

    rules = _document("Role")["rules"]
    hub = {"spec": {"selector": {"matchLabels": {"component": "hub"}}}}
    pod = {"metadata": {"name": "hub-test"}, "spec": {"containers": [{"name": "hub"}]}}
    paths = {
        "/apis/apps/v1/namespaces/ihv-cenic/deployments/hub": (
            "apps",
            "deployments",
            "get",
            hub,
        ),
        "/apis/apps/v1/namespaces/ihv-cenic/replicasets": (
            "apps",
            "replicasets",
            "list",
            {"items": []},
        ),
        "/api/v1/namespaces/ihv-cenic/pods": ("", "pods", "list", {"items": [pod]}),
        "/api/v1/namespaces/ihv-cenic/pods/hub-test": ("", "pods", "get", pod),
        "/api/v1/namespaces/ihv-cenic/pods/hub-test/log": ("", "pods/log", "get", "hub log\n"),
    }
    denied = []

    class RoleCheckedClient:
        """Reject requests outside the declared namespace Role."""

        def request(self, path, **kwargs):
            group, resource, verb, response = paths[path]
            if not any(
                group in rule["apiGroups"]
                and resource in rule["resources"]
                and verb in rule["verbs"]
                for rule in rules
            ):
                denied.append((resource, verb))
                raise KubernetesApiError("GET", path, 403, "forbidden by restart Role")
            return response

    capture_workload_bundle(
        RoleCheckedClient(),
        tmp_path,
        "ihv-cenic",
        resource_type="deployment",
        resource_name="hub",
        tail_lines=20,
    )
    assert denied == []
    assert (tmp_path / "replicasets.json").exists()
    assert (tmp_path / "hub-test-hub-logs.txt").read_text() == "hub log\n"
    assert (tmp_path / "hub-test-hub-previous-logs.txt").read_text() == "hub log\n"


def test_restart_role_adds_no_diagnostic_write_permissions() -> None:
    """Keep diagnostic reads separate from the existing Deployment patch permission."""

    role = _document("Role")
    assert role["metadata"]["namespace"] == "ihv-cenic"
    for rule in role["rules"]:
        assert "*" not in rule["apiGroups"] + rule["resources"] + rule["verbs"]
        if "deployments" in rule["resources"]:
            assert rule["resources"] == ["deployments"]
            assert set(rule["verbs"]) == {"get", "list", "watch", "patch"}
        else:
            assert set(rule["verbs"]) <= {"get", "list", "watch"}
