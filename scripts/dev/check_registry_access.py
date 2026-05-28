#!/usr/bin/env python3
"""Probe GitLab registry access with the live push-secret credentials.

The helper loads the `gitlab-registry-push` Kubernetes Secret, extracts the GitLab token from
the Docker config payload, and uses GitLab API v4 endpoints to confirm project and registry
repository visibility.
"""

from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def _load_run_text_command():
    """Import ``run_text_command`` after adding the repo and MCP source roots to ``sys.path``.

    Returns:
        The shared subprocess helper used to invoke ``kubectl``.
    """

    repo_root = Path(__file__).resolve().parents[2]
    mcp_src = repo_root / "mcp" / "src"
    for path in (str(repo_root), str(mcp_src)):
        if path not in sys.path:
            sys.path.insert(0, path)

    from ihv.subprocess_helpers import run_text_command

    return run_text_command


run_text_command = _load_run_text_command()


def get_secret_config() -> dict:
    """Load and decode the Docker config stored in the registry push Secret.

    Returns:
        The parsed ``.dockerconfigjson`` payload from the Kubernetes Secret.
    """

    result = run_text_command(
        ["kubectl", "-n", "ihv-cenic", "get", "secret", "gitlab-registry-push", "-o", "json"],
        check=True,
    )
    secret = json.loads(result.stdout)
    dockerconfig = base64.b64decode(secret["data"][".dockerconfigjson"]).decode()
    return json.loads(dockerconfig)


def fetch(url: str, token: str) -> tuple[int, str]:
    """Fetch one GitLab API endpoint with the supplied private token.

    Args:
        url: Fully qualified GitLab API URL.
        token: Private token used in the ``PRIVATE-TOKEN`` request header.

    Returns:
        A tuple of ``(status_code, response_body)`` for either success or HTTP error responses.
    """

    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def main() -> int:
    """Report project and registry repository access using the live registry Secret.

    Returns:
        ``0`` after printing the project/repository probe results.
    """

    cfg = get_secret_config()
    entry = cfg["auths"]["gitlab-registry.nrp-nautilus.io"]
    token = entry["password"]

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
