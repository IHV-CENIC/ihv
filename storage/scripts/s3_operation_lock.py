"""Coordinate backup uploads and S3-backed media reports with queued leases."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Callable, Mapping, Protocol, Sequence
from uuid import uuid4

import scripts.s3_cli as _s3_cli
from scripts.time_helpers import (
    parse_aware_rfc3339_utc as _parse_aware_rfc3339_utc,
)


DEFAULT_BUCKET = "ihv-cenic"
DEFAULT_KEY = "IHV_UPLOAD/_coordination/media-inventory.lock"
DEFAULT_WAIT_SECONDS = 21_600
DEFAULT_LEASE_SECONDS = 129_600
DEFAULT_POLL_SECONDS = 15
_QUEUE_SETTLE_SECONDS = 2.0
_S3_KEY = "_s3_key"
_S3_LAST_MODIFIED = "_s3_last_modified"
_S3_VERSION_ID = "_s3_version_id"


class OperationLockStore(Protocol):
    """Provide the S3 operations required by the queued lease owner."""

    def create(self, payload: bytes, token: str) -> None:
        """Create one token-specific candidate object."""

    def list(self) -> Sequence[Mapping[str, Any]]:
        """Return all current candidate payloads with S3 ordering metadata."""

    def read(self, token: str) -> Mapping[str, Any] | None:
        """Return one current candidate payload, or ``None`` when absent."""

    def delete(self, token: str, version_id: str | None = None) -> None:
        """Delete one token-specific candidate, optionally by exact version."""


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
        """Build validated lock settings from optional environment overrides."""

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


class Boto3OperationLockStore:
    """Adapt a boto3-compatible S3 client to token-specific queued leases."""

    def __init__(self, client: Any, *, bucket: str, key: str) -> None:
        self.client = client
        self.bucket = bucket
        self.key = key

    def create(self, payload: bytes, token: str) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=_candidate_key(self.key, token),
            Body=payload,
            ContentType="application/json",
        )

    def list(self) -> Sequence[Mapping[str, Any]]:
        """Return readable candidates across every boto3 listing page."""

        candidates: list[Mapping[str, Any]] = []
        continuation_token: str | None = None
        while True:
            request: dict[str, Any] = {
                "Bucket": self.bucket,
                "Prefix": _candidate_prefix(self.key),
            }
            if continuation_token:
                request["ContinuationToken"] = continuation_token
            response = self.client.list_objects_v2(**request)
            candidates.extend(
                _listed_candidate_payloads(
                    self,
                    self.key,
                    response.get("Contents") or (),
                )
            )
            continuation_token = response.get("NextContinuationToken")
            if not continuation_token:
                break
        return candidates

    def read(self, token: str) -> Mapping[str, Any] | None:
        key = _candidate_key(self.key, token)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            code = str(getattr(exc, "response", {}).get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                return None
            raise
        payload = _json_payload(response["Body"].read())
        payload[_S3_KEY] = key
        version_id = response.get("VersionId")
        if version_id:
            payload[_S3_VERSION_ID] = str(version_id)
        return payload

    def delete(self, token: str, version_id: str | None = None) -> None:
        request = {
            "Bucket": self.bucket,
            "Key": _candidate_key(self.key, token),
        }
        if version_id:
            request["VersionId"] = version_id
        self.client.delete_object(**request)


class AwsCliOperationLockStore:
    """Use the installed AWS CLI when the backup Mac's Python lacks boto3."""

    def __init__(
        self,
        *,
        bucket: str,
        key: str,
        endpoint_url: str | None = None,
    ) -> None:
        self.bucket = bucket
        self.key = key
        self.endpoint_url = endpoint_url

    def _run(self, arguments: Sequence[str]) -> _s3_cli.AwsCliTextResult:
        """Run one lock-store command through the repository AWS CLI transport.

        Args:
            arguments: Operation-specific arguments to append to the AWS CLI base command.

        Returns:
            The captured text-mode process result for local error handling.
        """

        return _s3_cli.run_aws_cli(
            [
                *_s3_cli.aws_cli_base(self.endpoint_url, executable="aws"),
                *arguments,
            ]
        )

    def create(self, payload: bytes, token: str) -> None:
        with tempfile.NamedTemporaryFile(prefix="ihv-operation-lock-", delete=False) as handle:
            handle.write(payload)
            payload_path = Path(handle.name)
        try:
            result = self._run(
                [
                    "s3api",
                    "put-object",
                    "--bucket",
                    self.bucket,
                    "--key",
                    _candidate_key(self.key, token),
                    "--body",
                    str(payload_path),
                    "--content-type",
                    "application/json",
                    "--no-cli-pager",
                ]
            )
        finally:
            payload_path.unlink(missing_ok=True)
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"AWS CLI lock candidate creation failed: {detail[-1000:]}")

    def list(self) -> Sequence[Mapping[str, Any]]:
        """Return readable candidates from the AWS CLI object listing."""

        result = self._run(
            [
                "s3api",
                "list-objects-v2",
                "--bucket",
                self.bucket,
                "--prefix",
                _candidate_prefix(self.key),
                "--output",
                "json",
                "--no-cli-pager",
            ]
        )
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"AWS CLI lock candidate listing failed: {detail[-1000:]}")
        document = json.loads(result.stdout or "{}")
        return _listed_candidate_payloads(
            self,
            self.key,
            document.get("Contents") or (),
        )

    def read(self, token: str) -> Mapping[str, Any] | None:
        with tempfile.NamedTemporaryFile(
            prefix="ihv-operation-lock-read-", delete=False
        ) as handle:
            output_path = Path(handle.name)
        output_path.unlink(missing_ok=True)
        key = _candidate_key(self.key, token)
        try:
            result = self._run(
                [
                    "s3api",
                    "get-object",
                    "--bucket",
                    self.bucket,
                    "--key",
                    key,
                    str(output_path),
                    "--no-cli-pager",
                ]
            )
            if result.returncode != 0:
                detail = result.stderr.strip() or result.stdout.strip()
                if "NoSuchKey" in detail or "404" in detail:
                    return None
                raise RuntimeError(f"AWS CLI lock candidate read failed: {detail[-1000:]}")
            payload = _json_payload(output_path.read_bytes())
            payload[_S3_KEY] = key
            try:
                response_metadata = json.loads(result.stdout or "{}")
            except json.JSONDecodeError:
                response_metadata = {}
            version_id = response_metadata.get("VersionId")
            if version_id:
                payload[_S3_VERSION_ID] = str(version_id)
            return payload
        finally:
            output_path.unlink(missing_ok=True)

    def delete(self, token: str, version_id: str | None = None) -> None:
        arguments = [
            "s3api",
            "delete-object",
            "--bucket",
            self.bucket,
            "--key",
            _candidate_key(self.key, token),
        ]
        if version_id:
            # Ceph S3 version identifiers may begin with ``-``. Bind the value to
            # the option so AWS CLI does not parse that identifier as another flag.
            arguments.append(f"--version-id={version_id}")
        arguments.append("--no-cli-pager")
        result = self._run(arguments)
        if result.returncode != 0:
            detail = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"AWS CLI lock candidate deletion failed: {detail[-1000:]}")


