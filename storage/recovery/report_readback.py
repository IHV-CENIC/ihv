"""Read all selected current versions and sample older versions through East."""

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import urlsplit

import boto3
from botocore.config import Config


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


class ReadbackGuard(RuntimeError):
    """The recovery proof failed one of its required guards."""


class RegionalTransport:
    """Reject West and other hosts before HTTP, with bounded summary counters."""

    def __init__(self):
        self.allowed = 0
        self.blocked = 0
        self.lock = threading.Lock()

    def gate(self, request, **_kwargs):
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


def _demand(condition, reason):
    if not condition:
        raise ReadbackGuard(reason)


def selection(body, expected_hash=PARENT_SHA256, expected_count=PARENT_COUNT):
    """Bind raw retained names to their full expected selection before data reads."""
    _demand(hashlib.sha256(body).hexdigest() == expected_hash, "Retained list hash differs")
    _demand(body.endswith(b"\n"), "Retained list is incomplete")
    names = body[:-1].decode("utf-8").split("\n")
    _demand(len(names) == expected_count, "Retained list count differs")
    _demand(len(set(names)) == expected_count, "Retained names are not unique")
    _demand(all(name and "\0" not in name for name in names), "Retained name is invalid")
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
            _demand(item["Key"].startswith(REPORT_PREFIX), "Version is outside report prefix")
            name = item["Key"][len(REPORT_PREFIX) :]
            if name not in selected:
                continue
            _demand(item["VersionId"] not in {None, "", "null"}, "Version ID is missing")
            row = {
                "name": name,
                "versionId": item["VersionId"],
                "bytes": item["Size"],
                "etag": item["ETag"],
                "modified": item["LastModified"].isoformat(),
            }
            if item["IsLatest"]:
                _demand(name not in current, "Duplicate current report version")
                current[name] = row
            else:
                older.setdefault(name, []).append(row)
        if not page.get("IsTruncated"):
            break
        marker = (page.get("NextKeyMarker"), page.get("NextVersionIdMarker"))
        _demand(marker[0] and marker not in markers, "Version pagination does not advance")
        markers.add(marker)
        request.update(KeyMarker=marker[0])
        if marker[1]:
            request["VersionIdMarker"] = marker[1]
        else:
            request.pop("VersionIdMarker", None)
    else:
        raise ReadbackGuard("Version inventory exceeds its page bound")
    _demand(set(current) == selected, "Current versions do not cover every selected name")
    return current, older


def read_version(client, row, check_deadline, throttle=lambda _size: None):
    """Stream one complete exact version, checking its identity, length, and available MD5."""
    check_deadline()
    response = client.get_object(
        Bucket=BUCKET, Key=REPORT_PREFIX + row["name"], VersionId=row["versionId"]
    )
    with closing(response["Body"]) as body:
        _demand(response.get("VersionId") == row["versionId"], "Returned version differs")
        _demand(response["ContentLength"] == row["bytes"], "Returned size differs")
        _demand(response["ETag"] == row["etag"], "Returned ETag differs")
        sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
        for chunk in iter(lambda: body.read(BLOCK_SIZE), b""):
            check_deadline()
            size += len(chunk)
            _demand(size <= row["bytes"], "Body exceeds its captured size")
            sha.update(chunk)
            md5.update(chunk)
            throttle(len(chunk))
    _demand(size == row["bytes"], "Body is truncated")
    if re.fullmatch(r'"[a-f0-9]{32}"', row["etag"]):
        _demand(md5.hexdigest() == row["etag"].strip('"'), "Single-part MD5 differs")
    return {**row, "sha256": sha.hexdigest(), "md5": md5.hexdigest()}


def read_current_set(client, names, current, path, check_deadline, throttle, abort):
    """Read four exact report versions at a time and record complete coverage."""
    completed, total, inflight = set(), 0, {}
    iterator = iter(names)
    with path.open("w", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=4) as pool:

        def fill():
            for name in iterator:
                inflight[
                    pool.submit(read_version, client, current[name], check_deadline, throttle)
                ] = name
                if len(inflight) == 4:
                    break

        fill()
        try:
            while inflight:
                check_deadline()
                done, _ = wait(inflight, timeout=1, return_when=FIRST_COMPLETED)
                for future in done:
                    name = inflight.pop(future)
                    result = future.result()
                    _demand(name not in completed, "Duplicate completed report read")
                    completed.add(name)
                    total += result["bytes"]
                    output.write(json.dumps(result, sort_keys=True) + "\n")
                    if len(completed) % 1000 == 0:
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
    _demand(completed == set(names), "Completed reads do not cover every selected name")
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
            max_pool_connections=4,
        ),
    )

    def operations(model, params, **_kwargs):
        allowed = model.name in {"GetObject", "ListObjectVersions", "GetBucketVersioning"}
        if publication_keys is not None:
            allowed = model.name == "PutObject" and urlsplit(params["url"]).path in {
                "/" + BUCKET + "/" + key for key in publication_keys
            }
        _demand(allowed, "Recovery client rejects this operation")

    def before_send(request, **kwargs):
        transport.gate(request, **kwargs)
        if publication_keys is not None:
            allowed = request.method == "PUT" and urlsplit(request.url).path in {
                "/" + BUCKET + "/" + key for key in publication_keys
            }
        else:
            allowed = request.method == "GET"
        _demand(allowed, "Recovery transport rejects this operation or path")

    client.meta.events.register("before-call.s3", operations)
    client.meta.events.register("before-send.s3", before_send)
    return client


