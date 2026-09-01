#!/usr/bin/env python3
"""Add centered vineyard block-label placemarks to an archived IHV KMZ export.

This archive-maintenance helper rebuilds the dedicated `Block Labels` folder inside a KMZ,
recomputing interior label positions from the polygon geometry and honoring any temporary
`<Block> Label Here` manual anchor placemarks that operators have dropped into the file.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path

from GIS.kmz.kmz_command import run_kmz_cli
from GIS.kmz.kmz_io import rewrite_kmz_tree
from GIS.kmz.kmz_label_placement import (
    collect_block_labels,
    extract_manual_point_overrides,
)
from GIS.kmz.kmz_label_rendering import LABEL_FOLDER_NAME, add_block_label_folder
from GIS.kmz.kmz_label_styles import ensure_label_style
from GIS.kmz.kml_tree_mutations import remove_kml_elements_by_name
from GIS.kmz.kml_tree_queries import document_or_folder_container

GIS_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = GIS_ROOT.parent
DEFAULT_INPUT = GIS_ROOT / "IHV-2026-06-24.kmz"
DEFAULT_OUTPUT = GIS_ROOT / "IHV-2026-06-24.kmz"


def update_kmz(input_path: Path, output_path: Path) -> int:
    """Rewrite a KMZ with a refreshed block-label folder.

    Args:
        input_path: Source KMZ to read.
        output_path: Destination KMZ to rewrite.

    Returns:
        The number of generated label placemarks.
    """

    def update_tree(root: ET.Element) -> int:
        """Inject block labels into the parsed KML tree."""
        container = document_or_folder_container(root)

        manual_point_overrides = extract_manual_point_overrides(container)
        labels = collect_block_labels(
            container,
            manual_point_overrides=manual_point_overrides,
        )
        remove_kml_elements_by_name(
            container,
            "Folder",
            LABEL_FOLDER_NAME,
            scope="descendants",
        )
        ensure_label_style(container)
        add_block_label_folder(container, labels)

        return len(labels)

    return rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the block-label KMZ rewrite CLI.

    Args:
        argv: Optional command arguments. Process arguments are used when omitted.

    Returns:
        A process-style exit code.
    """
    return run_kmz_cli(
        update_kmz,
        default_input=DEFAULT_INPUT,
        default_output=DEFAULT_OUTPUT,
        failure_prefix="Block label update failed",
        success_lines=lambda count, _output_path: (f"Added block labels: {count}",),
        description=__doc__,
        failure_to_stderr=False,
        argv=argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
