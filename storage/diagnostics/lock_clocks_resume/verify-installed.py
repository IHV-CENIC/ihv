from __future__ import annotations

import json

from typing import Any, Mapping

from datetime import datetime, timedelta, timezone

from storage.scripts.s3_operation_lock import acquire_operation_lock, release_operation_lock


class pytest:
    class raises:
        def __init__(self, expected):
            self.expected = expected

        def __enter__(self):
            return self

        def __exit__(self, kind, value, trace):
            assert kind is not None and issubclass(kind, self.expected), (kind, value)
            return True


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


test_durable_upload_cannot_expire_under_an_active_writer()

print("Installed durable claim: survives three days, blocks report, releases explicitly: PASS")
