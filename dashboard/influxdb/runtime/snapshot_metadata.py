#!/usr/bin/env python3
"""
Frequent, verified snapshots of InfluxDB's metadata store (bolt + sqlite).

The full `influx backup` CronJob also captures TSM, so it only runs daily -
which would leave up to 24h of orgs, buckets, users and tokens exposed if bolt
were zeroed again. The metadata alone is ~190KB, so it can be snapshotted every
few minutes and kept on two Ceph pools.

Every snapshot is validated before it is allowed to replace anything: bolt must
carry its magic and must not be a run of zeros, which is exactly how the
2026-07-24 corruption presented.

Standard library only - no pip install, so the job starts fast and cannot fail
on a package mirror.
"""

import os
import sys
import gzip
import shutil
import urllib.request
from datetime import datetime, timezone
from email.parser import BytesParser
from email.policy import default as default_policy

HOST = os.getenv("INFLUX_HOST", "http://nrp-thingsboard-influxdb-influxdb2:80")
TOKEN = os.environ["INFLUX_TOKEN"]
DESTS = [d for d in os.getenv("DESTS", "/snap-cephfs,/snap-central").split(",") if d]
RETAIN = int(os.getenv("RETAIN", "192"))  # 192 x 15min = 48h of history
# bolt writes its 0xED0CDAED magic little-endian, at offset 16 of the file
BOLT_MAGIC = b"\xed\xda\x0c\xed"


def log(msg):
    print(f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} {msg}", flush=True)


def fetch_metadata():
    req = urllib.request.Request(
        f"{HOST}/api/v2/backup/metadata",
        headers={"Authorization": f"Token {TOKEN}"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        ctype = r.headers.get("Content-Type", "")
        body = r.read()
    if "multipart" not in ctype:
        raise RuntimeError(f"unexpected content type: {ctype}")
    # rebuild a parseable message: the response body has no top-level headers
    msg = BytesParser(policy=default_policy).parsebytes(
        b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body
    )
    parts = {}
    for part in msg.iter_parts():
        name = (
            part.get_param("name", header="content-disposition")
            or part.get_filename()
            or "unnamed"
        )
        parts[name] = part.get_payload(decode=True)
    return parts


def verify_bolt(data):
    if not data:
        raise RuntimeError("bolt payload empty")
    if len(data) < 4096:
        raise RuntimeError(f"bolt suspiciously small: {len(data)} bytes")
    if BOLT_MAGIC not in data[:65536]:
        raise RuntimeError("bolt magic not found - not a valid boltdb file")
    if len(data.replace(b"\x00", b"")) < 1024:
        raise RuntimeError("bolt is effectively all zeros - refusing to store")
    return True


def prune(root):
    snaps = sorted(
        d for d in os.listdir(root) if d.endswith("Z") and os.path.isdir(os.path.join(root, d))
    )
    for old in snaps[:-RETAIN] if len(snaps) > RETAIN else []:
        shutil.rmtree(os.path.join(root, old), ignore_errors=True)
    return len(snaps) - max(0, len(snaps) - RETAIN)


def main():
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    parts = fetch_metadata()
    log(f"fetched parts: {sorted(parts)}")

    bolt = parts.get("kv")
    verify_bolt(bolt)
    nonzero = len(bolt.replace(b"\x00", b""))
    log(f"bolt verified: {len(bolt)} bytes, {nonzero} non-zero")

    written = 0
    for dest in DESTS:
        try:
            # keep metadata snapshots in their own subtree: the same PVCs also
            # hold the daily full backups under full/, and the two retention
            # policies must not prune each other
            root = os.path.join(dest, "meta")
            os.makedirs(root, exist_ok=True)
            out = os.path.join(root, stamp)
            os.makedirs(out, exist_ok=True)
            for name, payload in parts.items():
                if payload is None:
                    continue
                with gzip.open(os.path.join(out, f"{name}.gz"), "wb") as fh:
                    fh.write(payload)
            # marker written last, so a partial snapshot is never treated as good
            with open(os.path.join(out, "OK"), "w") as fh:
                fh.write(f"{stamp} bolt={len(bolt)} nonzero={nonzero}\n")
            kept = prune(root)
            log(f"{dest}: stored {stamp} ({kept} snapshots retained)")
            written += 1
        except Exception as e:
            # one unavailable pool must not lose the snapshot on the other
            log(f"ERROR {dest}: {e}")

    if written == 0:
        log("FATAL: no destination accepted the snapshot")
        sys.exit(1)
    if written < len(DESTS):
        log(f"WARNING: only {written}/{len(DESTS)} pools received this snapshot")


if __name__ == "__main__":
    main()
