"""Encrypt captures and publish verified regional CVAT backend backup pairs.

Archive construction and restoration retain their local owner. This module owns
recipient checks, exact-version readback, private receipts and scoped retention.
"""

from __future__ import annotations

from contextlib import closing
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
from typing import Any
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from storage.recovery import cvat_backend_backup as backend_archive


BUCKET = "ihv-cenic"


PREFIX = "_backups/cvat_backend/periodic/v1/"


RECIPIENT_SHA256 = "ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6"


RETAINED_BACKUPS = 30


ARCHIVE_NAME = re.compile(
    r"cvat-backend-\d{8}T\d{6}Z-(?:[0-9a-f]{8}|[0-9a-f]{64})\.tar\.gz\.age\Z"
)


class _CentralDeleteRedirect(RuntimeError):
    """Identify an uncertain exact-version delete before SDK redirect handling."""


def _central_response_retry(response, attempts, operation, request_dict, **_kwargs):
    """Bound Central read retries and defer uncertain deletes to exact-version checks."""
    if response is None or response[0].status_code != 302:
        return None
    url = request_dict["url"]
    target = urlsplit(url)
    exact_target = (
        target.scheme == "https"
        and target.hostname == "s3-central.nrp-nautilus.io"
        and target.port in {None, 443}
        and target.username is None
        and response[0].headers.get("location") == url
    )
    if (
        exact_target
        and operation.name == "DeleteObject"
        and request_dict["method"] == "DELETE"
    ):
        raise _CentralDeleteRedirect("Central exact-version delete returned a self-redirect")
    if (
        exact_target
        and operation.name
        in {"GetBucketVersioning", "HeadObject", "GetObject", "ListObjectVersions"}
        and request_dict["method"] in {"GET", "HEAD"}
    ):
        request_dict.setdefault("context", {}).setdefault("s3_redirect", {})["redirected"] = (
            True
        )
        if attempts >= 3:
            raise RuntimeError("Central read self-redirect limit exceeded")
        return 0.25 * attempts
    return None


def _delete_retained_version(client: Any, version: dict[str, str]) -> None:
    """Confirm exact-version absence before accepting or repeating a Central delete."""
    key, identity = version.get("Key"), version.get("VersionId")
    if (
        set(version) != {"Key", "VersionId"}
        or not isinstance(key, str)
        or not key.startswith(PREFIX)
        or not ARCHIVE_NAME.fullmatch(key.removeprefix(PREFIX).removesuffix(".receipt.json"))
        or not isinstance(identity, str)
        or identity in {"", "null"}
    ):
        raise ValueError("Invalid backend retention version")
    for attempt in range(3):
        redirect = None
        try:
            client.delete_object(Bucket=BUCKET, **version)
        except _CentralDeleteRedirect as error:
            redirect = error
        try:
            head = client.head_object(Bucket=BUCKET, **version)
        except Exception as error:
            response = getattr(error, "response", {})
            if response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404 and (
                response.get("Error", {}).get("Code")
                in {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}
            ):
                return
            raise
        if head.get("VersionId") != identity:
            raise ValueError("Backend retention readback returned another version")
        if redirect is None:
            raise ValueError("Backend retention deletion left the selected version present")
        if attempt == 2:
            raise redirect
        time.sleep(0.25 * (attempt + 1))


