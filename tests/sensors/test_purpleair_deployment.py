"""Regression coverage for the PurpleAir Kubernetes collector deployment."""

from __future__ import annotations

from pathlib import Path

import yaml

from sensors.transport import kubectl_transport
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
    pod = payload["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    container = pod["containers"][0]
    assert container["command"] == [
        "python",
        "/failure-code/failure-logging.pyz",
        "--",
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
                "hcc-chase-shor-c4705.unl.edu",
            ],
        }
    ]
    assert pod["automountServiceAccountToken"] is False
    assert {v["name"] for v in pod["volumes"]} == {"failure-code", "failure-temporary"}
    assert pod["volumes"][1]["emptyDir"]["sizeLimit"] == "8Mi"
    assert len(container["volumeMounts"]) == 2
    environment = {item["name"]: item for item in container["env"]}
    assert environment["PERSIST_COMMAND_LOGS_ONLY"]["value"] == "1"
    assert environment["PERSIST_HELPER_TIMEOUT_SECONDS"]["value"] == "30"
    assert environment["SEND_FAILURE_ALERTS"]["value"] == "0"
    assert environment["PERSIST_LOG_MAX_BYTES"]["value"] == "1048576"
    assert "PURPLEAIR_API_KEY" in environment["PERSIST_LOG_REDACT_ENV"]["value"]
    assert environment["POD_UID"]["valueFrom"]["fieldRef"]["fieldPath"] == "metadata.uid"
    assert container["resources"] == {
        "requests": {"cpu": "1", "memory": "2Gi"},
        "limits": {"cpu": "1", "memory": "2Gi"},
    }
    assert "ihv-environmental-collectors@sha256:" in container["image"]


def test_deadline_outlasts_a_node_download_queue_and_ends_before_the_next_run() -> None:
    """Let a Pod wait out a 7-minute image queue, but never hold the next run's slot.

    On December 3 a Pod waited 421 seconds for its node's image download queue, so the old
    300-second deadline failed the run before the command started. The command takes about 10
    seconds. With ``Forbid``, a Job that outlasts the 600-second period would skip the next
    run, which could start at once on a node that already holds the images.
    """

    payload = yaml.safe_load(deployment.CRONJOB_MANIFEST_PATH.read_text())
    assert payload["spec"]["concurrencyPolicy"] == "Forbid"
    assert payload["spec"]["schedule"] == "*/10 * * * *"
    deadline = payload["spec"]["jobTemplate"]["spec"]["activeDeadlineSeconds"]
    observed_queue_wait_seconds = 421
    normal_run_seconds = 15
    period_seconds = 600
    assert observed_queue_wait_seconds + normal_run_seconds < deadline < period_seconds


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
    assert f"--from-env-file={env_file}" in calls[0][0]
    assert calls[1] == (["apply", "-f", "-"], "kind: Secret\n")
    assert calls[2] == (["apply", "-f", "-"], deployment.CRONJOB_MANIFEST_PATH.read_text())
