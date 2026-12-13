"""Protect the shared upload, apply, and wait run for archive-backed image builds."""

from __future__ import annotations

from pathlib import Path
import shlex
import shutil

import pytest
import yaml

from tests.support.k8s_manifest_support import pod_spec_of
from tests.support.shell_script_test_support import run_shell, write_executable


ROOT = Path(__file__).resolve().parents[3]
TEMPLATE = "splat/k8s/jobs/build-train-image.job.yaml"
SETTINGS = """
K8S_NAMESPACE=build-namespace
REGISTRY_SECRET_NAME=registry-credentials
S3_SECRET_NAME=context-credentials
S3_CONTEXT_BUCKET=build-contexts
KANIKO_REGISTRY_MIRROR=mirror.invalid
KANIKO_IMAGE_DOWNLOAD_RETRY=4
IMAGE_ARCHIVE_PUBLISHER_IMAGE=registry.invalid/archive-publisher:fixture
"""


def _checkout(tmp_path: Path, *, upload_exit: int = 0) -> Path:
    """Build a checkout whose upload, wait, and kubectl commands record their calls.

    Args:
        tmp_path: Test directory that holds the checkout and the call log.
        upload_exit: Exit status for the recorded upload.

    Returns:
        The checkout root.
    """

    root = tmp_path / "checkout"
    (root / TEMPLATE).parent.mkdir(parents=True)
    shutil.copyfile(ROOT / TEMPLATE, root / TEMPLATE)
    (root / "k8s/images").mkdir(parents=True)
    write_executable(
        root / "k8s/images/upload_buildctx_from_archive.sh",
        "#!/bin/sh\n"
        'echo "upload $ARCHIVE_PATH $S3_CONTEXT_KEY $K8S_NAMESPACE $S3_SECRET_NAME'
        ' $S3_CONTEXT_BUCKET" >>"$CALLS"\n'
        f"exit {upload_exit}\n",
    )
    (root / "k8s/jobs").mkdir(parents=True)
    write_executable(
        root / "k8s/jobs/wait_job.sh",
        '#!/bin/sh\necho "wait $1 $2 ${WAIT_TIMEOUT:-unset}" >>"$CALLS"\n',
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    write_executable(
        bin_dir / "kubectl",
        '#!/bin/sh\necho "kubectl $*" >>"$CALLS"\ncat >"$MANIFEST"\nexit "${APPLY_EXIT:-0}"\n',
    )
    return root


def _run(
    tmp_path: Path, root: Path, prefix: str = "", suffix: str = "", setup: str = ""
) -> tuple[int, list[str], str]:
    """Run the shared archive build once against a recording checkout.

    Args:
        tmp_path: Test directory that holds the call log and the applied manifest.
        root: Checkout root passed to the function.
        prefix: Shell assignments placed before the function call.
        suffix: Shell text placed after the function call.
        setup: Shell text run after the libraries load and before the call.

    Returns:
        The exit status, the recorded calls, and the applied manifest text.
    """

    calls = tmp_path / "calls.log"
    manifest = tmp_path / "applied.yaml"
    script = (
        "set -euo pipefail\n"
        f'export PATH={shlex.quote(str(tmp_path / "bin"))}:"$PATH"\n'
        f"export CALLS={shlex.quote(str(calls))} MANIFEST={shlex.quote(str(manifest))}\n"
        "unset IMAGE_PUBLISH_PARALLEL_COPIES WAIT_TIMEOUT\n"
        f"source {shlex.quote(str(ROOT / 'k8s/images/k8s_runtime_images.sh'))}\n"
        f"source {shlex.quote(str(ROOT / 'k8s/jobs/manifest_rendering.sh'))}\n"
        f"source {shlex.quote(str(ROOT / 'k8s/images/k8s_image_build_common.sh'))}\n"
        + SETTINGS
        + setup
        + f"{prefix}k8s_image_run_archive_build {shlex.quote(str(root))} /contexts/app.tgz "
        f"archives/app.tgz build-app registry.invalid/app:fixture app/Dockerfile{suffix}\n"
        'echo after >>"$CALLS"\n'
    )
    result = run_shell(script)
    lines = calls.read_text().splitlines() if calls.exists() else []
    text = manifest.read_text() if manifest.exists() else ""
    return result.returncode, lines, text


def test_run_uploads_applies_the_rendered_job_and_waits(tmp_path: Path) -> None:
    """Upload the context, apply one complete Job, and wait with the caller's timeout."""

    root = _checkout(tmp_path)

    status, calls, applied = _run(tmp_path, root, prefix="WAIT_TIMEOUT=90m ")

    assert status == 0
    assert calls == [
        "upload /contexts/app.tgz archives/app.tgz build-namespace context-credentials"
        " build-contexts",
        "kubectl -n build-namespace apply -f -",
        "wait build-app build-namespace 90m",
        "after",
    ]
    job = yaml.safe_load(applied)
    assert job["metadata"]["name"] == "build-app"
    spec = pod_spec_of(job)
    fetch = {item["name"]: item for item in spec["initContainers"]}["fetch-context"]
    assert {item["name"]: item["value"] for item in fetch["env"] if "value" in item}[
        "S3_CONTEXT_KEY"
    ] == "archives/app.tgz"
    publisher = {item["name"]: item for item in spec["containers"]}["image-publish"]
    assert {item["name"]: item.get("value") for item in publisher["env"]}[
        "IMAGE_PUBLISH_PARALLEL_COPIES"
    ] == "1"
    assert "registry.invalid/app:fixture" in applied
    assert "/workspace/app/Dockerfile" in applied


def test_failed_upload_starts_no_job(tmp_path: Path) -> None:
    """Return the upload status before any manifest reaches the cluster."""

    root = _checkout(tmp_path, upload_exit=4)

    status, calls, applied = _run(tmp_path, root)

    assert status == 4
    assert [line.split()[0] for line in calls] == ["upload"]
    assert applied == ""


def test_failed_render_applies_nothing(tmp_path: Path) -> None:
    """Stop before kubectl when the Job template cannot render, even outside errexit."""

    root = _checkout(tmp_path)
    (root / TEMPLATE).unlink()

    status, calls, applied = _run(tmp_path, root, suffix=' || echo "returned $?" >>"$CALLS"')

    assert status == 0
    assert [line.split()[0] for line in calls] == ["upload", "returned", "after"]
    assert calls[1] != "returned 0"
    assert applied == ""


def test_caller_copy_count_reaches_the_publisher(tmp_path: Path) -> None:
    """Pass a caller's parallel copy count into the rendered publisher."""

    root = _checkout(tmp_path)

    status, _calls, applied = _run(
        tmp_path, root, setup="export IMAGE_PUBLISH_PARALLEL_COPIES=4\n"
    )

    assert status == 0
    spec = pod_spec_of(yaml.safe_load(applied))
    publisher = {item["name"]: item for item in spec["containers"]}["image-publish"]
    assert {item["name"]: item.get("value") for item in publisher["env"]}[
        "IMAGE_PUBLISH_PARALLEL_COPIES"
    ] == "4"


def test_failed_apply_skips_the_wait(tmp_path: Path) -> None:
    """Return the kubectl status without waiting for a Job that was not created."""

    root = _checkout(tmp_path)

    status, calls, _applied = _run(tmp_path, root, setup="export APPLY_EXIT=6\n")

    assert status == 6
    assert [line.split()[0] for line in calls] == ["upload", "kubectl"]


def test_failed_middle_render_step_stops_before_kubectl(tmp_path: Path) -> None:
    """Keep errexit for every render step, not only the last one."""

    root = _checkout(tmp_path)
    renderer = 'render_kaniko_job_template() { false; echo "kind: Job"; }\n'

    status, calls, applied = _run(tmp_path, root, setup=renderer)

    assert status != 0
    assert [line.split()[0] for line in calls] == ["upload"]
    assert applied == ""


@pytest.mark.parametrize(
    "size,exported,expected",
    [
        (" 12Gi", "", "12Gi"),
        (" 12Gi", "export IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY=64Gi\n", "64Gi"),
        ("", "", "48Gi"),
    ],
    ids=["builder-size", "caller-export-wins", "default"],
)
def test_builder_size_sets_the_kaniko_memory(
    tmp_path: Path, size: str, exported: str, expected: str
) -> None:
    """Request the builder's measured size, unless the caller exports another size."""

    root = _checkout(tmp_path)

    status, _calls, applied = _run(
        tmp_path,
        root,
        suffix=size,
        setup="unset IMAGE_BUILD_RESOURCE_TRAIN_KANIKO_MEMORY\n" + exported,
    )

    assert status == 0
    spec = pod_spec_of(yaml.safe_load(applied))
    kaniko = {item["name"]: item for item in spec["initContainers"]}["kaniko-build"]
    assert kaniko["resources"]["requests"]["memory"] == expected
    assert kaniko["resources"]["limits"]["memory"] == expected
