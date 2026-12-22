"""Keep the first-seen identity of a survey capture when its files move or split.

The survey identifies a capture and its map version by the object keys where it first saw the
capture. A sorting move or a route split copies the files to new keys. This ledger maps each
current object back to its first-seen key and ETag, so the capture keeps its inventory, its
identity, and its map version. Every recorded relocation must hold exactly the original files.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from common.io.json_helpers import load_json_object_if_exists, write_json_object_atomically

_SCHEMA_VERSION = 1


def _folder(prefix: str) -> str:
    """Return a prefix with exactly one trailing slash."""
    return prefix.rstrip("/") + "/"


def _etag(value: Any) -> str:
    """Return an ETag without its quotes."""
    return str(value).strip('"')


def _single_part(etag: str) -> bool:
    """Return whether an ETag is the MD5 of the whole object, not of multipart parts."""
    return "-" not in etag


def _files(inventory: Mapping[str, Any]) -> dict[str, tuple[int, str]]:
    """Return each object's path below the inventory prefix with its size and listed ETag."""
    prefix = _folder(str(inventory["prefix"]))
    files: dict[str, tuple[int, str]] = {}
    for item in inventory["objects"]:
        key = str(item["key"])
        if not key.startswith(prefix):
            raise ValueError(f"Object {key} is not under {prefix}")
        files[key[len(prefix) :]] = (int(item["size"]), str(item["etag"]))
    return files


@dataclass(frozen=True)
class SourceRelocations:
    """Map each relocated object and folder to its first-seen location.

    ``keys`` maps a current key to its first-seen key and ETag, with the size and current ETag
    that the copy had when we recorded it. ``prefixes`` maps each current folder to its
    first-seen folder. A key or folder that never moved resolves to itself. Instances do not
    change. ``record`` returns a new ledger.
    """

    keys: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    prefixes: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> SourceRelocations:
        """Read a saved ledger, or return an empty ledger when the file does not exist.

        Args:
            path: Ledger JSON file beside the survey journal.

        Returns:
            The saved ledger.

        Raises:
            ValueError: If the file has an unknown schema.
        """
        data = load_json_object_if_exists(path)
        if data is None:
            return cls()
        if data.get("schema_version") != _SCHEMA_VERSION:
            raise ValueError("Unknown source relocation ledger schema")
        return cls(keys=dict(data["keys"]), prefixes=dict(data["prefixes"]))

    def save(self, path: Path) -> None:
        """Replace the saved ledger atomically.

        Args:
            path: Ledger JSON file beside the survey journal.
        """
        write_json_object_atomically(
            path,
            {"schema_version": _SCHEMA_VERSION, "keys": self.keys, "prefixes": self.prefixes},
        )

    def first_seen_key(self, key: str) -> str:
        """Return the key where the survey first saw this object."""
        entry = self.keys.get(key)
        return str(entry["first_seen_key"]) if entry else key

    def first_seen_prefix(self, prefix: str) -> str:
        """Return the capture folder where the survey first saw this folder's files.

        The result has a trailing slash when the folder moved, and is the given prefix
        unchanged when it did not.
        """
        return self.prefixes.get(_folder(prefix), prefix)

    def current_prefixes(self, prefix: str) -> list[str]:
        """Return the folders that now hold a first-seen capture, or the folder itself."""
        first = _folder(prefix)
        pieces = sorted(p for p, origin in self.prefixes.items() if origin == first)
        return pieces or [prefix]

    def is_relocated(self, prefix: str) -> bool:
        """Return whether the files of a first-seen capture folder now live elsewhere."""
        return _folder(prefix) in set(self.prefixes.values())

    def is_piece(self, prefix: str) -> bool:
        """Return whether a folder holds relocated files of a capture first seen elsewhere."""
        return _folder(prefix) in self.prefixes

    def current_keys(self, first_seen_keys: Sequence[str]) -> dict[str, str]:
        """Return the current key of each relocated first-seen key, and leave out the rest."""
        wanted = set(first_seen_keys)
        return {
            str(entry["first_seen_key"]): key
            for key, entry in self.keys.items()
            if entry["first_seen_key"] in wanted
        }

    def first_seen_objects(self, objects: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Return current objects as the survey first saw them, sorted by first-seen key.

        An object that still has the size and ETag of its recorded copy gets its first-seen
        key and ETag. Any other object keeps its current key and ETag, so a changed or new
        file changes the inventory digest.
        """
        result = []
        for item in objects:
            key, size, etag = str(item["key"]), int(item["size"]), _etag(item["etag"])
            entry = self.keys.get(key)
            if entry and int(entry["size"]) == size and _etag(entry["etag"]) == etag:
                result.append(
                    dict(item, key=entry["first_seen_key"], etag=entry["first_seen_etag"])
                )
            else:
                result.append(dict(item))
        return sorted(result, key=lambda o: str(o["key"]))

    def record(
        self, original: Mapping[str, Any], pieces: Sequence[Mapping[str, Any]]
    ) -> SourceRelocations:
        """Return a ledger that also maps the pieces of one verified move or split.

        Args:
            original: Inventory of the capture folder before the move, with ``prefix`` and
                ``objects`` of ``key``, ``size``, and ``etag``.
            pieces: Inventories of the destination folders. One piece is a move, and more
                than one is a split.

        Returns:
            A new ledger. The current ledger does not change.

        Raises:
            ValueError: If the pieces do not hold exactly the original files, by path below
                the folder, size, and single-part ETag, or if a destination folder already
                belongs to another capture.
        """
        if not pieces:
            raise ValueError("A relocation needs at least one piece")
        old_prefix = _folder(str(original["prefix"]))
        old_files = _files(original)
        first_prefix = _folder(self.first_seen_prefix(old_prefix))
        keys = {k: v for k, v in self.keys.items() if not k.startswith(old_prefix)}
        prefixes = {p: o for p, o in self.prefixes.items() if p != old_prefix}
        seen: set[str] = set()
        for piece in pieces:
            new_prefix = _folder(str(piece["prefix"]))
            if new_prefix == old_prefix:
                raise ValueError("A piece has the same prefix as the original")
            owner = prefixes.get(new_prefix)
            if owner is not None and owner != first_prefix:
                raise ValueError(f"{new_prefix} already holds files of another capture")
            for name, (size, etag) in _files(piece).items():
                if name not in old_files:
                    raise ValueError(f"{name} is not in the original capture")
                if name in seen:
                    raise ValueError(f"{name} is in more than one piece")
                old_size, old_etag = old_files[name]
                if size != old_size:
                    raise ValueError(f"{name} changed size from {old_size} to {size}")
                new_tag, old_tag = _etag(etag), _etag(old_etag)
                if _single_part(new_tag) and _single_part(old_tag) and new_tag != old_tag:
                    raise ValueError(f"{name} changed ETag")
                seen.add(name)
                previous = self.keys.get(old_prefix + name)
                keys[new_prefix + name] = {
                    "first_seen_key": (
                        previous["first_seen_key"] if previous else old_prefix + name
                    ),
                    "first_seen_etag": previous["first_seen_etag"] if previous else old_etag,
                    "etag": etag,
                    "size": size,
                }
            prefixes[new_prefix] = first_prefix
        missing = sorted(set(old_files) - seen)
        if missing:
            raise ValueError(f"{len(missing)} original files are missing, first {missing[0]}")
        return SourceRelocations(keys=keys, prefixes=prefixes)


__all__ = ["SourceRelocations"]
