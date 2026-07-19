"""Regression tests for the shared subprocess helper module and Python consumers."""

from __future__ import annotations

import base64
import importlib
import json
import subprocess
from pathlib import Path
import zipfile

import pytest

from ihv.subprocess_helpers import require_binary, run_text_command


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_require_binary_returns_the_resolved_path(monkeypatch):
    """Return the executable location resolved from the caller's path."""
    monkeypatch.setattr("ihv.subprocess_helpers.shutil.which", lambda _name: "/usr/bin/tool")

    assert require_binary("tool") == "/usr/bin/tool"


def test_require_binary_reports_a_missing_executable(monkeypatch):
    """Raise a clear error when the requested executable is unavailable."""
    monkeypatch.setattr("ihv.subprocess_helpers.shutil.which", lambda _name: None)

    with pytest.raises(FileNotFoundError, match="tool"):
        require_binary("tool")


def test_run_text_command_uses_text_capture_defaults(monkeypatch):
    """Forward the shared text-capture defaults into ``subprocess.run``."""
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Record subprocess arguments while returning a fixed successful result."""
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="ok\n", stderr="warn\n")

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = run_text_command(["tool", "arg"], input_text="payload")

    assert result.stdout == "ok\n"
    assert result.stderr == "warn\n"
    assert recorded["args"] == ["tool", "arg"]
    assert recorded["kwargs"] == {
        "check": False,
        "capture_output": True,
        "text": True,
        "input": "payload",
        "encoding": "utf-8",
        "errors": "replace",
    }


def test_run_text_command_honors_check_flag(monkeypatch):
    """Propagate the caller's ``check`` preference into ``subprocess.run``."""
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Capture kwargs for the ``check=True`` path."""
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="done", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_text_command(["tool"], check=True)

    assert recorded["kwargs"] == {
        "check": True,
        "capture_output": True,
        "text": True,
        "input": None,
        "encoding": "utf-8",
        "errors": "replace",
    }


def test_run_text_command_forwards_an_explicit_timeout(monkeypatch):
    """Pass a timeout through only when the caller explicitly supplies one."""
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Capture explicit timeout options without starting a child process."""
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0, stdout="done", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    run_text_command(["tool"], timeout=2.5)

    assert recorded["kwargs"] == {
        "check": False,
        "capture_output": True,
        "text": True,
        "input": None,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 2.5,
    }


