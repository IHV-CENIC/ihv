"""Verify durable command logs for jobs that do not mount Kubernetes credentials."""

from __future__ import annotations

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread

import pytest
import yaml

from k8s.failure_logging import persist_k8s_failure_logs as persistence
from tests.support.cvat_backup_packaging_support import render_backup_jobs
from tests.support.native_image_context import unpack_native_context

JOB_LIBRARY = Path(__file__).resolve().parents[2] / "k8s/jobs/kubernetes_manifest_jobs.sh"


@contextmanager
def _s3_uploads():
    """Retain synthetic signed PUT bodies from the real upload transport."""
    uploads = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_PUT(self):
            assert self.headers.get("Authorization", "").startswith("AWS4-HMAC-SHA256 ")
            uploads[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", uploads
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize("exit_code", [0, 7])
def test_wrapper_retains_command_artifacts_without_a_service_account(tmp_path, exit_code):
    """A failed child keeps its status and uploads logs without Kubernetes access."""
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "k8s.failure_logging.run_with_python_failure_logging",
                "--",
                sys.executable,
                "-c",
                "import sys; print('safe stdout'); print('safe stderr', file=sys.stderr); "
                f"raise SystemExit({exit_code})",
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                "TMPDIR": str(tmp_path),
                "PERSIST_COMMAND_LOGS_ONLY": "1",
                "PERSIST_FAILURE_LOGS": "1",
                "SEND_FAILURE_ALERTS": "0",
                "POD_NAME": "fixture-pod",
                "POD_NAMESPACE": "fixture-ns",
                "RESOURCE_NAME": "fixture-pod",
                "RESOURCE_TYPE": "pod",
                "LOG_S3_BUCKET": "fixture-bucket",
                "LOG_S3_PREFIX": "fixture-logs",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "KUBERNETES_SERVICE_HOST": "invalid.fixture.test",
            },
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == exit_code, result.stderr
    assert "safe stdout" in result.stdout and "safe stderr" in result.stderr
    if exit_code == 0:
        assert uploads == {}
    else:
        artifacts = {Path(key).name: value for key, value in uploads.items()}
        assert set(artifacts) == {
            "stdout.log",
            "stderr.log",
            "wrapped-command.env",
            "metadata.env",
        }, result.stderr
        assert artifacts["stdout.log"] == b"safe stdout\n"
        assert artifacts["stderr.log"] == b"safe stderr\n"
        assert b"exit_code=7" in artifacts["wrapped-command.env"]
        assert b"fixture-secret" not in b"".join(artifacts.values())
        assert all("/fixture-logs/pod/fixture-ns/fixture-pod/" in key for key in uploads)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("apply_mode", "enabled", "denied", "runtime_ready", "captures"),
    [
        ("archive-rejection", True, True, True, True),
        ("archive-rejection", True, False, True, False),
        ("archive-rejection", False, True, True, False),
        ("plain", True, True, True, False),
        (None, True, True, True, False),
        ("archive-rejection", True, False, False, False),
        ("archive-rejection", True, True, False, False),
    ],
)
def test_rejection_archive_retains_a_failed_apply_before_the_job_exists(
    tmp_path, apply_mode, enabled, denied, runtime_ready, captures
):
    """Keep the original apply result and archive only a requested, failed apply.

    ``None`` omits the mode argument, as the four-argument callers do.
    """
    namespace, job_name = "batch-ns", "stage-fixture"
    owner = JOB_LIBRARY
    manifest = tmp_path / "staged job.yaml"
    manifest.touch()
    if not runtime_ready:
        # A copy in another checkout finds that checkout's interpreter, which cannot archive.
        copied_owner = tmp_path / "k8s/jobs/kubernetes_manifest_jobs.sh"
        copied_owner.parent.mkdir(parents=True)
        copied_owner.write_bytes(owner.read_bytes())
        owner = copied_owner
        python = tmp_path / ".venv/bin/python"
        python.parent.mkdir(parents=True)
        python.write_text("#!/bin/sh\nexit 8\n")
        python.chmod(0o700)
    applied = tmp_path / "apply.log"
    binary = tmp_path / "kubectl"
    binary.write_text(
        """#!/bin/sh
set -eu
[ "$#" -eq 5 ] && [ "$1" = -n ] && [ "$2" = "$FIXTURE_NAMESPACE" ] &&
    [ "$3" = apply ] && [ "$4" = -f ] && [ "$5" = "$FIXTURE_MANIFEST" ] || exit 44
printf '%s\\n' apply >> "$FIXTURE_APPLIED"
if [ "$FIXTURE_DENIED" = 1 ]; then
    printf '%s\\n' 'Forbidden: admission webhook denied the request: quota exceeded' >&2
    printf '%s\\n' "$AWS_SESSION_TOKEN" >&2
    exit 17
fi
printf '%s\\n' 'job created'
"""
    )
    binary.chmod(0o700)
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [
                "/bin/bash",
                "-c",
                """
set -euo pipefail
source "$1"
shift
wait_for_k8s_job_completion() { printf 'wait %s %s %s\\n' "$1" "$2" "$3"; }
run_staged_k8s_job "$@"
""",
                "fixture",
                str(owner),
                str(manifest),
                namespace,
                job_name,
                "required",
                *([] if apply_mode is None else [apply_mode]),
            ],
            env={
                "PATH": f"{tmp_path}:{Path(sys.executable).parent}:{os.defpath}",
                "TMPDIR": str(tmp_path),
                "FIXTURE_NAMESPACE": namespace,
                "FIXTURE_MANIFEST": str(manifest),
                "FIXTURE_DENIED": str(int(denied)),
                "FIXTURE_APPLIED": str(applied),
                "PERSIST_FAILURE_LOGS": str(int(enabled)),
                "LOG_S3_BUCKET": "fixture-bucket",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "AWS_SESSION_TOKEN": "fixture-session-token",
                "POD_NAMESPACE": "wrong-from-parent",
                "KUBERNETES_SERVICE_HOST": "invalid.fixture.test",
            },
            text=True,
            capture_output=True,
            timeout=15,
            check=False,
        )
    assert applied.read_text() == "apply\n"
    fallback = apply_mode == "archive-rejection" and enabled and not runtime_ready
    assert ("The Job rejection archive is unavailable.\n" in result.stderr) == fallback
    if denied:
        assert result.returncode == 17, result.stderr
        assert "admission webhook denied the request: quota exceeded" in result.stderr
        assert result.stdout == ""
    else:
        assert result.returncode == 0, result.stderr
        assert result.stdout == f"job created\nwait {job_name} {namespace} required\n"
    if captures:
        artifacts = {Path(key).name: body for key, body in uploads.items()}
        assert set(artifacts) == {
            "stdout.log",
            "stderr.log",
            "wrapped-command.env",
            "metadata.env",
        }
        assert b"quota exceeded" in artifacts["stderr.log"]
        assert b"fixture-session-token" not in b"".join(artifacts.values())
        assert b"exit_code=17" in artifacts["wrapped-command.env"]
        assert all(f"/_logs/job/{namespace}/{job_name}/" in key for key in uploads)
    else:
        assert uploads == {}


