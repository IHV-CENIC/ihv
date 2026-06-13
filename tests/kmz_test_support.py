"""Shared fixtures and archive helpers for KMZ regression tests."""

from __future__ import annotations

import xml.dom.minidom as minidom
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Mapping
from pathlib import Path

from GIS.kmz.kml_tree_helpers import KML_NS


REPO_ROOT = Path(__file__).resolve().parents[1]


def write_kmz_doc(
    kmz_path: Path,
    doc_kml: str,
    extra_files: Mapping[str, bytes | str] | None = None,
) -> Path:
    """Write a minimal KMZ archive containing ``doc.kml`` and optional extra files."""
    with zipfile.ZipFile(kmz_path, "w") as archive:
        archive.writestr("doc.kml", doc_kml)
        for filename, payload in (extra_files or {}).items():
            archive.writestr(filename, payload)
    return kmz_path


def kmz_namelist(kmz_path: Path) -> list[str]:
    """Return the archive member names for one KMZ."""
    with zipfile.ZipFile(kmz_path) as archive:
        return archive.namelist()


def read_kmz_root(kmz_path: Path) -> ET.Element:
    """Parse and return the ``doc.kml`` ElementTree root from a KMZ."""
    with zipfile.ZipFile(kmz_path) as archive:
        return ET.fromstring(archive.read("doc.kml"))


def read_kmz_dom(kmz_path: Path) -> minidom.Document:
    """Parse and return the ``doc.kml`` DOM from a KMZ."""
    with zipfile.ZipFile(kmz_path) as archive:
        return minidom.parseString(archive.read("doc.kml"))


__all__ = [
    "KML_NS",
    "REPO_ROOT",
    "kmz_namelist",
    "read_kmz_dom",
    "read_kmz_root",
    "write_kmz_doc",
]
