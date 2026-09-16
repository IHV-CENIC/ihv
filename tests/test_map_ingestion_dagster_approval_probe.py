"""Exercise approval checks when Dagster services cannot mount worker storage."""

from unittest.mock import MagicMock

import pytest
import requests

from ingestion.dagster.dagster_approval_probe import approval_manifest_exists

PATH = "/var/lib/map-ingestion/reports/approval #1.json"


@pytest.fixture
def remote_probe(monkeypatch):
    """Configure the deployed probe and replace only its HTTP transport."""
    monkeypatch.setenv("MAP_DIRECT_ODM_APPROVAL_PROBE", "webdav")
    monkeypatch.setenv("WEBDAV_USER", "probe-user")
    monkeypatch.setenv("WEBDAV_PASS", "probe-secret")
    session = MagicMock()
    session.__enter__.return_value = session
    monkeypatch.setattr(requests, "Session", lambda: session)
    return session


@pytest.mark.parametrize("status,expected", [(200, True), (404, False)])
def test_remote_approval_probe_checks_worker_file(remote_probe, status, expected):
    """A service without a local approval file observes the worker's file."""
    remote_probe.head.return_value.__enter__.return_value.status_code = status
    assert approval_manifest_exists(PATH) is expected
    remote_probe.head.assert_called_once_with(
        "http://ihv-dagster-webdav:8080/map-ingestion/reports/approval%20%231.json",
        auth=("probe-user", "probe-secret"),
        timeout=(3, 5),
        allow_redirects=False,
    )
    assert remote_probe.trust_env is False


@pytest.mark.parametrize("status", [301, 401, 403, 500, 503])
def test_remote_errors_never_mean_missing_or_approved(remote_probe, status):
    """Redirects, denied access, and storage errors fail the schedule evaluation."""
    remote_probe.head.return_value.__enter__.return_value.status_code = status
    with pytest.raises(RuntimeError, match=f"HTTP {status}"):
        approval_manifest_exists(PATH)


def test_remote_timeout_hides_transport_credentials(remote_probe):
    """An outage cannot authorize work or leak the transport's diagnostic text."""
    remote_probe.head.side_effect = requests.Timeout("probe-secret")
    with pytest.raises(RuntimeError, match="storage is unavailable") as error:
        approval_manifest_exists(PATH)
    assert "probe-secret" not in str(error.value)


@pytest.mark.parametrize(
    "path", ["/tmp/approval", "/var/lib/map-ingestion/../secret", "/var/lib/map-ingestion"]
)
def test_remote_probe_rejects_paths_outside_worker_root(remote_probe, path):
    """Credentials cannot be used to inspect files outside the worker report tree."""
    with pytest.raises(ValueError):
        approval_manifest_exists(path)
    remote_probe.head.assert_not_called()


def test_remote_probe_requires_credentials(remote_probe, monkeypatch):
    """Missing credentials fail before a network request."""
    monkeypatch.delenv("WEBDAV_PASS")
    with pytest.raises(ValueError, match="credentials are missing"):
        approval_manifest_exists(PATH)
    remote_probe.head.assert_not_called()


def test_local_probe_checks_files_only(tmp_path, monkeypatch):
    """Local workflows keep their file guard without a network dependency."""
    monkeypatch.delenv("MAP_DIRECT_ODM_APPROVAL_PROBE", raising=False)
    path = tmp_path / "approval.json"
    assert not approval_manifest_exists(str(path))
    path.write_text("{}")
    assert approval_manifest_exists(str(path))
    assert not approval_manifest_exists(str(tmp_path))
    monkeypatch.setenv("MAP_DIRECT_ODM_APPROVAL_PROBE", "invalid")
    with pytest.raises(ValueError, match="Unsupported"):
        approval_manifest_exists(str(path))
