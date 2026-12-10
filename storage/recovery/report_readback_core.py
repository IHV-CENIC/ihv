"""Guard selected East versions and stream complete bodies before proving reads."""

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
import hashlib
import json
import os
import re
import threading
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from botocore.exceptions import (
    ConnectionClosedError,
    ConnectTimeoutError,
    EndpointConnectionError,
    IncompleteReadError,
    ReadTimeoutError,
    ResponseStreamingError,
)

from storage.recovery.s3_exact_version import is_stored_version


BUCKET = "ihv-cenic"
HOST = "s3-east.nrp-nautilus.io"
REPORT_PREFIX = "IHV_UPLOAD/_dagster_artifacts/map-ingestion/reports/"
PARENT_KEY = (
    "_backups/dagster-report-copy/v1/668b288a-10f9-4ead-bfb8-a42bbb59329c/"
    "east/source-files.txt"
)
PARENT_SHA256 = "2f0470850f6b36a1ff16f6319b1a9b6e65488cd45eeda9daeb3eb4e96996b166"
PARENT_COUNT = 70221
BLOCK_SIZE = 1024 * 1024
CHECKPOINT_EVERY = 1000
RANGE_BYTES = 8 * 1024 * 1024
BODY_READ_ATTEMPTS = 3
READ_WORKERS = 16


class ReadbackGuard(RuntimeError):
    """The recovery proof failed one of its required guards."""


class RegionalTransport:
    """Reject West and other hosts before HTTP, with bounded summary counters."""

    def __init__(self):
        """Initialize synchronized allowed and blocked HTTP counters."""
        self.allowed = 0
        self.blocked = 0
        self.lock = threading.Lock()

    def gate(self, request, **_kwargs):
        """Count and reject a disallowed endpoint before HTTP transmission."""
        target = urlsplit(request.url)
        allowed = (
            target.scheme == "https"
            and target.hostname == HOST
            and target.port in {None, 443}
            and target.username is None
        )
        with self.lock:
            if allowed:
                self.allowed += 1
            else:
                self.blocked += 1
        if not allowed:
            raise ReadbackGuard("Recovery transport rejects this host before HTTP")


def demand(condition, reason):
    """Require a recovery invariant before proceeding.

    Args:
        condition: Required truth value.
        reason: Failure diagnostic for this invariant.

    Raises:
        ReadbackGuard: If the condition is false.
    """
    if not condition:
        raise ReadbackGuard(reason)


def selection(body, expected_hash=PARENT_SHA256, expected_count=PARENT_COUNT):
    """Bind raw retained names to their full expected selection before data reads."""
    demand(hashlib.sha256(body).hexdigest() == expected_hash, "Retained list hash differs")
    demand(body.endswith(b"\n"), "Retained list is incomplete")
    names = body[:-1].decode("utf-8").split("\n")
    demand(len(names) == expected_count, "Retained list count differs")
    demand(len(set(names)) == expected_count, "Retained names are not unique")
    demand(all(name and "\0" not in name for name in names), "Retained name is invalid")
    return names


def inventory(client, names, check_deadline):
    """Capture every selected current version and retain natural older-version metadata."""
    selected = set(names)
    current, older = {}, {}
    markers = set()
    request = {"Bucket": BUCKET, "Prefix": REPORT_PREFIX, "MaxKeys": 1000}
    for _page in range(1024):
        check_deadline()
        page = client.list_object_versions(**request)
        for item in page.get("DeleteMarkers", []):
            name = item["Key"].removeprefix(REPORT_PREFIX)
            if name in selected and item["IsLatest"]:
                raise ReadbackGuard("A selected report has a current deletion marker")
        for item in page.get("Versions", []):
            demand(item["Key"].startswith(REPORT_PREFIX), "Version is outside report prefix")
            name = item["Key"][len(REPORT_PREFIX) :]
            if name not in selected:
                continue
            demand(is_stored_version(item["VersionId"]), "Version ID is missing")
            row = {
                "name": name,
                "versionId": item["VersionId"],
                "bytes": item["Size"],
                "etag": item["ETag"],
                "modified": item["LastModified"].isoformat(),
            }
            if item["IsLatest"]:
                demand(name not in current, "Duplicate current report version")
                current[name] = row
            else:
                older.setdefault(name, []).append(row)
        if not page.get("IsTruncated"):
            break
        marker = (page.get("NextKeyMarker"), page.get("NextVersionIdMarker"))
        demand(marker[0] and marker not in markers, "Version pagination does not advance")
        markers.add(marker)
        request.update(KeyMarker=marker[0])
        if marker[1]:
            request["VersionIdMarker"] = marker[1]
        else:
            request.pop("VersionIdMarker", None)
    else:
        raise ReadbackGuard("Version inventory exceeds its page bound")
    demand(set(current) == selected, "Current versions do not cover every selected name")
    return current, older


