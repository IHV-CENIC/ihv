#!/usr/bin/env python3
"""Probe GitLab API v4 registry access with the live push-secret credentials.

The helper loads the ``gitlab-registry-push`` Kubernetes Secret, reuses the shared Docker
config credential extraction helper, and uses GitLab API v4 endpoints to confirm project and
registry repository visibility. Use ``gitlab_registry_v2_probe.py`` for Docker Registry HTTP
API v2 Bearer-token, manifest, and blob transfer diagnostics.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

try:
    from scripts.dev.direct_script_bootstrap import bootstrap_repo_root
except ModuleNotFoundError:  # Direct execution from scripts/dev.
    from direct_script_bootstrap import bootstrap_repo_root

bootstrap_repo_root()

from scripts.subprocess_bootstrap import load_run_text_command  # noqa: E402
from scripts.dev.registry_secret_helpers import (  # noqa: E402
    extract_registry_credentials,
    load_secret,
)

run_text_command = load_run_text_command()


def fetch(url: str, token: str) -> tuple[int, str]:
    """Fetch one GitLab API endpoint for the access probe.

    HTTP error responses are intentionally returned as status/body pairs so the CLI can print
    GitLab's diagnostic payload instead of hiding it behind an exception.

    Args:
        url: Fully qualified GitLab API URL.
        token: Private token used in the ``PRIVATE-TOKEN`` request header.

    Returns:
        A tuple of ``(status_code, response_body)`` for either success or HTTP error responses.

    Raises:
        urllib.error.URLError: If the request cannot reach GitLab at all.
    """

    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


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
        json.JSONDecodeError: If the Secret, project response, or repository response is not
            valid JSON on a successful HTTP status.
        subprocess.CalledProcessError: If ``kubectl get secret`` fails.
    """

    secret = load_secret(run_text_command, "ihv-cenic", "gitlab-registry-push")
    _, token = extract_registry_credentials(secret, "gitlab-registry.nrp-nautilus.io")

    base = "https://gitlab.nrp-nautilus.io/api/v4"
    project_status, project_body = fetch(f"{base}/projects/ihv-cenic%2Fihv", token)
    print(f"PROJECT_STATUS {project_status}")
    if project_status == 200:
        project = json.loads(project_body)
        print(f"PROJECT_ID {project.get('id')}")
        print(f"PROJECT_PATH {project.get('path_with_namespace')}")
        print(f"PROJECT_REGISTRY_ENABLED {project.get('container_registry_enabled')}")
        print(f"PROJECT_REGISTRY_ACCESS {project.get('container_registry_access_level')}")
    else:
        print(project_body)

    repos_status, repos_body = fetch(
        f"{base}/projects/ihv-cenic%2Fihv/registry/repositories",
        token,
    )
    print(f"REPOS_STATUS {repos_status}")
    if repos_status == 200:
        repos = json.loads(repos_body)
        print(f"REPOS_COUNT {len(repos)}")
        for repo in repos:
            print(f"REPO {repo.get('path')} {repo.get('status')} {repo.get('location')}")
    else:
        print(repos_body)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