def test_unknown_apply_mode_submits_nothing(tmp_path):
    """Reject a misspelled apply mode before kubectl or the Job wait runs."""
    calls = tmp_path / "calls.log"
    binary = tmp_path / "kubectl"
    binary.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{calls}"\n')
    binary.chmod(0o700)
    result = subprocess.run(
        [
            "/bin/bash",
            "-c",
            f"""
set -euo pipefail
source "$1"
wait_for_k8s_job_completion() {{ printf 'wait\\n' >> "{calls}"; }}
run_staged_k8s_job job.yaml batch-ns stage-fixture required archive
""",
            "fixture",
            str(JOB_LIBRARY),
        ],
        env={"PATH": f"{tmp_path}:{os.defpath}"},
        text=True,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 2
    assert result.stderr == "Unknown apply mode for stage-fixture: archive\n"
    assert not calls.exists()


def test_command_only_capture_requires_an_existing_wrapper_bundle(
    tmp_path, monkeypatch, capsys
):
    """Reject a missing command bundle before client construction or upload."""
    monkeypatch.setattr(
        persistence.KubernetesServiceAccountClient,
        "from_environment",
        lambda: pytest.fail("Command-only capture attempted Kubernetes authentication"),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["persist", "pod", "fixture", "--command-logs-only"],
    )
    with pytest.raises(SystemExit) as error:
        persistence.main()
    assert error.value.code == 2
    assert "requires --include-dir" in capsys.readouterr().err
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "persist",
            "pod",
            "fixture",
            "--command-logs-only",
            "--include-dir",
            str(tmp_path),
        ],
    )
    with pytest.raises(SystemExit) as error:
        persistence.main()
    assert error.value.code == 2
    assert "requires stdout.log and stderr.log" in capsys.readouterr().err


