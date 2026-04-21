#!/usr/bin/env python3
from __future__ import annotations

import base64
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path


def _load_run_text_command():
    repo_root = Path(__file__).resolve().parents[2]
    mcp_src = repo_root / "mcp" / "src"
    for path in (str(repo_root), str(mcp_src)):
        if path not in sys.path:
            sys.path.insert(0, path)

    from ihv.subprocess_helpers import run_text_command

    return run_text_command


run_text_command = _load_run_text_command()


def get_secret_config() -> dict:
    result = run_text_command(
        ["kubectl", "-n", "ihv-cenic", "get", "secret", "gitlab-registry-push", "-o", "json"],
        check=True,
    )
    secret = json.loads(result.stdout)
    dockerconfig = base64.b64decode(secret["data"][".dockerconfigjson"]).decode()
    return json.loads(dockerconfig)


def fetch(url: str, token: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def main() -> int:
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
