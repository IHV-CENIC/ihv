"""Regression tests for the storage bucket-job wrappers."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tests.support.shell_script_test_support import copy_executable, read_lines


REPO_ROOT = Path(__file__).resolve().parents[4]
STORAGE_SCRIPTS_DIR = REPO_ROOT / "storage" / "scripts"


def setup_storage_wrapper_repo(tmp_path: Path, *script_names: str) -> tuple[Path, Path]:
    """Stage the real storage wrappers with fake splat and Kubernetes helper owners."""
    temp_repo = tmp_path / "repo"
    storage_scripts_dir = temp_repo / "storage" / "scripts"
    splat_scripts_dir = temp_repo / "splat" / "scripts"
    k8s_runtime_dir = temp_repo / "k8s" / "runtime"
    k8s_jobs_dir = temp_repo / "k8s" / "jobs"
    admin_dir = storage_scripts_dir / "s3_admin"
    for directory in (admin_dir, splat_scripts_dir, k8s_runtime_dir, k8s_jobs_dir):
        directory.mkdir(parents=True)

    copy_executable(STORAGE_SCRIPTS_DIR / "common.sh", storage_scripts_dir / "common.sh")
    for script_name in script_names:
        copy_executable(
            STORAGE_SCRIPTS_DIR / "s3_admin" / script_name, admin_dir / script_name
        )

    run_log = tmp_path / "run.log"
    (splat_scripts_dir / "scene_identity.sh").write_text(
        "#!/bin/bash\nset -euo pipefail\nload_storage_config() { :; }\n",
        encoding="utf-8",
    )
    for helper_name in ("kubectl_runtime.sh", "kubernetes_secret_sync.sh"):
        (k8s_runtime_dir / helper_name).write_text(
            "#!/bin/bash\nset -euo pipefail\n",
            encoding="utf-8",
        )
    (splat_scripts_dir / "incluster_storage_job.sh").write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "prepare_incluster_storage_job() { printf 'run-123\\n'; }\n",
        encoding="utf-8",
    )
    (k8s_jobs_dir / "manifest_rendering.sh").write_text(
        "#!/bin/bash\nset -euo pipefail\n",
        encoding="utf-8",
    )
    (k8s_jobs_dir / "kubernetes_manifest_jobs.sh").write_text(
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        'run_rendered_k8s_job() { printf \'%s\\n\' "$@" >"$RUN_LOG"; }\n',
        encoding="utf-8",
    )
    return temp_repo, run_log


def default_env(run_log: Path) -> dict[str, str]:
    """Build the shared env used by the storage wrapper regressions."""
    env = os.environ.copy()
    env.update(
        {
            "RUN_LOG": str(run_log),
            "K8S_NAMESPACE": "demo-ns",
            "S3_SECRET_NAME": "demo-secret",
            "S3_BUCKET": "demo-bucket",
            "S3_ENDPOINT_URL": "https://s3.example.invalid",
        }
    )
    return env


def test_create_s3_bucket_uses_shared_storage_job_helper(tmp_path: Path) -> None:
    """Keep the create wrapper on the shared bounded-job submission path."""
    temp_repo, run_log = setup_storage_wrapper_repo(tmp_path, "create_s3_bucket.sh")
    proc = subprocess.run(
        [
            "/bin/bash",
            str(temp_repo / "storage" / "scripts" / "s3_admin" / "create_s3_bucket.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=default_env(run_log),
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(run_log) == [
        str(temp_repo / "splat" / "k8s" / "jobs" / "s3-mkbucket.job.yaml"),
        "s3-mkbucket.job.yaml",
        "demo-ns",
        "s3-mkbucket-run-123",
        "required",
        "RUN_ID",
        "run-123",
        "S3_SECRET_NAME",
        "demo-secret",
        "S3_BUCKET",
        "demo-bucket",
    ]


def test_copy_s3_bucket_uses_shared_storage_job_helper(tmp_path: Path) -> None:
    """Keep the bucket-copy wrapper on the shared bounded-job submission path."""
    temp_repo, run_log = setup_storage_wrapper_repo(tmp_path, "copy_s3_bucket.sh")
    env = default_env(run_log)
    env.update(
        {
            "S3_SRC_BUCKET": "source-bucket",
            "S3_DST_BUCKET": "dest-bucket",
            "S3_SYNC_ARGS": "--delete",
        }
    )

    proc = subprocess.run(
        [
            "/bin/bash",
            str(temp_repo / "storage" / "scripts" / "s3_admin" / "copy_s3_bucket.sh"),
        ],
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(run_log) == [
        str(temp_repo / "splat" / "k8s" / "jobs" / "s3-sync.job.yaml"),
        "s3-sync.job.yaml",
        "demo-ns",
        "s3-sync-run-123",
        "required",
        "RUN_ID",
        "run-123",
        "S3_SECRET_NAME",
        "demo-secret",
        "S3_SRC_BUCKET",
        "source-bucket",
        "S3_DST_BUCKET",
        "dest-bucket",
        "S3_SYNC_ARGS",
        "--delete",
    ]


def test_set_public_read_policy_waits_with_required_mode(tmp_path: Path) -> None:
    """Use the blocking wait mode and pass the explicit public prefix to the Job."""
    temp_repo, run_log = setup_storage_wrapper_repo(tmp_path, "set_public_read_policy.sh")

    env = default_env(run_log)

    proc = subprocess.run(
        [
            "/bin/bash",
            str(temp_repo / "storage" / "scripts" / "s3_admin" / "set_public_read_policy.sh"),
        ],
        input="y\n",
        check=False,
        capture_output=True,
        text=True,
        cwd=temp_repo,
        env=env,
    )

    assert proc.returncode == 0, proc.stderr
    assert read_lines(run_log) == [
        str(temp_repo / "splat" / "k8s" / "jobs" / "s3-public-read-policy.job.yaml"),
        "s3-public-read-policy.job.yaml",
        "demo-ns",
        "s3-public-policy-run-123",
        "required",
        "RUN_ID",
        "run-123",
        "S3_SECRET_NAME",
        "demo-secret",
        "S3_BUCKET",
        "demo-bucket",
        "S3_PUBLIC_READ_PREFIX",
        "IHV/PUBLISHED/",
    ]


def test_public_read_policy_is_limited_to_the_published_prefix() -> None:
    """Prevent the maintenance Job from making the entire data bucket anonymous-read."""
    manifest = (
        REPO_ROOT / "splat" / "k8s" / "jobs" / "s3-public-read-policy.job.yaml"
    ).read_text(encoding="utf-8")

    assert 'value: "__S3_PUBLIC_READ_PREFIX__"' in manifest
    assert '"s3:prefix": [' in manifest
    assert '"__S3_PUBLIC_READ_PREFIX__*"' in manifest
    assert '"arn:aws:s3:::__S3_BUCKET__/__S3_PUBLIC_READ_PREFIX__*"' in manifest
    assert '"arn:aws:s3:::__S3_BUCKET__/*"' not in manifest
    assert '"s3:PutObject"' not in manifest
    assert '"s3:DeleteObject"' not in manifest


def test_set_public_read_policy_rejects_unsafe_prefix(tmp_path: Path) -> None:
    """Reject empty, absolute, and parent-traversing public object prefixes."""
    temp_repo, run_log = setup_storage_wrapper_repo(tmp_path, "set_public_read_policy.sh")

    for unsafe_prefix in ("/", "/public/", "IHV/../private/"):
        env = default_env(run_log)
        env["S3_PUBLIC_READ_PREFIX"] = unsafe_prefix
        proc = subprocess.run(
            [
                "/bin/bash",
                str(
                    temp_repo
                    / "storage"
                    / "scripts"
                    / "s3_admin"
                    / "set_public_read_policy.sh"
                ),
            ],
            input="y\n",
            check=False,
            capture_output=True,
            text=True,
            cwd=temp_repo,
            env=env,
        )

        assert proc.returncode == 2
        assert "must be a non-empty relative object prefix" in proc.stderr
