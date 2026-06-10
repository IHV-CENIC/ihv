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
) -> T:
    """Rewrite a KMZ by replacing `doc.kml` with an updated payload."""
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
                for info in source.infolist():
                    if info.filename == "doc.kml":
                        target.writestr(info, updated_kml)
                    else:
                        target.writestr(info, source.read(info.filename))
            temp_path.replace(output_path)
        finally:
            if temp_path.exists():
                temp_path.unlink()

    return result
