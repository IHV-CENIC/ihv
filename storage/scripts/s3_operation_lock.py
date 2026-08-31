"""Coordinate backup uploads and S3-backed media reports with queued leases.

This module owns lease settings, queue ordering, expiry, acquisition/release, and the installed
AWS CLI entrypoint. Transport adapters and candidate-object metadata belong to
:mod:`storage.scripts.s3_operation_lock_stores`.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
import time
from typing import Any, Callable, Mapping, Sequence
from uuid import uuid4

from scripts.time_helpers import (
    parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc,
)
import storage.scripts.s3_operation_lock_stores as _lock_stores


DEFAULT_BUCKET = "ihv-cenic"
DEFAULT_KEY = "IHV_UPLOAD/_coordination/media-inventory.lock"
DEFAULT_WAIT_SECONDS = 21_600
DEFAULT_LEASE_SECONDS = 129_600
DEFAULT_POLL_SECONDS = 15
_QUEUE_SETTLE_SECONDS = 2.0


@dataclass(frozen=True)
class OperationLease:
    """Represent one shared media-inventory operation lease candidate."""

    token: str
    operation: str
    owner: str
    acquired_at: str
    expires_at: str

    def to_payload(self) -> dict[str, Any]:
        """Return the versioned JSON object written to the candidate key."""

        return {"version": 2, **self.__dict__}


@dataclass(frozen=True)
class OperationLockSettings:
    """Hold environment-configurable shared-lock location and timing policy."""

    bucket: str = DEFAULT_BUCKET
    key: str = DEFAULT_KEY
    wait_seconds: float = DEFAULT_WAIT_SECONDS
    lease_seconds: float = DEFAULT_LEASE_SECONDS
    poll_seconds: float = DEFAULT_POLL_SECONDS

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> OperationLockSettings:
        """Build validated lock settings from optional environment overrides.

        Args:
            environ: Optional environment mapping; process values are used when omitted.

        Returns:
            Validated bucket, key, and positive timing settings.

        Raises:
            ValueError: If a location is empty or a timing value is not positive.
        """

        values = os.environ if environ is None else environ
        settings = cls(
            bucket=values.get("IHV_MEDIA_OPERATION_LOCK_BUCKET", DEFAULT_BUCKET).strip(),
            key=values.get("IHV_MEDIA_OPERATION_LOCK_KEY", DEFAULT_KEY).strip("/"),
            wait_seconds=float(
                values.get("IHV_MEDIA_OPERATION_LOCK_WAIT_SECONDS", DEFAULT_WAIT_SECONDS)
            ),
            lease_seconds=float(
                values.get("IHV_MEDIA_OPERATION_LOCK_LEASE_SECONDS", DEFAULT_LEASE_SECONDS)
            ),
            poll_seconds=float(
                values.get("IHV_MEDIA_OPERATION_LOCK_POLL_SECONDS", DEFAULT_POLL_SECONDS)
            ),
        )
        if not settings.bucket or not settings.key:
            raise ValueError("media operation lock bucket and key must not be empty")
        if min(settings.wait_seconds, settings.lease_seconds, settings.poll_seconds) <= 0:
            raise ValueError("media operation lock timing values must be positive")
        return settings


def acquire_operation_lock(
    store: _lock_stores.OperationLockStore,
    *,
    operation: str,
    owner: str,
    wait_seconds: float,
    lease_seconds: float,
    poll_seconds: float,
    now: Callable[[], datetime] | None = None,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> OperationLease:
    """Join the S3 queue and wait for the earliest server-timestamped live lease.

    Args:
        store: Candidate-object transport implementing the operation-lock store contract.
        operation: Non-empty logical operation name recorded in the lease.
        owner: Non-empty process or run identity recorded in the lease.
        wait_seconds: Maximum queue wait before timing out.
        lease_seconds: Lifetime written into the candidate payload.
        poll_seconds: Maximum delay between queue observations.
        now: Optional timezone-aware wall-clock provider.
        monotonic: Monotonic clock used for local wait bounds.
        sleep: Delay function used between queue observations.

    Returns:
        This caller's lease after it becomes the earliest live candidate.

    Raises:
        ValueError: If identity or timing policy is invalid.
        TimeoutError: If another live candidate remains first beyond the wait bound.
    """

    if not operation.strip() or not owner.strip():
        raise ValueError("operation and owner must not be empty")
    if min(wait_seconds, lease_seconds, poll_seconds) <= 0:
        raise ValueError("lock timing values must be positive")
    clock = now or (lambda: datetime.now(timezone.utc))
    acquired_at = clock().astimezone(timezone.utc)
    lease = OperationLease(
        token=str(uuid4()),
        operation=operation,
        owner=owner,
        acquired_at=acquired_at.isoformat(),
        expires_at=(acquired_at + timedelta(seconds=lease_seconds)).isoformat(),
    )
    payload = json.dumps(lease.to_payload(), sort_keys=True).encode("utf-8")
    store.create(payload, lease.token)
    created_monotonic = monotonic()
    deadline = created_monotonic + wait_seconds
    eligible_at = created_monotonic + _QUEUE_SETTLE_SECONDS
    try:
        while True:
            observed_at = clock().astimezone(timezone.utc)
            active: list[Mapping[str, Any]] = []
            for candidate in store.list():
                token = str(candidate.get("token") or "")
                if not token:
                    continue
                if _expired(candidate, observed_at):
                    store.delete(token, _lock_stores.candidate_version_id(candidate))
                    continue
                active.append(candidate)
            active.sort(key=_candidate_order)
            current_monotonic = monotonic()
            if (
                active
                and str(active[0].get("token") or "") == lease.token
                and current_monotonic >= eligible_at
            ):
                return lease
            remaining = deadline - current_monotonic
            if remaining <= 0:
                holder = active[0] if active else {}
                raise TimeoutError(
                    "timed out waiting for media operation lock held by "
                    f"{holder.get('operation', 'unknown')} "
                    f"owner={holder.get('owner', 'unknown')}"
                )
            settle_remaining = max(eligible_at - current_monotonic, 0.0)
            sleep(min(poll_seconds, remaining, settle_remaining or poll_seconds))
    except BaseException:
        release_operation_lock(store, lease.token)
        raise


def release_operation_lock(
    store: _lock_stores.OperationLockStore,
    token: str,
) -> bool:
    """Delete this caller's token-specific candidate when it still exists.

    Args:
        store: Candidate-object transport implementing the operation-lock store contract.
        token: Unique lease token to read and conditionally delete.

    Returns:
        ``True`` when this exact token was observed and deleted; otherwise ``False``.
    """

    current = store.read(token)
    if current is None or str(current.get("token", "")) != token:
        return False
    store.delete(token, _lock_stores.candidate_version_id(current))
    return True


def _candidate_order(payload: Mapping[str, Any]) -> tuple[datetime, str]:
    """Return the server-time and token ordering key for one candidate."""

    return (
        _parse_aware_rfc3339_utc(_lock_stores.candidate_last_modified(payload)),
        str(payload.get("token") or ""),
    )


def _expired(payload: Mapping[str, Any], observed_at: datetime) -> bool:
    """Return whether one candidate is expired or has an invalid expiry."""

    try:
        expires_at = _parse_aware_rfc3339_utc(str(payload["expires_at"]))
    except (KeyError, TypeError, ValueError):
        return True
    return expires_at <= observed_at


def _parser() -> argparse.ArgumentParser:
    """Build the installed AWS CLI lock command parser."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("acquire", "release"))
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--key", default=DEFAULT_KEY)
    parser.add_argument("--endpoint-url", default=os.environ.get("S3_ENDPOINT_URL"))
    parser.add_argument("--operation", default="nightly-upload")
    parser.add_argument("--owner", default=f"pid:{os.getpid()}")
    parser.add_argument("--token")
    parser.add_argument("--wait-seconds", type=float, default=DEFAULT_WAIT_SECONDS)
    parser.add_argument("--lease-seconds", type=float, default=DEFAULT_LEASE_SECONDS)
    parser.add_argument("--poll-seconds", type=float, default=DEFAULT_POLL_SECONDS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Acquire or release the shared lock through the installed AWS CLI.

    Args:
        argv: Optional command arguments excluding the executable name.

    Returns:
        Zero after acquire or owned release, or one when the release token is not owned.
    """

    args = _parser().parse_args(argv)
    store = _lock_stores.AwsCliOperationLockStore(
        bucket=args.bucket,
        key=args.key,
        endpoint_url=args.endpoint_url,
    )
    if args.action == "acquire":
        lease = acquire_operation_lock(
            store,
            operation=args.operation,
            owner=args.owner,
            wait_seconds=args.wait_seconds,
            lease_seconds=args.lease_seconds,
            poll_seconds=args.poll_seconds,
        )
        print(lease.token)
        return 0
    if not args.token:
        raise SystemExit("--token is required for release")
    return 0 if release_operation_lock(store, args.token) else 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "OperationLease",
    "OperationLockSettings",
    "acquire_operation_lock",
    "release_operation_lock",
]
