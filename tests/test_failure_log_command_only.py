"""Verify durable command logs for jobs that do not mount Kubernetes credentials."""

from __future__ import annotations

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread

import pytest
import yaml

from k8s import persist_k8s_failure_logs as persistence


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
                "k8s.run_with_python_failure_logging",
                "--",
                sys.executable,
                "-c",
                "import sys; print('safe stdout'); print('safe stderr', file=sys.stderr); "
                f"raise SystemExit({exit_code})",
            ],
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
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


def test_cvat_deployer_packages_the_command_only_runtime(tmp_path):
    """Run the deployed wrapper from its actual ConfigMap projection outside the repo."""
    root = Path(__file__).resolve().parents[1]
    fake_bin = tmp_path / "bin"
    requests = tmp_path / "requests"
    fake_bin.mkdir()
    requests.mkdir()
    kubectl = fake_bin / "kubectl"
    kubectl.write_text(
        f"#!{sys.executable}\n"
        "import os,pathlib,sys\n"
        "root=pathlib.Path(os.environ['CVAT_RENDER_DIR'])\n"
        "index=len(list(root.glob('request-*')))\n"
        "(root/f'request-{index}').write_text(sys.stdin.read())\n"
        "print('captured')\n"
    )
    kubectl.chmod(0o755)
    environment = {
        **os.environ,
        "PATH": str(fake_bin) + os.pathsep + os.environ["PATH"],
        "CVAT_RENDER_DIR": str(requests),
    }
    result = subprocess.run(
        ["bash", str(root / "storage/recovery/deploy_cvat_coordinated_backup.sh"), "--enable"],
        env=environment,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    config = json.loads((requests / "request-0").read_text())
    cronjob = yaml.safe_load((requests / "request-1").read_text())
    pod = cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
    projection = next(v for v in pod["volumes"] if v["name"] == "scripts")["configMap"]
    assert projection["name"] == config["metadata"]["name"]
    assert config["immutable"] is True and cronjob["spec"]["suspend"] is False
    payload = tmp_path / "payload"
    for item in projection["items"]:
        path = payload / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(config["data"][item["key"]])
    command = pod["containers"][0]["command"]
    assert command[:5] == ["python3", "-u", "-m", "k8s.run_with_python_failure_logging", "--"]
    with _s3_uploads() as (endpoint, uploads):
        result = subprocess.run(
            [sys.executable, *command[1:5], sys.executable, "-c", "raise SystemExit(7)"],
            env={
                **environment,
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
