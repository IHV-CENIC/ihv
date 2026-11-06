"""Build boto3 S3 clients from shared, resolved runtime settings.

Field Capture and ingestion owners retain their environment and credential policy. This
module owns the common botocore configuration and boto3 construction boundary so those
runtimes do not rebuild transport mechanics independently.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


@dataclass(frozen=True)
class S3ClientRuntime:
    """Resolved settings for one boto3 S3 client.

    Attributes:
        endpoint_url: Optional S3-compatible service endpoint.
        region_name: AWS region used for request signing and endpoint resolution.
        max_attempts: Maximum botocore retry attempts.
        retry_mode: Botocore retry strategy name.
        connect_timeout: Optional connection timeout in seconds.
        read_timeout: Optional response-read timeout in seconds.
        max_pool_connections: Optional reusable HTTP connection limit.
        addressing_style: Optional S3 addressing style such as ``path``.
        signature_version: Optional botocore signature version such as ``s3v4``.
        access_key_id: Optional explicit access-key ID; omitted for the default credential
            chain.
        secret_access_key: Optional explicit secret paired with ``access_key_id``.
    """

    endpoint_url: str | None
    region_name: str
    max_attempts: int = 3
    retry_mode: str = "standard"
    connect_timeout: int | None = None
    read_timeout: int | None = None
    max_pool_connections: int | None = None
    addressing_style: str | None = None
    signature_version: str | None = None
    access_key_id: str | None = None
    secret_access_key: str | None = field(default=None, repr=False)


def build_s3_client(runtime: S3ClientRuntime) -> S3Client:
    """Build one boto3 S3 client from resolved runtime settings.

    Args:
        runtime: Endpoint, retry, timeout, addressing, and optional credential settings.

    Returns:
        A configured boto3 S3 client.

    Raises:
        ValueError: If only one member of the explicit credential pair is present.
    """

    if (runtime.access_key_id is None) != (runtime.secret_access_key is None):
        raise ValueError("S3 explicit credentials require both access and secret keys")

    import boto3
    from botocore.config import Config

    config_values: dict[str, Any] = {
        "retries": {
            "max_attempts": runtime.max_attempts,
            "mode": runtime.retry_mode,
        }
    }
    for name, value in (
        ("connect_timeout", runtime.connect_timeout),
        ("read_timeout", runtime.read_timeout),
        ("max_pool_connections", runtime.max_pool_connections),
        ("signature_version", runtime.signature_version),
    ):
        if value is not None:
            config_values[name] = value
    if runtime.addressing_style is not None:
        config_values["s3"] = {"addressing_style": runtime.addressing_style}

    client_values: dict[str, Any] = {
        "endpoint_url": runtime.endpoint_url,
        "region_name": runtime.region_name,
        "config": Config(**config_values),
    }
    if runtime.access_key_id is not None:
        client_values["aws_access_key_id"] = runtime.access_key_id
        client_values["aws_secret_access_key"] = runtime.secret_access_key
    return boto3.client("s3", **client_values)


def is_missing_object_error(exc: Exception) -> bool:
    """Return whether a client error reports an absent object, excluding missing versions.

    Args:
        exc: Exception with an optional botocore response mapping.

    Returns:
        True for 404, NoSuchKey and NotFound error codes.
    """
    return client_error_code(exc) in {"404", "NoSuchKey", "NotFound"}


def client_error_code(exc: Exception) -> str:
    """Read the botocore error code, or return empty text when no code is present.

    Args:
        exc: Exception with an optional botocore response mapping.

    Returns:
        String form of the response error code, or an empty string.
    """
    response = getattr(exc, "response", {}) or {}
    return str((response.get("Error") or {}).get("Code") or "")


__all__ = [
    "S3ClientRuntime",
    "build_s3_client",
    "client_error_code",
    "is_missing_object_error",
]
