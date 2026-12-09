"""Preserve audited CVAT cloud versions as private regional recovery objects."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode, urlsplit

from storage.recovery.s3_version_copy import error_code, head_object


BUCKET = "ihv-cenic"
PREFIX = "_backups/cvat_cloud/v1/"
MAX_OBJECT_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024 * 1024


def _central_read_retry(response, attempts, operation, request_dict, **_kwargs):
    """Retry an exact Central read self-redirect at most twice without following it."""
    if response is None or response[0].status_code != 302:
        return None
    url = request_dict["url"]
    target = urlsplit(url)
    if (
        operation.name
        in {
            "GetBucketVersioning",
            "HeadObject",
            "GetObject",
            "GetObjectAcl",
            "ListObjectVersions",
        }
        and request_dict["method"] in {"GET", "HEAD"}
        and target.scheme == "https"
        and target.hostname == "s3-central.nrp-nautilus.io"
        and target.port in {None, 443}
        and target.username is None
        and response[0].headers.get("location") == url
    ):
        # All SDK retry handlers run. Prevent the region redirector from changing
        # this known same-URL retry or issuing an extra HeadBucket request.
        request_dict.setdefault("context", {}).setdefault("s3_redirect", {})["redirected"] = (
            True
        )
        return False if attempts >= 3 else 0.25 * attempts
    return None


def validate_inventory(rows: list[dict[str, Any]]) -> None:
    """Reject unbounded, duplicate, or unversioned recovery inputs before requests."""
    if not rows or len(rows) > 10000:
        raise ValueError("Invalid cloud inventory count")
    keys = set()
    for row in rows:
        key = row["key"]
        if (
            not isinstance(key, str)
            or not key.startswith("_cvat/")
            or any(part in {"", ".", ".."} for part in key.split("/"))
            or key in keys
            or not isinstance(row["bytes"], int)
            or not 0 < row["bytes"] <= MAX_OBJECT_BYTES
            or not isinstance(row["versionId"], str)
            or row["versionId"] in {"", "null"}
            or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
        ):
            raise ValueError("Invalid cloud object identity")
        keys.add(key)
    if sum(row["bytes"] for row in rows) > MAX_TOTAL_BYTES:
        raise ValueError("Cloud inventory exceeds its byte limit")


def read_verified(
    client: Any, key: str, version: str, size: int, checksum: str, output: Any = None
) -> None:
    """Read the complete exact version and optionally stage its verified bytes."""
    response = client.get_object(Bucket=BUCKET, Key=key, VersionId=version)
    count, digest = 0, hashlib.sha256()
    with closing(response["Body"]) as body:
        if response.get("VersionId") != version:
            raise ValueError("Cloud read returned another version")
        for chunk in iter(lambda: body.read(1024 * 1024), b""):
            count += len(chunk)
            if count > size:
                raise ValueError("Cloud read exceeds its byte count")
            digest.update(chunk)
            if output is not None:
                output.write(chunk)
    if count != size or digest.hexdigest() != checksum:
        raise ValueError("Cloud bytes differ from the inventory")


def private_version(client: Any, key: str, version: str) -> None:
    """Require only owner FULL_CONTROL grants on the exact recovery version."""
    acl = client.get_object_acl(Bucket=BUCKET, Key=key, VersionId=version)
    owner = acl["Owner"]["ID"]
    if not acl.get("Grants") or any(
        grant.get("Grantee", {}).get("Type") != "CanonicalUser"
        or grant["Grantee"].get("ID") != owner
        or grant.get("Permission") != "FULL_CONTROL"
        for grant in acl["Grants"]
    ):
        raise ValueError("Cloud recovery version is not private")
    url = client.meta.endpoint_url.rstrip("/") + "/" + BUCKET + "/" + quote(key, safe="/")
    for target in (url, url + "?" + urlencode({"versionId": version})):
        _require_anonymous_denial(target)


def _require_anonymous_denial(target: str) -> None:
    """Require HTTP 403 after at most two retries for temporary DNS errors."""
    request = urllib.request.Request(target, method="HEAD")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=10):
                raise ValueError("Cloud recovery object permits anonymous access")
        except urllib.error.HTTPError as error:
            try:
                if error.code != 403:
                    raise ValueError(
                        "Cloud recovery anonymous denial is unverified"
                    ) from error
            finally:
                error.close()
            return
        except urllib.error.URLError as error:
            reason = error.reason
            if (
                attempt == 2
                or not isinstance(reason, socket.gaierror)
                or reason.errno != socket.EAI_AGAIN
            ):
                raise
            time.sleep(0.25 * (attempt + 1))


def _publish_private(client: Any, key: str, body: Any, size: int, checksum: str) -> str:
    """Reuse verified content or reconcile at most three uncertain Central PUT calls."""
    if key not in {
        PREFIX + "objects/" + checksum,
        PREFIX + "receipts/" + checksum + ".json",
    } or not re.fullmatch(r"[0-9a-f]{64}", checksum):
        raise ValueError("Cloud publication requires a content-addressed key")
    last_error: Exception | None = None
    for attempt in range(4):
        present = head_object(client, BUCKET, key)
        if present is not None:
            version = present.get("VersionId")
        else:
            if attempt == 3:
                if last_error is None:
                    raise RuntimeError("Cloud publication exceeds its attempt bound")
                raise last_error
            if hasattr(body, "seek"):
                body.seek(0)
            try:
                version = client.put_object(
                    Bucket=BUCKET,
                    Key=key,
                    Body=body,
                    ContentLength=size,
                    ACL="private",
                    IfNoneMatch="*",
                ).get("VersionId")
            except Exception as error:
                if (
                    client.meta.endpoint_url != "https://s3-central.nrp-nautilus.io"
                    or getattr(error, "operation_name", None) != "PutObject"
                    or error_code(error) != "302"
                    or getattr(error, "response", {})
                    .get("ResponseMetadata", {})
                    .get("HTTPStatusCode")
                    != 302
                ):
                    raise
                last_error = error
                if attempt < 2:
                    time.sleep(0.25 * (attempt + 1))
                continue
        if not isinstance(version, str) or version in {"", "null"}:
            raise ValueError("Cloud publication has no version identity")
        read_verified(client, key, version, size, checksum)
        private_version(client, key, version)
        return version
    raise RuntimeError("Cloud publication exceeds its attempt bound")


def copy_inventory(
    source: Any, destination: Any, rows: list[dict[str, Any]], region: str
) -> dict[str, Any]:
    """Copy exact source versions and verify all bytes before publishing a receipt.

    Existing content-addressed objects require full verification. No objects or versions
    are deleted. A failed run can leave verified objects but cannot publish a receipt.
    """
    validate_inventory(rows)
    if region not in {"central", "east"}:
        raise ValueError("Invalid cloud destination region")
    if source.meta.endpoint_url == destination.meta.endpoint_url:
        raise ValueError("Cloud recovery requires an independent endpoint")
    if destination.get_bucket_versioning(Bucket=BUCKET).get("Status") != "Enabled":
        raise ValueError("Cloud destination versioning is not enabled")

    def copy(row: dict[str, Any]) -> dict[str, Any]:
        """Keep one object's staging private and bounded until complete readback."""
        key = PREFIX + "objects/" + row["sha256"]
        with tempfile.TemporaryFile() as staged:
            read_verified(
                source, row["key"], row["versionId"], row["bytes"], row["sha256"], staged
            )
            version = _publish_private(destination, key, staged, row["bytes"], row["sha256"])
        return {**row, "destinationKey": key, "destinationVersionId": version}

    with ThreadPoolExecutor(max_workers=4) as pool:
        copied = list(pool.map(copy, rows))
    receipt = {
        "schema": 1,
        "region": region,
        "sourceEndpoint": source.meta.endpoint_url,
        "destinationEndpoint": destination.meta.endpoint_url,
        "bucket": BUCKET,
        "objects": copied,
        "bytes": sum(row["bytes"] for row in rows),
        "retention": "preserve all exact versions; no pruning",
        "applicationRestoreQualified": False,
    }
    payload = json.dumps(receipt, sort_keys=True).encode()
    checksum = hashlib.sha256(payload).hexdigest()
    key = PREFIX + "receipts/" + checksum + ".json"
    version = _publish_private(destination, key, payload, len(payload), checksum)
    return {
        **receipt,
        "receiptKey": key,
        "receiptVersionId": version,
        "receiptSha256": checksum,
    }


