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


def write_json(path: Path, payload: Any) -> None:
    """Write one JSON payload to disk with the repo's canonical formatting."""
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
