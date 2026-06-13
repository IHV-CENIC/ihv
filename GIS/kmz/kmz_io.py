"""Shared helpers for rewriting `doc.kml` inside KMZ archives."""

from __future__ import annotations

import tempfile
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
