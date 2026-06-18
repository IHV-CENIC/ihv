"""Shared helpers for loading registry credentials from Kubernetes Secrets.

The GitLab registry diagnostic scripts all read the same Kubernetes Docker config Secret. This
module keeps the kubectl loading, ``.dockerconfigjson`` decoding, and host-key lookup rules in
one place so API-v4 checks and registry-v2 probes agree on which credential is being tested.
"""

from __future__ import annotations

import base64
import json
import subprocess
from collections.abc import Callable, Mapping
from typing import Any, cast


def load_secret(
    run_text_command: Callable[..., subprocess.CompletedProcess[str]],
    namespace: str,
    secret_name: str,
) -> dict[str, Any]:
    """Load a Kubernetes Secret as decoded JSON.

    Args:
        run_text_command: Text-mode subprocess runner used to execute ``kubectl``.
        namespace: Namespace containing the Secret.
        secret_name: Secret name to read.

    Returns:
        Parsed Kubernetes Secret object.

    Raises:
        json.JSONDecodeError: If ``kubectl`` returns non-JSON output.
        subprocess.CalledProcessError: If the runner is configured with ``check=True`` and
            ``kubectl`` fails.
    """

    result = run_text_command(
        ["kubectl", "-n", namespace, "get", "secret", secret_name, "-o", "json"],
        check=True,
    )
    return cast(dict[str, Any], json.loads(result.stdout))


def dockerconfig_from_secret(secret: Mapping[str, Any]) -> dict[str, Any]:
    """Decode a Secret's ``.dockerconfigjson`` payload into a Docker config mapping.

    Args:
        secret: Kubernetes Secret object with base64-encoded ``data[".dockerconfigjson"]``.

    Returns:
        Parsed Docker config mapping.

    Raises:
        KeyError: If the Secret does not contain the expected Docker config key.
        json.JSONDecodeError: If the decoded payload is not valid JSON.
    """

    dockerconfig_raw = base64.b64decode(secret["data"][".dockerconfigjson"]).decode()
    return cast(dict[str, Any], json.loads(dockerconfig_raw))


def extract_registry_credentials(
    secret: Mapping[str, Any],
    registry_host: str,
) -> tuple[str, str]:
    """Extract registry username/password credentials from a Docker config Secret.

    The lookup accepts both bare host keys and ``https://``-prefixed host keys because
    Kubernetes Docker config Secrets can be written in either form.

    Args:
        secret: Kubernetes Secret object containing a Docker config payload.
        registry_host: Registry host to resolve, without a scheme.

    Returns:
        ``(username, password)`` for the matching registry auth entry.

    Raises:
        KeyError: If the registry host, username, or password field is missing.
        json.JSONDecodeError: If the Docker config payload is not valid JSON.
    """

    dockerconfig = dockerconfig_from_secret(secret)
    auths = cast(dict[str, Any], dockerconfig.get("auths") or {})
    entry = auths.get(registry_host) or auths.get(f"https://{registry_host}")
    if not isinstance(entry, dict):
        raise KeyError(f"Registry host {registry_host} not found in secret auths")
    return str(entry["username"]), str(entry["password"])
