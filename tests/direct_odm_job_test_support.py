"""Supply a fresh approved entry for processor and transfer Job tests."""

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
