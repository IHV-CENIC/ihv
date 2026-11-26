"""Derive a COLMAP mapping database from an immutable, checkpointed feature database."""

from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
import tempfile
from typing import TypedDict


_OMITTED = frozenset({"descriptors", "matches"})
_REQUIRED = _OMITTED | {"cameras", "images", "keypoints", "two_view_geometries"}
_SCOPE = (
    "For reconstruction only. Original features/raw matches remain in the source database; "
    "do not use this derived database for feature extraction or matching."
)


class TableFingerprint(TypedDict):
    """Exact row count and digest for one retained table."""

    rows: int
    sha256: str


class MappingReceipt(TypedDict):
    """Proof of the reconstruction-only handoff."""

    status: str
    source_bytes: int
    output_bytes: int
    omitted_tables: list[str]
    tables: dict[str, TableFingerprint]
    scope: str


def _identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _fingerprint(connection: sqlite3.Connection, schema: str, table: str) -> TableFingerprint:
    quoted = _identifier(table)
    columns = connection.execute(f"PRAGMA {schema}.table_info({quoted})").fetchall()
    keys = [_identifier(row[1]) for row in sorted(columns, key=lambda row: row[5]) if row[5]]
    order = ",".join(keys) if keys else "rowid"
    checksum = hashlib.sha256()
    count = 0
    for row in connection.execute(f"SELECT * FROM {schema}.{quoted} ORDER BY {order}"):
        count += 1
        for value in row:
            if value is None:
                tag, payload = b"n", b""
            elif isinstance(value, bytes):
                tag, payload = b"b", value
            elif isinstance(value, int):
                tag, payload = b"i", str(value).encode()
            elif isinstance(value, float):
                tag, payload = b"f", struct.pack("<d", value)
            else:
                tag, payload = b"s", value.encode("utf-8")
            checksum.update(tag + struct.pack("<Q", len(payload)) + payload)
    return {"rows": count, "sha256": checksum.hexdigest()}


def _source_identity(source: Path) -> tuple[int, ...]:
    for suffix in ("-wal", "-journal"):
        sidecar = source.with_name(source.name + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("Nonempty journal requires a transactional snapshot")
    state = source.stat()
    return state.st_dev, state.st_ino, state.st_size, state.st_mtime_ns, state.st_ctime_ns


def _require_unused_destination(destination: Path) -> None:
    for suffix in ("", "-journal", "-wal", "-shm"):
        path = destination.with_name(destination.name + suffix)
        if os.path.lexists(path):
            raise FileExistsError(path)


def _copy_mapping_tables(source: Path, staged: Path) -> dict[str, TableFingerprint]:
    with closing(sqlite3.connect(staged, uri=True)) as connection, connection:
        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute(
            "ATTACH DATABASE ? AS original", (f"{source.as_uri()}?mode=ro&immutable=1",)
        )
        schemas = connection.execute(
            "SELECT type,name,sql FROM original.sqlite_master "
            "WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY type DESC,name"
        ).fetchall()
        tables = {name: sql for kind, name, sql in schemas if kind == "table"}
        if not _REQUIRED.issubset(tables):
            raise ValueError("Source is missing required COLMAP tables")
        for sql in tables.values():
            connection.execute(sql)
        for name in tables:
            if name in _OMITTED:
                continue
            quoted = _identifier(name)
            connection.execute(f"INSERT INTO main.{quoted} SELECT * FROM original.{quoted}")
        for kind, _, sql in schemas:
            if kind != "table":
                connection.execute(sql)
        for key in ("user_version", "application_id"):
            value = int(connection.execute(f"PRAGMA original.{key}").fetchone()[0])
            connection.execute(f"PRAGMA main.{key}={value}")
        if connection.execute("PRAGMA main.quick_check").fetchall() != [("ok",)]:
            raise ValueError("Mapping database failed its integrity check")
        if connection.execute("PRAGMA main.foreign_key_check").fetchone() is not None:
            raise ValueError("Mapping database failed its foreign key check")

        fingerprints = {}
        for name in tables:
            copied = _fingerprint(connection, "main", name)
            if name in _OMITTED:
                if copied["rows"]:
                    raise ValueError(f"Mapping database unexpectedly contains rows in {name}")
            else:
                if copied != _fingerprint(connection, "original", name):
                    raise ValueError(f"Mapping table changed during copy: {name}")
                fingerprints[name] = copied
        images = fingerprints["images"]["rows"]
        if not images or images != fingerprints["keypoints"]["rows"]:
            raise ValueError("Image and keypoint mapping rows are incomplete")
        if not fingerprints["two_view_geometries"]["rows"]:
            raise ValueError("Verified pair mapping rows are missing")
        return fingerprints


def compact_database(source: Path | str, destination: Path | str) -> MappingReceipt:
    """Publish verified reconstruction tables and keep the full source unchanged.

    The caller supplies a stable SQLite source and an unused destination file path.
    Descriptor and raw-match schemas remain with empty tables in the new database.
    """
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    _require_unused_destination(destination)
    before = _source_identity(source)
    with tempfile.TemporaryDirectory(
        prefix=".colmap-mapping-", dir=destination.parent
    ) as scratch:
        staged = Path(scratch) / "mapping.db"
        tables = _copy_mapping_tables(source, staged)
        with staged.open("rb") as complete:
            os.fsync(complete.fileno())
        if _source_identity(source) != before:
            raise ValueError("Source changed during mapping database creation")
        _require_unused_destination(destination)
        os.link(staged, destination)
        directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return {
            "status": "mapping_only_database_all_required_tables_identical",
            "source_bytes": before[2],
            "output_bytes": staged.stat().st_size,
            "omitted_tables": sorted(_OMITTED),
            "tables": tables,
            "scope": _SCOPE,
        }


def main() -> int:
    """Write the mapping database and report its verified table fingerprints."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    try:
        receipt = compact_database(arguments.source, arguments.destination)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