def _read_body(client, row, check_deadline, throttle, *, byte_range=None):
    """Buffer one bounded exact body before hashing, with fixed transport retries."""
    request = {
        "Bucket": BUCKET,
        "Key": REPORT_PREFIX + row["name"],
        "VersionId": row["versionId"],
    }
    length = row["bytes"]
    if byte_range is not None:
        start, end = byte_range
        length = end - start + 1
        request.update(IfMatch=row["etag"], Range=f"bytes={start}-{end}")
    demand(0 <= length <= RANGE_BYTES, "Body request exceeds its bound")
    for attempt in range(BODY_READ_ATTEMPTS):
        check_deadline()
        try:
            response = client.get_object(**request)
            with closing(response["Body"]) as body:
                if byte_range is not None:
                    demand(
                        response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 206,
                        "Range response status differs",
                    )
                    demand(
                        response.get("ContentRange") == f"bytes {start}-{end}/{row['bytes']}",
                        "Returned range differs",
                    )
                demand(
                    response.get("VersionId") == row["versionId"], "Returned version differs"
                )
                demand(response["ETag"] == row["etag"], "Returned ETag differs")
                demand(response["ContentLength"] == length, "Returned body size differs")
                data = bytearray()
                for chunk in iter(lambda: body.read(BLOCK_SIZE), b""):
                    check_deadline()
                    demand(len(data) + len(chunk) <= length, "Body exceeds its bound")
                    data.extend(chunk)
                    throttle(len(chunk))
                demand(len(data) == length, "Body is truncated")
                check_deadline()
                return data
        except (
            ConnectionClosedError,
            ConnectTimeoutError,
            EndpointConnectionError,
            IncompleteReadError,
            ReadTimeoutError,
            ResponseStreamingError,
        ):
            check_deadline()
            if attempt == BODY_READ_ATTEMPTS - 1:
                raise


def _version_chunks(client, row, check_deadline, throttle):
    """Yield pinned body ranges until the complete captured byte count is read."""
    if row["bytes"] > RANGE_BYTES:
        for start in range(0, row["bytes"], RANGE_BYTES):
            yield _read_body(
                client,
                row,
                check_deadline,
                throttle,
                byte_range=(start, min(start + RANGE_BYTES, row["bytes"]) - 1),
            )
    else:
        yield _read_body(client, row, check_deadline, throttle)


def read_version(client, row, check_deadline, throttle=lambda _size: None):
    """Hash a complete exact version, using bounded ranges for large objects."""
    sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
    for chunk in _version_chunks(client, row, check_deadline, throttle):
        size += len(chunk)
        demand(size <= row["bytes"], "Body exceeds its captured size")
        sha.update(chunk)
        md5.update(chunk)
    demand(size == row["bytes"], "Body is truncated")
    if re.fullmatch(r'"[a-f0-9]{32}"', row["etag"]):
        demand(md5.hexdigest() == row["etag"].strip('"'), "Single-part MD5 differs")
    return {**row, "sha256": sha.hexdigest(), "md5": md5.hexdigest()}


