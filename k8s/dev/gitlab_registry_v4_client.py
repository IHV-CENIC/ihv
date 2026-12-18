"""Read project, repository, and tag metadata through the GitLab API v4.

``check_registry_access`` and ``gitlab_registry_diagnose`` both read the API through
:func:`v4_get`, so each sees an HTTP error's status and GitLab's message the same way.
"""

from __future__ import annotations

import json
from typing import Any, cast
import urllib.error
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


def build_v4_registry_repositories_url(api_base: str, project: int | str) -> str:
    """Build the API v4 registry repository listing URL for a project.

    Args:
        api_base: Base GitLab API v4 URL.
        project: Numeric GitLab project identifier, or its path-with-namespace.

    Returns:
        The fully qualified repository-listing URL.
    """

    if isinstance(project, str):
        return f"{build_v4_project_url(api_base, project)}/registry/repositories"
    return f"{api_base.rstrip('/')}/projects/{project}/registry/repositories"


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


def v4_get(url: str, token: str) -> tuple[int, Any]:
    """GET one API v4 URL with a private token, and return its status and body.

    An HTTP error returns its status and body too, so a caller can show GitLab's message.

    Args:
        url: Fully qualified GitLab API URL.
        token: Private token for the ``PRIVATE-TOKEN`` header.

    Returns:
        The status and the decoded JSON body, or the body text when it is not JSON.

    Raises:
        urllib.error.URLError: If the request cannot reach GitLab at all.
    """

    request = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status, body = response.status, response.read().decode()
    except urllib.error.HTTPError as error:
        with error:
            status, body = error.code, error.read().decode()
    try:
        return status, json.loads(body)
    except json.JSONDecodeError:
        return status, body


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
        urllib.error.URLError: If a request cannot reach GitLab at all.
    """

    project_status, project_payload = v4_get(
        build_v4_project_url(api_base, project_path), private_token
    )
    if project_status != 200:
        raise RuntimeError(f"Project lookup failed with status {project_status}")

    project = cast(dict[str, Any], project_payload)
    project_id = int(str(project["id"]))
    repos_status, repositories_payload = v4_get(
        build_v4_registry_repositories_url(api_base, project_id), private_token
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
    tag_status, tag_payload = v4_get(
        build_v4_registry_tag_url(api_base, project_id, repository_id, tag), private_token
    )
    if tag_status != 200:
        raise RuntimeError(f"Registry tag lookup failed with status {tag_status}")

    tag_data = cast(dict[str, Any], tag_payload)
    return project, matched_repository, tag_data


__all__ = [
    "build_v4_project_url",
    "build_v4_registry_repositories_url",
    "build_v4_registry_tag_url",
    "lookup_v4_registry_tag",
    "v4_get",
]
