"""Plan upload approval carry from verified receipts and read-only local evidence."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import sqlite3
from typing import Any

from storage.scripts.nightly_upload.upload_baseline_paths import baseline_path, upload_identity


@dataclass(frozen=True)
class BaselineCarryRequest:
    """Bind one audited move report to its uploader roots and approval stores.

    Attributes:
        report: Completed copy or move report containing verified receipts.
        local_root: Local source tree for the upload prefix.
        sorted_root: Local source tree for the sorted prefix.
        baseline_dir: Directory containing durable upload approval databases.
        endpoint: S3 endpoint used to identify the exact uploader destination.
        bucket: Bucket containing both source and destination objects.
        upload_prefix: Unsorted uploader root, normalized during planning.
        sorted_prefix: Sorted uploader root, normalized during planning.
        audit_dir: Parent directory for the unique plan, backups and result.
        client: Optional S3 client used for fresh destination identity checks.
        dry_run: Verify and record the plan without changing approval databases.
    """

    report: Path
    local_root: Path
    sorted_root: Path
    baseline_dir: Path
    endpoint: str | None
    bucket: str
    upload_prefix: str
    sorted_prefix: str
    audit_dir: Path
    client: Any = None
    dry_run: bool = False


@dataclass(frozen=True)
class BaselineCarryPlan:
    """Keep verified local candidates attached to their roots and database paths.

    Attributes:
        roots: Resolved local roots keyed by normalized destination prefix.
        paths: Existing approval database paths for those prefixes.
        counts: Reasons for retaining or omitting source approvals.
        operations: Ordered unique destination candidates awaiting remote verification.
    """

    roots: dict[str, Path]
    paths: dict[str, Path]
    counts: Counter[str]
    operations: dict[tuple[str, str], dict[str, Any]]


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


def local_snapshot(root: Path, name: str) -> tuple[int, int, int, int]:
    """Reject symlink escapes and capture identity, size, and nanosecond mtime."""
    path = root / name
    if path.resolve() != root.resolve() / name or not path.is_file():
        raise ValueError(f"Unsafe or missing baseline destination: {path}")
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def build_baseline_carry_plan(request: BaselineCarryRequest) -> BaselineCarryPlan:
    """Validate all candidate receipts and local snapshots before remote reads or writes.

    Args:
        request: Report, source roots and durable approval database settings.

    Returns:
        Ordered unique candidates with their exact local identities and counters.

    Raises:
        ValueError: If a candidate receipt, local file or destination approval conflicts.
    """
    upload_prefix = request.upload_prefix.strip("/") + "/"
    sorted_prefix = request.sorted_prefix.strip("/") + "/"
    roots = {
        upload_prefix: request.local_root.resolve(),
        sorted_prefix: request.sorted_root.resolve(),
    }
    paths = {
        prefix: baseline_path(
            request.baseline_dir.resolve(),
            upload_identity(request.endpoint, request.bucket, prefix),
            root,
        )
        for prefix, root in roots.items()
    }
    snapshots = {prefix: _rows(path) for prefix, path in paths.items()}
    operations = json.loads(request.report.read_text()).get("operations", [])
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
            proof.get("bucket") != request.bucket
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
        local = local_snapshot(roots[target_prefix], destination)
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
    return BaselineCarryPlan(roots, paths, counts, planned)
