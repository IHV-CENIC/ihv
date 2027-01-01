"""Coordinate backup uploads and S3-backed media reports with queued leases.

This module owns lease settings, queue ordering, expiry, acquisition/release, and the installed
AWS CLI entrypoint. Transport adapters and candidate-object metadata belong to
:mod:`storage.scripts.locks.s3_operation_lock_stores`.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
import sys
import time
from typing import Any, Callable, Mapping, Sequence
from uuid import uuid4

from common.values.time_helpers import (
    parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc,
)
import storage.scripts.locks.s3_operation_lock_stores as _lock_stores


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
    hold_until_release: bool = False,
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
        hold_until_release: Require explicit release instead of time-based takeover.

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
    lease = _new_lease(
        operation=operation,
        owner=owner,
        acquired_at=clock().astimezone(timezone.utc),
        lease_seconds=lease_seconds,
    )
    if hold_until_release:
        lease = OperationLease(
            lease.token,
            lease.operation,
            lease.owner,
            lease.acquired_at,
            "9999-12-31T23:59:59+00:00",
        )
    store.create(json.dumps(lease.to_payload(), sort_keys=True).encode("utf-8"), lease.token)
    created_monotonic = monotonic()
    try:
        _wait_for_turn(
            store,
            lease.token,
            deadline=created_monotonic + wait_seconds,
            eligible_at=created_monotonic + _QUEUE_SETTLE_SECONDS,
            poll_seconds=poll_seconds,
            clock=clock,
            monotonic=monotonic,
            sleep=sleep,
        )
    except BaseException:
        release_operation_lock(store, lease.token)
        raise
    return lease


def enqueue_operation_lock(
    store: _lock_stores.OperationLockStore,
    *,
    token: str,
    operation: str,
    owner: str,
    expires_at: datetime,
) -> None:
    """Persist an idempotent queue ticket without blocking a scheduler thread.

    The caller supplies a stable token and an absolute expiry covering its queue and
    processing budgets. Existing tickets are never rewritten or moved in queue order.
    """
    if store.read(token) is not None:
        return
    lease = OperationLease(
        token,
        operation,
        owner,
        datetime.now(timezone.utc).isoformat(),
        expires_at.isoformat(),
    )
    store.create(json.dumps(lease.to_payload(), sort_keys=True).encode("utf-8"), token)


def operation_lock_is_ready(
    store: _lock_stores.OperationLockStore,
    token: str,
    observed_at: datetime,
) -> bool:
    """Check queue leadership after the S3 ticket has settled, without sleeping."""
    active = _live_candidates(store, observed_at)
    return bool(
        _leads_queue(active, token)
        and (observed_at - _candidate_order(active[0])[0]).total_seconds()
        >= _QUEUE_SETTLE_SECONDS
    )


def _new_lease(
    *,
    operation: str,
    owner: str,
    acquired_at: datetime,
    lease_seconds: float,
) -> OperationLease:
    """Build one uniquely tokened lease candidate for this caller."""

    return OperationLease(
        token=str(uuid4()),
        operation=operation,
        owner=owner,
        acquired_at=acquired_at.isoformat(),
        expires_at=(acquired_at + timedelta(seconds=lease_seconds)).isoformat(),
    )


def _wait_for_turn(
    store: _lock_stores.OperationLockStore,
    token: str,
    *,
    deadline: float,
    eligible_at: float,
    poll_seconds: float,
    clock: Callable[[], datetime],
    monotonic: Callable[[], float],
    sleep: Callable[[float], None],
) -> None:
    """Poll the queue until this token is the earliest settled live candidate.

    The settle delay makes every caller observe the queue for the same minimum
    period before claiming it, so two callers that publish at nearly the same
    moment still agree on which server timestamp came first.

    Args:
        store: Candidate-object transport implementing the operation-lock store contract.
        token: This caller's unique lease token.
        deadline: Monotonic instant at which the wait gives up.
        eligible_at: Monotonic instant after which this caller may claim the queue.
        poll_seconds: Maximum delay between queue observations.
        clock: Timezone-aware wall-clock provider used for expiry checks.
        monotonic: Monotonic clock used for local wait bounds.
        sleep: Delay function used between queue observations.

    Raises:
        TimeoutError: If another live candidate stays first past the deadline.
    """

    while True:
        active = _live_candidates(store, clock().astimezone(timezone.utc))
        current_monotonic = monotonic()
        if _leads_queue(active, token) and current_monotonic >= eligible_at:
            return
        remaining = deadline - current_monotonic
        if remaining <= 0:
            raise _queue_timeout(active)
        settle_remaining = max(eligible_at - current_monotonic, 0.0)
        sleep(min(poll_seconds, remaining, settle_remaining or poll_seconds))


def _live_candidates(
    store: _lock_stores.OperationLockStore,
    observed_at: datetime,
) -> list[Mapping[str, Any]]:
    """List the unexpired candidates in queue order, deleting the expired ones.

    An expired candidate is deleted as it is observed, so a caller that died
    holding the lock blocks the queue only until its lease runs out. A candidate
    without a token is skipped rather than deleted, because there is nothing to
    delete it by.

    Args:
        store: Candidate-object transport implementing the operation-lock store contract.
        observed_at: Timezone-aware instant used to judge expiry.

    Returns:
        Live candidates ordered by server timestamp, then token.
    """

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
    return active


def _leads_queue(active: Sequence[Mapping[str, Any]], token: str) -> bool:
    """Report whether this token is the earliest live candidate."""

    return bool(active) and str(active[0].get("token") or "") == token


def _queue_timeout(active: Sequence[Mapping[str, Any]]) -> TimeoutError:
    """Name the candidate still ahead of this caller when the wait expires."""

    holder = active[0] if active else {}
    return TimeoutError(
        "timed out waiting for media operation lock held by "
        f"{holder.get('operation', 'unknown')} "
        f"owner={holder.get('owner', 'unknown')}"
    )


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


def reclaim_abandoned_operation_locks(
    store: _lock_stores.OperationLockStore,
    *,
    operation: str,
    owner_host: str,
    process_alive: Callable[[int], bool] | None = None,
) -> list[str]:
    """Delete the candidates of one operation whose owner process on this host is gone.

    A held candidate never expires, so a run that ended without its release, for example in a
    power loss, would block every later caller. The next run on the same host may delete such
    a candidate once its owner process is gone. The caller must first confirm that no writer
    of that run remains. An owner reads ``HOST:PID:START``. A candidate of another host or
    operation stays, and so does one whose owner names no process.

    Args:
        store: Candidate-object transport implementing the operation-lock store contract.
        operation: Operation name whose candidates may be reclaimed.
        owner_host: Host name that the owner of a reclaimed candidate must name.
        process_alive: Reports whether a process ID runs. Default: a signal-0 check.

    Returns:
        The tokens of the deleted candidates.
    """

    alive = process_alive or _process_alive
    reclaimed: list[str] = []
    for candidate in store.list():
        token = str(candidate.get("token") or "")
        host, _, rest = str(candidate.get("owner") or "").partition(":")
        pid_text = rest.partition(":")[0]
        if (
            not token
            or candidate.get("operation") != operation
            or host != owner_host
            or not pid_text.isdigit()
            or int(pid_text) <= 1
            or alive(int(pid_text))
        ):
            continue
        store.delete(token, _lock_stores.candidate_version_id(candidate))
        reclaimed.append(token)
    return reclaimed


def _process_alive(pid: int) -> bool:
    """Report whether a process ID runs; a process of another user counts as running."""

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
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
    parser.add_argument("action", choices=("acquire", "release", "reclaim"))
    parser.add_argument("--bucket", default=DEFAULT_BUCKET)
    parser.add_argument("--key", default=DEFAULT_KEY)
    parser.add_argument("--endpoint-url", default=os.environ.get("S3_ENDPOINT_URL"))
    parser.add_argument("--operation", default="nightly-upload")
    parser.add_argument("--owner", default=f"pid:{os.getpid()}")
    parser.add_argument("--token")
    parser.add_argument("--wait-seconds", type=float, default=DEFAULT_WAIT_SECONDS)
    parser.add_argument("--lease-seconds", type=float, default=DEFAULT_LEASE_SECONDS)
    parser.add_argument("--poll-seconds", type=float, default=DEFAULT_POLL_SECONDS)
    parser.add_argument("--hold-until-release", action="store_true")
    parser.add_argument(
        "--owner-host", help="host whose abandoned candidates reclaim may delete"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Acquire, release, or reclaim the shared lock through the installed AWS CLI.

    Args:
        argv: Optional command arguments excluding the executable name.

    Returns:
        Zero after acquire, reclaim, or owned release, or one when the release token is not
        owned.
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
            hold_until_release=args.hold_until_release,
        )
        print(lease.token)
        return 0
    if args.action == "reclaim":
        if not args.owner_host:
            raise SystemExit("--owner-host is required for reclaim")
        for token in reclaim_abandoned_operation_locks(
            store, operation=args.operation, owner_host=args.owner_host
        ):
            print(f"reclaimed abandoned {args.operation} candidate {token}", file=sys.stderr)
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
    "reclaim_abandoned_operation_locks",
    "release_operation_lock",
]
