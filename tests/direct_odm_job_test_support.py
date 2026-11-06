"""Supply fresh approved source entries for direct and local ODM Job tests."""

from __future__ import annotations


def direct_odm_entry() -> dict[str, str]:
    """Return a fresh approved multispectral entry for ODM Job tests.

    Returns:
        Independent mutable fields with the canonical dataset and source prefix.
    """

    return {
        "asset_class": "drone_multispectral",
        "dataset_id": "drone-multispectral-20260108-h4-dji-202601081557-002",
        "set_prefix": "IHV/SORTED/BLOCKS/H4/2026-01-08/m3m/DJI_202601081557_002",
    }


def local_rgb_entry() -> dict[str, object]:
    """Return an approved native RGB source."""
    return {
        "dataset_id": "rgb-example",
        "set_prefix": "IHV/SORTED/example",
        "asset_class": "drone_rgb_image",
        "file_count": 141,
        "total_size": 8 * 1024**3,
        "source_image_scope": "root_native_only",
    }
