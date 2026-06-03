"""Shared JSON-loading helpers for repo-level scripts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_json_object(path: Path) -> dict[str, Any]:
    """Load an object-shaped JSON file from disk.

    Args:
        path: JSON file path to read.

    Returns:
        The parsed JSON payload.

    Raises:
        ValueError: If the JSON payload is not an object.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected object JSON in {path}")
    return payload


def load_json_object_if_exists(path: Path) -> dict[str, Any] | None:
    """Load one object-shaped JSON file when it exists on disk."""
    if not path.exists():
        return None
    return load_json_object(path)


def load_json_records(directory: Path) -> list[dict[str, Any]]:
    """Load object-shaped JSON files from one directory in stable filename order."""
    if not directory.exists():
        return []
    return [load_json_object(path) for path in sorted(directory.glob("*.json"))]


def write_json(
    path: Path,
    payload: Any,
    *,
    create_parents: bool = False,
    sort_keys: bool = False,
) -> None:
    """Write one JSON payload to disk with the repo's canonical formatting."""
    if create_parents:
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=sort_keys) + "\n",
        encoding="utf-8",
    )
