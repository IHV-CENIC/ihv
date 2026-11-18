"""Build fresh complete metadata reports for sorted-ODM contract tests."""

from __future__ import annotations


def _metadata_report() -> dict[str, object]:
    """Build one sorted metadata report with the validated sets ODM planning reads."""

    return {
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


__all__ = ["_metadata_report"]
