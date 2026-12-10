"""Shared helpers for loading registry credentials from Kubernetes Secrets.

The GitLab registry diagnostic scripts all read the same Kubernetes Docker config Secret. This
module owns the ``.dockerconfigjson`` parsing and the host-key lookup rules. API-v4 checks and
registry-v2 probes therefore test the same credential. :mod:`common.io.kubectl` reads and
decodes the Secret value.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, cast

from common.io import kubectl


def load_dockerconfig(namespace: str, secret_name: str) -> dict[str, Any]:
    """Load the Docker config that one Kubernetes Docker config Secret holds.

    Args:
        namespace: Namespace containing the Secret.
        secret_name: Secret name to read.

    Returns:
        Parsed Docker config mapping.

    Raises:
        ValueError: If the Secret has no ``.dockerconfigjson`` key, or its value is not
            base64-encoded UTF-8 text.
        json.JSONDecodeError: If the decoded payload is not valid JSON.
        common.io.kubectl.KubectlError: If kubectl cannot read the Secret.
    """

    key = ".dockerconfigjson"
    payload = kubectl.secret_values(secret_name, (key,), namespace=namespace)[key]
    return cast(dict[str, Any], json.loads(payload))


def extract_registry_credentials(
    dockerconfig: Mapping[str, Any],
    registry_host: str,
) -> tuple[str, str]:
    """Extract registry username/password credentials from a Docker config.

    The lookup accepts both bare host keys and ``https://``-prefixed host keys because
    Kubernetes Docker config Secrets can be written in either form.

    Args:
        dockerconfig: Docker config mapping from :func:`load_dockerconfig`.
        registry_host: Registry host to resolve, without a scheme.

    Returns:
        ``(username, password)`` for the matching registry auth entry.

    Raises:
        KeyError: If the registry host, username, or password field is missing.
    """

    auths = cast(dict[str, Any], dockerconfig.get("auths") or {})
    entry = auths.get(registry_host) or auths.get(f"https://{registry_host}")
    if not isinstance(entry, dict):
        raise KeyError(f"Registry host {registry_host} not found in secret auths")
    return str(entry["username"]), str(entry["password"])
