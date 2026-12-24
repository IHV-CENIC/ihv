"""Name every S3 folder of a source record, including the folders of a verified relocation.

A source record names its folder in ``storage_uri``. After a verified move or split, the
path-update step points ``storage_uri`` at the main current folder and adds ``relocation``:
``original_folders`` lists where the capture was first seen, and ``current_folders`` lists
every folder that holds its files now. Matchers use these names so that a map made from the
original folder still finds its source record.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def _relocation(data: Mapping[str, Any]) -> Mapping[str, Any]:
    value = data.get("relocation")
    return value if isinstance(value, Mapping) else {}


def current_folder_uris(data: Mapping[str, Any]) -> list[str]:
    """Return the folders that hold the record's files now, as the record writes them."""
    current = _relocation(data).get("current_folders")
    if current:
        return [str(uri) for uri in current]
    return [str(data.get("storage_uri") or "")]


def source_folder_uris(data: Mapping[str, Any]) -> set[str]:
    """Return the storage URI and the original and current folders, without a final slash."""
    relocation = _relocation(data)
    uris = [data.get("storage_uri"), *relocation.get("original_folders", [])]
    uris += relocation.get("current_folders", [])
    return {str(uri).rstrip("/") for uri in uris if uri}


def relocated_input(data: Mapping[str, Any], prefix: str, *, bucket: str) -> dict[str, Any]:
    """Return the current paths for a map input that reads a moved folder of this source.

    A map can name the folder where the survey first saw its capture. When that folder has
    moved, the input gets the source's main current folder as ``set_prefix`` and the same
    ``relocation`` shape that the path-update step writes. Otherwise the result is empty.

    Args:
        data: The source record.
        prefix: The input's ``set_prefix``, relative to the bucket.
        bucket: Bucket of the source folders.
    """
    base = f"s3://{bucket}/"
    original = {str(u).rstrip("/") for u in _relocation(data).get("original_folders", [])}
    current = [uri.rstrip("/") for uri in current_folder_uris(data)]
    uri = (base + prefix.strip("/")).rstrip("/")
    main = str(data.get("storage_uri") or "").rstrip("/")
    folders = [main, *current]
    if uri not in original or uri in current or not all(f.startswith(base) for f in folders):
        return {}
    slash = "/" if prefix.endswith("/") else ""
    return dict(
        set_prefix=main[len(base) :] + slash,
        relocation=dict(
            original_folders=[prefix],
            current_folders=[f[len(base) :] + slash for f in current],
        ),
    )


__all__ = ["current_folder_uris", "relocated_input", "source_folder_uris"]
