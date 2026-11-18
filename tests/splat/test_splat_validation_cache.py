"""Verify exact-input receipt reuse, invalidation and failed-validation behavior."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import hashlib
from pathlib import Path
import sqlite3
import struct

import pytest

from ingestion.workflows import splat_geometry
from ingestion.workflows.splat_validation_cache import validate_features, validate_geometry


def fixture(root: Path):
    """Create a valid native model with one track and an untriangulated feature."""
    model = root / "model"
    model.mkdir()
    (model / "cameras.bin").write_bytes(
        struct.pack("<QiiQQ4d", 1, 1, 1, 640, 480, 100, 100, 320, 240)
    )
    (model / "images.bin").write_bytes(
        struct.pack("<QIdddddddI", 1, 7, 1, 0, 0, 0, 0, 0, 0, 1)
        + b"fixture.jpg\0"
        + struct.pack("<QddQddQ", 2, 330, 260, 5, 0, 0, 2**64 - 1)
    )
    (model / "points3D.bin").write_bytes(
        struct.pack("<QQdddBBBdQII", 1, 5, 1, 2, 10, 2, 3, 4, 9999, 1, 7, 0)
    )
    database = root / "mapping.db"
    with closing(sqlite3.connect(database)) as db, db:
        db.executescript(
            "CREATE TABLE cameras(camera_id INT,model INT,width INT,height INT);"
            "CREATE TABLE images(image_id INT,name TEXT,camera_id INT);"
            "CREATE TABLE keypoints(image_id INT,rows INT,cols INT,data BLOB);"
        )
        db.execute("INSERT INTO cameras VALUES(1,1,640,480)")
        db.execute("INSERT INTO images VALUES(7,'fixture.jpg',1)")
        db.execute(
            "INSERT INTO keypoints VALUES(7,2,2,?)", (struct.pack("<4f", 330, 260, 0, 0),)
        )
    return model, database, root / "receipts", {"version": 1, "all_observations": True}


def test_exact_inputs_reuse_both_receipts_and_force_checks_changed_output(
    tmp_path, monkeypatch
):
    """The same public validation seam must skip work only for exact accepted receipts."""
    model, database, cache, policy = fixture(tmp_path)
    first = validate_geometry(model, cache, policy)
    binding = validate_features(model, database, cache, policy)
    assert not first["evidence"]["cache_hit"]
    original = splat_geometry.audit

    def must_not_run(*args):
        raise RuntimeError("Unexpected repeated audit")

    monkeypatch.setattr(splat_geometry, "audit", must_not_run)
    reused = validate_geometry(model, cache, policy)
    assert reused["result"] == first["result"]
    assert reused["evidence"]["cache_hit"]
    assert validate_features(model, database, cache, policy)["result"] == binding["result"]
    with pytest.raises(RuntimeError, match="repeated audit"):
        validate_geometry(model, cache, policy, force=True)
    monkeypatch.setattr(splat_geometry, "audit", original)
    assert not validate_geometry(model, cache, policy, force=True)["evidence"]["cache_hit"]


@pytest.mark.parametrize(
    "change", ["model", "optional_model", "database", "policy", "validator"]
)
def test_receipt_identity_invalidates_on_each_dependency(tmp_path, monkeypatch, change):
    """Hash changes must prevent reuse even when the underlying check still passes."""
    from ingestion.workflows import splat_validation_cache as module

    model, database, cache, policy = fixture(tmp_path)
    before = validate_features(model, database, cache, policy)
    if change == "model":
        path = model / "points3D.bin"
        data = bytearray(path.read_bytes())
        data[40] ^= 1
        path.write_bytes(data)
    elif change == "optional_model":
        (model / "rigs.bin").write_bytes(struct.pack("<Q", 0))
    elif change == "database":
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("CREATE TABLE metadata(value TEXT)")
    elif change == "policy":
        policy["version"] = 2
    else:
        original = module._validator_fingerprints
        monkeypatch.setattr(
            module, "_validator_fingerprints", lambda: {**original(), "revision": "new"}
        )
    after = validate_features(model, database, cache, policy)
    assert not after["evidence"]["cache_hit"]
    assert after["evidence"]["key"] != before["evidence"]["key"]


@pytest.mark.parametrize("corrupt", ["truncated", "result", "identity"])
def test_corrupt_receipts_trigger_fresh_validation(tmp_path, corrupt):
    """Never treat damaged receipt data as a successful input audit."""
    model, _, cache, policy = fixture(tmp_path)
    before = validate_geometry(model, cache, policy)
    path = cache / (before["evidence"]["key"] + ".json")
    receipt = json.loads(path.read_text())
    if corrupt == "truncated":
        path.write_text("{")
    else:
        receipt["result" if corrupt == "result" else "identity"]["changed"] = True
        path.write_text(json.dumps(receipt))
    after = validate_geometry(model, cache, policy)
    assert not after["evidence"]["cache_hit"]
    assert after["evidence"]["reason"] == "invalid_receipt"
    assert (
        after["result"]["track_structure_sha256"] == before["result"]["track_structure_sha256"]
    )


def test_failed_validation_and_mid_check_mutation_never_publish_receipts(
    tmp_path, monkeypatch
):
    """A broken track or an input change during checking cannot seed the cache."""
    model, _, cache, policy = fixture(tmp_path)
    original = splat_geometry.audit

    def mutate(path):
        result = original(path)
        points = path / "points3D.bin"
        data = bytearray(points.read_bytes())
        data[40] ^= 1
        points.write_bytes(data)
        return result

    monkeypatch.setattr(splat_geometry, "audit", mutate)
    with pytest.raises(ValueError, match="changed"):
        validate_geometry(model, cache, policy)
    assert not list(cache.glob("*.json"))


def test_concurrent_publication_retains_one_complete_reusable_receipt(tmp_path):
    """Independent writers must publish complete receipts without shared temporary names."""
    model, _, cache, policy = fixture(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(
            workers.map(lambda _: validate_geometry(model, cache, policy), range(4))
        )
    assert len({r["evidence"]["key"] for r in results}) == 1
    assert validate_geometry(model, cache, policy)["evidence"]["cache_hit"]


def test_unavailable_cache_does_not_discard_completed_validation(tmp_path):
    """An optional receipt-write failure must remain explicit and retain fresh results."""
    model, _, cache, policy = fixture(tmp_path)
    cache.write_text("not a directory")
    result = validate_geometry(model, cache, policy)
    assert result["result"]["radial_pixel_rms"] == 0
    assert result["evidence"]["publication_error"]["type"] == "FileExistsError"


def test_broken_track_never_creates_a_receipt(tmp_path):
    """Failure during the actual audit must remain a failure with no cached success."""
    model, _, cache, policy = fixture(tmp_path)
    points = model / "points3D.bin"
    data = bytearray(points.read_bytes())
    struct.pack_into("<I", data, len(data) - 4, 1)
    points.write_bytes(data)
    with pytest.raises(AssertionError):
        validate_geometry(model, cache, policy)
    assert not list(cache.glob("*.json"))


def test_backend_binary_changes_invalidate_feature_receipts(tmp_path, monkeypatch):
    """The effective compiled artifact is part of validator identity, beyond source code."""
    model, database, cache, policy = fixture(tmp_path)
    library = tmp_path / "projection.so"
    library.write_bytes(b"first binary")
    monkeypatch.setenv("SPLAT_PROJECTION_LIBRARY", str(library))
    first = validate_features(model, database, cache, policy)
    library.write_bytes(b"changed binary")
    second = validate_features(model, database, cache, policy)
    assert first["evidence"]["key"] != second["evidence"]["key"]
    assert not second["evidence"]["cache_hit"]


def test_replaced_qualified_binary_rejects_even_an_existing_cache_entry(tmp_path, monkeypatch):
    """Cache hits must retain the qualified-artifact admission check."""
    model, database, cache, policy = fixture(tmp_path)
    library = tmp_path / "projection.so"
    library.write_bytes(b"qualified bytes")
    monkeypatch.setenv("SPLAT_PROJECTION_LIBRARY", str(library))
    monkeypatch.setenv(
        "SPLAT_PROJECTION_SHA256", hashlib.sha256(library.read_bytes()).hexdigest()
    )
    validate_features(model, database, cache, policy)
    library.write_bytes(b"replacement bytes")
    with pytest.raises(ValueError, match="qualified binary"):
        validate_features(model, database, cache, policy)
