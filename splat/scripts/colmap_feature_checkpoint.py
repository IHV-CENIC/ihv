"""Preserve a completed COLMAP feature database before validating its handoff."""

from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def _validate(database_path: Path, expected_images: int) -> None:
    """Check SQLite integrity and the feature rows for every image."""
    with closing(
        sqlite3.connect(f"{database_path.as_uri()}?mode=ro&immutable=1", uri=True)
    ) as database:
        if database.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
        image_count = database.execute("SELECT count(*) FROM images").fetchone()[0]
        if image_count != expected_images:
            raise ValueError(f"Expected {expected_images} images, found {image_count}")
        for table in ("keypoints", "descriptors"):
            if database.execute(f"SELECT count(*) FROM {table}").fetchone()[0] != image_count:
                raise ValueError(f"Feature rows are incomplete in {table}")
        incomplete = database.execute(
            """
            SELECT images.image_id
            FROM images
            LEFT JOIN keypoints USING (image_id)
            LEFT JOIN descriptors USING (image_id)
            WHERE keypoints.rows IS NULL OR descriptors.rows IS NULL
                  OR keypoints.rows != descriptors.rows OR keypoints.rows < 0
            LIMIT 1
            """
        ).fetchone()
        if incomplete:
            raise ValueError(f"Feature rows are incomplete for image ID {incomplete[0]}")


def publish_feature_checkpoint(source: Path, destination: Path, expected_images: int) -> None:
    """Save a SQLite snapshot and publish it only after it passes validation."""
    source = source.resolve()
    destination = destination.absolute()
    pending = destination.with_name(f"{destination.name}.pending")
    destination.parent.mkdir(parents=True, exist_ok=True)

    directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix=".features-"
        ) as staged:
            with (
                closing(sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)) as raw,
                closing(sqlite3.connect(staged.name)) as snapshot,
            ):
                raw.backup(snapshot)
            os.fsync(staged.fileno())
            os.link(staged.name, pending)
            os.fsync(directory)

        try:
            _validate(pending, expected_images)
        except (sqlite3.Error, ValueError) as error:
            raise ValueError(f"{error}. Saved database at {pending}") from error

        try:
            os.link(pending, destination)
        except FileExistsError:
            pending.unlink()
            os.fsync(directory)
            raise
        os.fsync(directory)
        pending.unlink()
        os.fsync(directory)
    finally:
        os.close(directory)


def main() -> None:
    """Publish a feature checkpoint from the COLMAP worker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("expected_images", type=int)
    args = parser.parse_args()
    if args.expected_images < 1:
        parser.error("expected_images must be positive")
    try:
        publish_feature_checkpoint(args.source, args.destination, args.expected_images)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"COLMAP feature checkpoint failed: {error}\n")
    print(f"COLMAP feature checkpoint ready: {args.destination}")


if __name__ == "__main__":
    main()
