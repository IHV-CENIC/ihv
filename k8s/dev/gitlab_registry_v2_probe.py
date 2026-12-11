#!/usr/bin/env python3
"""Probe GitLab registry v2 manifest and blob access with the live push secret.

The helper loads credentials from the configured registry push Secret, follows the Bearer-token
exchange advertised by the registry challenge, fetches one manifest, and prints a small header
trace for the config blob plus a configurable number of layer blobs. The credential, token, and
manifest requests come from :mod:`k8s.images.gitlab_registry`. This module adds the blob trace
and the operator report.

Examples:
    python3 -m k8s.dev.gitlab_registry_v2_probe \
      --registry-repo ihv-cenic1/ihv/colmap-runner \
      --tag 20260414-rebuild3
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import subprocess
import sys
import urllib.error
import urllib.parse
from typing import Any

from common.io.subprocess_helpers import run_text_command
from k8s.images.gitlab_registry import (
    DEFAULT_SECRET_NAME,
    DEFAULT_SECRET_NAMESPACE,
    build_manifest_url,
    fetch_manifest,
    fetch_registry_token,
    parse_www_authenticate,
    registry_credentials,
)


@dataclass(frozen=True)
class _RegistryBlobTrace:
    """Filtered response trace for one registry blob.

    Attributes:
        digest: Content digest requested from the registry.
        lines: Filtered redirect and content headers in request order.
    """

    digest: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class _RegistryProbeReport:
    """Authenticated manifest and blob evidence ready for operator rendering.

    Attributes:
        challenge_header: Raw registry Bearer challenge.
        manifest_headers: Manifest response headers.
        calculated_manifest_digest: Digest calculated from the manifest response bytes.
        blob_traces: Config and bounded layer blob traces in manifest order.
    """

    challenge_header: str
    manifest_headers: dict[str, str]
    calculated_manifest_digest: str
    blob_traces: tuple[_RegistryBlobTrace, ...]

    def lines(self) -> list[str]:
        """Render this acquired evidence as stable challenge, manifest, and blob lines."""
        lines = [f"CHALLENGE {self.challenge_header}"]
        challenge = parse_www_authenticate(self.challenge_header)
        for key, label in (
            ("realm", "REALM"),
            ("service", "SERVICE"),
            ("scope", "SCOPE"),
        ):
            if challenge.get(key):
                lines.append(f"{label} {challenge[key]}")

        manifest_digest = next(
            (
                value
                for key, value in self.manifest_headers.items()
                if key.lower() == "docker-content-digest"
            ),
            self.calculated_manifest_digest,
        )
        lines.append(
            "MANIFEST_GET "
            f"{self.manifest_headers.get(':status', '200')} "
            f"{manifest_digest} "
            f"{self.manifest_headers.get('Content-Length')} "
            f"{self.manifest_headers.get('Content-Type')}"
        )
        for trace in self.blob_traces:
            lines.append(f"BLOB_HEAD {trace.digest}")
            lines.extend(trace.lines[:8])
        return lines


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
        default=DEFAULT_SECRET_NAMESPACE,
        help=f"Registry push Secret namespace (default: {DEFAULT_SECRET_NAMESPACE})",
    )
    parser.add_argument(
        "--secret-name",
        default=DEFAULT_SECRET_NAME,
        help=f"Registry push Secret name (default: {DEFAULT_SECRET_NAME})",
    )
    parser.add_argument(
        "--layer-limit",
        type=int,
        default=1,
        help="Number of layer blobs to trace in addition to the config blob (default: 1)",
    )
    return parser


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
        redacted redirect destinations, Docker content digests, content lengths, and content
        types. Signed query strings are removed from redirects so diagnostic output never
        exposes a short-lived object-store credential.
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


def fetch_blob_trace(blob_url: str, token: str) -> list[str]:
    """Fetch a condensed redirect/header trace for one registry blob URL.

    Args:
        blob_url: Registry blob URL to probe.
        token: Bearer token acquired from the registry challenge exchange.

    Returns:
        Filtered redirect and content headers for the blob request.
    """

    result = run_text_command(
        [
            "curl",
            "-sSI",
            "-L",
            "-H",
            f"Authorization: Bearer {token}",
            blob_url,
        ],
        check=True,
    )
    return filter_trace_lines(result.stdout)


def _acquire_registry_probe_report(
    args: argparse.Namespace,
    manifest_url: str,
) -> _RegistryProbeReport:
    """Acquire authenticated manifest and blob evidence for one parsed CLI request.

    Args:
        args: Parsed registry host, repository, Secret, tag, and layer-limit options.
        manifest_url: Absolute manifest URL built from the parsed request.

    Returns:
        Private evidence with bound rendering, after complete authenticated acquisition.
    """

    username, password = registry_credentials(
        args.registry_host, namespace=args.secret_namespace, secret_name=args.secret_name
    )
    token, challenge_header = fetch_registry_token(manifest_url, username, password)
    manifest, headers, calculated_digest = fetch_manifest(manifest_url, token)
    blob_traces = tuple(
        _RegistryBlobTrace(
            digest=digest,
            lines=tuple(
                fetch_blob_trace(
                    f"https://{args.registry_host}/v2/{args.registry_repo}/blobs/{digest}",
                    token,
                )
            ),
        )
        for digest in collect_blob_digests(manifest, args.layer_limit)
    )
    return _RegistryProbeReport(
        challenge_header=challenge_header,
        manifest_headers=headers,
        calculated_manifest_digest=calculated_digest,
        blob_traces=blob_traces,
    )


def main(argv: list[str] | None = None) -> int:
    """Run the registry v2 manifest/blob probe CLI.

    Args:
        argv: Optional argument vector for tests or programmatic use.

    Returns:
        ``0`` after printing the probe trace, or a non-zero code on failure.
    """

    args = build_parser().parse_args(argv)
    manifest_url = build_manifest_url(
        args.registry_host,
        args.registry_repo,
        args.tag,
    )

    try:
        report = _acquire_registry_probe_report(args, manifest_url)
    except FileNotFoundError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    except (KeyError, RuntimeError, ValueError, urllib.error.URLError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    except subprocess.CalledProcessError as exc:
        if exc.stderr:
            sys.stderr.write(exc.stderr)
        elif exc.stdout:
            sys.stderr.write(exc.stdout)
        return exc.returncode

    for line in report.lines():
        print(line)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