def test_default_capture_still_reads_kubernetes_resources(tmp_path, monkeypatch):
    """The new opt-in does not disable API triage for existing persistence callers."""
    calls = []
    client = object()
    monkeypatch.setattr(
        persistence.KubernetesServiceAccountClient,
        "from_environment",
        lambda: calls.append("authenticate") or client,
    )
    monkeypatch.setattr(
        persistence,
        "capture_pod_bundle",
        lambda c, path, namespace, name, tail: calls.append((c, path, namespace, name, tail)),
    )

    class Uploader:
        def __init__(self, **kwargs):
            pass

        def upload_directory(self, directory, prefix):
            calls.append("upload")

    monkeypatch.setattr(persistence, "S3Uploader", Uploader)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "fixture-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fixture-secret")
    monkeypatch.setattr(
        sys,
        "argv",
        ["persist", "pod", "fixture", "fixture-ns", "--include-dir", str(tmp_path)],
    )
    assert persistence.main() == 0
    assert calls == [
        "authenticate",
        (client, tmp_path, "fixture-ns", "fixture", 2000),
        "upload",
    ]


def test_cvat_image_packages_the_command_only_runtime(tmp_path, monkeypatch):
    """Run the backup wrapper with the production image sources outside the repo."""
    (cronjob,) = render_backup_jobs(
        tmp_path, monkeypatch, "storage/recovery/deploy_cvat_coordinated_backup.sh", "--enable"
    )
    assert cronjob["spec"]["suspend"] is False
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    payload = unpack_native_context(tmp_path, "alert-audit-backup") / "runtime"
    command = pod["containers"][0]["command"]
    assert command[:5] == [
        "python3",
        "-u",
        "-m",
        "k8s.failure_logging.run_with_python_failure_logging",
        "--",
    ]
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [sys.executable, *command[1:5], sys.executable, "-c", "raise SystemExit(7)"],
            env={
                **os.environ,
                "PYTHONPATH": str(payload),
                "PERSIST_COMMAND_LOGS_ONLY": "1",
                "SEND_FAILURE_ALERTS": "0",
                "POD_NAME": "packaged-fixture",
                "POD_NAMESPACE": "fixture-ns",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "TMPDIR": str(tmp_path),
            },
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == 7, result.stderr
    assert {Path(key).name for key in uploads} == {
        "metadata.env",
        "stdout.log",
        "stderr.log",
        "wrapped-command.env",
    }, result.stderr


def test_free_space_manifest_archives_command_failure_without_api(tmp_path):
    """The free-space entrypoint retains failed command output without API access."""
    root = Path(__file__).resolve().parents[2]
    job = next(
        item
        for item in yaml.safe_load_all(
            (root / "storage/k8s/s3-to-cephfs-cronjob.yaml").read_text()
        )
        if item.get("kind") == "CronJob"
        and item["metadata"]["name"] == "ihv-cephfs-free-space-health"
    )
    container = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]["containers"][0]
    settings = {item["name"]: item["value"] for item in container["env"] if "value" in item}
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [
                sys.executable,
                *container["command"][1:],
                "import sys; print('free-space stdout'); "
                "print('free-space stderr', file=sys.stderr); raise SystemExit(23)",
            ],
            cwd=root,
            env={
                **os.environ,
                "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
                "PYTHONPATH": str(root),
                "TMPDIR": str(tmp_path),
                "PERSIST_FAILURE_LOGS": settings["PERSIST_FAILURE_LOGS"],
                "PERSIST_COMMAND_LOGS_ONLY": settings.get("PERSIST_COMMAND_LOGS_ONLY", "0"),
                "SEND_FAILURE_ALERTS": "0",
                "POD_NAME": "free-space-fixture",
                "POD_NAMESPACE": "fixture-ns",
                "RESOURCE_NAME": "free-space-fixture",
                "RESOURCE_TYPE": "pod",
                "LOG_S3_BUCKET": "fixture-bucket",
                "LOG_S3_PREFIX": "fixture-logs",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "KUBERNETES_SERVICE_HOST": "invalid.fixture.test",
            },
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == 23
    artifacts = {Path(key).name: value for key, value in uploads.items()}
    assert set(artifacts) == {
        "stdout.log",
        "stderr.log",
        "wrapped-command.env",
        "metadata.env",
    }, result.stderr
    assert artifacts["stdout.log"] == b"free-space stdout\n"
    assert artifacts["stderr.log"] == b"free-space stderr\n"
    assert b"exit_code=23" in artifacts["wrapped-command.env"]
    assert not list(tmp_path.iterdir())


