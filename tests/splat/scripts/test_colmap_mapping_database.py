"""Check the mapping-only handoff without changing the full feature database."""

from contextlib import closing
from pathlib import Path
import sqlite3

import pytest

from splat.scripts.colmap_mapping_database import compact_database


def source_database(path: Path) -> None:
    """Write the six native tables and one extra table with distinct SQLite value types."""
    with closing(sqlite3.connect(path)) as source, source:
        source.executescript("""
            PRAGMA user_version=12;
            PRAGMA application_id=107;
            CREATE TABLE cameras (camera_id INTEGER PRIMARY KEY);
            CREATE TABLE images (
                image_id INTEGER PRIMARY KEY, camera_id INTEGER REFERENCES cameras
            );
            CREATE TABLE keypoints (image_id INTEGER PRIMARY KEY REFERENCES images, data BLOB);
            CREATE TABLE descriptors (
                image_id INTEGER PRIMARY KEY REFERENCES images, data BLOB
            );
            CREATE TABLE matches (pair_id INTEGER PRIMARY KEY, data BLOB);
            CREATE TABLE two_view_geometries (pair_id INTEGER PRIMARY KEY, data BLOB);
            CREATE TABLE "extra values" (number REAL, text TEXT, note TEXT);
            CREATE INDEX image_camera ON images(camera_id);
            INSERT INTO cameras VALUES (1);
            INSERT INTO images VALUES (2, 1), (1, 1);
            INSERT INTO keypoints VALUES (2, X'00'), (1, X'FF');
            INSERT INTO descriptors VALUES (2, X'01'), (1, X'02');
            INSERT INTO matches VALUES (1, X'03');
            INSERT INTO two_view_geometries VALUES (1, X'04');
            INSERT INTO "extra values" VALUES (0.625, 'café', NULL);
        """)


def test_compact_preserves_mapping_rows_schema_and_source(tmp_path):
    """Copy the mapping rows and schema exactly, empty omitted tables, and keep the source."""
    source, compact = tmp_path / "matched.db", tmp_path / "mapping.db"
    source_database(source)
    original = source.read_bytes()
    receipt = compact_database(source, compact)
    assert source.read_bytes() == original
    assert receipt["status"] == "mapping_only_database_all_required_tables_identical"
    assert receipt["omitted_tables"] == ["descriptors", "matches"]
    assert receipt["tables"]["images"]["rows"] == receipt["tables"]["keypoints"]["rows"] == 2
    assert receipt["tables"]["two_view_geometries"]["rows"] == 1
    assert receipt["tables"]["extra values"]["rows"] == 1
    with closing(sqlite3.connect(compact)) as output:
        assert output.execute("PRAGMA quick_check").fetchall() == [("ok",)]
        assert output.execute("PRAGMA foreign_key_check").fetchall() == []
        assert output.execute("PRAGMA user_version").fetchone() == (12,)
        assert output.execute("PRAGMA application_id").fetchone() == (107,)
        assert output.execute("SELECT count(*) FROM descriptors").fetchone() == (0,)
        assert output.execute("SELECT count(*) FROM matches").fetchone() == (0,)
        assert output.execute("SELECT data FROM two_view_geometries").fetchone() == (b"\x04",)
        assert output.execute('SELECT * FROM "extra values"').fetchone() == (
            0.625,
            "café",
            None,
        )
        assert [entry[1] for entry in output.execute("PRAGMA index_list(images)")] == [
            "image_camera"
        ]


@pytest.mark.parametrize("sidecar", ["-wal", "-journal"])
def test_compact_rejects_uncheckpointed_input(tmp_path, sidecar):
    """Reject a source with a nonempty WAL or journal file and publish no output."""
    source, compact = tmp_path / "matched.db", tmp_path / "mapping.db"
    source_database(source)
    source.with_name(source.name + sidecar).write_bytes(b"active journal")
    with pytest.raises(ValueError, match="transactional snapshot"):
        compact_database(source, compact)
    assert not compact.exists()


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_destination_sidecar_is_preserved_when_output_is_absent(tmp_path, suffix):
    """Refuse to publish beside an existing SQLite sidecar file and keep that file."""
    source, compact = tmp_path / "matched.db", tmp_path / "mapping.db"
    source_database(source)
    sidecar = compact.with_name(compact.name + suffix)
    sidecar.write_bytes(b"existing SQLite sidecar")
    with pytest.raises(FileExistsError):
        compact_database(source, compact)
    assert sidecar.read_bytes() == b"existing SQLite sidecar"
    assert not compact.exists()


def test_failed_validation_and_name_collision_preserve_existing_data(tmp_path):
    """Leave no output when mapping rows are missing, and never replace an existing output."""
    source, compact = tmp_path / "matched.db", tmp_path / "mapping.db"
    source_database(source)
    with closing(sqlite3.connect(source)) as connection, connection:
        connection.execute("DELETE FROM two_view_geometries")
    with pytest.raises(ValueError, match="mapping rows"):
        compact_database(source, compact)
    assert not compact.exists()
    assert sorted(path.name for path in tmp_path.iterdir()) == ["matched.db"]

    compact.write_bytes(b"old output")
    with pytest.raises(FileExistsError):
        compact_database(source, compact)
    assert compact.read_bytes() == b"old output"
