"""Define physical survey source identities and bounded native object inventories."""

from collections.abc import Mapping
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

from ingestion.odm.survey.relocations import SourceRelocations

SURVEY_ROOTS = ("IHV/SORTED/", "IHV_UPLOAD/_unsorted/M3M/")
CAPTURE_PATTERN = re.compile(r"DJI_\d{12}_\d{3,6}")


def is_physical_source_prefix(prefix: str) -> bool:
    """Accept capture folders under approved roots without parent traversal segments."""
    return (
        prefix.startswith(SURVEY_ROOTS)
        and CAPTURE_PATTERN.fullmatch(prefix.rstrip("/").split("/")[-1]) is not None
        and ".." not in prefix.split("/")
    )


def source_inventory(
    client: Any, prefix: str, *, bucket: str, include_empty: bool = False
) -> dict[str, Any]:
    """List one physical capture without entering derivative directories.

    The survey leaves out empty files. A relocation lists them too, because an empty SRT or
    note must move with its capture.
    """
    prefix = prefix.rstrip("/") + "/"
    objects = [
        dict(key=o["Key"], size=o["Size"], etag=o["ETag"])
        for page in _pages(client, prefix, bucket)
        for o in page.get("Contents", [])
        if o["Size"] or include_empty
    ]
    return _inventory(prefix, objects, bucket)


def capture_subfolders(client: Any, prefix: str, *, bucket: str) -> list[str]:
    """Return the subfolders of a capture folder, which its inventory does not list.

    A capture folder can hold derived files in a subfolder, such as the frames of a video.
    """
    prefix = prefix.rstrip("/") + "/"
    return [
        p["Prefix"]
        for page in _pages(client, prefix, bucket)
        for p in page.get("CommonPrefixes", [])
    ]


def _pages(client: Any, prefix: str, bucket: str) -> list[dict[str, Any]]:
    """Return the bounded delimiter listing pages of one physical capture folder."""
    if not is_physical_source_prefix(prefix):
        raise ValueError("A physical DJI capture prefix is required")
    pages: list[dict[str, Any]] = []
    token: str | None = None
    for _ in range(30):
        args = dict(Bucket=bucket, Prefix=prefix, Delimiter="/", MaxKeys=1000)
        if token:
            args["ContinuationToken"] = token
        pages.append(client.list_objects_v2(**args))
        if not pages[-1].get("IsTruncated"):
            return pages
        token = pages[-1]["NextContinuationToken"]
    raise ValueError("Physical source inventory exceeds the page bound")


def _inventory(prefix: str, objects: list[dict[str, Any]], bucket: str) -> dict[str, Any]:
    """Sort the objects of one capture folder and bind them with one digest."""
    objects = sorted(objects, key=lambda o: o["key"])
    digest = sha256(
        json.dumps(objects, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    name = prefix.rstrip("/").split("/")[-1]
    return dict(
        capture=name, prefix=prefix, objects=objects, inventory_sha256=digest, bucket=bucket
    )


def first_seen_inventory(
    client: Any, prefix: str, *, bucket: str, relocations: SourceRelocations
) -> dict[str, Any]:
    """List a relocated capture in its current folders as the survey first saw it.

    The result has the first-seen prefix, keys, and ETags. Its digest equals the digest
    before the move until a file changes, appears, or disappears.
    """
    prefix = prefix.rstrip("/") + "/"
    objects = [
        item
        for piece in relocations.current_prefixes(prefix)
        for item in source_inventory(client, piece, bucket=bucket)["objects"]
    ]
    return _inventory(prefix, relocations.first_seen_objects(objects), bucket)


def native_objects(inventory: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Retain root native images from a complete physical inventory."""
    return [
        dict(o)
        for o in inventory["objects"]
        if Path(o["key"]).suffix.lower() in {".jpg", ".jpeg", ".tif", ".tiff"}
    ]


__all__ = [
    "first_seen_inventory",
    "is_physical_source_prefix",
    "native_objects",
    "source_inventory",
]
