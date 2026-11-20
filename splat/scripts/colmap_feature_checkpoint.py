"""Preserve a completed COLMAP database before validating its handoff."""

from __future__ import annotations

import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def _validate(
    database_path: Path,
    expected_images: int,
    min_verified_pairs: int,
    matcher_logs: tuple[Path, ...],
) -> None:
    """Check SQLite integrity, image feature rows, and optional verified matches."""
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

        if min_verified_pairs:
            pairs = database.execute(
                "SELECT count(*) FROM two_view_geometries WHERE rows > 0"
            ).fetchone()[0]
            if pairs < min_verified_pairs:
                raise ValueError(
                    f"Expected at least {min_verified_pairs} verified pairs, found {pairs}"
                )

    for log in matcher_logs:
        with log.open(encoding="utf-8", errors="replace") as lines:
            if any(
                "Failed to create feature matcher" in line
                or "Not enough GPU memory to match" in line
                for line in lines
            ):
                raise ValueError(f"COLMAP matcher reported failure in {log.name}")


def publish_feature_checkpoint(
    source: Path,
    destination: Path,
    expected_images: int,
    *,
    min_verified_pairs: int = 0,
    matcher_logs: tuple[Path, ...] = (),
    resume_pending: bool = False,
    hold_reason: str = "",
) -> None:
    """Save a SQLite snapshot and publish it only after it passes validation."""
    source = source.resolve()
    destination = destination.absolute()
    pending = destination.with_name(f"{destination.name}.pending")
    destination.parent.mkdir(parents=True, exist_ok=True)

    directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        if resume_pending:
            if source != pending.resolve() or not pending.is_file():
                raise ValueError("Resume requires the existing pending checkpoint as source")
        else:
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
            if hold_reason:
                raise ValueError(hold_reason)
            _validate(pending, expected_images, min_verified_pairs, matcher_logs)
        except (OSError, sqlite3.Error, ValueError) as error:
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
    parser.add_argument("--min-verified-pairs", type=int, default=0)
    parser.add_argument("--matcher-log", type=Path, action="append", default=[])
    parser.add_argument("--resume-pending", action="store_true")
    parser.add_argument("--hold-reason", default="")
    args = parser.parse_args()
    if args.expected_images < 1:
        parser.error("expected_images must be positive")
    if args.min_verified_pairs < 0:
        parser.error("min_verified_pairs must be nonnegative")
    try:
        publish_feature_checkpoint(
            args.source,
            args.destination,
            args.expected_images,
            min_verified_pairs=args.min_verified_pairs,
            matcher_logs=tuple(args.matcher_log),
            resume_pending=args.resume_pending,
            hold_reason=args.hold_reason,
        )
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"COLMAP feature checkpoint failed: {error}\n")
    print(f"COLMAP feature checkpoint ready: {args.destination}")


if __name__ == "__main__":
    main()
