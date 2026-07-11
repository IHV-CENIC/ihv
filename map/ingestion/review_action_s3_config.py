"""Build bounded runtime settings for review-action Python S3 clients.

The guarded copy and delete operations consume this configuration through
``map.ingestion.review_action_python_s3``. Keeping environment parsing here makes retry and
timeout policy independent from S3 operation execution.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from botocore.config import Config


_DEFAULT_CONNECT_TIMEOUT_SECONDS = 5
_DEFAULT_READ_TIMEOUT_SECONDS = 300
_DEFAULT_MAX_ATTEMPTS = 5
_DEFAULT_RETRY_MODE = "adaptive"


def python_s3_config() -> Config:
    """Return bounded botocore settings for review-action S3 requests.

    Returns:
        A botocore configuration with bounded timeouts, retries, connection pooling, and
        path-style S3 addressing.
    """

    from botocore.config import Config

    return Config(
        connect_timeout=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_CONNECT_TIMEOUT",
            _DEFAULT_CONNECT_TIMEOUT_SECONDS,
        ),
        read_timeout=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_READ_TIMEOUT",
            _DEFAULT_READ_TIMEOUT_SECONDS,
        ),
        retries=_retry_config(),
        max_pool_connections=_positive_int_env(
            "MAP_REVIEW_ACTION_S3_POOL_CONNECTIONS",
            64,
        ),
        s3={"addressing_style": "path"},
    )


def _positive_int_env(name: str, default: int) -> int:
    """Return a positive integer environment setting, or the supplied default."""

    try:
        value = int(os.environ.get(name, str(default)))
    except ValueError:
        return default
    return value if value > 0 else default


def _retry_config() -> dict[str, object]:
    """Return retry settings for throttled S3-compatible endpoints."""

    return {
        "max_attempts": _positive_int_env(
            "MAP_REVIEW_ACTION_S3_MAX_ATTEMPTS",
            _DEFAULT_MAX_ATTEMPTS,
        ),
        "mode": os.environ.get("MAP_REVIEW_ACTION_S3_RETRY_MODE", _DEFAULT_RETRY_MODE),
    }


__all__ = ["python_s3_config"]
