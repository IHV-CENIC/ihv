"""Deploy the least-privilege Weather.gov collector to Kubernetes.

This module owns temporary device-token handling, Secret rendering,
and CronJob application. The provisioning command supplies the token but does not implement
cluster transport or retain secret material.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from sensors.transport import kubectl_transport
from k8s.failure_logging.failure_logging_runtime import (
    build_runtime_configmap,
    render_manifest,
)


NAMESPACE = "ihv-cenic"
SECRET_NAME = "ihv-weather-gov-reference"
CRONJOB_MANIFEST_PATH = Path(__file__).with_name("k8s") / "weather-gov-observation-sync.yaml"


def deploy_sync(*, token: str, namespace: str = NAMESPACE) -> None:
    """Deploy the device-token Secret and the image-backed hourly CronJob.

    The token is written to a mode-``0600`` temporary file only for kubectl Secret rendering.
    The file is removed even when rendering or application fails.

    Args:
        token: Dedicated ThingsBoard device access token written only to the Secret.
        namespace: Kubernetes namespace receiving the collector resources.

    Raises:
        OSError: If the temporary token file cannot be created, protected, or removed.
        subprocess.CalledProcessError: If any kubectl operation fails.
    """

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="ihv-weather-gov-token-",
            delete=False,
        ) as temporary:
            temporary.write(token)
            temporary_path = temporary.name
        os.chmod(temporary_path, 0o600)
        secret = kubectl_transport.run(
            [
                "-n",
                namespace,
                "create",
                "secret",
                "generic",
                SECRET_NAME,
                f"--from-file=thingsboard-device-token={temporary_path}",
                "--dry-run=client",
                "-o",
                "yaml",
            ]
        )
        kubectl_transport.apply_rendered_manifest(secret)
    finally:
        if temporary_path is not None:
            Path(temporary_path).unlink(missing_ok=True)

    code = build_runtime_configmap(namespace)
    manifest = render_manifest(
        CRONJOB_MANIFEST_PATH.read_text(), code["metadata"]["name"], namespace
    )
    kubectl_transport.apply_rendered_manifest(json.dumps(code) + "\n---\n" + manifest)


__all__ = ["CRONJOB_MANIFEST_PATH", "NAMESPACE", "SECRET_NAME", "deploy_sync"]
