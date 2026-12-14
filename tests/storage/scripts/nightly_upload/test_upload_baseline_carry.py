"""Persisted receipt-to-baseline-to-fresh-upload regression coverage."""

from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3

import pytest

from storage.scripts.nightly_upload.upload_baseline_carry import carry_baselines
from storage.scripts.nightly_upload.upload_baseline_plan import BaselineCarryRequest
from storage.scripts.nightly_upload.upload_baseline_paths import baseline_path, upload_identity
from storage.scripts.nightly_upload.upload_metadata import select_uploads


class Remote:
    """Provide independent LIST and conditional HEAD state with absent user mtime."""

    def __init__(self, key, identity):
        self.key, self.identity = key, identity

    def list_objects_v2(self, **kwargs):
        size, etag, stamp = self.identity
        return {
            "Contents": [
                {
                    "Key": self.key,
                    "Size": size,
                    "ETag": etag,
                    "LastModified": datetime.fromisoformat(stamp),
                }
            ]
        }

    def head_object(self, **kwargs):
        size, etag, stamp = self.identity
        assert kwargs["IfMatch"] == etag
        return {
            "ContentLength": size,
            "ETag": etag,
            "LastModified": datetime.fromisoformat(stamp).replace(microsecond=0),
        }

    def get_paginator(self, operation):
        return self

    def paginate(self, **kwargs):
        return [self.list_objects_v2()]


@pytest.fixture
def case(tmp_path):
    """Make real databases and a reconciled local destination with an approved source row."""
    raw, sorted_root = tmp_path / "raw", tmp_path / "sorted"
    raw.mkdir()
    sorted_root.mkdir()
    destination = sorted_root / "BLOCKS/H4/file.tif"
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"data")
    stamp = 1735689600123456789
    os.utime(destination, ns=(stamp, stamp))
    source_identity = [4, '"source"', "2026-01-01T00:00:00.123000+00:00"]
    target_identity = [4, '"copied-2"', "2026-01-02T00:00:00.456000+00:00"]
    directory = tmp_path / "baselines"
    directory.mkdir()
    source_db = baseline_path(directory, upload_identity(None, "bucket", "IHV_UPLOAD/"), raw)
    with closing(sqlite3.connect(source_db)) as db, db:
        db.execute(
            "CREATE TABLE baseline(path TEXT PRIMARY KEY, "
            "identity TEXT NOT NULL, mtime TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO baseline VALUES (?, ?, ?)",
            ("_unsorted/file.tif", json.dumps(source_identity), str(stamp)),
        )
    row = {
        "status": "moved",
        "source_key": "IHV_UPLOAD/_unsorted/file.tif",
        "destination_key": "IHV/SORTED/BLOCKS/H4/file.tif",
    }
    row["verified_copy"] = {
        "version": 1,
        "bucket": "bucket",
        "source_key": row["source_key"],
        "destination_key": row["destination_key"],
        "source_identity": source_identity,
        "destination_identity": target_identity,
    }
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"operations": [row]}))
    target_db = baseline_path(
        directory, upload_identity(None, "bucket", "IHV/SORTED/"), sorted_root
    )
    options = dict(
        local_root=raw,
        sorted_root=sorted_root,
        baseline_dir=directory,
        endpoint=None,
        bucket="bucket",
        upload_prefix="IHV_UPLOAD",
        sorted_prefix="IHV/SORTED",
        audit_dir=tmp_path / "audit",
        client=Remote(row["destination_key"], target_identity),
    )
    return report, options, destination, target_db, source_db


def test_persisted_carry_prevents_reupload_with_fresh_cache(case):
    """A real persisted carry preserves the old approval and survives a cache-free next run."""
    report, options, destination, target_db, source_db = case
    before = source_db.read_bytes()
    result = carry_baselines(BaselineCarryRequest(report=report, **options))
    assert result["carried"] == 1
    assert source_db.read_bytes() == before
    assert Path(result["backups"][0]).exists()
    with (
        closing(sqlite3.connect(target_db)) as baseline,
        closing(sqlite3.connect(":memory:")) as cache,
    ):
        selected = select_uploads(
            [
                {
                    "Path": "BLOCKS/H4/file.tif",
                    "Size": 4,
                    "ModTime": "2025-01-01T00:00:00.123456789Z",
                }
            ],
            options["client"],
            "bucket",
            "IHV/SORTED/",
            cache,
            baseline=baseline,
        )
    assert selected == []
    assert (
        carry_baselines(BaselineCarryRequest(report=report, **options))["counts"][
            "already_carried"
        ]
        == 1
    )


