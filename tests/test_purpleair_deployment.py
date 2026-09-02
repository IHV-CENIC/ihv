"""Regression coverage for the PurpleAir Kubernetes collector deployment."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import yaml

from dashboard import kubectl_transport
from dashboard.purpleair import deployment


def test_manifest_runs_bounded_cloud_collector_with_private_environment() -> None:
    """Keep the production collector non-root, ten-minute, and Secret-backed."""

    payload = yaml.safe_load(deployment.CRONJOB_MANIFEST_PATH.read_text())
    assert payload["metadata"] == {
        "name": "ihv-purpleair-sync",
        "namespace": "ihv-cenic",
        "labels": {
            "app.kubernetes.io/name": "ihv-purpleair-sync",
            "app.kubernetes.io/component": "telemetry-ingestion",
        },
    }
    assert payload["spec"]["schedule"] == "*/10 * * * *"
    assert payload["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"] == 300
    pod = payload["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["command"] == [
        "python",
        "-m",
        "dashboard.purpleair.sync",
    ]
    assert container["envFrom"] == [{"secretRef": {"name": deployment.SECRET_NAME}}]
    assert container["securityContext"]["readOnlyRootFilesystem"] is True
    assert pod["securityContext"]["runAsNonRoot"] is True
    assert pod["affinity"]["nodeAffinity"]["requiredDuringSchedulingIgnoredDuringExecution"][
        "nodeSelectorTerms"
    ][0]["matchExpressions"] == [
        {
            "key": "kubernetes.io/hostname",
            "operator": "NotIn",
            "values": ["pas.hart2.net.internet2.edu"],
        }
    ]
    items = pod["volumes"][0]["configMap"]["items"]
    assert {
        "key": "http_transport.py",
        "path": "dashboard/http_transport.py",
    } in items
    assert {"key": "json_helpers.py", "path": "scripts/json_helpers.py"} in items
    assert {"key": "numeric_values.py", "path": "scripts/numeric_values.py"} in items
    assert {"key": "scripts_init.py", "path": "scripts/__init__.py"} in items
    assert {"key": "time_helpers.py", "path": "scripts/time_helpers.py"} in items
    assert {
        "key": "thingsboard_transport.py",
        "path": "dashboard/thingsboard/thingsboard_transport.py",
    } in items
    assert {
        "key": "influxdb_line_protocol.py",
        "path": "dashboard/influxdb/line_protocol.py",
    } in items


def test_deploy_stages_sources_and_secret_without_rendering_them_to_logs(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """Compose exact kubectl resources while passing sensitive YAML only over stdin."""

    env_file = tmp_path / "purpleair.env"
    env_file.write_text(
        "\n".join(f"{name}=value" for name in sorted(deployment.REQUIRED_ENVIRONMENT)) + "\n"
    )
    env_file.chmod(0o600)
    calls: list[tuple[list[str], str | None]] = []

    def run(args: list[str], *, input_text: str | None = None) -> str:
        calls.append((args, input_text))
        if "configmap" in args:
            return "kind: ConfigMap\n"
        if "secret" in args:
            return "kind: Secret\n"
        return ""

    monkeypatch.setattr(kubectl_transport, "run", run)

    deployment.deploy(env_file)

    assert len(calls) == 5
    assert calls[0][0][2:5] == ["create", "configmap", deployment.CONFIG_MAP_NAME]
    assert f"--from-file=http_transport.py={deployment.HTTP_TRANSPORT_PATH}" in calls[0][0]
    assert (
        f"--from-file=json_helpers.py={deployment.CONFIG_MAP_FILES['json_helpers.py']}"
        in calls[0][0]
    )
    assert (
        f"--from-file=time_helpers.py={deployment.CONFIG_MAP_FILES['time_helpers.py']}"
        in calls[0][0]
    )
    assert (
        f"--from-file=numeric_values.py={deployment.CONFIG_MAP_FILES['numeric_values.py']}"
        in calls[0][0]
    )
    assert (
        "--from-file=thingsboard_transport.py="
        f"{deployment.CONFIG_MAP_FILES['thingsboard_transport.py']}"
    ) in calls[0][0]
    assert (
        "--from-file=influxdb_line_protocol.py="
        f"{deployment.CONFIG_MAP_FILES['influxdb_line_protocol.py']}"
    ) in calls[0][0]
    assert calls[1] == (["apply", "-f", "-"], "kind: ConfigMap\n")
    assert f"--from-env-file={env_file}" in calls[2][0]
    assert calls[3] == (["apply", "-f", "-"], "kind: Secret\n")
    assert calls[4] == (
        ["apply", "-f", str(deployment.CRONJOB_MANIFEST_PATH)],
        None,
    )


def test_staged_sources_import_as_a_namespace_package(tmp_path: Path) -> None:
    """Prove every ConfigMap source supports the deployed module command.

    Args:
        tmp_path: Isolated filesystem root used to reconstruct the ConfigMap layout.
    """

    for key, source in deployment.CONFIG_MAP_FILES.items():
        relative_path = next(
            item["path"]
            for item in yaml.safe_load(deployment.CRONJOB_MANIFEST_PATH.read_text())["spec"][
                "jobTemplate"
            ]["spec"]["template"]["spec"]["volumes"][0]["configMap"]["items"]
            if item["key"] == key
        )
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, target)
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)

    result = subprocess.run(
        [sys.executable, "-m", "dashboard.purpleair.sync", "--help"],
        cwd=tmp_path,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )

    assert "--dry-run" in result.stdout
