"""Repair missing Central compute logs after a regional copy rejects a PUT."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, ConnectionClosedError, ReadTimeoutError

BUCKET = "ihv-cenic"
PREFIX = "IHV_UPLOAD/_dagster_artifacts/map-ingestion/compute-logs/"
WEST = "https://s3-west.nrp-nautilus.io"
CENTRAL = "https://s3-central.nrp-nautilus.io"
MAX_BYTES = 16 * 1024 * 1024
KEY = re.compile(
    r"ERROR : (storage/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}/"
    r"compute_logs/[a-z]+\.(?:err|out)(?:\.partial)?): Failed to copy:"
)
HEADERS = ("Metadata", "ContentType", "ContentEncoding", "ContentDisposition", "CacheControl")
STATE = ("ContentLength", "ETag", "VersionId", "LastModified", *HEADERS)
READS = {"GetBucketVersioning", "HeadObject", "GetObject", "GetObjectAcl"}


def failed_keys(lines: list[str], inventory: set[str]) -> list[str]:
    """Find supported failed PUTs within the current West inventory."""
    failed = {
        match[1]
        for line in lines
        if "S3: PutObject" in line
        and "SignatureDoesNotMatch" in line
        and (match := KEY.search(line))
    }
    if not failed or len(failed) > 200:
        raise ValueError("No supported failed PUTs or too many failed PUTs.")
    if failed - inventory:
        raise ValueError("A failed PUT is outside the source inventory.")
    return [PREFIX + item for item in sorted(failed)]


def retry_central(response, attempts, operation, request_dict, **_kwargs):
    """Retry known Central 302 responses on the same request URL."""
    if response is None or response[0].status_code != 302:
        return None
    url = request_dict["url"]
    location = response[0].headers.get("location")
    method = request_dict["method"]
    conditional = (
        operation.name == "PutObject"
        and method == "PUT"
        and request_dict["headers"].get("If-None-Match") == "*"
    )
    allowed = (
        url.startswith(CENTRAL + "/")
        and (location == url or (conditional and not location))
        and (conditional or (operation.name in READS and method in {"GET", "HEAD"}))
    )
    if not allowed or attempts >= 3:
        raise ClientError(response[1], operation.name)
    request_dict.setdefault("context", {}).setdefault("s3_redirect", {})["redirected"] = True
    return 0.25 * attempts


def _guard(client: Any, endpoint: str, keys: list[str]) -> None:
    allowed_paths = {f"/{BUCKET}/{key}" for key in keys}

    def check(request, **_kwargs):
        target = urlsplit(request.url)
        method = request.method
        if f"{target.scheme}://{target.netloc}" != endpoint:
            raise ValueError("Unexpected S3 endpoint.")
        if method == "GET" and target.path == f"/{BUCKET}" and target.query == "versioning":
            return
        if target.path not in allowed_paths:
            raise ValueError("Unexpected S3 key.")
        if method not in {"HEAD", "GET"} and not (
            endpoint == CENTRAL
            and method == "PUT"
            and not target.query
            and request.headers.get("If-None-Match") in {"*", b"*"}
        ):
            raise ValueError("Unexpected S3 write.")

    client.meta.events.register_first("before-send.s3", check)


def _state(client: Any, key: str) -> dict[str, Any] | None:
    try:
        head = client.head_object(Bucket=BUCKET, Key=key)
    except ClientError as error:
        if error.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise
    return {field: head[field] for field in STATE if field in head}


def _read(client: Any, key: str, head: dict[str, Any]) -> bytes:
    version = head.get("VersionId")
    pinned = {"VersionId": version} if version not in {None, "", "null"} else {}
    response = client.get_object(Bucket=BUCKET, Key=key, IfMatch=head["ETag"], **pinned)
    with closing(response["Body"]) as body:
        if response.get("ETag") != head["ETag"] or any(
            response.get(field) != value for field, value in pinned.items()
        ):
            raise ValueError("S3 returned a different object version.")
        data = body.read(head["ContentLength"] + 1)
    if len(data) != head["ContentLength"]:
        raise ValueError("S3 object length changed.")
    return data


def _create(central: Any, key: str, source: dict[str, Any], data: bytes) -> str | None:
    fields = {field: source[field] for field in HEADERS if field in source}
    try:
        result = central.put_object(
            Bucket=BUCKET,
            Key=key,
            Body=data,
            ContentLength=len(data),
            ACL="private",
            IfNoneMatch="*",
            **fields,
        )
    except ClientError as error:
        status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if status in {302, 412}:
            return None
        raise
    except (ConnectionClosedError, ReadTimeoutError):
        return None
    version = result.get("VersionId")
    if version in {None, "", "null"}:
        raise ValueError("Central PUT did not return a version.")
    return version


def repair_key(west: Any, central: Any, key: str) -> str:
    """Create an absent key with a conditional PUT, then check its exact bytes."""
    source = _state(west, key)
    if source is None or not 0 <= source["ContentLength"] <= MAX_BYTES:
        raise ValueError("West object is missing or too large for repair.")
    data = _read(west, key, source)
    if _state(west, key) != source:
        raise ValueError("West object changed during repair.")

    target = _state(central, key)
    write_attempted = target is None
    written = None
    if write_attempted:
        written = _create(central, key, source, data)
        target = _state(central, key)
    if (
        target is None
        or (written is not None and target.get("VersionId") != written)
        or target["ContentLength"] != len(data)
        or _read(central, key, target) != data
    ):
        raise ValueError("Central object differs from the expected copy.")
    if write_attempted:
        version = target.get("VersionId")
        if version in {None, "", "null"}:
            raise ValueError("Central object has no version.")
        acl = central.get_object_acl(Bucket=BUCKET, Key=key, VersionId=version)
        owner = {"Type": "CanonicalUser", "ID": acl["Owner"]["ID"]}
        grants = acl.get("Grants", [])
        if not grants or any(
            grant["Permission"] != "FULL_CONTROL"
            or any(grant["Grantee"].get(field) != value for field, value in owner.items())
            for grant in grants
        ):
            raise ValueError("Central object version is not private.")
    if _state(west, key) != source or _state(central, key) != target:
        raise ValueError("S3 object changed during repair.")
    if written:
        return "restored"
    return "verified-after-uncertain-create" if write_attempted else "matched"


def main() -> None:
    """Run the Central fallback for the failed copy's frozen inventory."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("copy_log", type=Path)
    args = parser.parse_args()
    keys = failed_keys(
        args.copy_log.read_text().splitlines(), set(args.inventory.read_text().splitlines())
    )
    config = Config(
        connect_timeout=5,
        read_timeout=12,
        retries={"total_max_attempts": 1},
        s3={"addressing_style": "path"},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    )
    session = boto3.Session(
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    )
    with (
        closing(session.client("s3", endpoint_url=WEST, config=config)) as west,
        closing(session.client("s3", endpoint_url=CENTRAL, config=config)) as central,
    ):
        _guard(west, WEST, keys)
        _guard(central, CENTRAL, keys)
        central.meta.events.register_first("needs-retry.s3", retry_central)
        if central.get_bucket_versioning(Bucket=BUCKET).get("Status") != "Enabled":
            raise ValueError("Central bucket versioning is not enabled.")
        for key in keys:
            print(
                json.dumps({"key": key, "status": repair_key(west, central, key)}), flush=True
            )


if __name__ == "__main__":
    main()
