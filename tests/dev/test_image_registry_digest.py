"""Registry digest resolution tests using local probe output and command evidence."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess

import pytest

from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[2]
COMMON_SH = REPO_ROOT / "k8s/images/k8s_image_build_common.sh"
BUILDERS = (
    "k8s/images/build_runtime_image_in_k8s.sh",
    "ingestion/dagster/build_dagster_image_in_k8s.sh",
    "map/scripts/build_frontend_image_in_k8s.sh",
    "map/scripts/build_i360_media_sdk_image_in_k8s.sh",
    "k8s/images/build_support_image_in_k8s.sh",
    "yolo/scripts/build_cvat_runtime_image_in_k8s.sh",
)
DIGEST = "sha256:" + "a" * 64


@pytest.mark.parametrize("builder", BUILDERS)
def test_builders_use_shared_registry_digest_resolution(builder: str) -> None:
    """Keep every builder on the shared probe while retaining its own image exports."""

    source = (REPO_ROOT / builder).read_text()
    assert (
        'image_digest="$(k8s_image_registry_digest "${root}" "${destination_image}"' in source
    )
    assert "k8s_image_build_common.sh" in source
    assert "MANIFEST_GET" not in source
    assert "probe_output=" not in source


@pytest.mark.parametrize("digest_label", [None, "digest"])
@pytest.mark.parametrize("inherited_path", [None, "existing/python/path"])
@pytest.mark.parametrize(
    ("probe_output", "probe_status", "expected_status"),
    [
        (f"MANIFEST_GET 200 {DIGEST} 12\n", 0, 0),
        (f"MANIFEST_GET 200 {DIGEST}\nMANIFEST_GET 200 sha256:{'b' * 64}\n", 0, 0),
        (f"MANIFEST_HEAD 200 {DIGEST}\nMANIFEST_GET 200 sha256:short\n", 0, 1),
        (f"MANIFEST_GET 200 sha256:{'A' * 64}\n", 0, 1),
        ("", 0, 1),
        (f"MANIFEST_GET 200 {DIGEST}\n", 7, 7),
        (f"MANIFEST_GET 200 {DIGEST}\n", 0, 13),
    ],
    ids=[
        "valid",
        "first-valid",
        "wrong-row-or-length",
        "uppercase",
        "empty",
        "probe-failure",
        "parser-failure",
    ],
)
def test_registry_digest_preserves_probe_contract(
    tmp_path: Path,
    digest_label: str | None,
    inherited_path: str | None,
    probe_output: str,
    probe_status: int,
    expected_status: int,
) -> None:
    """Preserve probe arguments, environment, first digest selection, and failure output."""

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    if expected_status == 13:
        write_executable(
            fake_bin / "awk", '#!/usr/bin/env bash\nprintf "parser failed\\n" >&2\nexit 13\n'
        )
    write_executable(
        fake_bin / "python3",
        "#!/usr/bin/env bash\n"
        'printf "%s\\n" "$PYTHONPATH" "$@" > "$PROBE_LOG"\n'
        'printf "%s" "$PROBE_OUTPUT"\n'
        'printf "%s" "$PROBE_ERROR" >&2\n'
        'exit "$PROBE_STATUS"\n',
    )
    checkout = tmp_path / "checkout with spaces"
    image = "registry.example:5000/group/nested/image:review-tag"
    log = tmp_path / "probe.log"
    env = os.environ.copy()
    env.update(
        PATH=f"{fake_bin}:{os.environ['PATH']}",
        PROBE_LOG=str(log),
        PROBE_OUTPUT=probe_output,
        PROBE_STATUS=str(probe_status),
        PROBE_ERROR="probe failed\n" if probe_status else "",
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
            *([digest_label] if digest_label else []),
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert proc.returncode == expected_status, proc.stderr
    assert proc.stdout == (DIGEST + "\n" if expected_status == 0 else "")
    expected_error = ""
    if probe_status:
        expected_error = "probe failed\n"
    elif expected_status == 13:
        expected_error = "parser failed\n"
    elif expected_status:
        expected_error = (
            f"Registry probe did not return a {digest_label or 'manifest digest'} "
            f"for {image}.\n"
            f"{probe_output.rstrip(chr(10))}\n"
        )
    assert proc.stderr == expected_error
    assert log.read_text().splitlines() == [
        str(checkout) + (f":{inherited_path}" if inherited_path else ""),
        "-m",
        "k8s.dev.gitlab_registry_v2_probe",
        "--registry-host",
        "registry.example:5000",
        "--registry-repo",
        "group/nested/image",
        "--tag",
        "review-tag",
        "--secret-namespace",
        "review-ns",
        "--secret-name",
        "push-secret",
        "--layer-limit",
        "0",
    ]
