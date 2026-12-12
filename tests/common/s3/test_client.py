"""Regression coverage for shared boto3 S3 client construction."""

from __future__ import annotations

from pathlib import Path

import boto3
import pytest

from common.s3 import client as s3_client
from common.s3.client import S3ClientRuntime, build_s3_client


REPO_ROOT = Path(__file__).resolve().parents[3]


def test_build_s3_client_applies_resolved_transport_and_credentials(monkeypatch) -> None:
    """One owner should translate typed settings into boto3 and botocore arguments."""

    captured: dict[str, object] = {}
    client = object()

    def fake_client(service_name: str, **kwargs: object) -> object:
        """Capture client arguments without opening a network connection."""

        captured["service_name"] = service_name
        captured.update(kwargs)
        return client

    monkeypatch.setattr(boto3, "client", fake_client)
    runtime = S3ClientRuntime(
        endpoint_url="https://s3.example.test",
        region_name="us-west-1",
        max_attempts=4,
        retry_mode="adaptive",
        connect_timeout=7,
        read_timeout=11,
        max_pool_connections=9,
        addressing_style="path",
        signature_version="s3v4",
        access_key_id="access-id",
        secret_access_key="secret-value",
    )

    assert build_s3_client(runtime) is client

    config = captured["config"]
    assert captured["service_name"] == "s3"
    assert captured["endpoint_url"] == "https://s3.example.test"
    assert captured["region_name"] == "us-west-1"
    assert captured["aws_access_key_id"] == "access-id"
    assert captured["aws_secret_access_key"] == "secret-value"
    assert config.connect_timeout == 7
    assert config.read_timeout == 11
    assert config.retries == {"max_attempts": 4, "mode": "adaptive"}
    assert config.max_pool_connections == 9
    assert config.s3 == {"addressing_style": "path"}
    assert config.signature_version == "s3v4"
    assert "secret-value" not in repr(runtime)


def test_build_s3_client_preserves_the_default_credential_chain(monkeypatch) -> None:
    """Credential-free runtimes should leave boto3 credential discovery intact."""

    captured: dict[str, object] = {}

    def fake_client(_service_name: str, **kwargs: object) -> object:
        """Capture client arguments without opening a network connection."""

        captured.update(kwargs)
        return object()

    monkeypatch.setattr(boto3, "client", fake_client)

    build_s3_client(S3ClientRuntime(endpoint_url=None, region_name="us-west-2"))

    assert "aws_access_key_id" not in captured
    assert "aws_secret_access_key" not in captured


@pytest.mark.parametrize(
    ("access_key_id", "secret_access_key"),
    (("access-id", None), (None, "secret-value")),
)
def test_build_s3_client_rejects_partial_explicit_credentials(
    access_key_id: str | None,
    secret_access_key: str | None,
) -> None:
    """Explicit S3 credentials must remain a complete pair."""

    with pytest.raises(ValueError, match="require both access and secret keys"):
        build_s3_client(
            S3ClientRuntime(
                endpoint_url=None,
                region_name="us-west-2",
                access_key_id=access_key_id,
                secret_access_key=secret_access_key,
            )
        )


def test_map_s3_consumers_do_not_rebuild_boto3_clients() -> None:
    """Field Capture and ingestion transports should consume only the shared builder."""

    assert set(s3_client.__all__) == {
        "S3ClientRuntime",
        "build_s3_client",
        "client_error_code",
        "is_missing_object_error",
    }
    for relative_path in (
        "map/field_capture/storage.py",
        "ingestion/storage/s3_clients.py",
        "ingestion/media/gps_evidence/embedded_cache_s3.py",
        "ingestion/media/gps_evidence/embedded_s3.py",
        "ingestion/media/gps_evidence/embedded_insv_range.py",
    ):
        source = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
        assert "boto3.client(" not in source
        assert "from botocore.config import Config" not in source


@pytest.mark.parametrize(
    "code,missing",
    [
        ("404", True),
        ("NoSuchKey", True),
        ("NotFound", True),
        ("NoSuchVersion", False),
        ("AccessDenied", False),
        ("", False),
    ],
)
def test_missing_object_classification_preserves_error_policy(code, missing):
    """Only absent objects permit callers to proceed without existing metadata."""
    from botocore.exceptions import ClientError

    error = ClientError({"Error": {"Code": code}}, "HeadObject")
    assert s3_client.is_missing_object_error(error) is missing
    assert s3_client.client_error_code(error) == code
    assert s3_client.client_error_code(RuntimeError("unavailable")) == ""
