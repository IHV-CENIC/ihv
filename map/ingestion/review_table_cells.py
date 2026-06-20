"""Cell serialization helpers for map-ingestion review-table artifacts."""

from __future__ import annotations

import json
from typing import Any


def compact_json_cell(value: Any) -> str:
    """Return deterministic compact JSON for a CSV cell value.

    Args:
        value: Value to encode when truthy.

    Returns:
        A compact JSON string with sorted object keys, or an empty string for falsey values.

    Raises:
        TypeError: If ``value`` contains a truthy object that ``json.dumps`` cannot serialize.
    """

    if not value:
        return ""
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def markdown_table_cell(value: Any) -> str:
    """Return a Markdown table-safe string for one rendered cell.

    Args:
        value: Value to render in a Markdown table cell.

    Returns:
        A stripped string with line breaks flattened, pipe characters escaped, and an explicit
        blank placeholder when the value is empty.
    """

    text = str(value).replace("\n", " ").replace("|", "\\|").strip()
    return text or " "


__all__ = ["compact_json_cell", "markdown_table_cell"]
