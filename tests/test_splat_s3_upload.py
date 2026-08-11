"""Regression tests for shared splat runtime S3 upload policy."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PIPELINE_COMMON = REPO_ROOT / "splat" / "images" / "splat-trainer" / "pipeline_common.sh"
COLMAP_OUTPUT_HELPERS = (
    REPO_ROOT / "splat" / "images" / "colmap-runner" / "colmap_output_helpers.sh"
)
TRAINING_OUTPUT_HELPERS = (
    REPO_ROOT / "splat" / "images" / "splat-trainer" / "nerfstudio_output_helpers.sh"
)
UPLOAD_ENV_NAMES = ("UPLOAD_S3", "S3_BUCKET", "S3_PREFIX_OUT", "S3_ENDPOINT_URL")


def run_pipeline_shell(
    script: str,
    *,
    helper: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run one shell snippet with shared policy and an optional stage helper loaded."""

    runtime_env = os.environ.copy()
    for name in UPLOAD_ENV_NAMES:
        runtime_env.pop(name, None)
    runtime_env.update(env or {})

    source_lines = [f"source '{PIPELINE_COMMON}'"]
    if helper is not None:
        source_lines.append(f"source '{helper}'")
    command = "\n".join(["set -euo pipefail", *source_lines, script])
    return subprocess.run(
        ["/bin/bash", "--noprofile", "--norc", "-lc", command],
        check=False,
        capture_output=True,
        text=True,
        env=runtime_env,
    )


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"UPLOAD_S3": "0"}, "UPLOAD_S3!=1; skipping S3 upload"),
        (
            {"UPLOAD_S3": "1", "S3_BUCKET": "bucket"},
            "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload",
        ),
    ],
)
def test_resolve_s3_output_base_skips_unconfigured_uploads(
    env: dict[str, str],
    message: str,
) -> None:
    """Keep disabled or incomplete upload settings as successful stage-level no-ops."""

    proc = run_pipeline_shell(
        "if resolve_s3_output_base; then exit 90; fi\n",
        env=env,
    )

    assert proc.returncode == 0
    assert proc.stdout == ""
    assert message in proc.stderr


def test_sync_s3_output_tree_owns_endpoint_retry_and_timing_policy() -> None:
    """Build the complete AWS request and record timing in the shared transport owner."""

    proc = run_pipeline_shell(
        """
aws_retry() {
    printf 'aws'
    printf ' <%s>' "$@"
    printf '\\n'
}
timing_log() {
    printf 'timing <%s> <%s>\\n' "$1" "$2"
}
sync_s3_output_tree \
    "/tmp/source tree" \
    "s3://bucket/prefix/output" \
    "Uploading test artifacts" \
    "s3_upload_test"
""",
        env={"S3_ENDPOINT_URL": "https://s3.example.invalid"},
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        (
            "aws <s3> <sync> <--only-show-errors> </tmp/source tree> "
            "<s3://bucket/prefix/output> <--endpoint-url> <https://s3.example.invalid>"
        ),
        "timing <s3_upload_test> <0>",
    ]
    assert "Uploading test artifacts" in proc.stderr


def test_sync_s3_output_tree_propagates_retry_failure_without_success_timing() -> None:
    """Return a failed retry result without writing a misleading successful timing record."""

    proc = run_pipeline_shell(
        """
aws_retry() { return 9; }
timing_log() { printf 'unexpected timing\\n'; }
set +e
sync_s3_output_tree /tmp/source s3://bucket/output "Uploading test" s3_upload_test
status=$?
set -e
printf 'status=%s\\n' "$status"
"""
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == "status=9\n"


def test_colmap_upload_helper_selects_stage_owned_artifact_trees() -> None:
    """Keep COLMAP output and log destinations in the COLMAP-specific helper."""

    proc = run_pipeline_shell(
        """
resolve_s3_output_base() { printf 's3://bucket/run\\n'; }
sync_s3_output_tree() {
    printf 'sync <%s> <%s> <%s> <%s>\\n' "$1" "$2" "$3" "$4"
}
COLMAP_ROOT="/work/custom-colmap"
maybe_upload_s3
""",
        helper=COLMAP_OUTPUT_HELPERS,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        (
            "sync </work/custom-colmap> <s3://bucket/run/colmap> "
            "<Uploading COLMAP artifacts to s3://bucket/run> <s3_upload_colmap>"
        ),
        (
            "sync </work/logs> <s3://bucket/run/logs/colmap> "
            "<Uploading COLMAP logs to s3://bucket/run/logs/colmap> "
            "<s3_upload_colmap_logs>"
        ),
    ]


def test_nerfstudio_upload_helpers_select_stage_owned_artifact_trees() -> None:
    """Keep training output suffixes and log destinations in the Nerfstudio helper."""

    proc = run_pipeline_shell(
        """
resolve_s3_output_base() { printf 's3://bucket/run\\n'; }
sync_s3_output_tree() {
    printf 'sync <%s> <%s> <%s> <%s>\\n' "$1" "$2" "$3" "${4:-}"
}
maybe_upload_s3 "/work/out" "exports"
maybe_upload_logs_s3
""",
        helper=TRAINING_OUTPUT_HELPERS,
    )

    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines() == [
        (
            "sync </work/out> <s3://bucket/run/exports> "
            "<Uploading outputs to s3://bucket/run/exports> <s3_upload_train>"
        ),
        (
            "sync </work/logs> <s3://bucket/run/logs/train> "
            "<Uploading logs to s3://bucket/run/logs/train> <>"
        ),
    ]


def test_stage_helpers_do_not_reintroduce_shared_upload_policy() -> None:
    """Keep upload gates and transport mechanics in the shared runtime owner."""

    common_source = PIPELINE_COMMON.read_text(encoding="utf-8")
    stage_sources = [
        COLMAP_OUTPUT_HELPERS.read_text(encoding="utf-8"),
        TRAINING_OUTPUT_HELPERS.read_text(encoding="utf-8"),
    ]

    assert "resolve_s3_output_base()" in common_source
    assert "sync_s3_output_tree()" in common_source
    for source in stage_sources:
        assert "resolve_s3_output_base()" not in source
        assert "sync_s3_output_tree()" not in source
        assert "UPLOAD_S3!=1; skipping S3 upload" not in source
        assert "S3_BUCKET/S3_PREFIX_OUT not set; skipping S3 upload" not in source
