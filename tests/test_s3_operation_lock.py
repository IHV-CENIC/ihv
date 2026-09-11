"""Contracts for the shared uploader and media-report S3 lease."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Mapping

import pytest

from common import time_helpers
from storage.scripts import s3_operation_lock, s3_operation_lock_stores
from storage.scripts.s3_operation_lock import (
    acquire_operation_lock,
    release_operation_lock,
)


class _FakeTimer:
    """Advance monotonic time without delaying lock tests."""

    def __init__(self) -> None:
        self.value = 0.0
        self.sleep_count = 0
        self.on_sleep: Any = None

    def monotonic(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.value += seconds
        self.sleep_count += 1
        if self.on_sleep is not None:
            self.on_sleep(self.sleep_count)


class _MemoryStore:
    """Model token-specific, version-aware S3 queue objects for unit tests."""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        self.payloads = {token: dict(payload) for token, payload in (payloads or {}).items()}
        self.deleted: list[tuple[str, str | None]] = []
        self.created_tokens: list[str] = []

    def create(self, payload: bytes, token: str) -> None:
        document = json.loads(payload)
        document["_s3_last_modified"] = "2026-08-28T12:00:01+00:00"
        document["_s3_version_id"] = f"version-{token}"
        self.payloads[token] = document
        self.created_tokens.append(token)

    def list(self) -> list[Mapping[str, Any]]:
        return list(self.payloads.values())

    def read(self, token: str) -> Mapping[str, Any] | None:
        return self.payloads.get(token)

    def delete(self, token: str, version_id: str | None = None) -> None:
        self.deleted.append((token, version_id))
        self.payloads.pop(token, None)


def _active_payload(
    token: str,
    *,
    last_modified: str = "2026-08-28T12:00:00+00:00",
    expires_at: str = "2026-08-29T12:00:00+00:00",
) -> dict[str, Any]:
    """Build one active lock candidate, with settable modification and expiry times."""

    return {
        "version": 2,
        "token": token,
        "operation": "nightly-upload",
        "owner": "backup-mac",
        "acquired_at": "2026-08-28T11:00:00+00:00",
        "expires_at": expires_at,
        "_s3_last_modified": last_modified,
        "_s3_version_id": f"version-{token}",
    }


def test_operation_lock_reuses_strict_shared_timestamp_parser() -> None:
    """Keep lock ordering and expiry on the operational timestamp owner."""

    assert s3_operation_lock._parse_aware_rfc3339_utc is time_helpers.parse_aware_rfc3339_utc
    assert not hasattr(s3_operation_lock, "_parse_timestamp")


def test_lock_store_adapters_have_one_direct_owner() -> None:
    """Keep transport adapters out of the queue-policy and CLI module."""

    assert s3_operation_lock.__all__ == [
        "OperationLease",
        "OperationLockSettings",
        "acquire_operation_lock",
        "release_operation_lock",
    ]
    assert s3_operation_lock_stores.__all__ == [
        "AwsCliOperationLockStore",
        "Boto3OperationLockStore",
        "OperationLockStore",
        "candidate_last_modified",
        "candidate_version_id",
    ]
    for name in (
        "AwsCliOperationLockStore",
        "Boto3OperationLockStore",
        "OperationLockStore",
    ):
        assert not hasattr(s3_operation_lock, name)


def test_aws_cli_store_reuses_shared_command_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep lock operations on the repository AWS CLI base and text runner."""

    store = s3_operation_lock_stores.AwsCliOperationLockStore(
        bucket="ihv-cenic",
        key="IHV_UPLOAD/_coordination/media-inventory.lock",
        endpoint_url="https://s3.example.test",
    )
    calls: list[list[str]] = []

    def fake_run(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "{}", "")

    monkeypatch.setattr(s3_operation_lock_stores._s3_cli, "run_aws_cli", fake_run)

    result = store._run(["s3api", "list-objects-v2", "--bucket", "ihv-cenic"])

    assert result.returncode == 0
    assert calls == [
        [
            "aws",
            "--endpoint-url",
            "https://s3.example.test",
            "s3api",
            "list-objects-v2",
            "--bucket",
            "ihv-cenic",
        ]
    ]


def test_listed_candidate_payloads_share_key_filtering_reads_and_metadata() -> None:
    """Keep both S3 transports on one object-summary adaptation contract."""

    key = "IHV_UPLOAD/_coordination/media-inventory.lock"
    store = _MemoryStore({"live": {"token": "live", "owner": "backup-mac"}})

    candidates = s3_operation_lock_stores._listed_candidate_payloads(
        store,
        key,
        [
            {
                "Key": f"{key}.d/live.json",
                "LastModified": datetime(2026, 8, 28, 12, tzinfo=timezone.utc),
            },
            {"Key": f"{key}.d/missing.json", "LastModified": "ignored"},
            {"Key": f"{key}.d/not-a-candidate.txt", "LastModified": "ignored"},
            {"Key": "another-prefix/live.json", "LastModified": "ignored"},
        ],
    )

    assert candidates == [
        {
            "token": "live",
            "owner": "backup-mac",
            "_s3_last_modified": "2026-08-28T12:00:00+00:00",
        }
    ]


