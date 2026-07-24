"""Read and atomically persist direct-ODM manifests and report documents.

The batch tick, publication lifecycle, and explicit-retry command share this owner. Concurrent
ticks never reuse one temporary report filename, and all consumers enforce one JSON-object
contract.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from scripts.json_helpers import write_json


def read_object(path: Path) -> dict[str, Any]:
    """Read one JSON object report or manifest from disk.

    Args:
        path: JSON document location.

    Returns:
        Decoded JSON object.

    Raises:
        ValueError: If the decoded JSON value is not an object.
    """

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object at {path}")
    return payload


def write_object(path: Path, payload: Mapping[str, Any]) -> None:
    """Atomically replace one JSON document without sharing a temporary path.

    Args:
        path: Destination manifest or report path.
        payload: JSON-object content to persist with stable key ordering.
    """

    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temporary_file:
        temporary = Path(temporary_file.name)
    try:
        write_json(temporary, payload, create_parents=True, sort_keys=True)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


__all__ = ["read_object", "write_object"]
