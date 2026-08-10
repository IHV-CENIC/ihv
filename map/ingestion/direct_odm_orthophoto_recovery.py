"""Validate and dispatch explicit direct-ODM orthophoto recovery strategies.

The ordinary full-workspace ODM invocation remains in
:mod:`map.ingestion.direct_odm_batch_process_scripts`. Sequential and spatially tiled
rendering belong to their direct strategy owners; this module retains only the approval
contract shared by both strategies.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from map.ingestion import direct_odm_orthophoto_sequential as sequential_recovery
from map.ingestion import direct_odm_orthophoto_tiled as tiled_recovery
from map.ingestion.direct_odm_batch_profiles import DirectOdmResourceProfile


def build_recovery_process_script(
    entry: Mapping[str, Any],
    *,
    workdir: str,
    profile: DirectOdmResourceProfile,
) -> str:
    """Build the selected orthophoto recovery script for one approved entry.

    Args:
        entry: Approved manifest entry with a recovery strategy and measured render settings.
        workdir: Absolute shared-workspace path for the ODM project.
        profile: CPU, memory, and GDAL-cache limits for this source inventory.

    Returns:
        Bash script that renders the recovered four-band orthophoto.

    Raises:
        ValueError: If the selected strategy or its measured settings are invalid.
    """

    strategy = entry.get("odm_orthophoto_strategy")
    if strategy not in {"sequential-bands", "spatially-tiled-bands"}:
        raise ValueError(f"unsupported direct ODM orthophoto strategy: {strategy}")
    settings = _recovery_orthophoto_settings(entry)
    if strategy == "sequential-bands":
        return sequential_recovery.build_sequential_band_recovery_script(
            workdir,
            profile,
            settings,
        )
    return tiled_recovery.build_spatially_tiled_band_recovery_script(
        workdir,
        profile,
        settings,
    )


def _recovery_orthophoto_settings(entry: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate and return the measured render settings for a recovery strategy.

    Args:
        entry: Approved manifest entry containing ``odm_orthophoto_settings``.

    Returns:
        The validated settings mapping supplied by the approval manifest.

    Raises:
        ValueError: If required settings are absent or the pixel density is not positive.
    """

    settings = entry.get("odm_orthophoto_settings")
    if not isinstance(settings, Mapping):
        raise ValueError("sequential-bands ODM recovery requires odm_orthophoto_settings")
    required = ("pixels_per_meter", "utm_north_offset", "utm_east_offset", "a_srs")
    missing = [name for name in required if not settings.get(name)]
    if missing:
        raise ValueError(
            f"sequential-bands ODM recovery missing settings: {', '.join(missing)}"
        )
    if float(settings["pixels_per_meter"]) <= 0:
        raise ValueError("sequential-bands ODM pixels_per_meter must be positive")
    return settings


__all__ = ["build_recovery_process_script"]
