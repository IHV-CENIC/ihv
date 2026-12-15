"""Fetch report artifacts for the backup pre-upload reconcile CLI.

This module owns local and direct-rclone report access. The CLI coordinates the run, while
the unsorted-source and sorted-prefix modules apply the resulting local reconciliation plans.
"""

from __future__ import annotations

from pathlib import Path
import sys

from storage.scripts.preupload.preupload_reconcile_rclone import (
    is_remote_uri as _is_remote_uri,
)
from storage.scripts.preupload.preupload_reconcile_rclone import (
    normalize_report_uri as _normalize_report_uri,
)
from storage.scripts.preupload.preupload_reconcile_rclone import run_command as _run_command


def fetch_report(
    uri: str,
    destination: Path,
    *,
    required: bool,
    rclone_bin: str,
) -> Path | None:
    """Fetch one local or remote report artifact for a reconcile run.

    Args:
        uri: Local path, rclone URI, or ``s3://`` URI to fetch.
        destination: Work-directory path for a remote report copy.
        required: Whether missing or failed fetches should raise an error.
        rclone_bin: Executable used for remote copies.

    Returns:
        A readable report path, or ``None`` for an unavailable optional report.

    Raises:
        RuntimeError: If a required remote fetch fails or produces no file.
    """

    if not uri:
        return None
    source = _normalize_report_uri(uri)
    if _is_remote_uri(source):
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination.unlink()
        try:
            _run_command([rclone_bin, "copyto", source, str(destination)])
        except RuntimeError:
            if required:
                raise
            print(f"WARNING: could not fetch optional report: {source}", file=sys.stderr)
            return None
        if destination.exists():
            return destination
        if required:
            raise RuntimeError(f"required report was not fetched: {source}")
        print(f"WARNING: optional report not found: {source}", file=sys.stderr)
        return None
    path = Path(source).expanduser()
    if path.exists():
        return path
    if required:
        raise RuntimeError(f"required report not found: {path}")
    return None


__all__ = ["fetch_report"]
