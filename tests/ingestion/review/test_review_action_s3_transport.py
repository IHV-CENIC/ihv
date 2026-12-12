"""Tests for review-action S3 transport contracts."""

from __future__ import annotations

from importlib.util import find_spec

import pytest
from botocore.exceptions import ClientError

from ingestion.review import review_action_s3_operations
from ingestion.review import review_action_s3_transport
from storage.s3.s3_client import client_error_code
from ingestion.review.review_action_s3_transport import (
    head_source_or_none,
)


def test_review_action_s3_owners_have_direct_surfaces() -> None:
    """Keep source inspection and mutation APIs separate from the removed aggregate."""

    assert find_spec("ingestion.review_action_python_s3") is None
    assert find_spec("ingestion.review.review_action_s3_config") is None
    assert set(review_action_s3_transport.__all__) == {"head_source_or_none"}
    assert set(review_action_s3_operations.__all__) == {
        "execute_copy_operation",
        "execute_generated_text_object",
        "execute_rollback_operation",
        "execute_source_delete",
    }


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
