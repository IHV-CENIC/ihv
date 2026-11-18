"""Resolve bounded runtime settings for review-action Python S3 clients.

The review-action transport consumes this configuration through
``ingestion.review.review_action_s3_transport``. Keeping environment parsing here makes retry
and timeout policy independent from S3 operation execution.
"""

from __future__ import annotations

import os

from storage.s3.s3_client import S3ClientRuntime as _S3ClientRuntime
from common.config.environment import positive_int_env as _positive_int_env


_DEFAULT_CONNECT_TIMEOUT_SECONDS = 5
_DEFAULT_READ_TIMEOUT_SECONDS = 300
_DEFAULT_MAX_ATTEMPTS = 5
_DEFAULT_RETRY_MODE = "adaptive"


def review_action_s3_runtime(endpoint_url: str | None) -> _S3ClientRuntime:
    """Resolve the complete shared-client runtime for review-action S3 requests.

    Args:
        endpoint_url: Optional request-scoped endpoint. ``S3_ENDPOINT_URL`` is the fallback.

    Returns:
        Endpoint, region, timeout, retry, pool, and path-style addressing settings.
    """

    return _S3ClientRuntime(
        endpoint_url=endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None,
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
        connect_timeout=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT",
            _DEFAULT_CONNECT_TIMEOUT_SECONDS,
            invalid_as_default=True,
        ),
        read_timeout=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_READ_TIMEOUT",
            _DEFAULT_READ_TIMEOUT_SECONDS,
            invalid_as_default=True,
        ),
        max_attempts=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS",
            _DEFAULT_MAX_ATTEMPTS,
            invalid_as_default=True,
        ),
        retry_mode=os.environ.get(
            "MAP_REVIEW_ACTION_S3_RETRY_MODE",
            _DEFAULT_RETRY_MODE,
        ),
        max_pool_connections=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS",
            64,
            invalid_as_default=True,
        ),
        addressing_style="path",
    )


__all__ = ["review_action_s3_runtime"]
