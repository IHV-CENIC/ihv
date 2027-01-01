"""Contract coverage for the shared Bash reader of Kubernetes Secret values."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from dev.tools.python_sources import tracked_source_paths
from tests.support.shell_script_test_support import (
    write_executable,
    write_kubectl_secret_fake,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
LIBRARY = REPO_ROOT / "k8s/runtime/k8s_secret_values.sh"
SECRETS = {
    "demo-ns/s3-credentials": {
        "AWS_ACCESS_KEY_ID": "demo-access",
        "AWS_SECRET_ACCESS_KEY": "demo-secret",
        "S3_ENDPOINT_URL": "https://s3.example.test",
    }
}


def _run(
    tmp_path: Path, script: str, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run one Bash snippet with the library sourced and the kubectl double on PATH.

    Args:
        tmp_path: Test directory that receives the kubectl double and a failing ``base64``.
        script: Bash commands that run after ``set -euo pipefail`` and the library load.
        env: Extra environment values for the snippet.

    Returns:
        The finished Bash process with its text output.
    """

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir(exist_ok=True)
    write_kubectl_secret_fake(fake_bin / "kubectl", SECRETS)
    write_executable(fake_bin / "base64", "#!/bin/sh\nexit 2\n")
    return subprocess.run(
        ["bash", "-c", f'set -euo pipefail; source "$1"; {script}', "bash", str(LIBRARY)],
        env={"PATH": f"{fake_bin}:/usr/bin:/bin", **(env or {})},
        text=True,
        capture_output=True,
        check=False,
    )


def test_secret_value_prints_the_decoded_value_without_a_local_base64_tool(
    tmp_path: Path,
) -> None:
    """kubectl decodes the value, so the failing ``base64`` stub is never called."""

    result = _run(tmp_path, "k8s_secret_value demo-ns s3-credentials AWS_ACCESS_KEY_ID")

    assert result.returncode == 0, result.stderr
    assert result.stdout == "demo-access"


def test_secret_value_prints_nothing_for_a_missing_key_and_fails_for_a_missing_secret(
    tmp_path: Path,
) -> None:
    """Keep the two kubectl outcomes apart so strict callers can stop on a missing Secret."""

    missing_key = _run(tmp_path, "k8s_secret_value demo-ns s3-credentials ABSENT")
    missing_secret = _run(tmp_path, "k8s_secret_value demo-ns absent-secret AWS_ACCESS_KEY_ID")

    assert (missing_key.returncode, missing_key.stdout) == (0, "")
    assert missing_secret.returncode == 1
    assert missing_secret.stdout == ""


def test_fill_unset_env_keeps_set_values_maps_keys_and_exports_the_rest(
    tmp_path: Path,
) -> None:
    """Fill only unset or empty variables, and let a child process see each filled value."""

    result = _run(
        tmp_path,
        "k8s_secret_fill_unset_env demo-ns s3-credentials "
        "AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY LOG_S3_ENDPOINT_URL=S3_ENDPOINT_URL; "
        'bash -c \'printf "%s|%s|%s" "$AWS_ACCESS_KEY_ID" "$AWS_SECRET_ACCESS_KEY" '
        '"$LOG_S3_ENDPOINT_URL"\'',
        env={"AWS_ACCESS_KEY_ID": "operator-access", "AWS_SECRET_ACCESS_KEY": ""},
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "operator-access|demo-secret|https://s3.example.test"


def test_fill_unset_env_exports_empty_values_when_the_secret_is_unreadable(
    tmp_path: Path,
) -> None:
    """A failed read leaves the check to the caller instead of stopping a strict shell."""

    result = _run(
        tmp_path,
        "k8s_secret_fill_unset_env demo-ns absent-secret AWS_ACCESS_KEY_ID; "
        'bash -c \'printf "%s|%s" "${AWS_ACCESS_KEY_ID+set}" "$AWS_ACCESS_KEY_ID"\'',
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "set|"
    assert result.stderr == ""


def test_only_the_shared_library_decodes_secret_values_in_shell() -> None:
    """Keep each Bash Secret read on the one kubectl-decoded template.

    A script of a kustomize folder runs in a container from its ConfigMap, and the library is
    not in that container, so the check leaves it out, as it did when the script was inline.
    """

    pattern = re.compile(r"""jsonpath=["']?\{\.data[.\[]|base64decode""")
    offenders = [
        str(path.relative_to(REPO_ROOT))
        for path in tracked_source_paths(REPO_ROOT, "*.sh", include_tests=True)
        if path != LIBRARY
        and not (path.parent / "kustomization.yaml").exists()
        and pattern.search(path.read_text(encoding="utf-8"))
    ]

    assert offenders == []
