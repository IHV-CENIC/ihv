"""Tests for review-action Python S3 helper contracts."""

from __future__ import annotations

import pytest
from botocore.exceptions import ClientError

from map.ingestion import review_action_s3_config
from map.ingestion.review_action_python_s3 import (
    client_error_code,
    python_s3_head_source_or_none,
)


def test_review_action_s3_config_exposes_only_config_builder() -> None:
    """The runtime-policy owner should not publish its parsing helpers or type imports."""

    assert "Config" not in review_action_s3_config.__dict__
    assert "positive_int_env" not in review_action_s3_config.__dict__
    assert set(review_action_s3_config.__all__) == {"python_s3_config"}


class _HeadObjectClient:
    """Tiny S3 client double for source head-object helper tests."""

    def __init__(self, payload: dict[str, object] | Exception) -> None:
        """Store the payload or exception returned by ``head_object``."""

        self.payload = payload

    def head_object(self, *, Bucket: str, Key: str) -> dict[str, object]:
        """Return the configured head payload or raise the configured exception."""

        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def test_python_s3_head_source_or_none_returns_matching_source() -> None:
    """Existing source objects should return their head payload after ETag validation."""

    payload = {"ETag": '"etag-jpg"', "ContentLength": 20}

    assert (
        python_s3_head_source_or_none(
            _HeadObjectClient(payload),
            "ihv-cenic",
            "source.JPG",
            "etag-jpg",
        )
        == payload
    )


def test_python_s3_head_source_or_none_returns_none_for_missing_source() -> None:
    """Missing source keys should return ``None`` so move reruns stay idempotent."""

    assert (
        python_s3_head_source_or_none(
            _HeadObjectClient(_client_error("NoSuchKey")),
            "ihv-cenic",
            "source.JPG",
            "etag-jpg",
        )
        is None
    )


def test_python_s3_head_source_or_none_rejects_etag_drift() -> None:
    """Existing sources with changed ETags should stop destructive review actions."""

    with pytest.raises(ValueError, match="source ETag mismatch"):
        python_s3_head_source_or_none(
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
