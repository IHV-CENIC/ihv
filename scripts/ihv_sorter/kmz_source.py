#!/usr/bin/env python3
"""KMZ selection and extraction helpers for the in-cluster sorter.

The sorter uses this module both to discover the newest KMZ export in object storage and to
split polygon placemarks into standalone KML files that the block-loading pipeline can ingest.
"""

from __future__ import annotations

import json
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

_scripts = Path(__file__).resolve().parents[1]
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))

from ihv_sorter import ensure_repo_import_paths  # noqa: E402

ensure_repo_import_paths()

from ihv.subprocess_helpers import run_text_command  # noqa: E402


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
    command = ["aws"]
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    command.extend(
        [
            "s3api",
            "list-objects-v2",
            "--bucket",
            bucket,
            "--prefix",
            prefix.lstrip("/"),
            "--output",
            "json",
        ]
    )
    result = run_text_command(command, check=True)
    payload = json.loads(result.stdout)
    objects = payload.get("Contents") or []
    candidates = []
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        key = str(obj.get("Key") or "")
        if key.startswith(prefix.rstrip("/")) and key.lower().endswith(".kmz"):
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

        raw_name = None
        polygon_points = 0
        for child in placemark.iter():
            tag = child.tag.lower()
            if tag.endswith("name") and raw_name is None:
                text = (child.text or "").strip()
                if text:
                    raw_name = text
            elif tag.endswith("coordinates"):
                text = (child.text or "").strip()
                if text:
                    polygon_points = max(
                        polygon_points,
                        len([chunk for chunk in text.replace("\n", " ").split() if chunk]),
                    )

        if polygon_points < 3:
            continue

        safe_name = "".join(
            char if char.isalnum() or char in "._-" else "_"
            for char in (raw_name or "placemark")
        )
        safe_name = safe_name.strip("._-") or "placemark"
        name_counts[safe_name] = name_counts.get(safe_name, 0) + 1
        if name_counts[safe_name] > 1:
            safe_name = f"{safe_name}_{name_counts[safe_name]}"

        kml_root = ET.Element("kml", xmlns="http://www.opengis.net/kml/2.2")
        document = ET.SubElement(kml_root, "Document")
        document.append(placemark)
        ET.ElementTree(kml_root).write(
            output_dir / f"{safe_name}.kml",
            encoding="utf-8",
            xml_declaration=True,
        )
        written += 1

    if written == 0:
        raise SystemExit(f"No polygon placemarks found in {kmz_path}")

    return written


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
