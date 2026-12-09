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
from typing import Any
from urllib.parse import urlsplit

from storage.recovery import cvat_backend_backup as backend_archive
from storage.recovery.anonymous_denial import require_anonymous_denial
from storage.recovery.archive_pair_retention import RECEIPT_SUFFIX, ArchivePairSeries


BUCKET = "ihv-cenic"


PREFIX = "_backups/cvat_backend/periodic/v1/"


RECIPIENT_SHA256 = "ec201459cd413cd0498c4405b747a3757d36e06912749680a3a87e8b1a0e1dc6"


RETAINED_BACKUPS = 30


ARCHIVE_NAME = re.compile(
    r"cvat-backend-\d{8}T\d{6}Z-(?:[0-9a-f]{8}|[0-9a-f]{64})\.tar\.gz\.age\Z"
)


class _CentralDeleteRedirect(RuntimeError):
    """Identify an uncertain exact-version delete before SDK redirect handling."""


SERIES = ArchivePairSeries(
    bucket=BUCKET,
    prefix=PREFIX,
    archive_name=ARCHIVE_NAME,
    label="backend",
    delete_redirect_error=_CentralDeleteRedirect,
)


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
    require_anonymous_denial(f"https://s3-{region}.nrp-nautilus.io/{BUCKET}/{key}")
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
        Bucket=BUCKET, Key=key + RECEIPT_SUFFIX, Body=encoded, ACL="private", IfNoneMatch="*"
    )
    receipt_version = result.get("VersionId")
    if not receipt_version or receipt_version == "null":
        raise ValueError("Backend receipt has no version identity")
    verify_object(client, key + RECEIPT_SUFFIX, receipt_version, encoded)
    SERIES.prune(client, archive.name, keep=RETAINED_BACKUPS, region=region)
    return receipt


__all__ = ["SERIES", "encrypt", "publish", "verify_object"]
