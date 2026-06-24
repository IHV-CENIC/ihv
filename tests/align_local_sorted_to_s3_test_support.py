"""Shared imports for local sorted-storage alignment tests."""

from __future__ import annotations

from pathlib import Path
import sys


SCRIPT_DIR = Path(__file__).resolve().parents[1] / "storage" / "scripts"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from align_local_sorted_to_s3_inventory import ObjectEntry  # noqa: E402


def object_entry(relative_path: str, size: int = 10) -> ObjectEntry:
    """Build a local or S3 object entry for alignment tests."""

    return ObjectEntry(relative_path, size)
