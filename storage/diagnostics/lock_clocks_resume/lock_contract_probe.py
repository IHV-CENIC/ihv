"""In-memory fixtures and durable-claim verification for tests and installed locks.

The caller supplies the lock functions so this module does not choose which
installation is under test. It requires only the Python standard library.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any, Callable, Mapping


class FakeTimer:
    """Advance monotonic time without delaying lock tests."""

    def __init__(self) -> None:
        """Start the clock at zero with no sleep callback."""
        self.value = 0.0
        self.sleep_count = 0
        self.on_sleep: Any = None

    def monotonic(self) -> float:
        """Return elapsed simulated seconds."""
        return self.value

    def sleep(self, seconds: float) -> None:
        """Advance the clock and call the optional sleep-count callback."""
        self.value += seconds
        self.sleep_count += 1
        if self.on_sleep is not None:
            self.on_sleep(self.sleep_count)


class MemoryStore:
    """Model token-specific, version-aware S3 queue objects for unit tests."""

    def __init__(self, payloads: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        """Copy initial payloads into a store with empty operation records."""
        self.payloads = {token: dict(payload) for token, payload in (payloads or {}).items()}
        self.deleted: list[tuple[str, str | None]] = []
        self.created_tokens: list[str] = []

    def create(self, payload: bytes, token: str) -> None:
        """Store a JSON claim with deterministic S3 metadata."""
        document = json.loads(payload)
        document["_s3_last_modified"] = "2026-08-28T12:00:01+00:00"
        document["_s3_version_id"] = f"version-{token}"
        self.payloads[token] = document
        self.created_tokens.append(token)

    def list(self) -> list[Mapping[str, Any]]:
        """Return the current claim payloads."""
        return list(self.payloads.values())

    def read(self, token: str) -> Mapping[str, Any] | None:
        """Return the selected claim, if present."""
        return self.payloads.get(token)

    def delete(self, token: str, version_id: str | None = None) -> None:
        """Record the version-aware deletion and remove the selected claim."""
        self.deleted.append((token, version_id))
        self.payloads.pop(token, None)


def verify_durable_claim(
    acquire_operation_lock: Callable[..., Any],
    release_operation_lock: Callable[..., bool],
) -> None:
    """Verify that a durable claim blocks a report until explicit release.

    Args:
        acquire_operation_lock: Acquisition function from the module under test.
        release_operation_lock: Release function from the same module.

    Raises:
        AssertionError: If a report can displace the writer or release fails.
    """
    store = MemoryStore()
    timer = FakeTimer()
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
    try:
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
    except TimeoutError:
        pass
    else:
        raise AssertionError("report acquired a durable claim before release")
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
