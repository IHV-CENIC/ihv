"""Registry digest resolution tests for the shared image-builder shell function."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.support.shell_script_test_support import write_executable

REPO_ROOT = Path(__file__).resolve().parents[3]
COMMON_SH = REPO_ROOT / "k8s/images/k8s_image_build_common.sh"
BUILDERS = (
    "k8s/images/build_runtime_image_in_k8s.sh",
    "ingestion/deploy/dagster/build_dagster_image_in_k8s.sh",
    "map/scripts/build_frontend_image_in_k8s.sh",
    "map/scripts/build_i360_media_sdk_image_in_k8s.sh",
    "k8s/images/build_support_image_in_k8s.sh",
    "vision/cvat/scripts/build_cvat_runtime_image_in_k8s.sh",
)
DIGEST = "sha256:" + "a" * 64


@pytest.mark.parametrize("builder", BUILDERS)
def test_builders_use_shared_registry_digest_resolution(builder: str) -> None:
    """Keep every builder on the shared digest lookup while retaining its own image exports."""

    source = (REPO_ROOT / builder).read_text()
    lookup = 'image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}"'
    # The shared publish step owns the lookup for every builder that uses it.
    assert lookup in COMMON_SH.read_text()
    assert lookup in source or 'k8s_image_build_publish "${root}"' in source
    assert "k8s_image_build_common.sh" in source
    assert "MANIFEST_GET" not in source
    assert "probe_output=" not in source


@pytest.mark.parametrize("inherited_path", [None, "existing/python/path"])
@pytest.mark.parametrize(
    ("lookup_output", "lookup_error", "lookup_status"),
    [
        (f"{DIGEST}\n", "", 0),
        ("", "Registry has no manifest for the image.\n", 1),
    ],
    ids=["digest", "absent"],
)
def test_registry_digest_hands_the_image_to_the_lookup_command(
    tmp_path: Path,
    inherited_path: str | None,
    lookup_output: str,
    lookup_error: str,
    lookup_status: int,
) -> None:
    """Pass the image, Secret, and package path to the lookup and keep its result."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    write_executable(
        fake_bin / "python3",
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$PYTHONPATH" "$@" > "$LOOKUP_LOG"\n'
        'printf "%s" "$LOOKUP_OUTPUT"\n'
        'printf "%s" "$LOOKUP_ERROR" >&2\n'
        'exit "$LOOKUP_STATUS"\n',
    )
    checkout = tmp_path / "checkout with spaces"
    image = "registry.example:5000/group/nested/image:review-tag"
    log = tmp_path / "lookup.log"
    env = os.environ.copy()
    env.update(
        PATH=f"{fake_bin}:{os.environ['PATH']}",
        LOOKUP_LOG=str(log),
        LOOKUP_OUTPUT=lookup_output,
        LOOKUP_ERROR=lookup_error,
        LOOKUP_STATUS=str(lookup_status),
    )
    if inherited_path is None:
        env.pop("PYTHONPATH", None)
    else:
        env["PYTHONPATH"] = inherited_path
    proc = subprocess.run(
        [
            "bash",
            "-c",
            'set -euo pipefail\nsource "$1"\nshift\n'
            'digest="$(k8s_image_registry_digest "$@")"\nprintf "%s\\n" "$digest"',
            "digest-test",
            str(COMMON_SH),
            str(checkout),
            image,
            "review-ns",
            "push-secret",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert proc.returncode == lookup_status, proc.stderr
    assert proc.stdout == lookup_output
    assert proc.stderr == lookup_error
    assert log.read_text().splitlines() == [
        str(checkout) + (f":{inherited_path}" if inherited_path else ""),
        "-m",
        "k8s.images.gitlab_registry",
        image,
        "--secret-namespace",
        "review-ns",
        "--secret-name",
        "push-secret",
    ]