def main():
    """Run preflight or complete readback, then read back only owned proof objects."""
    os.umask(0o077)
    mode = os.environ["READBACK_MODE"]
    _demand(mode in {"preflight", "full"}, "Unknown readback mode")
    uid = os.environ["READBACK_POD_UID"]
    _demand(
        re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", uid), "Invalid Pod UID"
    )
    output = Path(os.environ["READBACK_OUTPUT"])
    output.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + (240 if mode == "preflight" else 10200)
    stop = threading.Event()

    def check_deadline():
        _demand(not stop.is_set() and time.monotonic() < deadline, "Readback deadline reached")

    bandwidth_lock, next_read = threading.Lock(), time.monotonic()

    def throttle(size):
        nonlocal next_read
        with bandwidth_lock:
            now = time.monotonic()
            next_read = max(now, next_read) + size / (32 * 1024 * 1024)
            delay = next_read - now
        if stop.wait(delay):
            raise ReadbackGuard("Readback stopped")

    transport = RegionalTransport()
    evidence = f"_backups/dagster-report-readback/v1/{PARENT_SHA256}/{uid}/east/"
    proof_names = ["captured-versions.json.gz", "read-proof.jsonl.gz", "completion.json"]
    result = {"complete": False, "mode": mode, "podUID": uid, "selectionSHA256": PARENT_SHA256}
    with closing(make_client("east", transport)) as reader:
        try:
            with closing(make_client("west", transport)) as negative:
                try:
                    negative.get_object(Bucket=BUCKET, Key=PARENT_KEY)
                except ReadbackGuard:
                    pass
                else:
                    raise ReadbackGuard("West negative control unexpectedly succeeded")
            _demand(
                transport.blocked == 1 and transport.allowed == 0,
                "West control is not blocked",
            )
            _demand(
                reader.get_bucket_versioning(Bucket=BUCKET).get("Status") == "Enabled",
                "Versioning is disabled",
            )
            response = reader.get_object(Bucket=BUCKET, Key=PARENT_KEY)
            with closing(response["Body"]) as body:
                retained = body.read(16 * 1024 * 1024 + 1)
            _demand(len(retained) == response["ContentLength"], "Retained list is incomplete")
            names = selection(retained)
            current, older = inventory(reader, names, check_deadline)
            snapshots = {"current": current, "older": older}
            with gzip.open(output / proof_names[0], "wt", encoding="utf-8") as file:
                json.dump(snapshots, file, sort_keys=True)
            eligible = sorted(
                name
                for name, rows in older.items()
                if any(0 < row["bytes"] <= BLOCK_SIZE for row in rows)
            )
            _demand(len(eligible) >= 10, "Ten natural older reports are not available")
            chosen = [eligible[round(i * (len(eligible) - 1) / 9)] for i in range(10)]
            historical = []
            for name in chosen:
                row = next(row for row in older[name] if 0 < row["bytes"] <= BLOCK_SIZE)
                historical.append(read_version(reader, row, check_deadline, throttle))
            proof = output / "read-proof.jsonl"
            if mode == "full":
                total = read_current_set(
                    reader, names, current, proof, check_deadline, throttle, stop.set
                )
                _demand(
                    total == sum(row["bytes"] for row in current.values()),
                    "Complete byte total differs",
                )
                result.update(reportsRead=len(names), bytesRead=total)
            else:
                sample = next(
                    row for row in current.values() if 0 < row["bytes"] <= BLOCK_SIZE
                )
                proof.write_text(
                    json.dumps(read_version(reader, sample, check_deadline, throttle)) + "\n"
                )
                result.update(reportsRead=1, bytesRead=sample["bytes"])
            with (
                proof.open("rb") as source,
                gzip.open(output / proof_names[1], "wb") as target,
            ):
                for chunk in iter(lambda: source.read(BLOCK_SIZE), b""):
                    check_deadline()
                    target.write(chunk)
            proof.unlink()
            result.update(
                complete=True,
                capturedNames=len(names),
                naturalOlderNames=len(older),
                olderVersionReads=historical,
                blockedWestRequests=transport.blocked,
                capturedCurrentVersions=True,
                atomicSnapshot=False,
                currentWestParity=False,
                wholeMigrationComplete=False,
                completedAt=datetime.now(timezone.utc).isoformat(),
            )
            manifests = []
            for filename in proof_names[:2]:
                data = (output / filename).read_bytes()
                manifests.append(
                    {
                        "file": filename,
                        "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                )
            result["proofFiles"] = manifests
            with closing(
                make_client(
                    "east",
                    transport,
                    publication_keys={evidence + name for name in proof_names},
                )
            ) as publisher:
                for filename in proof_names:
                    check_deadline()
                    if filename == "completion.json":
                        result["proofReadbackPassed"] = True
                        (output / filename).write_text(
                            json.dumps(result, sort_keys=True) + "\n"
                        )
                    data = (output / filename).read_bytes()
                    response = publisher.put_object(
                        Bucket=BUCKET, Key=evidence + filename, Body=data, ACL="private"
                    )
                    version = response.get("VersionId")
                    _demand(version not in {None, "", "null"}, "Proof version is missing")
                    response = reader.get_object(
                        Bucket=BUCKET, Key=evidence + filename, VersionId=version
                    )
                    with closing(response["Body"]) as body:
                        check = body.read(len(data) + 1)
                    _demand(
                        response.get("VersionId") == version and check == data,
                        "Published proof readback differs",
                    )
            print(
                json.dumps({**result, "proofPrefix": evidence, "proofReadbackPassed": True}),
                flush=True,
            )
        except BaseException:
            stop.set()
            raise


if __name__ == "__main__":
    main()