def _listed_candidate_payloads(
    store: OperationLockStore,
    key: str,
    items: Sequence[Mapping[str, Any]],
) -> list[Mapping[str, Any]]:
    """Read and enrich the current lock candidates from one S3 listing.

    Args:
        store: Backend used to read each token-specific candidate.
        key: Base operation-lock object key.
        items: S3 object summaries to adapt into candidate payloads.

    Returns:
        Readable candidate payloads with server modification timestamps.
    """

    candidates: list[Mapping[str, Any]] = []
    for item in items:
        token = _token_from_key(key, str(item.get("Key") or ""))
        if token is None:
            continue
        payload = store.read(token)
        if payload is None:
            continue
        candidates.append(
            {
                **payload,
                _S3_LAST_MODIFIED: _timestamp_text(item.get("LastModified")),
            }
        )
    return candidates


def acquire_operation_lock(
    store: OperationLockStore,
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
    """Join the S3 queue and wait until this lease has the earliest server timestamp."""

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
                    store.delete(token, _version_id(candidate))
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


def release_operation_lock(store: OperationLockStore, token: str) -> bool:
    """Delete this caller's token-specific candidate when it still exists."""

    current = store.read(token)
    if current is None or str(current.get("token", "")) != token:
        return False
    store.delete(token, _version_id(current))
    return True


def _candidate_order(payload: Mapping[str, Any]) -> tuple[datetime, str]:
    return (
        _parse_aware_rfc3339_utc(str(payload.get(_S3_LAST_MODIFIED))),
        str(payload.get("token") or ""),
    )


def _expired(payload: Mapping[str, Any], observed_at: datetime) -> bool:
    try:
        expires_at = _parse_aware_rfc3339_utc(str(payload["expires_at"]))
    except (KeyError, TypeError, ValueError):
        return True
    return expires_at <= observed_at


def _timestamp_text(value: Any) -> str:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return str(value or "")


def _candidate_prefix(key: str) -> str:
    return f"{key}.d/"


def _candidate_key(key: str, token: str) -> str:
    return f"{_candidate_prefix(key)}{token}.json"


def _token_from_key(key: str, candidate_key: str) -> str | None:
    prefix = _candidate_prefix(key)
    if not candidate_key.startswith(prefix) or not candidate_key.endswith(".json"):
        return None
    token = candidate_key[len(prefix) : -len(".json")]
    return token or None


def _version_id(payload: Mapping[str, Any]) -> str | None:
    value = str(payload.get(_S3_VERSION_ID) or "").strip()
    return value or None


def _json_payload(value: bytes) -> dict[str, Any]:
    payload = json.loads(value.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("S3 operation lease must contain one JSON object")
    return payload


def _parser() -> argparse.ArgumentParser:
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
    """Acquire or release the shared lock through the installed AWS CLI."""

    args = _parser().parse_args(argv)
    store = AwsCliOperationLockStore(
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
    "AwsCliOperationLockStore",
    "Boto3OperationLockStore",
    "OperationLease",
    "OperationLockSettings",
    "acquire_operation_lock",
    "release_operation_lock",
]