def read_current_set(
    client,
    names,
    current,
    path,
    check_deadline,
    throttle,
    abort,
    *,
    resumed=(),
    checkpoint=lambda _path: None,
):
    """Read sixteen exact report versions at a time and record complete coverage."""
    prior = validated_completed_reads(resumed, current)
    completed, total, inflight = set(prior), sum(row["bytes"] for row in prior.values()), {}
    iterator = iter(name for name in names if name not in completed)
    with (
        path.open("w", encoding="utf-8") as output,
        ThreadPoolExecutor(max_workers=READ_WORKERS) as pool,
    ):
        for row in prior.values():
            output.write(json.dumps(row, sort_keys=True) + "\n")

        def fill():
            """Schedule bounded reads until the worker limit or selection is exhausted."""
            for name in iterator:
                inflight[
                    pool.submit(read_version, client, current[name], check_deadline, throttle)
                ] = name
                if len(inflight) == READ_WORKERS:
                    break

        fill()
        try:
            while inflight:
                check_deadline()
                done, _ = wait(inflight, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    name = inflight.pop(future)
                    result = future.result()
                    demand(name not in completed, "Duplicate completed report read")
                    completed.add(name)
                    total += result["bytes"]
                    output.write(json.dumps(result, sort_keys=True) + "\n")
                    if len(completed) % CHECKPOINT_EVERY == 0:
                        output.flush()
                        checkpoint(path)
                        print(
                            json.dumps({"reportsRead": len(completed), "bytes": total}),
                            flush=True,
                        )
                if done:
                    fill()
        except BaseException:
            abort()
            for future in inflight:
                future.cancel()
            raise
    demand(completed == set(names), "Completed reads do not cover every selected name")
    return total


def make_client(region, transport, *, publication_keys=None):
    """Use existing credentials and reject writes outside the exact auxiliary receipt set."""
    client = boto3.client(
        "s3",
        endpoint_url=f"https://s3-{region}.nrp-nautilus.io",
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(
            connect_timeout=5,
            read_timeout=30,
            retries={"total_max_attempts": 1},
            s3={"addressing_style": "path"},
            max_pool_connections=READ_WORKERS,
        ),
    )

    def operations(model, params, **_kwargs):
        """Require read operations or publication to the exact auxiliary keys."""
        allowed = model.name in {"GetObject", "ListObjectVersions", "GetBucketVersioning"}
        if publication_keys is not None:
            allowed = model.name == "PutObject" and urlsplit(params["url"]).path in {
                "/" + BUCKET + "/" + key for key in publication_keys
            }
        demand(allowed, "Recovery client rejects this operation")

    def before_send(request, **kwargs):
        """Gate the endpoint, HTTP method and publication path before sending."""
        transport.gate(request, **kwargs)
        if publication_keys is not None:
            allowed = request.method == "PUT" and urlsplit(request.url).path in {
                "/" + BUCKET + "/" + key for key in publication_keys
            }
        else:
            allowed = request.method == "GET"
        demand(allowed, "Recovery transport rejects this operation or path")

    client.meta.events.register("before-call.s3", operations)
    client.meta.events.register("before-send.s3", before_send)
    return client


def validated_completed_reads(rows, current):
    """Validate completed identities and digests against a frozen version inventory.

    Args:
        rows: Completed rows containing exact inventory fields plus SHA-256 and MD5.
        current: Expected version records keyed by retained name.

    Returns:
        Unique completed rows indexed by retained name.

    Raises:
        ReadbackGuard: If identity, fields, version or digest evidence differs.
    """
    completed = {}
    for row in rows:
        demand(isinstance(row, dict), "Completed row is invalid")
        name = row.get("name")
        demand(name in current and name not in completed, "Completed identity is invalid")
        expected = current[name]
        demand(set(row) == set(expected) | {"sha256", "md5"}, "Completed fields differ")
        demand(all(row[k] == v for k, v in expected.items()), "Completed version differs")
        demand(
            isinstance(row["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", row["sha256"]),
            "Completed SHA-256 is invalid",
        )
        demand(
            isinstance(row["md5"], str) and re.fullmatch(r"[a-f0-9]{32}", row["md5"]),
            "Completed MD5 is invalid",
        )
        if re.fullmatch(r'"[a-f0-9]{32}"', expected["etag"]):
            demand(row["md5"] == expected["etag"].strip('"'), "Completed MD5 differs")
        completed[name] = row
    return completed


def older_version_sample(older):
    """Choose ten small natural versions from the frozen version inventory."""
    eligible = sorted(
        name
        for name, rows in older.items()
        if any(0 < row["bytes"] <= BLOCK_SIZE for row in rows)
    )
    demand(len(eligible) >= 10, "Ten natural older reports are not available")
    chosen = [eligible[round(i * (len(eligible) - 1) / 9)] for i in range(10)]
    return {
        name: next(row for row in older[name] if 0 < row["bytes"] <= BLOCK_SIZE)
        for name in chosen
    }
