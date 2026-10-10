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
import tempfile
from typing import Any
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode

from storage.recovery.s3_version_copy import head_object


BUCKET = "ihv-cenic"
PREFIX = "_backups/cvat_cloud/v1/"
MAX_OBJECT_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024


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
        try:
            with urllib.request.urlopen(
                urllib.request.Request(target, method="HEAD"), timeout=10
            ):
                raise ValueError("Cloud recovery object permits anonymous access")
        except urllib.error.HTTPError as error:
            try:
                if error.code != 403:
                    raise ValueError(
                        "Cloud recovery anonymous denial is unverified"
                    ) from error
            finally:
                error.close()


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
            present = head_object(destination, BUCKET, key)
            if present is None:
                staged.seek(0)
                stored = destination.put_object(
                    Bucket=BUCKET,
                    Key=key,
                    Body=staged,
                    ContentLength=row["bytes"],
                    ACL="private",
                    IfNoneMatch="*",
                )
                version = stored.get("VersionId")
            else:
                version = present.get("VersionId")
            if not version or version == "null":
                raise ValueError("Cloud destination has no version identity")
            read_verified(destination, key, version, row["bytes"], row["sha256"])
            private_version(destination, key, version)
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
    stored = destination.put_object(
        Bucket=BUCKET, Key=key, Body=payload, ACL="private", IfNoneMatch="*"
    )
    version = stored.get("VersionId")
    if not version or version == "null":
        raise ValueError("Cloud receipt has no version identity")
    read_verified(destination, key, version, len(payload), checksum)
    private_version(destination, key, version)
    return {
        **receipt,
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


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # SDK exception messages can contain credentials. Retain only safe fields.
        details = {"errorType": type(error).__name__}
        if hasattr(error, "response"):
            details["operation"] = str(getattr(error, "operation_name", "unknown"))
            details["code"] = str(error.response.get("Error", {}).get("Code", "unknown"))
        raise SystemExit(json.dumps(details)) from None
