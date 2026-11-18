"""Report-facing inventory helpers for sorter scan snapshots."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ingestion.sorter.scan_inventory import normalize_inventory_entry
from common.io.json_helpers import load_json_object


def inventory_counts(inventory: dict[str, dict[str, Any]]) -> dict[str, int]:
    """Count inventory entries by type.

    Args:
        inventory: Inventory mapping to summarize.

    Returns:
        Totals for entries, directories, and files.
    """

    directories = sum(1 for entry in inventory.values() if entry.get("type") == "directory")
    files = sum(1 for entry in inventory.values() if entry.get("type") == "file")
    return {
        "entries": len(inventory),
        "directories": directories,
        "files": files,
    }


def build_inventory_tree(inventory: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build a nested tree view from an inventory mapping.

    Args:
        inventory: Inventory mapping to transform.

    Returns:
        The root node of the inventory tree.
    """

    nodes: dict[str, dict[str, Any]] = {
        "": {
            "name": ".",
            "path": "",
            "type": "directory",
            "children": [],
        }
    }

    def ensure_directory(rel_path: str) -> dict[str, Any]:
        """Return the virtual-tree node for ``rel_path``, creating parents as needed."""

        key = rel_path.strip("/")
        node = nodes.get(key)
        if node is not None:
            return node

        parent_rel = str(Path(key).parent)
        if parent_rel == ".":
            parent_rel = ""
        parent_node = ensure_directory(parent_rel)
        node = {
            "name": Path(key).name,
            "path": key,
            "type": "directory",
            "children": [],
        }
        parent_node["children"].append(node)
        nodes[key] = node
        return node

    for rel_path, entry in sorted(
        inventory.items(),
        key=lambda item: (item[0].count("/"), item[0]),
    ):
        parent_rel = str(Path(rel_path).parent)
        if parent_rel == ".":
            parent_rel = ""
        parent_node = ensure_directory(parent_rel)

        if entry.get("type") == "directory":
            ensure_directory(rel_path)
            continue

        parent_node["children"].append(
            {
                "name": Path(rel_path).name,
                "path": rel_path,
                "type": "file",
                "size": entry.get("size"),
                "modified": entry.get("modified"),
                "etag": entry.get("etag"),
            }
        )

    def sort_children(node: dict[str, Any]) -> None:
        """Recursively sort a node's children with directories before files."""

        children = node.get("children")
        if not isinstance(children, list):
            return
        children.sort(
            key=lambda child: (
                0 if child.get("type") == "directory" else 1,
                child.get("name") or "",
            )
        )
        for child in children:
            sort_children(child)

    root = nodes[""]
    sort_children(root)
    return root


def load_json_report(report_path: Path | None) -> dict[str, Any] | None:
    """Load a JSON report payload if the file exists.

    Args:
        report_path: Path to the JSON report, or ``None``.

    Returns:
        The parsed JSON object, or ``None`` when no report is available.

    Raises:
        RuntimeError: If the JSON payload is not an object.
    """

    if report_path is None or not report_path.exists():
        return None
    try:
        return load_json_object(report_path)
    except json.JSONDecodeError:
        raise
    except ValueError as error:
        raise RuntimeError(f"JSON report must be an object: {report_path}") from error


def diff_inventory(
    previous_inventory: dict[str, Any] | None,
    current_inventory: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Diff two inventory snapshots.

    Args:
        previous_inventory: Previous persisted inventory mapping.
        current_inventory: Current inventory mapping.

    Returns:
        Added, changed, and deleted inventory entries.
    """

    previous_entries_raw = previous_inventory if isinstance(previous_inventory, dict) else {}
    previous_entries = {
        path: normalize_inventory_entry(entry)
        for path, entry in previous_entries_raw.items()
        if isinstance(path, str) and isinstance(entry, dict)
    }

    added: list[dict[str, Any]] = []
    changed: list[dict[str, Any]] = []
    deleted: list[dict[str, Any]] = []

    for path, current in sorted(current_inventory.items()):
        previous = previous_entries.get(path)
        if previous is None:
            added.append({"path": path, "type": current.get("type"), "current": current})
            continue
        if previous.get("signature") != current.get("signature"):
            changed.append(
                {
                    "path": path,
                    "type": current.get("type") or previous.get("type"),
                    "previous": previous,
                    "current": current,
                }
            )

    for path, previous in sorted(previous_entries.items()):
        if path not in current_inventory:
            deleted.append({"path": path, "type": previous.get("type"), "previous": previous})

    return {
        "added": added,
        "changed": changed,
        "deleted": deleted,
    }


def describe_inventory_change(change: dict[str, Any]) -> str:
    """Describe the changed fields for one inventory diff entry.

    Args:
        change: A diff entry from :func:`diff_inventory`.

    Returns:
        A human-readable summary of the changed metadata.
    """

    current_value = change.get("current")
    previous_value = change.get("previous")
    current = current_value if isinstance(current_value, dict) else {}
    previous = previous_value if isinstance(previous_value, dict) else {}
    details: list[str] = []
    for key in ("size", "modified", "etag"):
        before = previous.get(key)
        after = current.get(key)
        if before != after:
            details.append(f"{key}: {before} -> {after}")
    if not details:
        details.append("metadata changed")
    return "; ".join(details)
