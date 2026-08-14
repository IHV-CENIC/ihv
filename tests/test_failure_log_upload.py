"""Focused tests for direct failure-log S3 settings and transport owners."""

from __future__ import annotations

from pathlib import Path

from scripts import failure_log_upload
from scripts import failure_log_upload_settings
from scripts import k8s_failure_capture
from scripts import k8s_failure_capture_client


def test_failure_log_upload_owners_expose_only_their_direct_contracts() -> None:
    """Keep configuration names off transport and transport names off settings."""

    assert not hasattr(failure_log_upload, "DEFAULT_ENDPOINT")
    assert not hasattr(failure_log_upload, "FailureLogUploadSettings")
    assert not hasattr(failure_log_upload, "slugify_path_component")
    assert not hasattr(failure_log_upload_settings, "S3Uploader")


def test_upload_settings_read_environment_and_build_slugged_prefix(monkeypatch) -> None:
    """Read S3 settings once and build the canonical failure-log object prefix."""

    monkeypatch.setenv("LOG_S3_BUCKET", "demo-bucket")
    monkeypatch.setenv("LOG_S3_PREFIX", "/demo-logs/")
    monkeypatch.setenv("LOG_S3_ENDPOINT_URL", "https://log-s3.example.test")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://fallback-s3.example.test")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "demo-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")

    settings = failure_log_upload_settings.FailureLogUploadSettings.from_environment()

    assert settings.bucket == "demo-bucket"
    assert settings.prefix == "/demo-logs/"
    assert settings.endpoint_url == "https://log-s3.example.test"
    assert settings.region == "us-west-2"
    assert (
        settings.object_prefix("job/run", "demo ns", "demo/name", "20260618T010203Z")
        == "demo-logs/job-run/demo-ns/demo-name/20260618T010203Z"
    )


def test_upload_settings_ignore_generic_s3_endpoint(monkeypatch) -> None:
    """Use the failure-log default when its dedicated endpoint is absent."""

    monkeypatch.delenv("LOG_S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://generic-s3.example.test")

    settings = failure_log_upload_settings.FailureLogUploadSettings.from_environment()

    assert settings.endpoint_url == failure_log_upload_settings.DEFAULT_ENDPOINT


def test_upload_settings_require_credentials(monkeypatch) -> None:
    """Raise the existing clear error when S3 credentials are missing."""

    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    settings = failure_log_upload_settings.FailureLogUploadSettings.from_environment()

    try:
        settings.require_credentials()
    except SystemExit as exc:
        assert str(exc) == "Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY for S3 upload"
    else:
        raise AssertionError("missing access key should fail before upload")


def test_persistence_coordinator_builds_sigv4_transport_from_settings() -> None:
    """Keep settings-to-transport composition in the persistence coordinator."""

    transport_source = Path("scripts/failure_log_upload.py").read_text(encoding="utf-8")
    persistence_source = Path("scripts/persist_k8s_failure_logs.py").read_text(
        encoding="utf-8"
    )

    assert "from scripts.failure_log_upload_settings import" not in transport_source
    assert "S3Uploader(" in persistence_source
    assert "endpoint_url=upload_settings.endpoint_url" in persistence_source


def test_python_failure_log_consumers_import_direct_owners() -> None:
    """Prevent the removed mixed upload surface from returning through forwarding imports."""

    capture_source = Path("scripts/k8s_failure_capture.py").read_text(encoding="utf-8")
    client_source = Path("scripts/k8s_failure_capture_client.py").read_text(encoding="utf-8")
    persistence_source = Path("scripts/persist_k8s_failure_logs.py").read_text(
        encoding="utf-8"
    )

    assert k8s_failure_capture_client.__all__ == ["KubernetesClient"]
    assert not hasattr(k8s_failure_capture, "KubernetesClient")
    assert "from scripts.failure_log_upload_settings import slugify_path_component" in (
        capture_source
    )
    assert "KubernetesClient as _KubernetesClient" in capture_source
    assert "from scripts.k8s_failure_capture_client import KubernetesClient" in (
        persistence_source
    )
    assert "urllib.request" not in capture_source + persistence_source
    assert "urllib.request" in client_source
    assert "from scripts.failure_log_upload import S3Uploader" in persistence_source
    assert "from scripts.failure_log_upload_settings import FailureLogUploadSettings" in (
        persistence_source
    )
    assert ".uploader()" not in persistence_source
    assert ".from_settings(" not in persistence_source
