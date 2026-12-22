"""Serve S3 delimiter listings from memory for survey relocation tests."""

from __future__ import annotations

from typing import Any


class InMemoryBucket:
    """Hold objects as key to size and ETag, and list them like ``list_objects_v2``."""

    def __init__(self, objects: dict[str, tuple[int, str]]):
        self.objects = dict(objects)

    def list_objects_v2(self, *, Prefix: str, **_: Any) -> dict[str, Any]:
        """Return the files and subfolders directly below ``Prefix`` on one page."""
        contents, folders = [], set()
        for key, (size, etag) in sorted(self.objects.items()):
            if key.startswith(Prefix):
                rest = key[len(Prefix) :]
                if "/" in rest:
                    folders.add(Prefix + rest.split("/")[0] + "/")
                else:
                    contents.append(dict(Key=key, Size=size, ETag=etag))
        return dict(
            Contents=contents,
            CommonPrefixes=[dict(Prefix=f) for f in sorted(folders)],
            IsTruncated=False,
        )

    def copy(self, original: str, pieces: dict[str, list[str]]) -> None:
        """Copy each named file of the original folder into each piece that lists it."""
        for prefix, names in pieces.items():
            for name in names:
                self.objects[prefix + name] = self.objects[original + name]

    def delete(self, original: str) -> None:
        """Delete every file directly in the original folder."""
        for key in [
            k for k in self.objects if k.startswith(original) and "/" not in k[len(original) :]
        ]:
            del self.objects[key]


__all__ = ["InMemoryBucket"]
