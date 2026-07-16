"""Shared parser and pure helpers for GitLab registry v2 diagnostics.

The probe and diagnosis CLIs both use this module so registry URL construction,
``WWW-Authenticate`` parsing, token-exchange URL quoting, blob selection, and curl trace
filtering stay consistent across operational checks.
"""

from __future__ import annotations

import argparse
import base64
import re
import urllib.parse
from typing import Any


_AUTH_PARAM_RE = re.compile(r'(\w+)="([^"]*)"')


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the registry v2 manifest/blob probe.

    Returns:
        Parser configured with the registry repository, tag, host, Secret location, and layer
        trace limit options used by the probe entrypoint.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--registry-repo",
        required=True,
        help="Registry repository path, e.g. ihv-cenic1/ihv/colmap-runner",
    )
    parser.add_argument("--tag", required=True, help="Registry tag to inspect")
    parser.add_argument(
        "--registry-host",
        default="gitlab-registry.nrp-nautilus.io",
        help="Registry hostname for the /v2 manifest and blob probes",
    )
    parser.add_argument(
        "--secret-namespace",
        default="ihv-cenic",
        help="Namespace containing the registry push Secret (default: ihv-cenic)",
    )
    parser.add_argument(
        "--secret-name",
        default="gitlab-registry-push",
        help="Registry push Secret name (default: gitlab-registry-push)",
    )
    parser.add_argument(
        "--layer-limit",
        type=int,
        default=1,
        help="Number of layer blobs to trace in addition to the config blob (default: 1)",
    )
    return parser


def parse_www_authenticate(header: str | None) -> dict[str, str]:
    """Parse a registry ``WWW-Authenticate`` challenge header.

    Args:
        header: Raw response header from a registry challenge. ``None`` or an empty string
            returns an empty mapping.

    Returns:
        A mapping with the auth scheme under ``scheme`` and quoted auth parameters keyed by
        lowercase parameter name, such as ``realm``, ``service``, and ``scope``.
    """
    if not header:
        return {}

    scheme, _, params_text = header.partition(" ")
    parsed = {"scheme": scheme.strip()}
    for match in _AUTH_PARAM_RE.finditer(params_text):
        parsed[match.group(1).lower()] = match.group(2)
    return parsed


def build_manifest_url(registry_host: str, repository_path: str, tag: str) -> str:
    """Build the registry manifest URL for a repository/tag pair.

    Args:
        registry_host: Registry hostname, with or without a trailing slash.
        repository_path: Registry repository path under ``/v2``.
        tag: Manifest tag to inspect.

    Returns:
        Fully qualified Docker Registry HTTP API v2 manifest endpoint.
    """
    return f"https://{registry_host.rstrip('/')}/v2/{repository_path}/manifests/{tag}"


def build_token_url(realm: str, service: str, scope: str) -> str:
    """Build the GitLab JWT auth URL for one registry challenge response.

    Args:
        realm: Token service URL from the registry challenge.
        service: Registry service value to echo back to the token endpoint.
        scope: Repository access scope requested by the registry.

    Returns:
        Token-exchange URL with service and scope query values percent-encoded the same way the
        registry probe sends them during live diagnostics.
    """
    return f"{realm}?service={urllib.parse.quote(service)}&scope={urllib.parse.quote(scope)}"


def build_basic_auth_header(username: str, password: str) -> str:
    """Build a preemptive HTTP Basic auth header for GitLab's JWT endpoint.

    Args:
        username: Registry username extracted from the Docker config Secret.
        password: Registry password or token extracted from the Docker config Secret.

    Returns:
        ``Authorization`` header value for the JWT token exchange request.
    """
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return f"Basic {token}"


def collect_blob_digests(manifest: dict[str, Any], layer_limit: int) -> list[str]:
    """Collect the config digest plus a bounded number of layer digests.

    Args:
        manifest: Docker distribution manifest payload returned by the registry.
        layer_limit: Maximum number of layer digests to include after the config digest.
            Negative values behave like zero.

    Returns:
        Digest strings in the order the probe should trace them: config blob first, then
        selected layers in manifest order.

    Raises:
        KeyError: If the manifest config digest, or a selected layer digest, is missing.
    """
    digests = [str(manifest["config"]["digest"])]
    layers = manifest.get("layers")
    if not isinstance(layers, list):
        return digests
    for layer in layers[: max(layer_limit, 0)]:
        if isinstance(layer, dict):
            digests.append(str(layer["digest"]))
    return digests


def filter_trace_lines(output: str) -> list[str]:
    """Keep only useful redirect and content headers from ``curl -sSI -L`` output.

    Args:
        output: Raw header trace emitted by curl while following registry blob redirects.

    Returns:
    Header lines that explain transfer routing and blob identity: HTTP status lines,
    redacted redirect destinations, Docker content digests, content lengths, and content types.
    Signed query strings are removed from redirects so diagnostic output never exposes a
    short-lived object-store credential.
    """
    kept: list[str] = []
    for line in output.splitlines():
        lower_line = line.lower()
        if (
            line.startswith("HTTP/")
            or lower_line.startswith("docker-content-digest:")
            or (
                lower_line.startswith("content-length:")
                or lower_line.startswith("content-type:")
            )
        ):
            kept.append(line)
        elif lower_line.startswith("location:"):
            location = line.partition(":")[2].strip()
            parsed_location = urllib.parse.urlsplit(location)
            if parsed_location.scheme and parsed_location.netloc:
                kept.append(
                    f"location: {parsed_location.scheme}://{parsed_location.netloc}"
                    f"{parsed_location.path}"
                )
            else:
                kept.append("location: [redacted]")
    return kept
