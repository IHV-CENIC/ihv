"""Read all selected current versions and sample older versions through East."""

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from datetime import datetime, timezone
import gzip
from io import BytesIO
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
from botocore.exceptions import (
    ConnectionClosedError,
    ConnectTimeoutError,
    EndpointConnectionError,
    IncompleteReadError,
    ReadTimeoutError,
    ResponseStreamingError,
)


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
RANGE_ATTEMPTS = 3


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


def _read_range(client, row, start, end, check_deadline, throttle):
    """Buffer one exact range, discarding interrupted attempts before hashing."""
    _demand(0 <= start <= end < row["bytes"], "Range is outside the captured object")
    length = end - start + 1
    _demand(length <= RANGE_BYTES, "Range exceeds its memory bound")
    for attempt in range(RANGE_ATTEMPTS):
        check_deadline()
        try:
            response = client.get_object(
                Bucket=BUCKET,
                Key=REPORT_PREFIX + row["name"],
                VersionId=row["versionId"],
                IfMatch=row["etag"],
                Range=f"bytes={start}-{end}",
            )
            with closing(response["Body"]) as body:
                _demand(
                    response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 206,
                    "Range response status differs",
                )
                _demand(
                    response.get("ContentRange") == f"bytes {start}-{end}/{row['bytes']}",
                    "Returned range differs",
                )
                _demand(
                    response.get("VersionId") == row["versionId"], "Returned version differs"
                )
                _demand(response["ETag"] == row["etag"], "Returned ETag differs")
                _demand(response["ContentLength"] == length, "Returned range size differs")
                data = bytearray()
                for chunk in iter(lambda: body.read(BLOCK_SIZE), b""):
                    check_deadline()
                    _demand(len(data) + len(chunk) <= length, "Range body exceeds its bound")
                    data.extend(chunk)
                    throttle(len(chunk))
                _demand(len(data) == length, "Range body is truncated")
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
            if attempt == RANGE_ATTEMPTS - 1:
                raise


def _version_chunks(client, row, check_deadline, throttle):
    if row["bytes"] > RANGE_BYTES:
        for start in range(0, row["bytes"], RANGE_BYTES):
            yield _read_range(
                client,
                row,
                start,
                min(start + RANGE_BYTES, row["bytes"]) - 1,
                check_deadline,
                throttle,
            )
    else:
        check_deadline()
        response = client.get_object(
            Bucket=BUCKET, Key=REPORT_PREFIX + row["name"], VersionId=row["versionId"]
        )
        with closing(response["Body"]) as body:
            _demand(response.get("VersionId") == row["versionId"], "Returned version differs")
            _demand(response["ContentLength"] == row["bytes"], "Returned size differs")
            _demand(response["ETag"] == row["etag"], "Returned ETag differs")
            for chunk in iter(lambda: body.read(BLOCK_SIZE), b""):
                check_deadline()
                throttle(len(chunk))
                yield chunk


def read_version(client, row, check_deadline, throttle=lambda _size: None):
    """Hash a complete exact version, using bounded ranges for large objects."""
    sha, md5, size = hashlib.sha256(), hashlib.md5(), 0
    for chunk in _version_chunks(client, row, check_deadline, throttle):
        size += len(chunk)
        _demand(size <= row["bytes"], "Body exceeds its captured size")
        sha.update(chunk)
        md5.update(chunk)
    _demand(size == row["bytes"], "Body is truncated")
    if re.fullmatch(r'"[a-f0-9]{32}"', row["etag"]):
        _demand(md5.hexdigest() == row["etag"].strip('"'), "Single-part MD5 differs")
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
    """Read four exact report versions at a time and record complete coverage."""
    prior = _validated_completed(resumed, current)
    completed, total, inflight = set(prior), sum(row["bytes"] for row in prior.values()), {}
    iterator = iter(name for name in names if name not in completed)
    with path.open("w", encoding="utf-8") as output, ThreadPoolExecutor(max_workers=4) as pool:
        for row in prior.values():
            output.write(json.dumps(row, sort_keys=True) + "\n")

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


CHECKPOINT_PREFIX = f"_backups/dagster-report-readback/v2/{PARENT_SHA256}/"
MAX_PROOF_BYTES = 16 * 1024 * 1024
MAX_INFLATED_BYTES = 64 * 1024 * 1024
UID_PATTERN = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


