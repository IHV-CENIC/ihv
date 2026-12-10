"""Tests for failure-bundle artifacts: log text, Pod logs, and init-container logs."""

from __future__ import annotations

from email.message import Message
import io
import ssl
import urllib.error
import urllib.parse

import pytest

from k8s.failure_logging import k8s_failure_bundle_artifacts
from k8s.runtime import k8s_service_account


def test_bundle_artifact_owner_writes_log_text(tmp_path) -> None:
    """Persist log text without making workload capture own filesystem writes."""

    text_path = tmp_path / "nested" / "pod.log"

    k8s_failure_bundle_artifacts.write_text(text_path, "raw log")

    assert text_path.read_text(encoding="utf-8") == "raw log"


def test_bundle_artifact_owner_materializes_current_and_failed_previous_logs(tmp_path) -> None:
    """Keep one missing previous log as an artifact without aborting Pod materialization."""

    class RecordingClient:
        """Record log requests while simulating an unavailable previous container log."""

        def request(self, path, *, query, response_json, accept_header):
            """Return current logs and reject previous-log requests."""

            assert path == "/api/v1/namespaces/demo/pods/pod/name/log"
            assert response_json is False
            assert accept_header == "*/*"
            if query.get("previous") == "true":
                raise RuntimeError("previous log unavailable")
            return "current log\n"

    k8s_failure_bundle_artifacts.capture_pod_logs(
        RecordingClient(),
        tmp_path,
        "demo",
        {
            "metadata": {"name": "pod/name"},
            "spec": {"containers": [{"name": "main/container"}]},
        },
        25,
    )

    assert (tmp_path / "pod-name-pod.json").is_file()
    assert (tmp_path / "pod-name-main-container-logs.txt").read_text(encoding="utf-8") == (
        "current log\n"
    )
    assert (tmp_path / "pod-name-main-container-previous-logs.txt").read_text(
        encoding="utf-8"
    ) == "ERROR: previous log unavailable\n"


def test_failed_init_logs_are_preserved_alongside_regular_logs(tmp_path, monkeypatch) -> None:
    """Retain startup diagnostics when a regular container never starts."""
    context = ssl.create_default_context()
    requests = []

    def api(request, *, context: object, timeout: int):
        assert context is expected_context
        assert timeout == 20
        assert request.get_header("Authorization") == "Bearer fixture-token"
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        assert query["tailLines"] == ["25"]
        assert query["timestamps"] == ["true"]
        container = query["container"][0]
        previous = query.get("previous") == ["true"]
        requests.append((container, previous))
        if container == "prepare-data" and previous:
            raise urllib.error.HTTPError(
                request.full_url,
                400,
                "Bad Request",
                Message(),
                io.BytesIO(b"no previous init container log"),
            )
        return io.BytesIO(
            f"{container} {'previous' if previous else 'current'} log\n".encode()
        )

    expected_context = context
    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    client = k8s_service_account.KubernetesServiceAccountClient(
        base_url="https://api.example.test", token="fixture-token", context=context
    )
    k8s_failure_bundle_artifacts.capture_pod_logs(
        client,
        tmp_path,
        "demo",
        {
            "metadata": {"name": "failed-pod"},
            "spec": {
                "initContainers": [{"name": "prepare-data"}],
                "containers": [{"name": "main"}],
            },
        },
        25,
    )
    assert (
        tmp_path / "failed-pod-prepare-data-logs.txt"
    ).read_text() == "prepare-data current log\n"
    assert (
        "no previous init container log"
        in (tmp_path / "failed-pod-prepare-data-previous-logs.txt").read_text()
    )
    assert (tmp_path / "failed-pod-main-logs.txt").read_text() == "main current log\n"
    assert (
        tmp_path / "failed-pod-main-previous-logs.txt"
    ).read_text() == "main previous log\n"
    assert set(requests) == {
        ("prepare-data", False),
        ("prepare-data", True),
        ("main", False),
        ("main", True),
    }


def test_init_transport_failure_keeps_regular_log_artifacts(tmp_path, monkeypatch) -> None:
    """Keep the existing regular logs when a later init-log read cannot connect."""

    def api(request, *, context: object, timeout: int):
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request.full_url).query)
        if query["container"] == ["prepare-data"]:
            raise urllib.error.URLError("fixture connection lost")
        return io.BytesIO(b"regular log\n")

    monkeypatch.setattr(k8s_service_account.urllib.request, "urlopen", api)
    client = k8s_service_account.KubernetesServiceAccountClient(
        base_url="https://api.example.test",
        token="fixture-token",
        context=ssl.create_default_context(),
    )
    with pytest.raises(urllib.error.URLError, match="fixture connection lost"):
        k8s_failure_bundle_artifacts.capture_pod_logs(
            client,
            tmp_path,
            "demo",
            {
                "metadata": {"name": "failed-pod"},
                "spec": {
                    "initContainers": [{"name": "prepare-data"}],
                    "containers": [{"name": "main"}],
                },
            },
            25,
        )
    assert (tmp_path / "failed-pod-main-logs.txt").read_text() == "regular log\n"
    assert (tmp_path / "failed-pod-main-previous-logs.txt").read_text() == "regular log\n"
