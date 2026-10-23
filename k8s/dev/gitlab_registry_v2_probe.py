#!/usr/bin/env python3
"""Probe GitLab registry v2 manifest and blob access with the live push secret.

The helper loads credentials from the configured registry push Secret, follows the Bearer-token
exchange advertised by the registry challenge, fetches one manifest, and prints a small header
trace for the config blob plus a configurable number of layer blobs.

Examples:
    PYTHONPATH=mcp/src python3 -m k8s.dev.gitlab_registry_v2_probe \
      --registry-repo ihv-cenic1/ihv/colmap-runner \
      --tag 20260414-rebuild3
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any, cast

from ihv.subprocess_helpers import run_text_command
from k8s.dev.gitlab_registry_v2_probe_helpers import (
    build_basic_auth_header,
    build_manifest_url,
    build_parser,
    build_token_url,
    collect_blob_digests,
    filter_trace_lines,
    parse_www_authenticate,
)
from k8s.dev.registry_secret_helpers import (
    extract_registry_credentials,
    load_secret,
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


def fetch_registry_token(manifest_url: str, username: str, password: str) -> tuple[str, str]:
    """Follow the registry Bearer challenge and exchange secret credentials for a token.

    Args:
        manifest_url: Manifest URL to probe without auth.
        username: Registry username from the Docker config Secret.
        password: Registry password from the Docker config Secret.

    Returns:
        A tuple of ``(token, raw_challenge_header)``.
    """

    request = urllib.request.Request(manifest_url, method="HEAD")
    try:
        urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code != 401:
                raise RuntimeError(f"Expected 401 challenge, got {exc.code}") from exc
            challenge_header = exc.headers.get("WWW-Authenticate")
        params = parse_www_authenticate(challenge_header)
        realm = params.get("realm")
        scope = params.get("scope")
        if not challenge_header or not realm or not scope:
            raise RuntimeError(f"Unparseable registry auth challenge: {challenge_header}")

        token_url = build_token_url(
            realm,
            params.get("service", ""),
            scope,
        )
        token_request = urllib.request.Request(
            token_url,
            headers={
                "Authorization": build_basic_auth_header(
                    username,
                    password,
                )
            },
        )
        with urllib.request.urlopen(token_request, timeout=30) as response:
            payload = cast(dict[str, Any], json.loads(response.read().decode()))
        token = str(payload["token"])
        return token, challenge_header
    else:
        raise RuntimeError("Unexpectedly accessed manifest without a Bearer challenge")


def fetch_manifest(
    manifest_url: str,
    token: str,
) -> tuple[dict[str, Any], dict[str, str], str]:
    """Fetch one registry manifest with the supplied Bearer token.

    Args:
        manifest_url: Manifest URL to fetch.
        token: Bearer token acquired from the registry challenge exchange.

    Returns:
        A tuple of ``(manifest_payload, response_headers, manifest_digest)``. The digest is
        calculated from the response bytes so it remains available when a registry omits the
        optional ``Docker-Content-Digest`` response header.
    """

    request = urllib.request.Request(
        manifest_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.docker.distribution.manifest.v2+json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        manifest_bytes = response.read()
        manifest = cast(dict[str, Any], json.loads(manifest_bytes.decode()))
        return (
            manifest,
            dict(response.headers.items()),
            f"sha256:{hashlib.sha256(manifest_bytes).hexdigest()}",
        )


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

    secret = load_secret(run_text_command, args.secret_namespace, args.secret_name)
    username, password = extract_registry_credentials(secret, args.registry_host)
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
    except (KeyError, RuntimeError, urllib.error.URLError, json.JSONDecodeError) as exc:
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
