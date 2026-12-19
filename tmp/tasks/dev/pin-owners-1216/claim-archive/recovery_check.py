"""Decrypt each archived map claim with the recovery identity and match it to its receipt.

The archive Job proved each object with a one-time key. This check proves that the recovery
identity, which outlives the Job, also opens each object. For each receipt under ``PREFIX``,
it streams the object from S3 through ``age -d`` into ``tar -tf -``. It then compares the
ciphertext size and SHA-256, the tar size and SHA-256, and the entry count with the receipt.

Environment:
    S3_ENDPOINT_URL: The S3 endpoint. Read-only credentials come from the standard AWS
        variables.
    PREFIX: The key prefix to check. The default checks every retained map claim archive.

Prints one ``CHECK`` JSON line as each object finishes, so a lost node keeps the results so
far. Exits 1 when any object fails.
"""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time

import boto3
from botocore.config import Config

BUCKET = "ihv-cenic"
PREFIX = os.environ.get("PREFIX", "_backups/map-postgis-retained-claims/")
IDENTITY = "/recovery/identity.agekey"
CHUNK = 1 << 20


class Count:
    """Hash and count the bytes that pass one point of the stream."""

    def __init__(self):
        self.sha = hashlib.sha256()
        self.size = 0

    def add(self, data):
        self.sha.update(data)
        self.size += len(data)


def pump(read, sink, count, errors):
    """Copy chunks to ``sink`` and count them.

    Keep counting after ``tar`` stops reading.
    """
    open_sink = True
    try:
        for chunk in iter(lambda: read(CHUNK), b""):
            count.add(chunk)
            if open_sink:
                try:
                    sink.write(chunk)
                except BrokenPipeError:
                    open_sink = False
    except Exception as exc:  # noqa: BLE001 - report every stream fault in the result
        errors.append(repr(exc))
    finally:
        try:
            sink.close()
        except BrokenPipeError:
            pass


def check(s3, receipt_key):
    """Return the result of one object against its receipt."""
    receipt = json.loads(s3.get_object(Bucket=BUCKET, Key=receipt_key)["Body"].read())
    body = s3.get_object(Bucket=BUCKET, Key=receipt["key"])["Body"]
    pipe = subprocess.PIPE
    decrypt = subprocess.Popen(["age", "-d", "-i", IDENTITY], stdin=pipe, stdout=pipe)
    listing = subprocess.Popen(["tar", "-tf", "-"], stdin=pipe, stdout=pipe)
    cipher, plain, errors = Count(), Count(), []
    threads = [
        threading.Thread(target=pump, args=(body.read, decrypt.stdin, cipher, errors)),
        threading.Thread(
            target=pump, args=(decrypt.stdout.read, listing.stdin, plain, errors)
        ),
    ]
    for thread in threads:
        thread.start()
    entries = sum(1 for _ in listing.stdout)
    for thread in threads:
        thread.join()
    codes = [decrypt.wait(), listing.wait()]
    checks = {
        "exit_codes": codes == [0, 0] and not errors,
        "ciphertext_bytes": cipher.size == receipt["encrypted_bytes"],
        "ciphertext_sha256": cipher.sha.hexdigest() == receipt["encrypted_sha256"],
        "tar_bytes": plain.size == receipt["tar_bytes"],
        "tar_sha256": plain.sha.hexdigest() == receipt["tar_sha256"],
        "entries": entries == receipt["listed_entries"],
    }
    return {
        "claim": receipt["claim"],
        "key": receipt["key"],
        "passed": all(checks.values()),
        "checks": checks,
        "entries": entries,
        "errors": errors,
    }


def main():
    """Check every receipt under the prefix and exit 1 when one fails."""
    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ["S3_ENDPOINT_URL"],
        config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 5}),
    )
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PREFIX)
    receipts = sorted(
        item["Key"]
        for page in pages
        for item in page.get("Contents", [])
        if item["Key"].endswith(".json")
    )
    print(f"{len(receipts)} receipts under {PREFIX}", flush=True)
    results = []
    for key in receipts:
        started = time.monotonic()
        result = check(s3, key)
        result["seconds"] = round(time.monotonic() - started, 1)
        results.append(result)
        print("CHECK", json.dumps(result, sort_keys=True), flush=True)
    passed = sum(result["passed"] for result in results)
    print(f"{passed} of {len(results)} objects passed with the recovery identity")
    if not results or passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
