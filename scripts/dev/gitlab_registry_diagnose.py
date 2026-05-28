#!/usr/bin/env python3
"""Diagnose GitLab registry auth flows.

Use GitLab API v4 for metadata and registry `/v2` only for manifest/blob transfer. A `/v2`
401 response that includes a Bearer challenge from GitLab's `jwt/auth` service means the
registry is requesting a token exchange, not that the credentials are necessarily wrong.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from enum import Enum
from typing import Any, cast


_AUTH_PARAM_RE = re.compile(r'(\w+)="([^"]*)"')


class RegistryAuthOutcome(str, Enum):
    """Classify the response from a registry challenge probe.

    The enum distinguishes the expected GitLab Bearer-token exchange from a plain unauthorized
    response so the CLI can report the next diagnostic step more clearly.
    """

    BEARER_CHALLENGE = "bearer_challenge"
    UNAUTHORIZED = "unauthorized"
    OTHER = "other"


def parse_www_authenticate(header: str | None) -> dict[str, str]:
    """Parse a ``WWW-Authenticate`` header into a lowercase-keyed mapping.

    Args:
        header: Raw header value from an HTTP response, or ``None`` when absent.

    Returns:
        A dictionary containing the auth scheme plus any parsed challenge parameters.
    """

    if not header:
        return {}

    scheme, _, params_text = header.partition(" ")
    parsed = {"scheme": scheme.strip()}
    for match in _AUTH_PARAM_RE.finditer(params_text):
        parsed[match.group(1).lower()] = match.group(2)
    return parsed


def classify_registry_401(header: str | None) -> RegistryAuthOutcome:
    """Classify a 401 registry response by its auth challenge.

    Args:
        header: Raw ``WWW-Authenticate`` header from the registry response.

    Returns:
        The normalized auth outcome used by the CLI summary.
    """

    params = parse_www_authenticate(header)
    if (
        params.get("scheme", "").lower() == "bearer"
        and "jwt/auth" in params.get("realm", "")
        and params.get("service", "") in {"", "container_registry"}
    ):
        return RegistryAuthOutcome.BEARER_CHALLENGE
    return RegistryAuthOutcome.UNAUTHORIZED


def build_v4_project_url(api_base: str, project_path: str) -> str:
    """Build the GitLab API v4 project URL for a path-based project lookup.

    Args:
        api_base: Base GitLab API v4 URL.
        project_path: GitLab path-with-namespace identifier.

    Returns:
        The fully qualified project lookup URL.
    """

    return f"{api_base.rstrip('/')}/projects/{urllib.parse.quote(project_path, safe='')}"


def build_v4_registry_repositories_url(api_base: str, project_id: int) -> str:
    """Build the GitLab API v4 registry repository listing URL for a project.

    Args:
        api_base: Base GitLab API v4 URL.
        project_id: Numeric GitLab project identifier.

    Returns:
        The fully qualified repository-listing URL.
    """

    return f"{api_base.rstrip('/')}/projects/{project_id}/registry/repositories"


def build_v4_registry_tag_url(
    api_base: str, project_id: int, repository_id: int, tag: str
) -> str:
    """Build the GitLab API v4 URL for a specific registry tag.

    Args:
        api_base: Base GitLab API v4 URL.
        project_id: Numeric GitLab project identifier.
        repository_id: Numeric GitLab registry repository identifier.
        tag: Registry tag name to inspect.

    Returns:
        The fully qualified registry-tag metadata URL.
    """

    tag_path = urllib.parse.quote(tag, safe="")
    return (
        f"{api_base.rstrip('/')}/projects/{project_id}/registry/repositories/"
        f"{repository_id}/tags/{tag_path}"
    )


def build_registry_manifest_url(registry_host: str, repository_path: str, tag: str) -> str:
    """Build the registry ``/v2`` manifest URL for a repo/tag pair.

    Args:
        registry_host: Registry hostname to probe.
        repository_path: Repository path under the registry.
        tag: Manifest tag to inspect.

    Returns:
        The manifest URL used for the unauthenticated challenge probe.
    """

    return f"https://{registry_host.rstrip('/')}/v2/{repository_path}/manifests/{tag}"


def http_get_json(url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], Any]:
    """Fetch JSON from a URL and return the response status, headers, and payload.

    Args:
        url: Fully qualified HTTP endpoint.
        headers: Request headers to send, typically including ``PRIVATE-TOKEN``.

    Returns:
        A tuple of ``(status, headers, payload)`` for the decoded JSON response.
    """

    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode())
        return response.status, dict(response.headers.items()), payload


def probe_registry_challenge(manifest_url: str) -> tuple[int, str | None]:
    """Probe a registry manifest URL without auth and capture the challenge header.

    Args:
        manifest_url: Registry manifest endpoint to probe with ``HEAD``.

    Returns:
        A tuple of ``(status_code, www_authenticate_header)``.
    """

    request = urllib.request.Request(manifest_url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.headers.get("WWW-Authenticate")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("WWW-Authenticate")


def lookup_v4_registry_tag(
    api_base: str,
    project_path: str,
    repository_path: str,
    tag: str,
    private_token: str,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Look up the project, repository, and tag metadata via GitLab API v4.

    Args:
        api_base: Base GitLab API v4 URL.
        project_path: Path-with-namespace for the GitLab project.
        repository_path: Registry repository path to match inside the project.
        tag: Registry tag name to resolve.
        private_token: GitLab private token used for API access.

    Returns:
        A tuple of ``(project, repository, tag_data)`` dictionaries.

    Raises:
        RuntimeError: If any project, repository, or tag lookup fails.
    """

    project_status, _, project_payload = http_get_json(
        build_v4_project_url(api_base, project_path),
        {"PRIVATE-TOKEN": private_token},
    )
    if project_status != 200:
        raise RuntimeError(f"Project lookup failed with status {project_status}")

    project = cast(dict[str, Any], project_payload)
    project_id = int(str(project["id"]))
    repos_status, _, repositories_payload = http_get_json(
        build_v4_registry_repositories_url(api_base, project_id),
        {"PRIVATE-TOKEN": private_token},
    )
    if repos_status != 200:
        raise RuntimeError(f"Repository lookup failed with status {repos_status}")

    repositories = cast(list[dict[str, Any]], repositories_payload)
    matched_repository: dict[str, Any] | None = None
    for repository in repositories:
        path = str(repository.get("path", ""))
        if path == repository_path or path.endswith(f"/{repository_path}"):
            matched_repository = repository
            break

    if matched_repository is None:
        raise RuntimeError(f"No registry repository matched {repository_path}")

    repository_id = int(str(matched_repository["id"]))
    tag_status, _, tag_payload = http_get_json(
        build_v4_registry_tag_url(api_base, project_id, repository_id, tag),
        {"PRIVATE-TOKEN": private_token},
    )
    if tag_status != 200:
        raise RuntimeError(f"Registry tag lookup failed with status {tag_status}")

    tag_data = cast(dict[str, Any], tag_payload)
    return project, matched_repository, tag_data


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
        help="GitLab project path, e.g. ihv-cenic1/ih",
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

    manifest_url = build_registry_manifest_url(
        args.registry_host, args.registry_repo, args.tag
    )
    status, www_authenticate = probe_registry_challenge(manifest_url)
    print(f"V2_STATUS {status}")

    challenge = classify_registry_401(www_authenticate)
    print(f"V2_CLASSIFICATION {challenge.value}")
    if www_authenticate:
        params = parse_www_authenticate(www_authenticate)
        print(f"V2_WWW_AUTHENTICATE {www_authenticate}")
        if challenge == RegistryAuthOutcome.BEARER_CHALLENGE:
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

    project, repository, tag_data = lookup_v4_registry_tag(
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
