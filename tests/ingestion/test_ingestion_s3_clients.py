"""Tests for the named S3 client profiles of ingestion traffic."""

from __future__ import annotations

from dataclasses import replace
import threading
from typing import Any

import boto3
import pytest

from ingestion.storage import s3_clients
from ingestion.storage.s3_clients import (
    DEFAULT_PROFILE,
    GPS_CACHE_PROFILE,
    MEDIA_READ_PROFILE,
    s3_client,
    s3_runtime,
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start each test with no endpoint, region, or GPS cache override settings."""

    for name in ("S3_ENDPOINT_URL", "AWS_DEFAULT_REGION"):
        monkeypatch.delenv(name, raising=False)
    for name in (
        "CONNECT_TIMEOUT",
        "READ_TIMEOUT",
        "MAX_ATTEMPTS",
        "RETRY_MODE",
        "POOL_CONNECTIONS",
    ):
        monkeypatch.delenv(f"MAP_EMBEDDED_GPS_CACHE_S3_{name}", raising=False)
    monkeypatch.setattr(s3_clients, "_THREAD_LOCAL", threading.local())


def test_default_profile_is_bounded_and_uses_path_addressing(monkeypatch) -> None:
    """Review actions and the other default users never get unbounded botocore defaults."""

    created: list[dict[str, Any]] = []
    monkeypatch.setattr(boto3, "client", lambda _name, **kwargs: created.append(kwargs))

    s3_client(DEFAULT_PROFILE, "https://s3.example.test")

    config = created[0]["config"]
    assert created[0]["endpoint_url"] == "https://s3.example.test"
    assert created[0]["region_name"] == "us-west-2"
    assert (config.connect_timeout, config.read_timeout) == (5, 300)
    assert config.retries == {"max_attempts": 5, "mode": "adaptive"}
    assert config.max_pool_connections == 64
    assert config.s3 == {"addressing_style": "path"}


def test_endpoint_and_region_come_from_the_environment(monkeypatch) -> None:
    """An empty endpoint uses ``S3_ENDPOINT_URL``. The region uses ``AWS_DEFAULT_REGION``."""

    monkeypatch.setenv("S3_ENDPOINT_URL", "https://env.example.test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")

    runtime = s3_runtime(MEDIA_READ_PROFILE, "")

    assert (runtime.endpoint_url, runtime.region_name) == (
        "https://env.example.test",
        "us-east-1",
    )
    assert (runtime.connect_timeout, runtime.read_timeout) == (10, 120)
    assert (runtime.max_attempts, runtime.retry_mode) == (3, "standard")
    assert runtime.max_pool_connections is None
    assert runtime.addressing_style == "path"


def test_profile_overrides_apply_only_to_their_own_prefix(monkeypatch) -> None:
    """The GPS cache reads its documented settings, and the default profile reads none."""

    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT", "7")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT", "11")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS", "4")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_POOL_CONNECTIONS", "9")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_RETRY_MODE", "standard")
    monkeypatch.setenv("MAP_REVIEW_ACTION_S3_READ_TIMEOUT", "180")

    cache = s3_runtime(GPS_CACHE_PROFILE)
    default = s3_runtime(DEFAULT_PROFILE)

    assert (cache.connect_timeout, cache.read_timeout, cache.max_attempts) == (7, 11, 4)
    assert (cache.max_pool_connections, cache.retry_mode) == (9, "standard")
    assert default.read_timeout == 300


def test_invalid_override_keeps_the_profile_value(monkeypatch) -> None:
    """A zero, negative, or non-numeric setting falls back to the profile."""

    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_CONNECT_TIMEOUT", "0")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_READ_TIMEOUT", "not-a-number")
    monkeypatch.setenv("MAP_EMBEDDED_GPS_CACHE_S3_MAX_ATTEMPTS", "-1")

    runtime = s3_runtime(GPS_CACHE_PROFILE)

    assert (runtime.connect_timeout, runtime.read_timeout, runtime.max_attempts) == (5, 30, 5)
    assert (runtime.retry_mode, runtime.max_pool_connections) == ("adaptive", 16)


def test_derived_profile_keeps_the_unchanged_rules() -> None:
    """A caller with a tighter limit changes only the fields it names."""

    runtime = s3_runtime(
        replace(DEFAULT_PROFILE, read_timeout=10, max_attempts=1, retry_mode="standard")
    )

    assert (runtime.connect_timeout, runtime.read_timeout) == (5, 10)
    assert (runtime.max_attempts, runtime.retry_mode) == (1, "standard")
    assert runtime.max_pool_connections == 64


def test_each_thread_reuses_one_client_per_runtime(monkeypatch) -> None:
    """A repeated call reuses the client, and another endpoint or thread gets its own."""

    monkeypatch.setattr(s3_clients, "build_s3_client", lambda runtime: object())

    first = s3_client(DEFAULT_PROFILE, "https://one.example.test")
    other_thread: list[object] = []
    thread = threading.Thread(
        target=lambda: other_thread.append(
            s3_client(DEFAULT_PROFILE, "https://one.example.test")
        )
    )
    thread.start()
    thread.join()

    assert s3_client(DEFAULT_PROFILE, "https://one.example.test") is first
    assert s3_client(DEFAULT_PROFILE, "https://two.example.test") is not first
    assert other_thread[0] is not first
