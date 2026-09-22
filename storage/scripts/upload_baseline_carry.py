"""Carry existing approved upload snapshots through identity-verified sorting receipts.

Run under the local media mutex and shared S3 lease, after local reconciliation and before
upload selection. This preserves legacy size/time approval; it never certifies file contents.
Each destination database is backed up and updated transactionally without replacing rows.
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
from pathlib import Path, PurePosixPath
import sqlite3
from typing import Any
from uuid import uuid4

from common.json_helpers import write_json
from storage.s3_copy_receipt import listed_identity
from .upload_baseline_paths import baseline_path, upload_identity


def _relative(key: str, prefix: str) -> str | None:
    """Admit canonical relative keys only, including no alias or traversal components."""
    if not key.startswith(prefix):
        return None
    name = key[len(prefix) :]
    path = PurePosixPath(name)
    if not name or path.is_absolute() or any(p in {"", ".", ".."} for p in name.split("/")):
        return None
    if "\n" in name or "\r" in name:
        return None
    return name


def _rows(path: Path) -> dict[str, tuple[str, str]]:
    """Read an existing baseline without creating a database or schema."""
    if not path.exists():
        return {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        # A killed first carry may leave a valid empty SQLite file before schema commit.
        if not db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            return {}
        return {
            p: (identity, mtime) for p, identity, mtime in db.execute("SELECT * FROM baseline")
        }


def _local_snapshot(root: Path, name: str) -> tuple[int, int, int, int]:
    """Reject symlink escapes and capture identity, size, and nanosecond mtime."""
    path = root / name
    if path.resolve() != root.resolve() / name or not path.is_file():
        raise ValueError(f"Unsafe or missing baseline destination: {path}")
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def carry_baselines(
    report: Path,
    *,
    local_root: Path,
    sorted_root: Path,
    baseline_dir: Path,
    endpoint: str | None,
    bucket: str,
    upload_prefix: str,
    sorted_prefix: str,
    audit_dir: Path,
    client: Any = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Validate completed receipts, then carry only unchanged existing source approvals.

    Missing legacy receipts or stale source approvals are counted and skipped. A receipt that
    would carry an approval but fails identity, local-file, or conflict checks aborts before
    writes. Existing identical target rows make reruns idempotent. Audit plans precede writes;
    SQLite backups and insert-only transactions preserve all earlier approvals.
    """
    upload_prefix = upload_prefix.strip("/") + "/"
    sorted_prefix = sorted_prefix.strip("/") + "/"
    roots = {upload_prefix: local_root.resolve(), sorted_prefix: sorted_root.resolve()}
    paths = {
        prefix: baseline_path(
            baseline_dir.resolve(), upload_identity(endpoint, bucket, prefix), root
        )
        for prefix, root in roots.items()
    }
    snapshots = {prefix: _rows(path) for prefix, path in paths.items()}
    operations = json.loads(report.read_text()).get("operations", [])
    counts: Counter[str] = Counter()
    planned: dict[tuple[str, str], dict[str, Any]] = {}
    for row in operations:
        if row.get("status") not in {"copied", "moved"}:
            continue
        source = _relative(str(row.get("source_key", "")), upload_prefix)
        if source is None or not source.startswith("_unsorted/"):
            continue
        old = snapshots[upload_prefix].get(source)
        if old is None:
            counts["no_source_baseline"] += 1
            continue
        proof = row.get("verified_copy")
        if not isinstance(proof, dict) or proof.get("version") != 1:
            counts["legacy_receipt_without_identity"] += 1
            continue
        if (
            proof.get("bucket") != bucket
            or proof.get("source_key") != row["source_key"]
            or proof.get("destination_key") != row.get("destination_key")
        ):
            raise ValueError(f"Copy receipt does not match the requested move: {source}")
        if proof.get("source_identity") != json.loads(old[0]):
            # An earlier upload approval cannot approve a later source version. Leave this
            # file to normal upload selection without blocking unrelated valid approvals.
            counts["source_baseline_changed"] += 1
            continue
        destination_key = str(row["destination_key"])
        target_prefix = next(
            (p for p in roots if _relative(destination_key, p) is not None), None
        )
        if target_prefix is None:
            counts["outside_upload_roots"] += 1
            continue
        destination = _relative(destination_key, target_prefix)
        assert destination is not None
        identity = proof.get("destination_identity")
        source_identity = proof["source_identity"]
        if (
            not isinstance(identity, list)
            or len(identity) != 3
            or identity[0] != source_identity[0]
            or not isinstance(identity[1], str)
            or not identity[1]
            or not isinstance(identity[2], str)
            or not identity[2]
        ):
            raise ValueError(f"Invalid destination receipt: {destination_key}")
        value = (json.dumps(identity), old[1])
        existing = snapshots[target_prefix].get(destination)
        if existing is not None and existing != value:
            raise ValueError(f"Conflicting destination baseline: {destination_key}")
        # Already carried rows need no new trust decision. The uploader still checks fresh
        # remote identity and local time and selects any changed file on every run.
        if existing == value:
            counts["already_carried"] += 1
            continue
        local = _local_snapshot(roots[target_prefix], destination)
        if local[2:] != (identity[0], int(old[1])):
            raise ValueError(f"Local file changed before baseline carry: {destination_key}")
        item: dict[str, Any] = {
            "source": source,
            "destination": destination,
            "prefix": target_prefix,
            "identity": identity,
            "mtime": old[1],
            "local_snapshot": local,
        }
        key = target_prefix, destination
        if key in planned and (planned[key]["identity"], planned[key]["mtime"]) != (
            identity,
            old[1],
        ):
            raise ValueError(f"Conflicting baseline receipts: {destination_key}")
        planned[key] = item
    if planned and client is None:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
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
        if listed_identity(client, bucket, remote_key) != item["identity"]:
            raise ValueError(f"Destination changed since verified copy: {remote_key}")

    # Only remote reads run concurrently. All checks finish before the audit and writes.
    with ThreadPoolExecutor(max_workers=32) as pool:
        for _ in pool.map(verify_destination, planned.values()):
            pass
    audit: dict[str, Any] = {
        "dry_run": dry_run,
        "report_sha256": hashlib.sha256(report.read_bytes()).hexdigest(),
        "counts": dict(counts),
        "planned": len(planned),
        "carried": 0,
        "operations": list(planned.values()),
        "backups": [],
    }
    audit_dir = audit_dir / uuid4().hex
    audit_dir.mkdir(parents=True, exist_ok=False)
    write_json(audit_dir / "baseline-carry-plan.json", audit, sort_keys=True)
    if not dry_run:
        for prefix, path in paths.items():
            items = [item for item in planned.values() if item["prefix"] == prefix]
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
                            _local_snapshot(roots[prefix], item["destination"])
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
