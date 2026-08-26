"""Regression tests for shared KMZ archive and ElementTree rewrite ownership."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from GIS.kmz.kmz_io import rewrite_kmz_tree


def test_rewrite_kmz_tree_owns_xml_lifecycle_and_archive_filtering(
    tmp_path: Path,
) -> None:
    """Apply payload transforms around one tree mutation while preserving archive metadata."""
    input_path = tmp_path / "input.kmz"
    output_path = tmp_path / "nested" / "output.kmz"
    with zipfile.ZipFile(input_path, "w") as archive:
        archive.comment = b"IHV archive"
        archive.writestr("doc.kml", b"<BROKEN><name>before</name></BROKEN>")
        archive.writestr("files/keep.txt", b"keep")
        archive.writestr("files/drop.txt", b"drop")

    lifecycle: list[str] = []

    def prepare_payload(payload: bytes) -> bytes:
        lifecycle.append("input")
        return payload.replace(b"BROKEN", b"root")

    def update_tree(root: ET.Element) -> dict[str, int]:
        lifecycle.append("mutate")
        name = root.find("name")
        assert name is not None
        name.text = "after"
        return {"updated": 1}

    def finalize_payload(payload: bytes) -> bytes:
        lifecycle.append("output")
        return payload.replace(b"after", b"final")

    result = rewrite_kmz_tree(
        input_path=input_path,
        output_path=output_path,
        mutator=update_tree,
        input_transform=prepare_payload,
        output_transform=finalize_payload,
        copy_entry=lambda info: info.filename == "files/keep.txt",
    )

    assert result == {"updated": 1}
    assert lifecycle == ["input", "mutate", "output"]
    with zipfile.ZipFile(output_path) as archive:
        assert archive.comment == b"IHV archive"
        assert archive.namelist() == ["doc.kml", "files/keep.txt"]
        assert archive.read("files/keep.txt") == b"keep"
        root = ET.fromstring(archive.read("doc.kml"))
    assert root.findtext("name") == "final"
