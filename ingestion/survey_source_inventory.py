"""Define physical survey source identities and bounded native object inventories."""

from collections.abc import Mapping
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any

SURVEY_ROOTS = ("IHV/SORTED/", "IHV_UPLOAD/_unsorted/M3M/")
CAPTURE_PATTERN = re.compile(r"DJI_\d{12}_\d{3,6}")


def is_physical_source_prefix(prefix: str) -> bool:
    """Accept capture folders under approved roots without parent traversal segments."""
    return (
        prefix.startswith(SURVEY_ROOTS)
        and CAPTURE_PATTERN.fullmatch(prefix.rstrip("/").split("/")[-1]) is not None
        and ".." not in prefix.split("/")
    )


def source_inventory(client: Any, prefix: str, *, bucket: str) -> dict[str, Any]:
    """List one physical capture without entering derivative directories."""
    prefix = prefix.rstrip("/") + "/"
    name = prefix.rstrip("/").split("/")[-1]
    if not is_physical_source_prefix(prefix):
        raise ValueError("A physical DJI capture prefix is required")
    objects: list[dict[str, Any]] = []
    token: str | None = None
    for _ in range(30):
        args = dict(Bucket=bucket, Prefix=prefix, Delimiter="/", MaxKeys=1000)
        if token:
            args["ContinuationToken"] = token
        page = client.list_objects_v2(**args)
        objects.extend(
            dict(key=o["Key"], size=o["Size"], etag=o["ETag"])
            for o in page.get("Contents", [])
            if o["Size"]
        )
        if not page.get("IsTruncated"):
            break
        token = page["NextContinuationToken"]
    else:
        raise ValueError("Physical source inventory exceeds the page bound")
    objects.sort(key=lambda o: o["key"])
    digest = sha256(
        json.dumps(objects, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return dict(
        capture=name, prefix=prefix, objects=objects, inventory_sha256=digest, bucket=bucket
    )


def native_objects(inventory: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Retain root native images from a complete physical inventory."""
    return [
        dict(o)
        for o in inventory["objects"]
        if Path(o["key"]).suffix.lower() in {".jpg", ".jpeg", ".tif", ".tiff"}
    ]


__all__ = ["source_inventory", "native_objects", "is_physical_source_prefix"]
