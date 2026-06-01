"""Shared helpers for loading registry credentials from Kubernetes Secrets."""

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
    """Load a Kubernetes Secret as decoded JSON."""

    result = run_text_command(
        ["kubectl", "-n", namespace, "get", "secret", secret_name, "-o", "json"],
        check=True,
    )
    return cast(dict[str, Any], json.loads(result.stdout))


def dockerconfig_from_secret(secret: Mapping[str, Any]) -> dict[str, Any]:
    """Decode a Secret's ``.dockerconfigjson`` payload into a Docker config mapping."""

    dockerconfig_raw = base64.b64decode(secret["data"][".dockerconfigjson"]).decode()
    return cast(dict[str, Any], json.loads(dockerconfig_raw))


def extract_registry_credentials(
    secret: Mapping[str, Any],
    registry_host: str,
) -> tuple[str, str]:
    """Extract registry username/password credentials from a Docker config Secret."""

    dockerconfig = dockerconfig_from_secret(secret)
    auths = cast(dict[str, Any], dockerconfig.get("auths") or {})
    entry = auths.get(registry_host) or auths.get(f"https://{registry_host}")
    if not isinstance(entry, dict):
        raise KeyError(f"Registry host {registry_host} not found in secret auths")
    return str(entry["username"]), str(entry["password"])