@pytest.mark.parametrize(
    "change", ["local_time", "local_size", "remote", "conflict", "symlink"]
)
def test_changed_evidence_never_creates_or_replaces_baseline(case, change):
    """Reject changed local files, remote copies, approvals, and conflicting target rows."""
    report, options, destination, target_db, source_db = case
    if change == "local_time":
        os.utime(destination, ns=(1, 1))
    elif change == "local_size":
        destination.write_bytes(b"changed")
    elif change == "remote":
        options["client"].identity = [4, '"replacement"', "2026-01-03T00:00:00+00:00"]
    elif change == "symlink":
        other = destination.parent / "elsewhere"
        destination.rename(other)
        destination.symlink_to(other)
    else:
        with closing(sqlite3.connect(target_db)) as db, db:
            db.execute(
                "CREATE TABLE baseline(path TEXT PRIMARY KEY, "
                "identity TEXT NOT NULL, mtime TEXT NOT NULL)"
            )
            db.execute(
                "INSERT INTO baseline VALUES (?, ?, ?)", ("BLOCKS/H4/file.tif", "old", "1")
            )
    before = target_db.read_bytes() if target_db.exists() else None
    with pytest.raises(ValueError):
        carry_baselines(BaselineCarryRequest(report=report, **options))
    assert (target_db.read_bytes() if target_db.exists() else None) == before


def test_stale_source_approval_stays_unapproved_without_blocking_valid_carry(case):
    """A mixed report carries valid approvals and leaves stale evidence to upload selection."""
    import copy

    report, options, _, target_db, source_db = case
    payload = json.loads(report.read_text())
    row = copy.deepcopy(payload["operations"][0])
    row["source_key"] = "IHV_UPLOAD/_unsorted/stale.tif"
    row["destination_key"] = "IHV/SORTED/BLOCKS/H4/stale.tif"
    row["verified_copy"].update(
        source_key=row["source_key"], destination_key=row["destination_key"]
    )
    payload["operations"].append(row)
    report.write_text(json.dumps(payload))
    with closing(sqlite3.connect(source_db)) as db, db:
        db.execute(
            "INSERT INTO baseline VALUES (?, ?, ?)",
            ("_unsorted/stale.tif", '[4, "old", "2025-01-01"]', "1"),
        )
    result = carry_baselines(BaselineCarryRequest(report=report, **options))
    assert result["carried"] == 1
    assert result["counts"]["source_baseline_changed"] == 1
    local = {"Path": "BLOCKS/H4/stale.tif", "Size": 4, "ModTime": "2025-01-01T00:00:00Z"}
    with (
        closing(sqlite3.connect(target_db)) as baseline,
        closing(sqlite3.connect(":memory:")) as cache,
    ):
        assert baseline.execute("SELECT path FROM baseline").fetchall() == [
            ("BLOCKS/H4/file.tif",)
        ]
        assert select_uploads(
            [local],
            Remote(row["destination_key"], row["verified_copy"]["destination_identity"]),
            "bucket",
            "IHV/SORTED/",
            cache,
            baseline=baseline,
        ) == [local]


def test_dry_run_and_legacy_receipts_do_not_establish_baselines(case):
    """Dry runs and old reports cannot silently create new legacy approvals."""
    report, options, _, target_db, _ = case
    assert (
        carry_baselines(BaselineCarryRequest(report=report, **options, dry_run=True))[
            "planned"
        ]
        == 1
    )
    assert not target_db.exists()
    payload = json.loads(report.read_text())
    del payload["operations"][0]["verified_copy"]
    report.write_text(json.dumps(payload))
    result = carry_baselines(BaselineCarryRequest(report=report, **options))
    assert result["counts"]["legacy_receipt_without_identity"] == 1
    assert not target_db.exists()


