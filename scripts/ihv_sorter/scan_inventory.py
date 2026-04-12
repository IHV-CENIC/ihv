"""Inventory and persisted-report helpers for the unsorted-media sorter."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from ihv_sorter.models import S3Context


def inventory_entry_signature(entry: dict[str, Any]) -> str:
    parts = [str(entry.get("type") or "")]
    for key in ("size", "modified", "etag"):
        value = entry.get(key)
        parts.append("" if value is None else str(value))
    return ":".join(parts)


def normalize_inventory_entry(entry: dict[str, Any]) -> dict[str, Any]:
    normalized = {
        "path": str(entry.get("path") or "").strip("/"),
        "type": str(entry.get("type") or ""),
        "size": entry.get("size"),
        "modified": entry.get("modified"),
        "etag": entry.get("etag"),
    }
    normalized["signature"] = inventory_entry_signature(normalized)
    return normalized


def build_local_inventory(
    unsorted_root: Path,
    *,
    iso_utc_from_mtime: Any,
) -> dict[str, dict[str, Any]]:
    inventory: dict[str, dict[str, Any]] = {}

    for dirpath, dirnames, filenames in os.walk(unsorted_root):
        current_dir = Path(dirpath)
        if current_dir != unsorted_root:
            rel_dir = current_dir.relative_to(unsorted_root).as_posix()
        else:
            rel_dir = ""
        if rel_dir:
            dir_stat = current_dir.stat()
            inventory[rel_dir] = normalize_inventory_entry(
                {
                    "path": rel_dir,
                    "type": "directory",
                    "size": None,
                    "modified": iso_utc_from_mtime(dir_stat.st_mtime),
                    "etag": None,
                }
            )

        dirnames.sort()
        filenames.sort()
        for file_name in filenames:
            file_path = current_dir / file_name
            file_stat = file_path.stat()
            rel_file = file_path.relative_to(unsorted_root).as_posix()
            inventory[rel_file] = normalize_inventory_entry(
                {
                    "path": rel_file,
                    "type": "file",
                    "size": file_stat.st_size,
                    "modified": iso_utc_from_mtime(file_stat.st_mtime),
                    "etag": None,
                }
            )

    return inventory


def build_s3_inventory(s3ctx: S3Context) -> dict[str, dict[str, Any]]:
    inventory: dict[str, dict[str, Any]] = {}
    directories: set[str] = set()
    prefix_with_slash = f"{s3ctx.prefix}/" if s3ctx.prefix else ""

    for key in s3ctx.keys:
        if prefix_with_slash and key.startswith(prefix_with_slash):
            rel = key[len(prefix_with_slash) :]
        else:
            rel = key
        rel = rel.strip("/")
        if not rel:
            continue

        parts = Path(rel).parts
        for depth in range(1, len(parts)):
            directories.add(Path(*parts[:depth]).as_posix())

        obj = s3ctx.object_map.get(key, {})
        etag = str(obj.get("ETag") or "").strip('"') or None
        inventory[rel] = normalize_inventory_entry(
            {
                "path": rel,
                "type": "file",
                "size": int(obj.get("Size") or 0),
                "modified": str(obj.get("LastModified") or "") or None,
                "etag": etag,
            }
        )

    for directory in sorted(directories):
        inventory[directory] = normalize_inventory_entry(
            {
                "path": directory,
                "type": "directory",
                "size": None,
                "modified": None,
                "etag": None,
            }
        )

    return inventory


def inventory_counts(inventory: dict[str, dict[str, Any]]) -> dict[str, int]:
    directories = sum(1 for entry in inventory.values() if entry.get("type") == "directory")
    files = sum(1 for entry in inventory.values() if entry.get("type") == "file")
    return {
        "entries": len(inventory),
        "directories": directories,
        "files": files,
    }


def build_inventory_tree(inventory: dict[str, dict[str, Any]]) -> dict[str, Any]:
    nodes: dict[str, dict[str, Any]] = {
        "": {
            "name": ".",
            "path": "",
            "type": "directory",
            "children": [],
        }
    }

    def ensure_directory(rel_path: str) -> dict[str, Any]:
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
    if report_path is None or not report_path.exists():
        return None
    with report_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise RuntimeError(f"JSON report must be an object: {report_path}")
    return payload


def diff_inventory(
    previous_inventory: dict[str, Any] | None,
    current_inventory: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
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
