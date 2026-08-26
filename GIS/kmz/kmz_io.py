"""Shared helpers for rewriting `doc.kml` inside KMZ archives."""

from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Callable, TypeVar

T = TypeVar("T")


def rewrite_kmz_doc(
    *,
    input_path: Path,
    output_path: Path,
    updater: Callable[[bytes], tuple[bytes, T]],
    copy_entry: Callable[[zipfile.ZipInfo], bool] | None = None,
) -> T:
    """Rewrite a KMZ by replacing `doc.kml` with an updated payload.

    Args:
        input_path: Source KMZ archive.
        output_path: Destination KMZ archive, which may be the same path as ``input_path``.
        updater: Callback that receives the original ``doc.kml`` bytes and returns the
            replacement payload plus this helper's return value.
        copy_entry: Optional predicate for deciding which non-``doc.kml`` entries to keep.

    Returns:
        The updater result.
    """
    result: T
    temp_path: Path | None = None
    with zipfile.ZipFile(input_path) as source:
        try:
            kml_payload = source.read("doc.kml")
        except KeyError as exc:
            raise ValueError(f"{input_path} does not contain doc.kml") from exc

        updated_kml, result = updater(kml_payload)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=output_path.parent, delete=False) as tmp_handle:
            temp_path = Path(tmp_handle.name)

        try:
            with zipfile.ZipFile(temp_path, "w") as target:
                target.comment = source.comment
                for info in source.infolist():
                    if info.filename == "doc.kml":
                        target.writestr(info, updated_kml)
                        continue
                    if copy_entry is not None and not copy_entry(info):
                        continue
                    target.writestr(info, source.read(info.filename))
        except Exception:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()
            raise

    if temp_path is None:
        raise RuntimeError("KMZ rewrite did not create a temporary archive")
    temp_path.replace(output_path)

    return result


def rewrite_kmz_tree(
    *,
    input_path: Path,
    output_path: Path,
    mutator: Callable[[ET.Element], T],
    input_transform: Callable[[bytes], bytes] | None = None,
    output_transform: Callable[[bytes], bytes] | None = None,
    copy_entry: Callable[[zipfile.ZipInfo], bool] | None = None,
) -> T:
    """Rewrite a KMZ by mutating its parsed ElementTree document.

    This higher-level owner keeps XML parsing, UTF-8 declaration serialization, and archive
    replacement consistent while command modules retain their domain-specific tree mutations.

    Args:
        input_path: Source KMZ archive.
        output_path: Destination KMZ archive, which may replace ``input_path``.
        mutator: Callback that mutates the parsed KML root and returns the command result.
        input_transform: Optional byte transformation applied before XML parsing.
        output_transform: Optional byte transformation applied after XML serialization.
        copy_entry: Optional predicate for deciding which non-``doc.kml`` entries to keep.

    Returns:
        The mutator result.

    Raises:
        xml.etree.ElementTree.ParseError: If the transformed ``doc.kml`` is malformed.
        ValueError: If the archive has no ``doc.kml`` entry.
    """

    def update_doc(kml_payload: bytes) -> tuple[bytes, T]:
        """Adapt the tree mutator to the raw-payload archive writer."""
        if input_transform is not None:
            kml_payload = input_transform(kml_payload)
        root = ET.fromstring(kml_payload)
        result = mutator(root)
        updated_kml = ET.tostring(root, encoding="UTF-8", xml_declaration=True)
        if output_transform is not None:
            updated_kml = output_transform(updated_kml)
        return updated_kml, result

    return rewrite_kmz_doc(
        input_path=input_path,
        output_path=output_path,
        updater=update_doc,
        copy_entry=copy_entry,
    )
