"""Build fresh complete metadata reports for sorted-ODM contract tests."""

from __future__ import annotations


_BANDS = ("G", "R", "RE", "NIR")


def m3m_file_rows(
    relative_set_path: str,
    captures: int,
    *,
    rgb: bool = True,
    sidecars: int = 4,
    root: str = "IHV/SORTED/BLOCKS",
) -> list[dict[str, object]]:
    """Return the report file rows of one M3M multispectral set folder.

    Each capture has four single-band TIFFs and, with ``rgb``, one RGB JPG, named as the M3M
    names them on a waypoint flight, such as ``DJI_20250828145314_0001_MS_G_point1.TIF``. The
    flight also leaves sidecars, such as the timestamp ``.MRK`` and the PPK files.

    Args:
        relative_set_path: Set path below the report root.
        captures: Captures in the folder.
        rgb: Whether each capture has its RGB JPG.
        sidecars: Sidecar files of the flight.
        root: Report root.
    """

    flight = relative_set_path.rsplit("/", 1)[-1]
    stamp = flight.split("_")[1] if flight.count("_") == 2 else "202607171200"
    names: list[tuple[str, str]] = []
    for index in range(1, captures + 1):
        capture = f"DJI_{stamp}00_{index:04d}"
        names += [(f"{capture}_MS_{band}_point{index}.TIF", "media") for band in _BANDS]
        if rgb:
            names.append((f"{capture}_D_point{index}.JPG", "media"))
    sidecar_names = [
        f"{flight}_Timestamp.MRK",
        f"{flight}_PPKNAV.nav",
        f"{flight}_PPKOBS.obs",
        f"{flight}_PPKRAW.bin",
    ]
    names += [
        (sidecar_names[index] if index < 4 else f"{flight}_note_{index}.txt", "sidecar")
        for index in range(sidecars)
    ]
    return [
        {
            "file_name": name,
            "key": f"{root}/{relative_set_path}/{name}",
            "relative_parent": relative_set_path,
            "relative_path": f"{relative_set_path}/{name}",
            "role": role,
        }
        for name, role in names
    ]


def _metadata_report() -> dict[str, object]:
    """Build one sorted metadata report with the validated sets ODM planning reads.

    The multispectral set has 264 captures, each with four band TIFFs and one RGB JPG, and
    10 sidecars.
    """

    return {
        "files": m3m_file_rows("H4/2026-01-08/m3m/DJI_202601081557_002", 264, sidecars=10),
        "source": {
            "bucket": "ihv-cenic",
            "prefix": "IHV/SORTED/BLOCKS",
            "uri": "s3://ihv-cenic/IHV/SORTED/BLOCKS/",
        },
        "set_validation": {
            "sets": [
                {
                    "asset_class": "drone_multispectral",
                    "classification_confidence": "high",
                    "extracted_metadata": {
                        "capture_end": "2026-01-08T15:59:39Z",
                        "capture_start": "2026-01-08T15:54:12Z",
                        "capture_geometry": {
                            "bbox": [-122.899, 38.454, -122.897, 38.456],
                        },
                    },
                    "file_count": 1330,
                    "modality": "multispectral",
                    "path_metadata": {
                        "block_id": "H4",
                        "capture_date": "2026-01-08",
                        "set_name": "DJI_202601081557_002",
                        "source": "m3m",
                    },
                    "relative_set_path": "H4/2026-01-08/m3m/DJI_202601081557_002",
                    "set_prefix": ("IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002"),
                    "status": "ready",
                    "total_size": 1_000,
                },
                {
                    "asset_class": "i360_row_video",
                    "modality": "i360",
                    "path_metadata": {
                        "block_id": "H4",
                        "capture_date": "2026-01-09",
                        "set_name": "clip-001",
                        "source": "i360",
                    },
                    "relative_set_path": "H4/2026-01-09/i360/clip-001",
                    "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-09/i360/clip-001",
                    "status": "ready",
                },
            ]
        },
    }


__all__ = ["_metadata_report", "m3m_file_rows"]