def test_free_space_command_capture_uses_the_pinned_runtime_image():
    """Use the command-only wrapper and data claim directly from the pinned image."""
    root = Path(__file__).resolve().parents[2]
    job = next(
        item
        for item in yaml.safe_load_all(
            (root / "storage/k8s/s3-to-cephfs-cronjob.yaml").read_text()
        )
        if item.get("kind") == "CronJob"
        and item["metadata"]["name"] == "ihv-cephfs-free-space-health"
    )
    pod = job["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    assert "initContainers" not in pod
    assert {v["name"] for v in pod["volumes"]} == {"data"}
    assert pod["serviceAccountName"] == "ihv-s3-to-cephfs-sync"
    (container,) = pod["containers"]
    assert container["volumeMounts"] == [
        {"name": "data", "mountPath": "/data", "readOnly": True}
    ]
    assert "/ihv-failure-runtime@sha256:" in container["image"]
    assert container["command"][2] == "k8s.failure_logging.run_with_python_failure_logging"
    assert {"name": "PERSIST_COMMAND_LOGS_ONLY", "value": "1"} in container["env"]


def test_bounded_logs_keep_tail_and_redact_secrets_without_changing_live_output(tmp_path):
    """Retain bounded diagnostics across long lines, chunk edges and private arguments."""
    secret = "fixture-private-value-0123456789"
    output = "x" * 8187 + secret + "y" * 24000 + secret + " END\n"
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "k8s.failure_logging.run_with_python_failure_logging",
                "--",
                sys.executable,
                "-c",
                "import os,sys; value=os.environ['FIXTURE_OUTPUT']; "
                "sys.stdout.write(value); sys.stderr.write(value); raise SystemExit(19)",
                secret,
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                "TMPDIR": str(tmp_path),
                "PERSIST_COMMAND_LOGS_ONLY": "1",
                "PERSIST_LOG_MAX_BYTES": "128",
                "PERSIST_LOG_REDACT_ENV": "FIXTURE_SECRET",
                "FIXTURE_SECRET": secret,
                "FIXTURE_OUTPUT": output,
                "SEND_FAILURE_ALERTS": "0",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "POD_NAME": "bounded-fixture",
                "POD_NAMESPACE": "fixture-ns",
            },
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == 19, result.stderr
    assert result.stdout == output and output in result.stderr
    artifacts = {Path(key).name: value for key, value in uploads.items()}
    assert set(artifacts) == {
        "stdout.log",
        "stderr.log",
        "metadata.env",
        "wrapped-command.env",
    }
    for name in ["stdout.log", "stderr.log"]:
        assert 0 < len(artifacts[name]) <= 128
        assert artifacts[name].decode().endswith("[REDACTED] END\n")
    assert secret.encode() not in b"".join(artifacts.values())
    assert b"log_max_bytes=128" in artifacts["wrapped-command.env"]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("limit", ["-1", "invalid"])
def test_invalid_log_limit_fails_before_running_a_child(tmp_path, limit):
    """Reject an invalid capture policy before a command can have side effects."""
    marker = tmp_path / "child-ran"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "k8s.failure_logging.run_with_python_failure_logging",
            "--",
            sys.executable,
            "-c",
            "from pathlib import Path; Path(__import__('sys').argv[1]).touch()",
            str(marker),
        ],
        env={**os.environ, "PERSIST_LOG_MAX_BYTES": limit},
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 2 and "PERSIST_LOG_MAX_BYTES" in result.stderr
    assert not marker.exists()


def test_zip_runtime_imports_its_helpers_without_shadowing_the_application(tmp_path):
    """Archive a packaged failure while the application keeps its own common module."""
    from k8s.failure_logging.failure_logging_runtime import build_runtime_archive

    archive = tmp_path / "failure-logging.pyz"
    archive.write_bytes(build_runtime_archive())
    app = tmp_path / "app"
    (app / "common").mkdir(parents=True)
    (app / "common" / "__init__.py").write_text("VALUE='original application'\n")
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [
                sys.executable,
                str(archive),
                "--",
                sys.executable,
                "-c",
                "import common; print(common.VALUE); raise SystemExit(13)",
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(app),
                "SEND_FAILURE_ALERTS": "0",
                "PERSIST_COMMAND_LOGS_ONLY": "1",
                "PERSIST_LOG_MAX_BYTES": "128",
                "LOG_S3_ENDPOINT_URL": endpoint,
                "AWS_ACCESS_KEY_ID": "fixture-access",
                "AWS_SECRET_ACCESS_KEY": "fixture-secret",
                "POD_NAME": "zip-fixture",
                "POD_NAMESPACE": "fixture-ns",
            },
            cwd=app,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    assert result.returncode == 13 and "original application" in result.stdout
    artifacts = {Path(key).name: value for key, value in uploads.items()}
    assert set(artifacts) == {
        "stdout.log",
        "stderr.log",
        "wrapped-command.env",
        "metadata.env",
    }, result.stderr
    assert artifacts["stdout.log"] == b"original application\n"
