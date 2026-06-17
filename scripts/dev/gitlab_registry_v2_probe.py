#!/usr/bin/env python3
"""Probe GitLab registry v2 manifest and blob access with the live push secret.

The helper loads credentials from the configured registry push Secret, follows the Bearer-token
exchange advertised by the registry challenge, fetches one manifest, and prints a small header
trace for the config blob plus a configurable number of layer blobs.

Examples:
    python3 scripts/dev/gitlab_registry_v2_probe.py \
      --registry-repo ihv-cenic1/ihv/colmap-runner \
      --tag 20260414-rebuild3
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any, cast

try:
    from scripts.dev.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from scripts/dev.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from scripts.subprocess_bootstrap import (  # noqa: E402
    bootstrap_repo_paths,
    load_run_text_command,
)

bootstrap_repo_paths()
from scripts.dev.registry_secret_helpers import (  # noqa: E402
    extract_registry_credentials,
    load_secret,
)
import scripts.dev.gitlab_registry_v2_probe_helpers as registry_probe_helpers  # noqa: E402

run_text_command = load_run_text_command()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the registry v2 probe CLI.

    Returns:
        The populated argparse namespace for the probe command.
    """
    return registry_probe_helpers.build_parser().parse_args()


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
        if exc.code != 401:
            raise RuntimeError(f"Expected 401 challenge, got {exc.code}") from exc
        challenge_header = exc.headers.get("WWW-Authenticate")
        params = registry_probe_helpers.parse_www_authenticate(challenge_header)
        realm = params.get("realm")
        scope = params.get("scope")
        if not challenge_header or not realm or not scope:
            raise RuntimeError(f"Unparseable registry auth challenge: {challenge_header}")

        token_url = registry_probe_helpers.build_token_url(
            realm,
            params.get("service", ""),
            scope,
        )
        token_request = urllib.request.Request(
            token_url,
            headers={
                "Authorization": registry_probe_helpers.build_basic_auth_header(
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
) -> tuple[dict[str, Any], dict[str, str]]:
    """Fetch one registry manifest with the supplied Bearer token.

    Args:
        manifest_url: Manifest URL to fetch.
        token: Bearer token acquired from the registry challenge exchange.

    Returns:
        A tuple of ``(manifest_payload, response_headers)``.
    """

    request = urllib.request.Request(
        manifest_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.docker.distribution.manifest.v2+json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        manifest = cast(dict[str, Any], json.loads(response.read().decode()))
        return manifest, dict(response.headers.items())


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
    return registry_probe_helpers.filter_trace_lines(result.stdout)


def main(argv: list[str] | None = None) -> int:
    """Run the registry v2 manifest/blob probe CLI.

    Args:
        argv: Optional argument vector for tests or programmatic use.

    Returns:
        ``0`` after printing the probe trace, or a non-zero code on failure.
    """

    args = parse_args() if argv is None else parse_args_from(argv)
    manifest_url = registry_probe_helpers.build_manifest_url(
        args.registry_host,
        args.registry_repo,
        args.tag,
    )

    try:
        secret = load_secret(run_text_command, args.secret_namespace, args.secret_name)
        username, password = extract_registry_credentials(secret, args.registry_host)
        token, challenge_header = fetch_registry_token(manifest_url, username, password)
        manifest, headers = fetch_manifest(manifest_url, token)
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

    print(f"CHALLENGE {challenge_header}")
    challenge = registry_probe_helpers.parse_www_authenticate(challenge_header)
    if challenge.get("realm"):
        print(f"REALM {challenge['realm']}")
    if challenge.get("service"):
        print(f"SERVICE {challenge['service']}")
    if challenge.get("scope"):
        print(f"SCOPE {challenge['scope']}")

    print(
        "MANIFEST_GET",
        headers.get(":status", "200"),
        headers.get("Docker-Content-Digest"),
        headers.get("Content-Length"),
        headers.get("Content-Type"),
    )

    for digest in registry_probe_helpers.collect_blob_digests(
        manifest,
        args.layer_limit,
    ):
        blob_url = f"https://{args.registry_host}/v2/{args.registry_repo}/blobs/{digest}"
        print(f"BLOB_HEAD {digest}")
        for line in fetch_blob_trace(blob_url, token)[:8]:
            print(line)

    return 0


def parse_args_from(argv: list[str]) -> argparse.Namespace:
    """Parse CLI arguments from an explicit argv list.

    Args:
        argv: Argument vector excluding the program name.

    Returns:
        Parsed namespace for tests or programmatic invocation.
    """
    return registry_probe_helpers.build_parser().parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(main())
