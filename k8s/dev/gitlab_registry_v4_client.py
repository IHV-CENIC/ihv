"""Read project, repository, and tag metadata through the GitLab API v4."""

from __future__ import annotations

import json
from typing import Any, cast
import urllib.parse
import urllib.request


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
    """Build the API v4 registry repository listing URL for a project.

    Args:
        api_base: Base GitLab API v4 URL.
        project_id: Numeric GitLab project identifier.

    Returns:
        The fully qualified repository-listing URL.
    """

    return f"{api_base.rstrip('/')}/projects/{project_id}/registry/repositories"


def build_v4_registry_tag_url(
    api_base: str,
    project_id: int,
    repository_id: int,
    tag: str,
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


def http_get_json(url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], Any]:
    """Fetch JSON from a URL and return its status, headers, and payload.

    Args:
        url: Fully qualified HTTP endpoint.
        headers: Request headers to send, typically including ``PRIVATE-TOKEN``.

    Returns:
        A tuple of ``(status, headers, payload)`` for the decoded JSON response.

    Raises:
        json.JSONDecodeError: If the response is not valid JSON.
        urllib.error.URLError: If the request fails.
    """

    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode())
        return response.status, dict(response.headers.items()), payload


def lookup_v4_registry_tag(
    api_base: str,
    project_path: str,
    repository_path: str,
    tag: str,
    private_token: str,
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    """Look up project, repository, and tag metadata through GitLab API v4.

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

    request_headers = {"PRIVATE-TOKEN": private_token}
    project_status, _, project_payload = http_get_json(
        build_v4_project_url(api_base, project_path),
        request_headers,
    )
    if project_status != 200:
        raise RuntimeError(f"Project lookup failed with status {project_status}")

    project = cast(dict[str, Any], project_payload)
    project_id = int(str(project["id"]))
    repos_status, _, repositories_payload = http_get_json(
        build_v4_registry_repositories_url(api_base, project_id),
        request_headers,
    )
    if repos_status != 200:
        raise RuntimeError(f"Repository lookup failed with status {repos_status}")

    repositories = cast(list[dict[str, Any]], repositories_payload)
    matched_repository = next(
        (
            repository
            for repository in repositories
            if str(repository.get("path", "")) == repository_path
            or str(repository.get("path", "")).endswith(f"/{repository_path}")
        ),
        None,
    )
    if matched_repository is None:
        raise RuntimeError(f"No registry repository matched {repository_path}")

    repository_id = int(str(matched_repository["id"]))
    tag_status, _, tag_payload = http_get_json(
        build_v4_registry_tag_url(api_base, project_id, repository_id, tag),
        request_headers,
    )
    if tag_status != 200:
        raise RuntimeError(f"Registry tag lookup failed with status {tag_status}")

    tag_data = cast(dict[str, Any], tag_payload)
    return project, matched_repository, tag_data


__all__ = [
    "build_v4_project_url",
    "build_v4_registry_repositories_url",
    "build_v4_registry_tag_url",
    "http_get_json",
    "lookup_v4_registry_tag",
]
