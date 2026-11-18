"""Tests for review-action S3 transport contracts."""

from __future__ import annotations

from importlib.util import find_spec

import boto3
import pytest
from botocore.exceptions import ClientError

from ingestion.review import review_action_s3_config
from ingestion.review import review_action_s3_operations
from ingestion.review import review_action_s3_transport
from storage.s3.s3_client import client_error_code
from ingestion.review.review_action_s3_transport import (
    head_source_or_none,
)


def test_review_action_s3_owners_have_direct_surfaces() -> None:
    """Keep configuration, transport, and mutation APIs separate from the removed aggregate."""

    assert find_spec("ingestion.review_action_python_s3") is None
    assert set(review_action_s3_config.__all__) == {"review_action_s3_runtime"}
    assert set(review_action_s3_transport.__all__) == {
        "head_source_or_none",
        "review_action_s3_client",
    }
    assert set(review_action_s3_operations.__all__) == {
        "execute_copy_operation",
        "execute_generated_text_object",
        "execute_rollback_operation",
        "execute_source_delete",
    }
    assert "Config" not in review_action_s3_config.__dict__
    assert "S3ClientRuntime" not in review_action_s3_config.__dict__
    assert "positive_int_env" not in review_action_s3_config.__dict__
    assert "review_action_s3_client" not in review_action_s3_operations.__dict__


def test_review_action_s3_client_uses_bounded_timeout_config(monkeypatch) -> None:
    """Review-action boto3 clients should not inherit unbounded retry defaults."""

    captured: dict[str, object] = {}

    def fake_client(service_name: str, **kwargs: object) -> object:
        """Capture boto3 client configuration without creating a network client."""

        captured["service_name"] = service_name
        captured.update(kwargs)
        return object()

    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT", "7")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_READ_TIMEOUT", "180")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_RETRY_MODE", "standard")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS", "96")
    monkeypatch.setattr(
        review_action_s3_transport._THREAD_LOCAL, "s3_clients", {}, raising=False
    )
    monkeypatch.setattr(boto3, "client", fake_client)

    review_action_s3_transport.review_action_s3_client("https://s3.example.test")

    config = captured["config"]
    assert captured["service_name"] == "s3"
    assert captured["endpoint_url"] == "https://s3.example.test"
    assert config.connect_timeout == 7
    assert config.read_timeout == 180
    assert config.retries["max_attempts"] == 3
    assert config.retries["mode"] == "standard"
    assert config.max_pool_connections == 96
    assert config.s3["addressing_style"] == "path"

    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT", "0")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_READ_TIMEOUT", "not-a-number")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS", "-1")
    monkeypatch.delenv("MAP_REVIEW_ACTION_S3_RETRY_MODE")
    fallback_runtime = review_action_s3_config.review_action_s3_runtime(None)
    assert fallback_runtime.connect_timeout == 5
    assert fallback_runtime.read_timeout == 300
    assert fallback_runtime.max_attempts == 5
    assert fallback_runtime.retry_mode == "adaptive"


class _HeadObjectClient:
    """Tiny S3 client double for source head-object helper tests."""

    def __init__(self, payload: dict[str, object] | Exception) -> None:
        """Store the payload or exception returned by ``head_object``."""

        self.payload = payload

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        """Return the configured head payload or raise the configured exception."""

        del Bucket, Key
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def test_head_source_or_none_returns_matching_source() -> None:
    """Existing source objects should return their head payload after ETag validation."""

    payload = {"ETag": '"etag-jpg"', "ContentLength": 20}

    assert (
        head_source_or_none(
            _HeadObjectClient(payload),
            "ihv-cenic",
            "source.JPG",
            "etag-jpg",
        )
        == payload
    )


def test_head_source_or_none_returns_none_for_missing_source() -> None:
    """Missing source keys should return ``None`` so move reruns stay idempotent."""

    assert (
        head_source_or_none(
            _HeadObjectClient(_client_error("NoSuchKey")),
            "ihv-cenic",
            "source.JPG",
            "etag-jpg",
        )
        is None
    )


def test_head_source_or_none_rejects_etag_drift() -> None:
    """Existing sources with changed ETags should stop destructive review actions."""

    with pytest.raises(ValueError, match="source ETag mismatch"):
        head_source_or_none(
            _HeadObjectClient({"ETag": '"new-etag"'}),
            "ihv-cenic",
            "source.JPG",
            "etag-jpg",
        )


def test_client_error_code_reads_botocore_response_code() -> None:
    """Botocore error responses should expose the normalized error code string."""

    assert client_error_code(_client_error("NotFound")) == "NotFound"


def _client_error(code: str) -> ClientError:
    """Build a botocore client error with a specific service error code."""

    return ClientError({"Error": {"Code": code}}, "HeadObject")