def test_lock_acquire_and_owned_release_use_observed_s3_version() -> None:
    """Release only the object version the lock observed when it acquired the lease."""

    store = _MemoryStore()
    timer = _FakeTimer()
    observed_at = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)

    lease = acquire_operation_lock(
        store,
        operation="unsorted-media-report",
        owner="dagster:test-run",
        wait_seconds=60,
        lease_seconds=300,
        poll_seconds=1,
        now=lambda: observed_at,
        monotonic=timer.monotonic,
        sleep=timer.sleep,
    )

    assert timer.value >= 2
    assert store.payloads[lease.token]["token"] == lease.token
    assert not release_operation_lock(store, "someone-else")
    assert release_operation_lock(store, lease.token)
    assert store.deleted == [(lease.token, f"version-{lease.token}")]


def test_aws_cli_delete_binds_leading_hyphen_version_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep Ceph version IDs from being interpreted as AWS CLI options."""

    store = s3_operation_lock_stores.AwsCliOperationLockStore(
        bucket="ihv-cenic",
        key="IHV_UPLOAD/_coordination/media-inventory.lock",
        endpoint_url="https://s3.example.test",
    )
    calls: list[list[str]] = []

    def fake_run(arguments: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(arguments)
        return subprocess.CompletedProcess(arguments, 0, "{}", "")

    monkeypatch.setattr(store, "_run", fake_run)

    store.delete("lease-token", "-leading-hyphen-version")

    assert calls == [
        [
            "s3api",
            "delete-object",
            "--bucket",
            "ihv-cenic",
            "--key",
            "IHV_UPLOAD/_coordination/media-inventory.lock.d/lease-token.json",
            "--version-id=-leading-hyphen-version",
            "--no-cli-pager",
        ]
    ]


def test_expired_candidate_is_removed_before_new_owner_acquires() -> None:
    """Remove an expired candidate before the next owner takes the lease."""

    store = _MemoryStore(
        {
            "expired": _active_payload(
                "expired",
                expires_at="2026-08-27T12:00:00+00:00",
            )
        }
    )
    timer = _FakeTimer()
    observed_at = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)

    lease = acquire_operation_lock(
        store,
        operation="sorted-media-report",
        owner="dagster:new-run",
        wait_seconds=60,
        lease_seconds=300,
        poll_seconds=1,
        now=lambda: observed_at,
        monotonic=timer.monotonic,
        sleep=timer.sleep,
    )

    assert lease.operation == "sorted-media-report"
    assert ("expired", "version-expired") in store.deleted
    assert store.payloads[lease.token]["token"] == lease.token


def test_timezone_less_expiry_candidate_is_removed() -> None:
    """Reject a lease expiry that could otherwise be interpreted as local time."""

    store = _MemoryStore(
        {
            "timezone-less": _active_payload(
                "timezone-less",
                expires_at="2026-08-29T12:00:00",
            )
        }
    )
    timer = _FakeTimer()
    observed_at = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)

    lease = acquire_operation_lock(
        store,
        operation="sorted-media-report",
        owner="dagster:new-run",
        wait_seconds=60,
        lease_seconds=300,
        poll_seconds=1,
        now=lambda: observed_at,
        monotonic=timer.monotonic,
        sleep=timer.sleep,
    )

    assert ("timezone-less", "version-timezone-less") in store.deleted
    assert store.payloads[lease.token]["token"] == lease.token


def test_queued_candidate_waits_for_earlier_owner_then_acquires() -> None:
    """Wait behind an earlier candidate, then take the lease once it goes away."""

    store = _MemoryStore({"earlier": _active_payload("earlier")})
    timer = _FakeTimer()
    timer.on_sleep = lambda count: (
        store.delete("earlier", "version-earlier") if count == 3 else None
    )
    observed_at = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)

    lease = acquire_operation_lock(
        store,
        operation="unsorted-media-report",
        owner="dagster:queued-run",
        wait_seconds=60,
        lease_seconds=300,
        poll_seconds=1,
        now=lambda: observed_at,
        monotonic=timer.monotonic,
        sleep=timer.sleep,
    )

    assert timer.sleep_count == 3
    assert store.payloads[lease.token]["owner"] == "dagster:queued-run"


def test_timeout_removes_only_callers_candidate() -> None:
    """Remove only the caller's own candidate when the wait times out."""

    store = _MemoryStore({"earlier": _active_payload("earlier")})
    timer = _FakeTimer()
    observed_at = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)

    with pytest.raises(TimeoutError, match="nightly-upload owner=backup-mac"):
        acquire_operation_lock(
            store,
            operation="sorted-media-report",
            owner="dagster:timed-out-run",
            wait_seconds=3,
            lease_seconds=300,
            poll_seconds=1,
            now=lambda: observed_at,
            monotonic=timer.monotonic,
            sleep=timer.sleep,
        )

    created_token = store.created_tokens[0]
    assert "earlier" in store.payloads
    assert created_token not in store.payloads
    assert store.deleted[-1] == (created_token, f"version-{created_token}")