def _validated_completed(rows, current):
    completed = {}
    for row in rows:
        _demand(isinstance(row, dict), "Completed row is invalid")
        name = row.get("name")
        _demand(name in current and name not in completed, "Completed identity is invalid")
        expected = current[name]
        _demand(set(row) == set(expected) | {"sha256", "md5"}, "Completed fields differ")
        _demand(all(row[k] == v for k, v in expected.items()), "Completed version differs")
        _demand(
            isinstance(row["sha256"], str) and re.fullmatch(r"[a-f0-9]{64}", row["sha256"]),
            "Completed SHA-256 is invalid",
        )
        _demand(
            isinstance(row["md5"], str) and re.fullmatch(r"[a-f0-9]{32}", row["md5"]),
            "Completed MD5 is invalid",
        )
        if re.fullmatch(r'"[a-f0-9]{32}"', expected["etag"]):
            _demand(row["md5"] == expected["etag"].strip('"'), "Completed MD5 differs")
        completed[name] = row
    return completed


def _older_sample(older):
    """Choose ten small natural versions from the frozen version inventory."""
    eligible = sorted(
        name
        for name, rows in older.items()
        if any(0 < row["bytes"] <= BLOCK_SIZE for row in rows)
    )
    _demand(len(eligible) >= 10, "Ten natural older reports are not available")
    chosen = [eligible[round(i * (len(eligible) - 1) / 9)] for i in range(10)]
    return {
        name: next(row for row in older[name] if 0 < row["bytes"] <= BLOCK_SIZE)
        for name in chosen
    }


