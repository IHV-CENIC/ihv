"""Adapt boto3 and AWS CLI transports to the queued S3 operation-lock store contract.

The queue coordinator owns lease timing, ordering, expiry, and CLI policy. This module owns
token-specific S3 keys, candidate payload metadata, transport-specific operations, and the
shared object-list adaptation used by both deployed backends.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
from typing import Any, Mapping, Protocol, Sequence

import storage.s3.s3_cli as _s3_cli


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


class Boto3OperationLockStore:
    """Adapt a boto3-compatible S3 client to token-specific queued leases.

    Attributes:
        client: Boto3-compatible client that owns S3 request execution.
        bucket: Bucket containing the candidate objects.
        key: Base operation-lock key used to derive candidate keys.
    """

    def __init__(self, client: Any, *, bucket: str, key: str) -> None:
        """Bind the store to one candidate object.

        Args:
            client: S3 client, injected so tests can supply a fake.
            bucket: Bucket holding the lock candidates.
            key: Candidate object key prefix.
        """

        self.client = client
        self.bucket = bucket
        self.key = key

    def create(self, payload: bytes, token: str) -> None:
        """Create one JSON candidate through the boto3 client.

        Args:
            payload: Encoded lease payload to persist.
            token: Unique lease token used in the candidate key.
        """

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
        """Read one current candidate and preserve its exact S3 version.

        Args:
            token: Unique lease token used in the candidate key.

        Returns:
            Decoded candidate payload with store metadata, or ``None`` when absent.
        """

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
        """Delete one candidate, optionally binding its observed version.

        Args:
            token: Unique lease token used in the candidate key.
            version_id: Optional exact S3 version to delete.
        """

        request = {
            "Bucket": self.bucket,
            "Key": _candidate_key(self.key, token),
        }
        if version_id:
            request["VersionId"] = version_id
        self.client.delete_object(**request)


class AwsCliOperationLockStore:
    """Use the installed AWS CLI when the backup Mac's Python lacks boto3.

    Attributes:
        bucket: Bucket containing the candidate objects.
        key: Base operation-lock key used to derive candidate keys.
        endpoint_url: Optional S3-compatible endpoint passed to the AWS CLI.
    """

    def __init__(
        self,
        *,
        bucket: str,
        key: str,
        endpoint_url: str | None = None,
    ) -> None:
        """Bind the store to one candidate object, using the installed AWS CLI.

        Args:
            bucket: Bucket holding the lock candidates.
            key: Candidate object key prefix.
            endpoint_url: Optional S3 endpoint override.
        """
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
        """Create one JSON candidate through the AWS CLI.

        Args:
            payload: Encoded lease payload to persist.
            token: Unique lease token used in the candidate key.

        Raises:
            RuntimeError: If the AWS CLI rejects the candidate creation.
        """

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
        """Return readable candidates from the AWS CLI object listing.

        Raises:
            RuntimeError: If the AWS CLI rejects the candidate listing.
        """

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
        """Read one current candidate and preserve its exact S3 version.

        Args:
            token: Unique lease token used in the candidate key.

        Returns:
            Decoded candidate payload with store metadata, or ``None`` when absent.

        Raises:
            RuntimeError: If the AWS CLI fails for a reason other than a missing object.
        """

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
                # Some Ceph missing-key responses contain a null Error.Message.
                # AWS CLI's error enhancer then crashes before it can expose NoSuchKey.
                if (
                    "argument of type 'NoneType' is not a container or iterable" in detail
                    and self._head_confirms_missing(key)
                ):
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

    def _head_confirms_missing(self, key: str) -> bool:
        """Require an explicit HEAD 404 before ignoring an unreadable candidate."""

        result = self._run(
            [
                "s3api",
                "head-object",
                "--bucket",
                self.bucket,
                "--key",
                key,
                "--no-cli-pager",
            ]
        )
        detail = result.stderr.strip() or result.stdout.strip()
        return result.returncode != 0 and (
            "An error occurred (404) when calling the HeadObject operation" in detail
        )

    def delete(self, token: str, version_id: str | None = None) -> None:
        """Delete one candidate, optionally binding its observed version.

        Args:
            token: Unique lease token used in the candidate key.
            version_id: Optional exact S3 version to delete.

        Raises:
            RuntimeError: If the AWS CLI rejects the candidate deletion.
        """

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


def candidate_last_modified(payload: Mapping[str, Any]) -> str:
    """Return the S3 server timestamp attached to a listed candidate.

    Args:
        payload: Candidate payload returned by an operation-lock store.

    Returns:
        Timestamp text used by queue ordering.
    """

    return str(payload.get(_S3_LAST_MODIFIED))


def candidate_version_id(payload: Mapping[str, Any]) -> str | None:
    """Return the exact non-empty S3 version attached to a read candidate.

    Args:
        payload: Candidate payload returned by an operation-lock store.

    Returns:
        Stripped version identifier, or ``None`` when no version was observed.
    """

    value = str(payload.get(_S3_VERSION_ID) or "").strip()
    return value or None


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


def _timestamp_text(value: Any) -> str:
    """Return a stable timestamp string from boto3 or AWS CLI metadata."""

    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return str(value or "")


def _candidate_prefix(key: str) -> str:
    """Return the token-specific object prefix below one lock key."""

    return f"{key}.d/"


def _candidate_key(key: str, token: str) -> str:
    """Return the token-specific JSON object key for one candidate."""

    return f"{_candidate_prefix(key)}{token}.json"


def _token_from_key(key: str, candidate_key: str) -> str | None:
    """Return a token parsed from one valid candidate object key."""

    prefix = _candidate_prefix(key)
    if not candidate_key.startswith(prefix) or not candidate_key.endswith(".json"):
        return None
    token = candidate_key[len(prefix) : -len(".json")]
    return token or None


def _json_payload(value: bytes) -> dict[str, Any]:
    """Decode one object-shaped JSON candidate payload.

    Args:
        value: UTF-8 JSON bytes read from S3.

    Returns:
        Decoded candidate object.

    Raises:
        ValueError: If the payload is not a JSON object.
    """

    payload = json.loads(value.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("S3 operation lease must contain one JSON object")
    return payload


__all__ = [
    "AwsCliOperationLockStore",
    "Boto3OperationLockStore",
    "OperationLockStore",
    "candidate_last_modified",
    "candidate_version_id",
]
