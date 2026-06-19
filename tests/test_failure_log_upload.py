"""Focused tests for the failure-log S3 upload settings helper."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_failure_log_upload() -> ModuleType:
    """Load the upload helper module for direct pure-helper assertions."""

    module_name = "failure_log_upload_under_test"
    module_path = REPO_ROOT / "scripts" / "failure_log_upload.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def test_upload_settings_read_environment_and_build_slugged_prefix(monkeypatch) -> None:
    """Read S3 settings once and build the canonical failure-log object prefix."""

    upload = load_failure_log_upload()
    monkeypatch.setenv("LOG_S3_BUCKET", "demo-bucket")
    monkeypatch.setenv("LOG_S3_PREFIX", "/demo-logs/")
    monkeypatch.setenv("LOG_S3_ENDPOINT_URL", "https://log-s3.example.test")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://fallback-s3.example.test")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "demo-access")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")

    settings = upload.FailureLogUploadSettings.from_environment()

    assert settings.bucket == "demo-bucket"
    assert settings.prefix == "/demo-logs/"
    assert settings.endpoint_url == "https://log-s3.example.test"
    assert settings.region == "us-west-2"
    assert (
        settings.object_prefix("job/run", "demo ns", "demo/name", "20260618T010203Z")
        == "demo-logs/job-run/demo-ns/demo-name/20260618T010203Z"
    )


def test_upload_settings_fall_back_to_generic_s3_endpoint(monkeypatch) -> None:
    """Use S3_ENDPOINT_URL only when the failure-log endpoint is absent."""

    upload = load_failure_log_upload()
    monkeypatch.delenv("LOG_S3_ENDPOINT_URL", raising=False)
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://generic-s3.example.test")

    settings = upload.FailureLogUploadSettings.from_environment()

    assert settings.endpoint_url == "https://generic-s3.example.test"


def test_upload_settings_require_credentials(monkeypatch) -> None:
    """Raise the existing clear error when S3 credentials are missing."""

    upload = load_failure_log_upload()
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "demo-secret")
    settings = upload.FailureLogUploadSettings.from_environment()

    try:
        settings.require_credentials()
    except SystemExit as exc:
        assert str(exc) == "Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY for S3 upload"
    else:
        raise AssertionError("missing access key should fail before upload")
