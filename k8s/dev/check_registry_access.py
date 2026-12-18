#!/usr/bin/env python3
"""Probe GitLab API v4 registry access with the live push-secret credentials.

The helper reads the ``gitlab-registry-push`` Kubernetes Secret through
:func:`k8s.images.gitlab_registry.registry_credentials`, and uses GitLab API v4 endpoints to
confirm project and registry repository visibility.

For Docker Registry HTTP API v2 Bearer-token, manifest, and blob transfer diagnostics, use
``k8s.dev.gitlab_registry_v2_probe``.
"""

from __future__ import annotations

import json

from k8s.dev.gitlab_registry_v4_client import (
    build_v4_project_url,
    build_v4_registry_repositories_url,
    v4_get,
)
from k8s.images.gitlab_registry import registry_credentials

API_BASE = "https://gitlab.nrp-nautilus.io/api/v4"
PROJECT_PATH = "ihv-cenic1/ihv"


def _show(body: object) -> None:
    """Print an error body as GitLab sent it, so its diagnostic message stays readable."""
    print(body if isinstance(body, str) else json.dumps(body))


def main() -> int:
    """Report project and registry repository access using the live registry Secret.

    The token comes from the password field of the Docker config entry for
    ``gitlab-registry.nrp-nautilus.io``. The printed summary is meant for quick operator
    triage: project metadata first, then the visible registry repositories for the same
    project.

    Returns:
        ``0`` after printing the project/repository probe results.

    Raises:
        KeyError: If the Secret does not contain credentials for the expected registry host.
        ValueError: If the Secret has no ``.dockerconfigjson`` key, or its value is not
            base64-encoded UTF-8 JSON.
        urllib.error.URLError: If a request cannot reach GitLab at all.
        common.io.kubectl.KubectlError: If kubectl cannot read the Secret.
    """

    _, token = registry_credentials("gitlab-registry.nrp-nautilus.io")

    project_status, project = v4_get(build_v4_project_url(API_BASE, PROJECT_PATH), token)
    print(f"PROJECT_STATUS {project_status}")
    if project_status == 200:
        print(f"PROJECT_ID {project.get('id')}")
        print(f"PROJECT_PATH {project.get('path_with_namespace')}")
        print(f"PROJECT_REGISTRY_ENABLED {project.get('container_registry_enabled')}")
        print(f"PROJECT_REGISTRY_ACCESS {project.get('container_registry_access_level')}")
    else:
        _show(project)

    repos_status, repos = v4_get(
        build_v4_registry_repositories_url(API_BASE, PROJECT_PATH), token
    )
    print(f"REPOS_STATUS {repos_status}")
    if repos_status == 200:
        print(f"REPOS_COUNT {len(repos)}")
        for repo in repos:
            print(f"REPO {repo.get('path')} {repo.get('status')} {repo.get('location')}")
    else:
        _show(repos)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
