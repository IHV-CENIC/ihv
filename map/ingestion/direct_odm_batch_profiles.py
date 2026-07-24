"""Select resource reservations for approved direct-ODM source inventories.

This module is the sole owner of the named CPU, memory, scratch-storage, and GDAL-cache
profiles used by the direct-ODM Job and its preceding source-copy Job.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_GIBIBYTE = 1024**3


@dataclass(frozen=True)
class DirectOdmResourceProfile:
    """Describe the reservation and renderer limits for one approved source-inventory tier.

    The processor and its low-resource source-copy Job use separate reservations. Keeping them
    together prevents a profile change from under-provisioning the prerequisite transfer.
    """

    name: str
    cpu: str
    memory: str
    ephemeral_request: str
    ephemeral_limit: str
    download_cpu: str
    download_memory: str
    download_ephemeral_request: str
    download_ephemeral_limit: str
    gdal_cache_max_mib: str


_COMPACT_PROFILE = DirectOdmResourceProfile(
    name="compact",
    cpu="8",
    memory="48Gi",
    ephemeral_request="40Gi",
    ephemeral_limit="120Gi",
    download_cpu="1",
    download_memory="4Gi",
    download_ephemeral_request="10Gi",
    download_ephemeral_limit="50Gi",
    gdal_cache_max_mib="4096",
)
_BALANCED_PROFILE = DirectOdmResourceProfile(
    name="balanced",
    cpu="16",
    memory="96Gi",
    ephemeral_request="75Gi",
    ephemeral_limit="225Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="8192",
)
_HIGH_MEMORY_PROFILE = DirectOdmResourceProfile(
    name="high-memory",
    cpu="16",
    memory="192Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="8192",
)
_MAXIMUM_MEMORY_PROFILE = DirectOdmResourceProfile(
    name="maximum-memory",
    cpu="16",
    memory="1Ti",
    ephemeral_request="300Gi",
    ephemeral_limit="600Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="8192",
)
_FULL_PROFILE = DirectOdmResourceProfile(
    name="full",
    cpu="32",
    memory="160Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    download_cpu="2",
    download_memory="8Gi",
    download_ephemeral_request="20Gi",
    download_ephemeral_limit="100Gi",
    gdal_cache_max_mib="16384",
)


def direct_odm_resource_profile(entry: Mapping[str, Any]) -> DirectOdmResourceProfile:
    """Choose the smallest safe profile from an approved source inventory.

    Args:
        entry: Approved direct-ODM entry, including optional inventory facts and an explicit
            recovery-profile selection.

    Returns:
        The profile required for the entry's processing and source-copy Jobs.

    """

    requested = entry.get("odm_resource_profile")
    if requested == "maximum-memory":
        return _MAXIMUM_MEMORY_PROFILE
    if requested == "high-memory":
        return _HIGH_MEMORY_PROFILE

    file_count = _nonnegative_int(entry.get("file_count"))
    total_size = _nonnegative_int(entry.get("total_size"))
    if file_count is None or total_size is None:
        return _FULL_PROFILE
    if file_count <= 512 and total_size <= 8 * _GIBIBYTE:
        return _COMPACT_PROFILE
    if file_count <= 1200 and total_size <= 16 * _GIBIBYTE:
        return _BALANCED_PROFILE
    return _FULL_PROFILE


def _nonnegative_int(value: object) -> int | None:
    """Return an integer inventory fact when it is present and nonnegative."""

    try:
        converted = int(value)
    except (TypeError, ValueError):
        return None
    return converted if converted >= 0 else None
