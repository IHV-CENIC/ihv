"""Regression coverage for the PurpleAir Kubernetes collector deployment."""

from __future__ import annotations

from pathlib import Path

import yaml

from sensors import kubectl_transport
from sensors.purpleair import deployment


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
        "sensors.purpleair.sync",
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
            "values": [
                "pas.hart2.net.internet2.edu",
                "hcc-nrp-sec-c1109.unl.edu",
                "hcc-nrp-pki-c1703.unl.edu",
                "hcc-chase-shor-c4705.unl.edu",
            ],
        }
    ]
    assert not pod.get("volumes")
    assert not container.get("volumeMounts")
    assert "ihv-environmental-collectors@sha256:" in container["image"]


def test_deploy_stages_secret_without_rendering_it_to_logs(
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

    assert len(calls) == 3
    assert all("configmap" not in args for args, _ in calls)
    assert f"--from-env-file={env_file}" in calls[0][0]
    assert calls[1] == (["apply", "-f", "-"], "kind: Secret\n")
    assert calls[2] == (
        ["apply", "-f", str(deployment.CRONJOB_MANIFEST_PATH)],
        None,
    )
