"""Keep bulk feature binding exact across native layouts and rejected corruption."""

from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import struct

import pytest

from ingestion.workflows.splat_feature_binding import verify_raw_database


def fixture(root: Path, cols: int = 4, rows: int = 3) -> tuple[Path, bytes]:
    """Write native binary records and database features with a known proof stream."""
    (root / "cameras.bin").write_bytes(
        struct.pack("<QiiQQ8d", 1, 7, 4, 640, 480, 110, 120, 320, 240, 0, 0, 0, 0)
    )
    coordinates = [(float(i) + 0.25, -float(i) - 0.5) for i in range(rows)]
    name = b"capture.jpg"
    header = struct.pack("<IIQ", 13, 7, rows) + name + b"\0"
    observations = b"".join(struct.pack("<ddQ", x, y, 2**64 - 1) for x, y in coordinates)
    (root / "images.bin").write_bytes(
        struct.pack("<QIdddddddI", 1, 13, 1, 0, 0, 0, 0, 0, 0, 7)
        + name
        + b"\0"
        + struct.pack("<Q", rows)
        + observations
    )
    db_path = root / "input.db"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.executescript(
            "CREATE TABLE cameras(camera_id INT,model INT,width INT,height INT);"
            "CREATE TABLE images(image_id INT,name TEXT,camera_id INT);"
            "CREATE TABLE keypoints(image_id INT,rows INT,cols INT,data BLOB);"
        )
        db.execute("INSERT INTO cameras VALUES(7,4,640,480)")
        db.execute("INSERT INTO images VALUES(13,'capture.jpg',7)")
        features = b"".join(
            struct.pack("<" + "f" * cols, x, y, *([0] * (cols - 2))) for x, y in coordinates
        )
        db.execute("INSERT INTO keypoints VALUES(13,?,?,?)", (rows, cols, features))
    stream = header + b"".join(struct.pack("<dd", x, y) for x, y in coordinates)
    return db_path, stream


@pytest.mark.parametrize("cols", [2, 4, 6])
@pytest.mark.parametrize("rows", [0, 3, 65539])
def test_binding_preserves_order_and_exact_proof_across_chunks(tmp_path, cols, rows):
    """Bulk comparison must retain the original all-feature digest and row counts."""
    database, stream = fixture(tmp_path, cols, rows)
    result = verify_raw_database(tmp_path, database)
    assert result["identity_xy_sha256"] == hashlib.sha256(stream).hexdigest()
    assert result["point2D_rows"] == rows
    assert result["registered_images"] == 1
    assert result["active_camera_ids"] == [7]


@pytest.mark.parametrize(
    "corruption",
    [
        "reorder",
        "coordinate",
        "nan",
        "name",
        "camera",
        "layout",
        "missing",
        "truncate",
        "tail",
    ],
)
def test_binding_rejects_corrupt_handoffs(tmp_path, corruption):
    """Reject changes to source identity, layout, coordinates and binary structure."""
    database, _ = fixture(tmp_path)
    with closing(sqlite3.connect(database)) as db, db:
        if corruption in ("reorder", "coordinate", "nan"):
            blob = db.execute("SELECT data FROM keypoints").fetchone()[0]
            if corruption == "reorder":
                blob = blob[16:] + blob[:16]
            else:
                blob = struct.pack("<f", float("nan") if corruption == "nan" else 9) + blob[4:]
            db.execute("UPDATE keypoints SET data=?", (blob,))
        elif corruption == "name":
            db.execute("UPDATE images SET name='other.jpg'")
        elif corruption == "camera":
            db.execute("UPDATE cameras SET model=1")
        elif corruption == "layout":
            db.execute("UPDATE keypoints SET cols=3")
        elif corruption == "missing":
            db.execute("DELETE FROM keypoints")
        else:
            image = tmp_path / "images.bin"
            raw = image.read_bytes()
            image.write_bytes(raw[:-1] if corruption == "truncate" else raw + b"x")
    with pytest.raises(ValueError):
        verify_raw_database(tmp_path, database)


def test_last_row_after_chunk_boundary_is_checked(tmp_path):
    """The final chunk must reject a changed feature, even after valid earlier chunks."""
    database, _ = fixture(tmp_path, rows=65539)
    with closing(sqlite3.connect(database)) as db, db:
        blob = db.execute("SELECT data FROM keypoints").fetchone()[0]
        db.execute("UPDATE keypoints SET data=?", (blob[:-16] + bytes(16),))
    with pytest.raises(ValueError, match="coordinates differ"):
        verify_raw_database(tmp_path, database)


def test_signed_zero_preserves_native_hash_bytes(tmp_path):
    """Numeric equality with database zero must not normalize signed native zero."""
    database, _ = fixture(tmp_path, cols=2, rows=1)
    image = tmp_path / "images.bin"
    raw = image.read_bytes()
    xy = struct.pack("<dd", -0.0, 0.0)
    image.write_bytes(raw[:-24] + xy + raw[-8:])
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE keypoints SET data=?", (struct.pack("<ff", 0, 0),))
    header = struct.pack("<IIQ", 13, 7, 1) + b"capture.jpg\0"
    assert (
        verify_raw_database(tmp_path, database)["identity_xy_sha256"]
        == hashlib.sha256(header + xy).hexdigest()
    )


def test_native_sub_float32_change_and_nonfinite_values_are_rejected(tmp_path):
    """Float conversion must not hide precision changes or nonfinite native coordinates."""
    database, _ = fixture(tmp_path, rows=1)
    image = tmp_path / "images.bin"
    raw = image.read_bytes()
    for value in [0.25 + 1e-12, float("inf"), float("nan")]:
        image.write_bytes(raw[:-24] + struct.pack("<d", value) + raw[-16:])
        with pytest.raises(ValueError, match="coordinates differ"):
            verify_raw_database(tmp_path, database)


def test_multiple_images_preserve_file_order_and_feature_identity(tmp_path):
    """The proof must retain image-file order even when image IDs are unsorted."""
    database, stream = fixture(tmp_path)
    image = tmp_path / "images.bin"
    record = image.read_bytes()[8:]
    second = struct.pack("<I", 5) + record[4:]
    second = second.replace(b"capture.jpg\0", b"next.jpg\0")
    image.write_bytes(struct.pack("<Q", 2) + record + second)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("INSERT INTO images VALUES(5,'next.jpg',7)")
        db.execute(
            "INSERT INTO keypoints SELECT 5,rows,cols,data FROM keypoints WHERE image_id=13"
        )
    expected = stream + struct.pack("<IIQ", 5, 7, 3) + b"next.jpg\0" + stream[28:]
    result = verify_raw_database(tmp_path, database)
    assert result["registered_images"] == 2 and result["point2D_rows"] == 6
    assert result["identity_xy_sha256"] == hashlib.sha256(expected).hexdigest()


@pytest.mark.parametrize("model,count", [(0, 3), (1, 4), (2, 4), (4, 8)])
def test_supported_camera_layouts_remain_bound(tmp_path, model, count):
    """Feature binding accepts each camera layout used by the independent audit."""
    database, _ = fixture(tmp_path)
    (tmp_path / "cameras.bin").write_bytes(
        struct.pack("<QiiQQ" + "d" * count, 1, 7, model, 640, 480, *([1.0] * count))
    )
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE cameras SET model=?", (model,))
    assert verify_raw_database(tmp_path, database)["point2D_rows"] == 3
