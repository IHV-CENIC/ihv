#!/usr/bin/env python3
"""Diagnose GitLab registry auth flows.

Use GitLab API v4 for metadata and registry `/v2` only for manifest/blob transfer. A `/v2`
401 response that includes a Bearer challenge from GitLab's `jwt/auth` service means the
registry is requesting a token exchange, not that the credentials are necessarily wrong.
"""

from __future__ import annotations

import argparse
from enum import Enum
import os

from k8s.dev import gitlab_registry_v4_client as _v4
from k8s.images.gitlab_registry import (
    build_manifest_url,
    parse_www_authenticate,
    probe_registry_challenge,
)


class _RegistryAuthOutcome(str, Enum):
    """Classify the response from a registry challenge probe.

    The enum distinguishes the expected GitLab Bearer-token exchange from a plain unauthorized
    response so the summary can report the next step clearly.
    """

    BEARER_CHALLENGE = "bearer_challenge"
    UNAUTHORIZED = "unauthorized"


def _classify_challenge(header: str | None) -> _RegistryAuthOutcome:
    """Classify a registry response by its auth challenge.

    Args:
        header: Raw ``WWW-Authenticate`` header from the registry response.

    Returns:
        ``BEARER_CHALLENGE`` for a GitLab ``jwt/auth`` Bearer challenge, else ``UNAUTHORIZED``.
    """

    params = parse_www_authenticate(header)
    if (
        params.get("scheme", "").lower() == "bearer"
        and "jwt/auth" in params.get("realm", "")
        and params.get("service", "") in {"", "container_registry"}
    ):
        return _RegistryAuthOutcome.BEARER_CHALLENGE
    return _RegistryAuthOutcome.UNAUTHORIZED


def main(argv: list[str] | None = None) -> int:
    """Run the registry diagnosis helper from the command line.

    Args:
        argv: Optional argument vector for tests or programmatic use.

    Returns:
        ``0`` after printing the diagnosis summary.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-path",
        required=True,
        help="GitLab project path, e.g. ihv-cenic1/ihv",
    )
    parser.add_argument(
        "--registry-repo",
        required=True,
        help="Registry repository path, e.g. ihv-cenic1/ih/colmap-runner",
    )
    parser.add_argument("--tag", required=True, help="Registry tag to inspect")
    parser.add_argument(
        "--registry-host",
        default="gitlab-registry.nrp-nautilus.io",
        help="Registry host to probe for /v2 challenge responses",
    )
    parser.add_argument(
        "--gitlab-api-base",
        default="https://gitlab.nrp-nautilus.io/api/v4",
        help="GitLab API v4 base URL",
    )
    parser.add_argument(
        "--gitlab-token",
        default=os.environ.get("GITLAB_TOKEN", ""),
        help="GitLab private token for API v4 lookups",
    )
    parser.add_argument(
        "--skip-v4",
        action="store_true",
        help="Skip the GitLab API v4 metadata lookup",
    )
    args = parser.parse_args(argv)

    manifest_url = build_manifest_url(
        args.registry_host,
        args.registry_repo,
        args.tag,
    )
    status, www_authenticate = probe_registry_challenge(manifest_url)
    print(f"V2_STATUS {status}")

    challenge = _classify_challenge(www_authenticate)
    print(f"V2_CLASSIFICATION {challenge.value}")
    if www_authenticate:
        params = parse_www_authenticate(www_authenticate)
        print(f"V2_WWW_AUTHENTICATE {www_authenticate}")
        if challenge == _RegistryAuthOutcome.BEARER_CHALLENGE:
            print(
                "V2_NEXT_STEP registry challenge -> use GitLab API v4 metadata lookup before"
                " calling the credentials bad"
            )
        else:
            print("V2_NEXT_STEP registry request failed without a GitLab Bearer challenge")

        if params.get("realm"):
            print(f"V2_REALM {params['realm']}")
        if params.get("service"):
            print(f"V2_SERVICE {params['service']}")
        if params.get("scope"):
            print(f"V2_SCOPE {params['scope']}")

    if args.skip_v4:
        return 0

    if not args.gitlab_token:
        print("V4_SKIPPED missing GitLab token; pass --gitlab-token or set GITLAB_TOKEN")
        return 0

    project, repository, tag_data = _v4.lookup_v4_registry_tag(
        args.gitlab_api_base,
        args.project_path,
        args.registry_repo,
        args.tag,
        args.gitlab_token,
    )
    print(f"V4_PROJECT {project.get('id')} {project.get('path_with_namespace')}")
    print(f"V4_REPOSITORY {repository.get('id')} {repository.get('path')}")
    print(f"V4_TAG {tag_data.get('name')} {tag_data.get('digest')}")
    print(f"V4_LOCATION {tag_data.get('location')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main"]
