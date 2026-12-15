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
from datetime import datetime, timezone

from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from sensors.influxdb.runtime.metadata_payload import (
        BOLT_MAGIC as BOLT_MAGIC,
        fetch_metadata,
        verify_bolt,
    )
    from sensors.influxdb.runtime.runtime_support import log
else:
    from metadata_payload import BOLT_MAGIC as BOLT_MAGIC, fetch_metadata, verify_bolt
    from runtime_support import log

HOST = os.getenv("INFLUX_HOST", "http://nrp-thingsboard-influxdb-influxdb2:80")
TOKEN = os.environ["INFLUX_TOKEN"]
DESTS = [d for d in os.getenv("DESTS", "/snap-cephfs,/snap-central").split(",") if d]
RETAIN = int(os.getenv("RETAIN", "192"))  # 192 x 15min = 48h of history


def prune(root):
    """Delete the oldest snapshots beyond ``RETAIN`` and return how many remain.

    Args:
        root: Directory holding one pool's timestamped snapshot subtrees.

    Returns:
        The number of snapshots kept.
    """

    snaps = sorted(
        d for d in os.listdir(root) if d.endswith("Z") and os.path.isdir(os.path.join(root, d))
    )
    for old in snaps[:-RETAIN] if len(snaps) > RETAIN else []:
        shutil.rmtree(os.path.join(root, old), ignore_errors=True)
    return len(snaps) - max(0, len(snaps) - RETAIN)


def main():
    """Store one verified metadata snapshot in every destination pool.

    The Bolt payload is verified before anything is written, and the ``OK`` marker
    is written last, so a partial snapshot is never read back as a good one. One
    unavailable pool does not lose the snapshot on the others.

    Returns:
        Nothing. The process exits with status 1 when no pool accepted the snapshot.
    """

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    parts = fetch_metadata(HOST, TOKEN)
    log(f"fetched parts: {sorted(parts)}")

    bolt = parts["kv"]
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
