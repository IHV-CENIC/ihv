"""Verify planned upload approval carry, journal backups and commit insert-only state.

The caller holds the local media mutex and S3 lease. Planning reads saved receipts
and local evidence. This owner verifies remote identity before audit and writes.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import sqlite3
from typing import Any
from uuid import uuid4

from common.io.json_helpers import write_json
from common.s3.copy_receipt import listed_identity
from storage.scripts.nightly_upload import upload_baseline_plan as _plan


def carry_baselines(request: _plan.BaselineCarryRequest) -> dict[str, Any]:
    """Verify fresh destinations and carry unchanged source approvals transactionally.

    Missing legacy receipts and stale approvals are skipped. Planning and remote
    checks complete before audit and writes. Each destination database gets its
    own backup and insert-only transaction, which rechecks local snapshots.
    Errors roll back the current transaction.

    Args:
        request: Complete move report, uploader roots, transport and audit settings.

    Returns:
        Counts, backup paths and result fields, excluding individual operations.
    """
    plan = _plan.build_baseline_carry_plan(request)
    client = request.client
    audit_dir = request.audit_dir
    if plan.operations and client is None:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "s3",
            endpoint_url=request.endpoint,
            config=Config(
                max_pool_connections=32,
                connect_timeout=10,
                read_timeout=30,
                retries={"mode": "standard", "total_max_attempts": 3},
                s3={"addressing_style": "path"},
            ),
        )

    def verify_destination(item: dict[str, Any]) -> None:
        """Check a fresh remote identity before any approval transaction starts."""
        remote_key = item["prefix"] + item["destination"]
        if listed_identity(client, request.bucket, remote_key) != item["identity"]:
            raise ValueError(f"Destination changed since verified copy: {remote_key}")

    # Only remote reads run concurrently. All checks finish before the audit and writes.
    with ThreadPoolExecutor(max_workers=32) as pool:
        for _ in pool.map(verify_destination, plan.operations.values()):
            pass
    audit: dict[str, Any] = {
        "dry_run": request.dry_run,
        "report_sha256": hashlib.sha256(request.report.read_bytes()).hexdigest(),
        "counts": dict(plan.counts),
        "planned": len(plan.operations),
        "carried": 0,
        "operations": list(plan.operations.values()),
        "backups": [],
    }
    audit_dir = audit_dir / uuid4().hex
    audit_dir.mkdir(parents=True, exist_ok=False)
    write_json(audit_dir / "baseline-carry-plan.json", audit, sort_keys=True)
    if not request.dry_run:
        for prefix, path in plan.paths.items():
            items = [item for item in plan.operations.values() if item["prefix"] == prefix]
            if not items:
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as db:
                backup = audit_dir / f"{path.stem}.before.sqlite"
                if backup.exists():
                    raise FileExistsError(backup)
                with closing(sqlite3.connect(backup)) as saved:
                    db.backup(saved)
                audit["backups"].append(str(backup))
                db.execute("BEGIN IMMEDIATE")
                try:
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS baseline "
                        "(path TEXT PRIMARY KEY, identity TEXT NOT NULL, mtime TEXT NOT NULL)"
                    )
                    for item in items:
                        if (
                            _plan.local_snapshot(plan.roots[prefix], item["destination"])
                            != item["local_snapshot"]
                        ):
                            raise ValueError(
                                "Local file changed during baseline carry: "
                                f"{item['destination']}"
                            )
                        db.execute(
                            "INSERT INTO baseline VALUES (?, ?, ?)",
                            (
                                item["destination"],
                                json.dumps(item["identity"]),
                                item["mtime"],
                            ),
                        )
                    db.commit()
                except Exception:
                    db.rollback()
                    raise
            audit["carried"] += len(items)
    write_json(audit_dir / "baseline-carry-result.json", audit, sort_keys=True)
    return {key: value for key, value in audit.items() if key != "operations"}
