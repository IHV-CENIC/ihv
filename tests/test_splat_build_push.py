"""Regression tests for the local splat image build/push helper."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[1]
BUILD_PUSH_SH = REPO_ROOT / "splat" / "images" / "build_push.sh"


def run_build_push(
    env_overrides: dict[str, str],
    path_prefix: Path,
) -> subprocess.CompletedProcess[str]:
    """Run the local build helper with one controlled environment and PATH prefix."""
    env = os.environ.copy()
    env.update(env_overrides)
    env["PATH"] = f"{path_prefix}:/usr/bin:/bin"
    return subprocess.run(
        ["/bin/bash", str(BUILD_PUSH_SH)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_build_push_requires_registry_repo_without_old_splat_alias(tmp_path: Path) -> None:
    """Require REGISTRY_REPO instead of silently accepting the removed SPLAT alias."""
    proc = run_build_push(
        {
            "SPLAT_REGISTRY_REPO": "ghcr.io/example/project",
            "TAG": "demo",
        },
        tmp_path,
    )

    assert proc.returncode == 2
    assert "Missing REGISTRY_REPO" in proc.stderr


def test_build_push_uses_registry_env_and_optional_host_override(tmp_path: Path) -> None:
    """Use REGISTRY_* variables for login and push without the removed SPLAT aliases."""
    docker_log = tmp_path / "docker.log"
    docker_stdin = tmp_path / "docker.stdin"

    write_executable(
        tmp_path / "docker",
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$*\" >>\"$DOCKER_LOG\"\n"
        "if [[ \"$1\" == \"login\" ]]; then\n"
        "  cat >\"$DOCKER_STDIN\"\n"
        "fi\n",
    )

    proc = run_build_push(
        {
            "REGISTRY_REPO": "registry.example.com/myteam",
            "REGISTRY_HOST": "ghcr.io",
            "REGISTRY_USERNAME": "ci-user",
            "REGISTRY_PASSWORD": "secret-token",
            "TAG": "demo",
            "PUSH": "1",
            "DOCKER_LOG": str(docker_log),
            "DOCKER_STDIN": str(docker_stdin),
        },
        tmp_path,
    )

    assert proc.returncode == 0, proc.stderr
    assert docker_stdin.read_text(encoding="utf-8") == "secret-token"
    assert docker_log.read_text(encoding="utf-8").splitlines() == [
        "build -t registry.example.com/myteam/colmap-runner:demo -f "
        f"{REPO_ROOT / 'splat' / 'images' / 'colmap-runner' / 'Dockerfile'} "
        f"{REPO_ROOT / 'splat'}",
        "build -t registry.example.com/myteam/splat-trainer-base:demo -f "
        f"{REPO_ROOT / 'splat' / 'images' / 'splat-trainer' / 'Dockerfile'} "
        f"{REPO_ROOT / 'splat' / 'images' / 'splat-trainer'}",
        "build -t registry.example.com/myteam/splat-trainer:demo --build-arg "
        "BASE_TRAIN_IMAGE=registry.example.com/myteam/splat-trainer-base:demo -f "
        f"{REPO_ROOT / 'splat' / 'images' / 'splat-trainer' / 'Dockerfile.patch'} "
        f"{REPO_ROOT / 'splat' / 'images' / 'splat-trainer'}",
        "login ghcr.io -u ci-user --password-stdin",
        "push registry.example.com/myteam/colmap-runner:demo",
        "push registry.example.com/myteam/splat-trainer-base:demo",
        "push registry.example.com/myteam/splat-trainer:demo",
    ]