def encrypt(archive: Path, recipient: Path, destination: Path) -> None:
    """Encrypt with the existing recipient and remove partial output on failure."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Backend ciphertext already exists")
    if hashlib.sha256(recipient.read_bytes()).hexdigest() != RECIPIENT_SHA256:
        raise ValueError("Unexpected backend recovery recipient")
    try:
        result = subprocess.run(
            ["age", "-R", str(recipient), "-o", str(destination), str(archive)],
            capture_output=True,
            timeout=180,
            check=False,
        )
        if (
            result.returncode
            or result.stderr
            or not 0 < destination.stat().st_size <= backend_archive.MAX_ARCHIVE_BYTES
        ):
            raise ValueError("Backend encryption failed")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


def verify_object(client: Any, key: str, version: str, expected: bytes | Path) -> None:
    """Read one exact object version and require its complete size and SHA-256."""
    expected_size = len(expected) if isinstance(expected, bytes) else expected.stat().st_size
    expected_hash = (
        hashlib.sha256(expected).hexdigest()
        if isinstance(expected, bytes)
        else backend_archive.digest(expected)
    )
    checksum, size = hashlib.sha256(), 0
    with closing(client.get_object(Bucket=BUCKET, Key=key, VersionId=version)["Body"]) as body:
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            size += len(chunk)
            if size > expected_size:
                raise ValueError("Backend regional readback exceeds its size")
            checksum.update(chunk)
    if size != expected_size or checksum.hexdigest() != expected_hash:
        raise ValueError("Backend regional readback differs")


def retention_plan(versions: list[dict[str, Any]], current: str) -> list[dict[str, str]]:
    """Select older complete owned pairs, preserving unknown and incomplete objects."""
    groups: dict[str, list[dict[str, str]]] = {}
    latest: dict[str, set[str]] = {}
    for version in versions:
        key = version["Key"]
        if not key.startswith(PREFIX) or version.get("VersionId") in {None, "null"}:
            continue
        name = key.removeprefix(PREFIX)
        archive = name.removesuffix(".receipt.json")
        if not ARCHIVE_NAME.fullmatch(archive):
            continue
        groups.setdefault(archive, []).append({"Key": key, "VersionId": version["VersionId"]})
        if version.get("IsLatest"):
            latest.setdefault(archive, set()).add(name.removeprefix(archive))
    complete = {name for name, suffixes in latest.items() if suffixes == {"", ".receipt.json"}}
    if current not in complete:
        raise ValueError("Current verified backend pair is missing")
    keep = {current, *sorted(complete - {current}, reverse=True)[: RETAINED_BACKUPS - 1]}
    return [version for name in sorted(complete - keep) for version in groups[name]]


def publish(
    client: Any, archive: Path, rows: list[dict[str, Any]], region: str
) -> dict[str, Any]:
    """Verify an exact private version before receipt publication and scoped retention."""
    if region not in {"west", "central", "east"} or not ARCHIVE_NAME.fullmatch(archive.name):
        raise ValueError("Invalid backend destination or archive name")
    checksum = backend_archive.digest(archive)
    if archive.name.rsplit("-", 1)[-1].removesuffix(".tar.gz.age") != checksum:
        raise ValueError("Backend ciphertext name must match its complete SHA-256")
    if client.get_bucket_versioning(Bucket=BUCKET).get("Status") != "Enabled":
        raise ValueError("Backend destination versioning is not enabled")
    key = PREFIX + archive.name
    with archive.open("rb") as body:
        stored = client.put_object(
            Bucket=BUCKET, Key=key, Body=body, ACL="private", IfNoneMatch="*"
        )
    version = stored.get("VersionId")
    if not version or version == "null":
        raise ValueError("Backend archive has no version identity")
    verify_object(client, key, version, archive)
    try:
        with urllib.request.urlopen(
            urllib.request.Request(
                f"https://s3-{region}.nrp-nautilus.io/{BUCKET}/{key}", method="HEAD"
            ),
            timeout=10,
        ):
            raise ValueError("Backend archive permits anonymous access")
    except urllib.error.HTTPError as error:
        try:
            if error.code != 403:
                raise ValueError("Backend archive privacy is unverified") from error
        finally:
            error.close()
    receipt = {
        "schema": 1,
        "sourceClaim": "cvat-backend-data-west-v1",
        "region": region,
        "key": key,
        "versionId": version,
        "bytes": archive.stat().st_size,
        "sha256": backend_archive.digest(archive),
        "recipientSha256": RECIPIENT_SHA256,
        "inventorySha256": hashlib.sha256(
            json.dumps(rows, sort_keys=True).encode()
        ).hexdigest(),
        "files": sum(row["kind"] == "file" for row in rows),
        "sourceBytes": sum(row.get("size", 0) for row in rows),
        "completedAt": datetime.now(UTC).isoformat(),
        "applicationRestoreVerified": False,
    }
    encoded = json.dumps(receipt, sort_keys=True).encode()
    result = client.put_object(
        Bucket=BUCKET, Key=key + ".receipt.json", Body=encoded, ACL="private", IfNoneMatch="*"
    )
    receipt_version = result.get("VersionId")
    if not receipt_version or receipt_version == "null":
        raise ValueError("Backend receipt has no version identity")
    verify_object(client, key + ".receipt.json", receipt_version, encoded)
    versions = [
        version
        for page in client.get_paginator("list_object_versions").paginate(
            Bucket=BUCKET, Prefix=PREFIX
        )
        for version in page.get("Versions", [])
    ]
    for item in retention_plan(versions, archive.name):
        if region == "central":
            _delete_retained_version(client, item)
        else:
            client.delete_object(Bucket=BUCKET, **item)
    return receipt


__all__ = ["encrypt", "publish", "retention_plan", "verify_object"]
