#!/usr/bin/env python3
"""Add centered vineyard block-label placemarks to the current IHV KMZ export.

This helper rebuilds the dedicated `Block Labels` folder inside the canonical vineyard KMZ,
recomputing interior label positions from the polygon geometry and honoring any temporary
`<Block> Label Here` manual anchor placemarks that operators have dropped into the file.
"""

from __future__ import annotations

import argparse
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from GIS.kmz.kmz_io import rewrite_kmz_doc
from GIS.kmz.kmz_label_placement import (
    collect_block_labels,
    extract_manual_point_overrides,
)
from GIS.kmz.kmz_label_rendering import (
    add_block_label_folder,
    remove_existing_label_folder,
)
from GIS.kmz.kmz_label_styles import ensure_label_style
from GIS.kmz.kml_tree_helpers import document_or_folder_container

GIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = GIS_ROOT.parent
DEFAULT_INPUT = GIS_ROOT / "IHV 2026-05-26.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV 2026-05-26.kmz"


def update_kmz(input_path: Path, output_path: Path) -> int:
    """Rewrite a KMZ with a refreshed block-label folder.

    Args:
        input_path: Source KMZ to read.
        output_path: Destination KMZ to rewrite.

    Returns:
        The number of generated label placemarks.
    """

    def update_doc(kml_payload: bytes) -> tuple[bytes, int]:
        """Parse the KMZ payload, inject block labels, and return updated KML bytes."""
        root = ET.fromstring(kml_payload)
        container = document_or_folder_container(root)

        manual_point_overrides = extract_manual_point_overrides(container)
        labels = collect_block_labels(
            container,
            manual_point_overrides=manual_point_overrides,
        )
        remove_existing_label_folder(container)
        ensure_label_style(container)
        add_block_label_folder(container, labels)

        updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        return updated_kml, len(labels)

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
    )


def main() -> int:
    """Run the block-label KMZ rewrite CLI and return a process-style exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    try:
        count = update_kmz(args.input, args.output)
    except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(f"Block label update failed: {exc}")
        return 1

    print(f"Added block labels: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