@pytest.mark.parametrize("head_code", [0, 403, 404, 500])
def test_aws_cli_null_error_requires_confirmed_missing_candidate(
    monkeypatch: pytest.MonkeyPatch, head_code: int
) -> None:
    """Confirm absence without hiding access failures or a still-present lease."""

    store = s3_operation_lock_stores.AwsCliOperationLockStore(
        bucket="ihv-cenic", key="locks/media"
    )
    calls: list[list[str]] = []

    def fake_run(arguments: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(arguments)
        if arguments[1] == "get-object":
            return subprocess.CompletedProcess(
                arguments,
                255,
                "",
                "argument of type 'NoneType' is not a container or iterable",
            )
        assert arguments[1] == "head-object"
        assert arguments[arguments.index("--key") + 1] == "locks/media.d/departed.json"
        return subprocess.CompletedProcess(
            arguments,
            0 if head_code == 0 else 255,
            "{}",
            ""
            if head_code == 0
            else f"An error occurred ({head_code}) when calling the HeadObject operation",
        )

    monkeypatch.setattr(store, "_run", fake_run)
    if head_code == 404:
        assert store.read("departed") is None
    else:
        with pytest.raises(RuntimeError, match="lock candidate read failed"):
            store.read("departed")
    assert len(calls) == 2


@pytest.mark.parametrize("override", [None, "60"])
def test_nightly_wait_covers_report_lease_after_job_deadline(
    override: str | None,
) -> None:
    """Replay a 02:00 uploader waiting behind the previous 21:00 report lease."""
    wrapper = Path("storage/macos/run-nightly-upload.sh").read_text()
    expression = re.search(
        r'--wait-seconds "(\$\{IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS[^" ]+})"', wrapper
    )
    assert expression is not None
    environ = {
        k: v for k, v in os.environ.items() if k != "IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS"
    }
    if override is not None:
        environ["IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS"] = override
    wait_seconds = float(
        subprocess.check_output(
            ["bash", "-c", 'printf "%s" "' + expression[1] + '"'], env=environ, text=True
        )
    )
    launcher = Path("ingestion/dagster/k8s/dagster.yaml").read_text()
    configured_lease = re.search(r"IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS=(\d+)", launcher)
    assert configured_lease is not None
    remaining_lease = int(configured_lease[1]) - 5 * 3600
    started = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
    timer = _FakeTimer()
    store = _MemoryStore(
        {
            "report": _active_payload(
                "report", expires_at=(started + timedelta(seconds=remaining_lease)).isoformat()
            )
        }
    )

    store.payloads["report"].update(operation="unsorted-media-report", owner="dagster:report")

    def acquire() -> None:
        acquire_operation_lock(
            store,
            operation="nightly-upload",
            owner="backup-mac",
            wait_seconds=wait_seconds,
            lease_seconds=129600,
            poll_seconds=15,
            now=lambda: started + timedelta(seconds=timer.value),
            monotonic=timer.monotonic,
            sleep=timer.sleep,
        )

    if override is None:
        acquire()
        assert timer.value >= remaining_lease
        assert ("report", "version-report") in store.deleted
    else:
        with pytest.raises(TimeoutError, match="timed out waiting"):
            acquire()
        assert timer.value == 60
        assert "report" in store.payloads


def test_durable_upload_cannot_expire_under_an_active_writer() -> None:
    """A waiting report cannot take ownership after the former 36-hour boundary."""
    store = _MemoryStore()
    timer = _FakeTimer()
    start = datetime(2026, 8, 28, 12, tzinfo=timezone.utc)
    upload = acquire_operation_lock(
        store,
        operation="nightly-upload",
        owner="studio",
        wait_seconds=60,
        lease_seconds=129600,
        poll_seconds=15,
        hold_until_release=True,
        now=lambda: start,
        monotonic=timer.monotonic,
        sleep=timer.sleep,
    )
    later = start + timedelta(days=3)
    store.payloads[upload.token]["_s3_last_modified"] = "2026-08-28T11:00:00+00:00"
    with pytest.raises(TimeoutError):
        acquire_operation_lock(
            store,
            operation="report",
            owner="dagster",
            wait_seconds=60,
            lease_seconds=3600,
            poll_seconds=15,
            now=lambda: later,
            monotonic=timer.monotonic,
            sleep=timer.sleep,
        )
    assert set(store.payloads) == {upload.token}
    assert release_operation_lock(store, upload.token)
    following = acquire_operation_lock(
        store,
        operation="report",
        owner="dagster",
        wait_seconds=60,
        lease_seconds=3600,
        poll_seconds=15,
        now=lambda: later,
        monotonic=timer.monotonic,
        sleep=timer.sleep,
    )
    assert following.token != upload.token