def test_retry_after_uncommitted_first_database_creation(case):
    """A persisted empty database left by an interrupted first carry can be recovered."""
    report, options, _, target_db, _ = case
    with closing(sqlite3.connect(target_db)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE baseline(path TEXT PRIMARY KEY, identity TEXT, mtime TEXT)")
        db.rollback()
    assert carry_baselines(BaselineCarryRequest(report=report, **options))["carried"] == 1


def test_retry_after_local_change_rolls_back_and_keeps_each_audit(case, monkeypatch):
    """A failed first transaction leaves no approval and a retry retains its own backup."""
    from storage.scripts.nightly_upload import upload_baseline_plan as owner

    report, options, _, target_db, _ = case
    actual = owner.local_snapshot
    calls = 0

    def changed_during_commit(root, name):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise ValueError("changed during transaction")
        return actual(root, name)

    monkeypatch.setattr(owner, "local_snapshot", changed_during_commit)
    with pytest.raises(ValueError, match="changed during transaction"):
        carry_baselines(BaselineCarryRequest(report=report, **options))
    monkeypatch.setattr(owner, "local_snapshot", actual)
    assert carry_baselines(BaselineCarryRequest(report=report, **options))["carried"] == 1
    assert len(list(options["audit_dir"].glob("*/*.before.sqlite"))) == 2


def test_executor_report_receipt_drives_persisted_carry(case, monkeypatch):
    """Serialize the real guarded copy report and consume its receipt after a source move."""
    from tests.ingestion.review.test_review_action_s3_execution import (
        _FakeManagedCopyClient,
        _single_operation_approval,
        _use_client,
    )
    from ingestion.review.review_action_copy_requests import run_copy_tagging_request

    report, options, _, target_db, source_db = case
    source = "IHV_UPLOAD/_unsorted/file.tif"
    destination = "IHV/SORTED/BLOCKS/H4/file.tif"
    original = json.loads(report.read_text())["operations"][0]["verified_copy"][
        "source_identity"
    ]
    client = _FakeManagedCopyClient(
        {
            source: {
                "ContentLength": original[0],
                "ETag": original[1],
                "LastModified": datetime.fromisoformat(original[2]),
            }
        }
    )
    _use_client(monkeypatch, client)
    approval = _single_operation_approval(source, destination, size=4, source_etag="source")
    approval["approval_candidates"][0]["destination"]["bucket"] = "bucket"
    result = run_copy_tagging_request(
        approval, trigger_copy_tagging=True, execute_copy_tagging=True
    )
    assert result["operations"][0]["status"] == "moved"
    assert source not in client.objects
    receipt = result["operations"][0]["verified_copy"]
    assert receipt["source_identity"] == original
    assert receipt["destination_identity"][1] != original[1]
    report.write_text(json.dumps(result))
    options["client"] = client
    assert carry_baselines(BaselineCarryRequest(report=report, **options))["carried"] == 1
    with closing(sqlite3.connect(target_db)) as db, db:
        assert (
            json.loads(db.execute("SELECT identity FROM baseline").fetchone()[0])
            == receipt["destination_identity"]
        )


def test_parallel_identity_failure_preserves_all_prior_approvals(case, monkeypatch):
    """Concurrent remote checks must complete before any destination row is inserted."""
    import copy
    import threading
    from storage.scripts.nightly_upload import upload_baseline_carry as owner

    report, options, destination, target_db, source_db = case
    payload = json.loads(report.read_text())
    second = copy.deepcopy(payload["operations"][0])
    second["source_key"] = "IHV_UPLOAD/_unsorted/second.tif"
    second["destination_key"] = "IHV/SORTED/BLOCKS/H4/second.tif"
    second["verified_copy"].update(
        source_key=second["source_key"], destination_key=second["destination_key"]
    )
    other = destination.with_name("second.tif")
    other.write_bytes(destination.read_bytes())
    os.utime(other, ns=(destination.stat().st_mtime_ns, destination.stat().st_mtime_ns))
    with closing(sqlite3.connect(source_db)) as db, db:
        db.execute(
            "INSERT INTO baseline SELECT ?, identity, mtime FROM baseline LIMIT 1",
            ("_unsorted/second.tif",),
        )
    payload["operations"].append(second)
    report.write_text(json.dumps(payload))
    before = source_db.read_bytes()
    barrier = threading.Barrier(2, timeout=5)

    def remote_identity(client, bucket, key):
        barrier.wait()
        if key == second["destination_key"]:
            return [4, '"changed"', "2026-01-03T00:00:00+00:00"]
        return payload["operations"][0]["verified_copy"]["destination_identity"]

    monkeypatch.setattr(owner, "listed_identity", remote_identity)
    with pytest.raises(ValueError, match="Destination changed"):
        carry_baselines(BaselineCarryRequest(report=report, **options))
    assert not target_db.exists()
    assert source_db.read_bytes() == before