class ReadbackCheckpoint:
    """Retain and load exact-version proofs for one immutable captured inventory."""

    filenames = {"captured-versions.json.gz", "read-proof.jsonl.gz", "checkpoint.json"}

    def __init__(self, reader, publisher, uid, check_deadline):
        _demand(re.fullmatch(UID_PATTERN, uid), "Invalid checkpoint Pod UID")
        self.reader = reader
        self.publisher = publisher
        self.prefix = CHECKPOINT_PREFIX + uid + "/east/"
        self.check_deadline = check_deadline
        self.snapshot_ref = None
        self.current = None
        self.inventory_bytes = None
        self.last_snapshot_ref = None
        self.last_rows_ref = None
        self.last_token = None
        self.publication_failed = False

    def _read(self, reference, filename):
        _demand(isinstance(reference, dict), "Proof reference is invalid")
        _demand(
            set(reference) == {"key", "versionId", "bytes", "sha256"}, "Proof fields differ"
        )
        pattern = re.escape(CHECKPOINT_PREFIX) + UID_PATTERN + "/east/" + re.escape(filename)
        _demand(
            isinstance(reference["key"], str) and re.fullmatch(pattern, reference["key"]),
            "Proof key differs",
        )
        _demand(
            isinstance(reference["versionId"], str)
            and reference["versionId"] not in {"", "null"},
            "Proof version is invalid",
        )
        _demand(
            type(reference["bytes"]) is int and 0 <= reference["bytes"] <= MAX_PROOF_BYTES,
            "Proof size exceeds its bound",
        )
        _demand(
            isinstance(reference["sha256"], str)
            and re.fullmatch(r"[a-f0-9]{64}", reference["sha256"]),
            "Proof SHA-256 is invalid",
        )
        self.check_deadline()
        response = self.reader.get_object(
            Bucket=BUCKET, Key=reference["key"], VersionId=reference["versionId"]
        )
        with closing(response["Body"]) as body:
            data = body.read(reference["bytes"] + 1)
        self.check_deadline()
        _demand(
            response.get("VersionId") == reference["versionId"]
            and response["ContentLength"] == len(data) == reference["bytes"],
            "Proof identity or length differs",
        )
        _demand(hashlib.sha256(data).hexdigest() == reference["sha256"], "Proof bytes differ")
        return data

    def _publish(self, filename, data):
        self.check_deadline()
        _demand(
            filename in self.filenames and len(data) <= MAX_PROOF_BYTES,
            "Publication exceeds its bound",
        )
        self.publication_failed = True
        response = self.publisher.put_object(
            Bucket=BUCKET, Key=self.prefix + filename, Body=data, ACL="private"
        )
        reference = {
            "key": self.prefix + filename,
            "versionId": response.get("VersionId"),
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        print(json.dumps({"unverifiedCheckpointObject": reference}), flush=True)
        _demand(self._read(reference, filename) == data, "Checkpoint readback differs")
        self.publication_failed = False
        return reference

    @staticmethod
    def _inflate(data):
        with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
            expanded = stream.read(MAX_INFLATED_BYTES + 1)
        _demand(len(expanded) <= MAX_INFLATED_BYTES, "Inflated proof exceeds its bound")
        return expanded

    def prepare(self, snapshots):
        inventory_bytes = json.dumps(
            {key: snapshots[key] for key in ("current", "older")}, sort_keys=True
        ).encode()
        _demand(
            self.inventory_bytes is None or self.inventory_bytes == inventory_bytes,
            "Captured inventory changed",
        )
        self.inventory_bytes = inventory_bytes
        self.current = snapshots["current"]
        data = json.dumps(snapshots, sort_keys=True).encode()
        _demand(len(data) <= MAX_INFLATED_BYTES, "Snapshot exceeds its bound")
        self.snapshot_ref = self._publish(
            "captured-versions.json.gz", gzip.compress(data, mtime=0)
        )

    def load(self, token, names):
        _demand(
            isinstance(token, dict) and set(token) == {"checkpointRef"},
            "Resume token is invalid",
        )
        saved = json.loads(self._read(token["checkpointRef"], "checkpoint.json"))
        _demand(
            saved["selectionSHA256"] == PARENT_SHA256 and saved["capturedNames"] == len(names),
            "Resume selection differs",
        )
        snapshots = json.loads(
            self._inflate(self._read(saved["snapshotRef"], "captured-versions.json.gz"))
        )
        current, older = snapshots["current"], snapshots["older"]
        _demand(
            set(current) == set(names) and set(older) <= set(names),
            "Resume inventory coverage differs",
        )
        for name, row in current.items():
            _demand(
                row["name"] == name
                and isinstance(row["versionId"], str)
                and row["versionId"] not in {"", "null"}
                and type(row["bytes"]) is int
                and row["bytes"] >= 0
                and isinstance(row["etag"], str)
                and isinstance(row["modified"], str),
                "Resume current version is invalid",
            )
        historical = snapshots["historical"]
        _demand(isinstance(historical, list), "Resume older sample is invalid")
        verified_historical = _validated_completed(historical, _older_sample(older))
        _demand(len(verified_historical) <= 10, "Resume older sample differs")
        body = self._inflate(self._read(saved["rowsRef"], "read-proof.jsonl.gz"))
        _demand(not body or body.endswith(b"\n"), "Resume rows are incomplete")
        completed = _validated_completed(
            [json.loads(line) for line in body.splitlines()], current
        )
        _demand(
            len(completed) == saved["reportsRead"]
            and sum(r["bytes"] for r in completed.values()) == saved["bytesRead"],
            "Resume totals differ",
        )
        _demand(
            type(saved["reportsRead"]) is int
            and type(saved["bytesRead"]) is int
            and type(saved["complete"]) is bool,
            "Resume totals are invalid",
        )
        _demand(
            saved["complete"] == (len(completed) == len(names)), "Resume completion differs"
        )
        _demand(
            saved["rowsRef"]["key"].rsplit("/", 1)[0]
            == token["checkpointRef"]["key"].rsplit("/", 1)[0],
            "Resume owner differs",
        )
        _demand(
            not completed or len(verified_historical) == 10,
            "Current reads precede the complete older sample",
        )
        self.inventory_bytes = json.dumps(
            {key: snapshots[key] for key in ("current", "older")}, sort_keys=True
        ).encode()
        self.snapshot_ref = saved["snapshotRef"]
        self.current = current
        return snapshots, list(completed.values())

    def save(self, path, names):
        _demand(self.snapshot_ref is not None, "Captured inventory is not retained")
        raw = path.read_bytes()
        _demand(
            len(raw) <= MAX_INFLATED_BYTES and (not raw or raw.endswith(b"\n")),
            "Checkpoint rows are incomplete",
        )
        data = gzip.compress(raw, mtime=0)
        if (
            self.last_rows_ref
            and hashlib.sha256(data).hexdigest() == self.last_rows_ref["sha256"]
            and self.snapshot_ref == self.last_snapshot_ref
        ):
            return self.last_token
        _demand(
            self.current is not None and set(self.current) == set(names),
            "Checkpoint selection differs",
        )
        rows = list(
            _validated_completed(
                [json.loads(line) for line in raw.splitlines()], self.current
            ).values()
        )
        state = {
            "selectionSHA256": PARENT_SHA256,
            "capturedNames": len(names),
            "reportsRead": len(rows),
            "bytesRead": sum(r["bytes"] for r in rows),
            "complete": len(rows) == len(names),
            "snapshotRef": self.snapshot_ref,
            "rowsRef": self._publish("read-proof.jsonl.gz", data),
        }
        reference = self._publish(
            "checkpoint.json", (json.dumps(state, sort_keys=True) + "\n").encode()
        )
        self.last_rows_ref = state["rowsRef"]
        self.last_snapshot_ref = self.snapshot_ref
        self.last_token = {"checkpointRef": reference}
        print(
            json.dumps(
                {
                    "verifiedReadbackCheckpoint": {
                        "reportsRead": len(rows),
                        "bytesRead": state["bytesRead"],
                        "complete": state["complete"],
                        "resumeToken": self.last_token,
                    }
                }
            ),
            flush=True,
        )
        return self.last_token


def resumable_main():
    """Resume frozen East versions and retain completed reads before a terminal failure."""
    uid = os.environ["READBACK_POD_UID"]
    output = Path(os.environ["READBACK_OUTPUT"])
    output.mkdir(parents=True, exist_ok=True)
    final_deadline = time.monotonic() + 10200
    data_deadline = final_deadline - 120
    stop = threading.Event()

    def retention_deadline():
        _demand(time.monotonic() < final_deadline, "Checkpoint retention deadline reached")

    def check_deadline():
        _demand(
            not stop.is_set() and time.monotonic() < data_deadline, "Readback deadline reached"
        )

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
    _demand(re.fullmatch(UID_PATTERN, uid), "Invalid Pod UID")
    prefix = CHECKPOINT_PREFIX + uid + "/east/"
    keys = {prefix + filename for filename in ReadbackCheckpoint.filenames}
    with (
        closing(make_client("east", transport)) as reader,
        closing(make_client("east", transport, publication_keys=keys)) as publisher,
    ):
        with closing(make_client("west", transport)) as negative:
            try:
                negative.get_object(Bucket=BUCKET, Key=PARENT_KEY)
            except ReadbackGuard:
                pass
            else:
                raise ReadbackGuard("West negative control unexpectedly succeeded")
        _demand(
            transport.blocked == 1 and transport.allowed == 0, "West control is not blocked"
        )
        _demand(
            reader.get_bucket_versioning(Bucket=BUCKET).get("Status") == "Enabled",
            "Versioning is disabled",
        )
        response = reader.get_object(Bucket=BUCKET, Key=PARENT_KEY)
        with closing(response["Body"]) as body:
            retained = body.read(MAX_PROOF_BYTES + 1)
        _demand(len(retained) == response["ContentLength"], "Retained list is incomplete")
        names = selection(retained)
        session = ReadbackCheckpoint(reader, publisher, uid, retention_deadline)
        resume = os.environ.get("READBACK_RESUME", "")
        if resume:
            snapshots, prior = session.load(json.loads(resume), names)
        else:
            current, older = inventory(reader, names, check_deadline)
            snapshots = {"current": current, "older": older, "historical": []}
            prior = []
            session.prepare(snapshots)
        proof = output / "read-proof.jsonl"
        proof.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in prior))
        session.save(proof, names)
        try:
            completed_historical = _validated_completed(
                snapshots["historical"], _older_sample(snapshots["older"])
            )
            for name, row in _older_sample(snapshots["older"]).items():
                if name in completed_historical:
                    continue
                snapshots["historical"].append(
                    read_version(reader, row, check_deadline, throttle)
                )
                session.prepare(snapshots)
                session.save(proof, names)
            total = read_current_set(
                reader,
                names,
                snapshots["current"],
                proof,
                check_deadline,
                throttle,
                stop.set,
                resumed=prior,
                checkpoint=lambda path: session.save(path, names),
            )
        except BaseException:
            if not session.publication_failed:
                try:
                    session.save(proof, names)
                except BaseException as error:
                    print(
                        json.dumps(
                            {
                                "finalCheckpointFailed": type(error).__name__,
                                "existingResumeToken": session.last_token,
                            }
                        ),
                        flush=True,
                    )
            raise
        _demand(
            total == sum(r["bytes"] for r in snapshots["current"].values()),
            "Complete byte total differs",
        )
        token = session.save(proof, names)
        print(
            json.dumps(
                {
                    "complete": True,
                    "mode": "resumable",
                    "reportsRead": len(names),
                    "bytesRead": total,
                    "capturedNames": len(names),
                    "resumedReports": len(prior),
                    "selectionSHA256": PARENT_SHA256,
                    "olderVersionReads": snapshots["historical"],
                    "naturalOlderNames": len(snapshots["older"]),
                    "blockedWestRequests": transport.blocked,
                    "proofReadbackPassed": True,
                    "atomicSnapshot": False,
                    "currentWestParity": False,
                    "wholeMigrationComplete": False,
                    "resumeToken": token,
                }
            ),
            flush=True,
        )


def main():
    """Run preflight or complete readback, then read back only owned proof objects."""
    os.umask(0o077)
    mode = os.environ["READBACK_MODE"]
    _demand(mode in {"preflight", "full", "resumable"}, "Unknown readback mode")
    if mode == "resumable":
        return resumable_main()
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
