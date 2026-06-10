"""Parser and pure helper functions for the GitLab registry v2 probe."""

from __future__ import annotations

import argparse
import base64
import re
import urllib.parse
from typing import Any


_AUTH_PARAM_RE = re.compile(r'(\w+)="([^"]*)"')


def build_parser() -> argparse.ArgumentParser:
    """Build the shared argument parser for the registry v2 probe CLI."""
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
    """Parse a ``WWW-Authenticate`` header into a lowercase-keyed mapping."""
    if not header:
        return {}

    scheme, _, params_text = header.partition(" ")
    parsed = {"scheme": scheme.strip()}
    for match in _AUTH_PARAM_RE.finditer(params_text):
        parsed[match.group(1).lower()] = match.group(2)
    return parsed


def build_manifest_url(registry_host: str, repository_path: str, tag: str) -> str:
    """Build the registry manifest URL for a repository/tag pair."""
    return f"https://{registry_host.rstrip('/')}/v2/{repository_path}/manifests/{tag}"


def build_token_url(realm: str, service: str, scope: str) -> str:
    """Build the GitLab JWT auth URL for one challenge response."""
    return (
        f"{realm}?service={urllib.parse.quote(service)}"
        f"&scope={urllib.parse.quote(scope)}"
    )


def build_basic_auth_header(username: str, password: str) -> str:
    """Build a preemptive HTTP Basic auth header for GitLab's JWT endpoint."""
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return f"Basic {token}"


def collect_blob_digests(manifest: dict[str, Any], layer_limit: int) -> list[str]:
    """Collect the config digest plus a bounded number of layer digests."""
    digests = [str(manifest["config"]["digest"])]
    layers = manifest.get("layers")
    if not isinstance(layers, list):
        return digests
    for layer in layers[: max(layer_limit, 0)]:
        if isinstance(layer, dict):
            digests.append(str(layer["digest"]))
    return digests


def filter_trace_lines(output: str) -> list[str]:
    """Keep only the useful redirect and content headers from curl output."""
    kept: list[str] = []
    for line in output.splitlines():
        lower_line = line.lower()
        if (
            line.startswith("HTTP/")
            or lower_line.startswith("location:")
            or lower_line.startswith("docker-content-digest:")
            or lower_line.startswith("content-length:")
            or lower_line.startswith("content-type:")
        ):
            kept.append(line)
    return kept