def publish_bundle(
    destination: Any, archive: Path, capture: dict[str, Any], receipt: dict[str, Any]
) -> dict[str, Any]:
    """Verify the cloud receipt before publishing its matching encrypted recovery bundle."""
    region = receipt.get("region")
    if (
        region not in {"east", "central"}
        or destination.meta.endpoint_url != f"https://s3-{region}.nrp-nautilus.io"
        or receipt.get("destinationEndpoint") != destination.meta.endpoint_url
        or receipt.get("sourceEndpoint") != "https://s3-west.nrp-nautilus.io"
        or receipt.get("bucket") != BUCKET
        or receipt.get("applicationRestoreQualified") is not False
        or capture.get("sourceUnchanged") is not True
        or capture.get("applicationRestoreQualified") is not False
    ):
        raise ValueError("Unexpected coordinated recovery destination or qualification")
    rows = receipt["objects"]
    validate_inventory(rows)
    if capture["cloudObjects"] != len(rows) or capture["cloudBytes"] != sum(
        row["bytes"] for row in rows
    ):
        raise ValueError("Cloud receipt differs from the coordinated capture")
    source_rows = [
        {k: row[k] for k in ["key", "versionId", "bytes", "sha256"]} for row in rows
    ]
    inventory_hash = hashlib.sha256(
        json.dumps(source_rows, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    if capture.get("cloudInventorySha256") != inventory_hash:
        raise ValueError("Cloud versions differ from the coordinated capture")
    payload = json.dumps(
        {
            k: v
            for k, v in receipt.items()
            if k not in {"receiptKey", "receiptVersionId", "receiptSha256"}
        },
        sort_keys=True,
    ).encode()
    checksum = hashlib.sha256(payload).hexdigest()
    if receipt["receiptKey"] != PREFIX + "receipts/" + checksum + ".json":
        raise ValueError("Unexpected cloud receipt content identity")
    if receipt["receiptSha256"] != checksum:
        raise ValueError("Cloud receipt hash differs")
    read_verified(
        destination, receipt["receiptKey"], receipt["receiptVersionId"], len(payload), checksum
    )
    private_version(destination, receipt["receiptKey"], receipt["receiptVersionId"])
    size = archive.stat().st_size
    if not 0 < size <= 260 * 1024 * 1024:
        raise ValueError("Recovery bundle exceeds its byte limit")
    with archive.open("rb") as body:
        if body.read(22) != b"age-encryption.org/v1\n":
            raise ValueError("Recovery bundle is not age ciphertext")
        body.seek(0)
        checksum = hashlib.file_digest(body, "sha256").hexdigest()
        body.seek(0)
        key = PREFIX + "objects/" + checksum
        version = _publish_private(destination, key, body, size, checksum)
    result = {
        **capture,
        "kind": "coordinated-cvat-recovery",
        "region": region,
        "cloudReceiptKey": receipt["receiptKey"],
        "cloudReceiptVersionId": receipt["receiptVersionId"],
        "cloudReceiptSha256": receipt["receiptSha256"],
        "bundleKey": key,
        "bundleVersionId": version,
        "bundleBytes": size,
        "bundleSha256": checksum,
        "retention": "preserve all exact versions; no pruning",
    }
    payload = json.dumps(result, sort_keys=True).encode()
    checksum = hashlib.sha256(payload).hexdigest()
    key = PREFIX + "receipts/" + checksum + ".json"
    version = _publish_private(destination, key, payload, len(payload), checksum)
    return {
        **result,
        "receiptKey": key,
        "receiptVersionId": version,
        "receiptSha256": checksum,
    }


def main() -> None:
    """Run the bounded copy using the workstation's existing S3 credentials."""
    import boto3
    from botocore.config import Config

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("region", choices=["central", "east"])
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.receipt.exists():
        raise FileExistsError("Cloud receipt output already exists")
    config = Config(
        connect_timeout=5,
        read_timeout=30,
        retries={"max_attempts": 2},
        s3={"addressing_style": "path"},
        max_pool_connections=8,
    )
    with (
        closing(
            boto3.client("s3", endpoint_url="https://s3-west.nrp-nautilus.io", config=config)
        ) as source,
        closing(
            boto3.client(
                "s3", endpoint_url=f"https://s3-{args.region}.nrp-nautilus.io", config=config
            )
        ) as destination,
    ):
        if args.region == "central":
            destination.meta.events.register_first(
                "needs-retry.s3", _central_read_retry, unique_id="cvat-central-read-302"
            )
        receipt = copy_inventory(
            source, destination, json.loads(args.inventory.read_text()), args.region
        )
    with args.receipt.open("x") as output:
        json.dump(receipt, output, indent=2)
        output.write("\n")
    print(
        json.dumps(
            {
                "region": args.region,
                "objects": len(receipt["objects"]),
                "bytes": receipt["bytes"],
            }
        )
    )


def safe_error_details(error: BaseException) -> dict[str, Any]:
    """Return the error class, S3 codes, and network cause, with no message text.

    SDK and network messages can contain credentials, hosts, or object keys. Only type
    names, error numbers, and S3 error codes leave the process.
    """
    details: dict[str, Any] = {"errorType": type(error).__name__}
    if hasattr(error, "response"):
        details["operation"] = str(getattr(error, "operation_name", "unknown"))
        details["code"] = str(error.response.get("Error", {}).get("Code", "unknown"))
    cause = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(cause, BaseException) and cause is not error:
        details["reason"] = type(cause).__name__
    if isinstance(cause, OSError) and cause.errno is not None:
        details["errno"] = cause.errno
    return details


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(json.dumps(safe_error_details(error))) from None
