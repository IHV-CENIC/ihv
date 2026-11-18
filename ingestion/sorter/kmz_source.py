#!/usr/bin/env python3
"""KMZ selection and extraction helpers for the in-cluster sorter.

The sorter uses this module both to discover the newest KMZ export in object storage and to
split polygon placemarks into standalone KML files that the block-loading pipeline can ingest.
"""

from __future__ import annotations

import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from GIS.scripts.coordinate_parsing import parse_kml_coordinate_points
from storage.s3.s3_cli import list_s3_objects as _list_s3_objects


MINIMUM_POLYGON_POINTS = 3
_SAFE_STEM_PUNCTUATION = "._-"
_DEFAULT_STEM = "placemark"


def select_latest_kmz_key(bucket: str, prefix: str, endpoint_url: str | None) -> str:
    """Return the newest KMZ object key under a bucket prefix.

    Args:
        bucket: S3 bucket name that stores the KMZ exports.
        prefix: Object prefix to scan for KMZ files.
        endpoint_url: Optional S3 endpoint override for in-cluster use.

    Returns:
        The object key for the newest matching KMZ file.

    Raises:
        SystemExit: If the AWS CLI cannot list objects or no KMZ objects exist.
    """
    normalized_prefix = prefix.lstrip("/")
    try:
        objects = _list_s3_objects(bucket, normalized_prefix, endpoint_url)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    candidates = []
    for obj in objects:
        key = str(obj.get("Key") or "")
        if key.startswith(normalized_prefix.rstrip("/")) and key.lower().endswith(".kmz"):
            candidates.append(obj)
    if not candidates:
        raise SystemExit(1)

    candidates.sort(
        key=lambda obj: (
            str(obj.get("LastModified") or ""),
            str(obj.get("Key") or ""),
        )
    )
    return str(candidates[-1]["Key"])


def extract_kmz_placemarks(kmz_path: Path, output_dir: Path) -> int:
    """Extract polygon placemarks from a KMZ into standalone KML files.

    Args:
        kmz_path: Path to the KMZ file to unpack.
        output_dir: Directory where extracted KML files should be written.

    Returns:
        The number of extracted placemark files.

    Raises:
        SystemExit: If the KMZ has no usable polygon placemarks.
    """
    with zipfile.ZipFile(kmz_path) as archive:
        root = ET.fromstring(archive.read("doc.kml"))

    name_counts: dict[str, int] = {}
    written = 0
    for placemark in root.iter():
        if not placemark.tag.lower().endswith("placemark"):
            continue
        raw_name, polygon_points = _placemark_name_and_size(placemark)
        if polygon_points < MINIMUM_POLYGON_POINTS:
            continue
        stem = _unique_file_stem(raw_name, name_counts)
        _write_placemark_kml(placemark, output_dir / f"{stem}.kml")
        written += 1

    if written == 0:
        raise SystemExit(f"No polygon placemarks found in {kmz_path}")

    return written


def _placemark_name_and_size(placemark: ET.Element) -> tuple[str | None, int]:
    """Find one placemark's first name and its largest coordinate list.

    A placemark can carry several geometries, so the largest coordinate list decides
    whether it describes a polygon. Tags are matched by suffix because KML documents
    carry a namespace prefix.

    Args:
        placemark: One placemark element and its descendants.

    Returns:
        The first non-empty name, or None, and the largest coordinate point count.
    """

    raw_name: str | None = None
    polygon_points = 0
    for child in placemark.iter():
        tag = child.tag.lower()
        if tag.endswith("coordinates"):
            polygon_points = max(
                polygon_points,
                len(parse_kml_coordinate_points(child.text or "")),
            )
        elif raw_name is None and tag.endswith("name"):
            raw_name = (child.text or "").strip() or None
    return raw_name, polygon_points


def _unique_file_stem(raw_name: str | None, name_counts: dict[str, int]) -> str:
    """Build one filesystem-safe file stem, numbering repeats after the first.

    Every character outside letters, digits, and ``._-`` becomes an underscore, so a
    placemark name cannot direct the write outside the output directory. A name that
    sanitizes to nothing falls back to a fixed stem.

    Args:
        raw_name: Placemark name, or None when the placemark has no usable name.
        name_counts: Stems already used, updated in place.

    Returns:
        A stem unique among the stems this call has already issued.
    """

    stem = "".join(
        char if char.isalnum() or char in _SAFE_STEM_PUNCTUATION else "_"
        for char in (raw_name or _DEFAULT_STEM)
    )
    stem = stem.strip(_SAFE_STEM_PUNCTUATION) or _DEFAULT_STEM
    name_counts[stem] = name_counts.get(stem, 0) + 1
    if name_counts[stem] > 1:
        return f"{stem}_{name_counts[stem]}"
    return stem


def _write_placemark_kml(placemark: ET.Element, path: Path) -> None:
    """Write one placemark as a standalone KML document.

    Args:
        placemark: Placemark element, reparented into the new document.
        path: Destination KML file.
    """

    kml_root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
    document = ET.SubElement(kml_root, "Document")
    document.append(placemark)
    ET.ElementTree(kml_root).write(path, encoding="utf-8", xml_declaration=True)


def main(argv: list[str]) -> int:
    """Dispatch the KMZ helper CLI.

    Args:
        argv: Command-line argument vector, including the program name.

    Returns:
        Process exit status code.
    """
    if len(argv) < 2:
        print("Usage: kmz_source.py <select|extract> ...", file=sys.stderr)
        return 2

    command = argv[1]
    if command == "select":
        if len(argv) != 5:
            print(
                "Usage: kmz_source.py select <bucket> <prefix> <endpoint-url-or-empty>",
                file=sys.stderr,
            )
            return 2
        endpoint_url = argv[4] or None
        print(select_latest_kmz_key(argv[2], argv[3], endpoint_url))
        return 0

    if command == "extract":
        if len(argv) != 4:
            print(
                "Usage: kmz_source.py extract <kmz-path> <output-dir>",
                file=sys.stderr,
            )
            return 2
        written = extract_kmz_placemarks(Path(argv[2]), Path(argv[3]))
        print(written)
        return 0

    print(f"Unknown command: {command}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