def test_retry_k8s_job_uses_shared_runner(monkeypatch):
    """Route retry-job kubectl calls through the shared subprocess helper."""
    retry_k8s_job = importlib.import_module("scripts.retry_k8s_job")
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Record kubectl calls while returning minimal fake Job payloads."""
        calls = recorded.setdefault("calls", [])
        if not isinstance(calls, list):
            raise AssertionError("calls record must be a list")
        calls.append((args, kwargs))
        if args[3:6] == ["get", "job", "source-job"]:
            return subprocess.CompletedProcess(args, 0, stdout='{"kind":"Job"}', stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(retry_k8s_job, "run_text_command", fake_run)

    job = retry_k8s_job.load_job("ns", "source-job")
    assert job == {"kind": "Job"}

    retry_k8s_job.create_job("ns", {"metadata": {"name": "new-job"}})

    calls = recorded["calls"]
    assert calls[0][0] == ["kubectl", "-n", "ns", "get", "job", "source-job", "-o", "json"]
    assert calls[0][1] == {"check": True}
    assert calls[1][0] == ["kubectl", "-n", "ns", "create", "-f", "-"]
    assert calls[1][1] == {
        "check": True,
        "input_text": '{"metadata": {"name": "new-job"}}',
    }


def test_retry_k8s_job_main_accepts_explicit_argv(monkeypatch):
    """Run the retry-job entrypoint with an explicit argument vector."""
    retry_k8s_job = importlib.import_module("scripts.retry_k8s_job")
    calls: dict[str, object] = {}
    loaded_job = {"metadata": {"name": "source-job"}}
    sanitized_job = {"metadata": {"name": "retry-job"}}

    def fake_load_job(namespace: str, source_job: str) -> dict[str, object]:
        calls["load"] = (namespace, source_job)
        return loaded_job

    def fake_sanitize_job(
        job: dict[str, object],
        new_job: str,
        backoff_limit: int | None,
    ) -> dict[str, object]:
        calls["sanitize"] = (job, new_job, backoff_limit)
        return sanitized_job

    def fake_create_job(namespace: str, job: dict[str, object]) -> None:
        calls["create"] = (namespace, job)

    monkeypatch.setattr(retry_k8s_job, "load_job", fake_load_job)
    monkeypatch.setattr(retry_k8s_job, "sanitize_job", fake_sanitize_job)
    monkeypatch.setattr(retry_k8s_job, "create_job", fake_create_job)

    exit_code = retry_k8s_job.main(
        [
            "source-job",
            "retry-job",
            "--namespace",
            "ihv-cenic",
            "--backoff-limit",
            "2",
        ]
    )

    assert exit_code == 0
    assert calls == {
        "load": ("ihv-cenic", "source-job"),
        "sanitize": (loaded_job, "retry-job", 2),
        "create": ("ihv-cenic", sanitized_job),
    }


def test_kmz_source_uses_shared_runner_and_extracts_placemarks(tmp_path: Path, monkeypatch):
    """Use the shared runner for KMZ discovery while preserving placemark extraction."""
    kmz_source = importlib.import_module("scripts.ihv_sorter.kmz_source")
    recorded: dict[str, object] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Return a deterministic S3 listing for the KMZ discovery path."""
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        payload = {
            "Contents": [
                {"Key": "exports/older.kmz", "LastModified": "2025-01-01T00:00:00Z"},
                {"Key": "exports/newer.kmz", "LastModified": "2025-01-02T00:00:00Z"},
            ]
        }
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(kmz_source, "run_text_command", fake_run)

    assert kmz_source.select_latest_kmz_key("bucket", "exports/", None) == "exports/newer.kmz"
    assert recorded["args"] == [
        "aws",
        "s3api",
        "list-objects-v2",
        "--bucket",
        "bucket",
        "--prefix",
        "exports/",
        "--output",
        "json",
    ]
    assert recorded["kwargs"] == {"check": True}

    kmz_path = tmp_path / "sample.kmz"
    with zipfile.ZipFile(kmz_path, "w") as archive:
        archive.writestr(
            "doc.kml",
            """<?xml version='1.0' encoding='UTF-8'?>
<kml xmlns='http://www.opengis.net/kml/2.2'>
  <Document>
    <Placemark>
      <name>Block A</name>
      <Polygon>
        <outerBoundaryIs>
          <LinearRing>
            <coordinates>
              -122.0,38.0,0 -122.0,38.1,0 -122.1,38.1,0 -122.0,38.0,0
            </coordinates>
          </LinearRing>
        </outerBoundaryIs>
      </Polygon>
    </Placemark>
    <Placemark>
      <name>Invalid Token Polygon</name>
      <Polygon>
        <outerBoundaryIs>
          <LinearRing>
            <coordinates>
              invalid -122.0,38.0,0 still-invalid -122.0,38.1,0
            </coordinates>
          </LinearRing>
        </outerBoundaryIs>
      </Polygon>
    </Placemark>
  </Document>
</kml>
""",
        )

    output_dir = tmp_path / "out"
    output_dir.mkdir()
    assert kmz_source.extract_kmz_placemarks(kmz_path, output_dir) == 1
    assert (output_dir / "Block_A.kml").exists()
    assert not (output_dir / "Invalid_Token_Polygon.kml").exists()


def test_check_registry_access_uses_shared_runner(monkeypatch, capsys):
    """Use the shared runner when the registry access helper reads Kubernetes secrets."""
    check_registry_access = importlib.import_module("scripts.dev.check_registry_access")
    secret_payload = {
        "data": {
            ".dockerconfigjson": base64.b64encode(
                json.dumps(
                    {
                        "auths": {
                            "gitlab-registry.nrp-nautilus.io": {
                                "username": "gitlab-user",
                                "password": "token-value",
                            }
                        }
                    }
                ).encode("utf-8")
            ).decode("utf-8")
        }
    }
    recorded: dict[str, object] = {}
    fetch_calls: list[tuple[str, str]] = []

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        """Return a deterministic secret payload for the registry access helper."""
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return subprocess.CompletedProcess(
            args,
            0,
            stdout=json.dumps(secret_payload),
            stderr="",
        )

    monkeypatch.setattr(check_registry_access, "run_text_command", fake_run)

    def fake_fetch(url: str, token: str) -> tuple[int, str]:
        """Record GitLab API requests and return deterministic probe responses."""
        fetch_calls.append((url, token))
        if url.endswith("/projects/ihv-cenic%2Fihv"):
            return (
                200,
                json.dumps(
                    {
                        "id": 42,
                        "path_with_namespace": "ihv-cenic/ihv",
                        "container_registry_enabled": True,
                        "container_registry_access_level": "enabled",
                    }
                ),
            )
        return (200, json.dumps([{"path": "repo", "status": "ready", "location": "loc"}]))

    monkeypatch.setattr(check_registry_access, "fetch", fake_fetch)

    exit_code = check_registry_access.main()
    assert recorded["args"] == [
        "kubectl",
        "-n",
        "ihv-cenic",
        "get",
        "secret",
        "gitlab-registry-push",
        "-o",
        "json",
    ]
    assert recorded["kwargs"] == {"check": True}

    assert exit_code == 0
    assert [token for _, token in fetch_calls] == ["token-value", "token-value"]
    output = capsys.readouterr().out
    assert "PROJECT_STATUS 200" in output
    assert "REPOS_COUNT 1" in output
