"""Give each kind of ingestion S3 traffic one named client profile.

A profile holds the retry, timeout, connection-pool, and addressing rules of one kind of
traffic. ``s3_runtime`` resolves the endpoint and region from the call or the environment. It
also applies the optional environment overrides of the profile. ``s3_client`` keeps one boto3
client per resolved runtime in each thread. ``storage.s3.s3_client`` still builds the client.

Profiles:

- ``DEFAULT_PROFILE``: review actions, Dagster report and upload state, capture galleries,
  direct-ODM reads, and survey sources.
- ``MEDIA_READ_PROFILE``: image and video reads for embedded GPS extraction.
- ``GPS_CACHE_PROFILE``: embedded-GPS cache reads and writes. Operators can change it with the
  ``MAP_EMBEDDED_GPS_CACHE_S3_*`` settings.

A caller with a tighter limit derives a profile with ``dataclasses.replace``.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import threading
from typing import TYPE_CHECKING

from common.config.environment import positive_int_env
from storage.s3.s3_client import S3ClientRuntime, build_s3_client

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

_THREAD_LOCAL = threading.local()
# The boto3 client factory uses the shared default session, which is not thread-safe.
_BUILD_LOCK = threading.Lock()


@dataclass(frozen=True)
class S3ClientProfile:
    """Retry, timeout, pool, and addressing rules for one kind of S3 traffic.

    Attributes:
        connect_timeout: Connection timeout in seconds.
        read_timeout: Response-read timeout in seconds.
        max_attempts: Maximum botocore attempts.
        retry_mode: Botocore retry mode, ``standard`` or ``adaptive``.
        max_pool_connections: Reusable HTTP connection limit, or ``None`` for the botocore
            default.
        addressing_style: S3 addressing style.
        env_prefix: Prefix of the environment settings that override the values above. With
            ``MAP_EMBEDDED_GPS_CACHE_S3``, ``MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT`` overrides
            ``read_timeout``. ``None`` means the profile has no overrides.
    """

    connect_timeout: int
    read_timeout: int
    max_attempts: int = 3
    retry_mode: str = "standard"
    max_pool_connections: int | None = None
    addressing_style: str = "path"
    env_prefix: str | None = None


DEFAULT_PROFILE = S3ClientProfile(
    connect_timeout=5,
    read_timeout=300,
    max_attempts=5,
    retry_mode="adaptive",
    max_pool_connections=64,
)
MEDIA_READ_PROFILE = S3ClientProfile(connect_timeout=10, read_timeout=120)
GPS_CACHE_PROFILE = S3ClientProfile(
    connect_timeout=5,
    read_timeout=30,
    max_attempts=5,
    retry_mode="adaptive",
    max_pool_connections=16,
    env_prefix="MAP_EMBEDDED_GPS_CACHE_S3",
)


def s3_runtime(profile: S3ClientProfile, endpoint_url: str | None = None) -> S3ClientRuntime:
    """Resolve the complete client runtime of one profile.

    Args:
        profile: Traffic rules to apply.
        endpoint_url: Endpoint for this call. An empty value uses ``S3_ENDPOINT_URL``, then the
            boto3 default.

    Returns:
        Endpoint, region (``AWS_DEFAULT_REGION``, default ``us-west-2``), and the profile rules
        after its environment overrides. An invalid override keeps the profile value.
    """

    def setting(name: str, value: int) -> int:
        if profile.env_prefix is None:
            return value
        return positive_int_env(f"{profile.env_prefix}_{name}", value, invalid_as_default=True)

    pool = profile.max_pool_connections
    return S3ClientRuntime(
        endpoint_url=endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None,
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-west-2"),
        connect_timeout=setting("CONNECT_TIMEOUT", profile.connect_timeout),
        read_timeout=setting("READ_TIMEOUT", profile.read_timeout),
        max_attempts=setting("MAX_ATTEMPTS", profile.max_attempts),
        retry_mode=(
            os.environ.get(f"{profile.env_prefix}_RETRY_MODE", profile.retry_mode)
            if profile.env_prefix
            else profile.retry_mode
        ),
        max_pool_connections=None if pool is None else setting("POOL_CONNECTIONS", pool),
        addressing_style=profile.addressing_style,
    )


def s3_client(profile: S3ClientProfile, endpoint_url: str | None = None) -> S3Client:
    """Return this thread's boto3 client for one profile and endpoint.

    Each thread keeps one client per resolved runtime, so a changed environment setting or
    endpoint gets a new client. New clients are built one at a time, because the boto3 default
    session is not safe in two threads at once.

    Args:
        profile: Traffic rules to apply.
        endpoint_url: Endpoint for this call. An empty value uses ``S3_ENDPOINT_URL``.

    Returns:
        A configured boto3 S3 client.
    """

    clients = getattr(_THREAD_LOCAL, "clients", None)
    if clients is None:
        clients = _THREAD_LOCAL.clients = {}
    runtime = s3_runtime(profile, endpoint_url)
    if runtime not in clients:
        with _BUILD_LOCK:
            clients[runtime] = build_s3_client(runtime)
    return clients[runtime]


__all__ = [
    "DEFAULT_PROFILE",
    "GPS_CACHE_PROFILE",
    "MEDIA_READ_PROFILE",
    "S3ClientProfile",
    "s3_client",
    "s3_runtime",
]
