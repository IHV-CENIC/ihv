"""Select resource reservations for approved direct-ODM source inventories.

This module is the sole owner of the named CPU, memory, scratch-storage, and GDAL-cache
profiles used by the direct-ODM processor. Source-copy reservations belong to the
transfer owner.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from common.values.numeric_values import nonnegative_int_or_none as _nonnegative_int

_GIBIBYTE = 1024**3


@dataclass(frozen=True)
class DirectOdmResourceProfile:
    """Describe the reservation and renderer limits for one approved source-inventory tier.

    These profiles reserve processor resources. Transfer reservations do not scale with the
    processor tier.
    """

    name: str
    cpu: str
    memory: str
    ephemeral_request: str
    ephemeral_limit: str
    gdal_cache_max_mib: str


_COMPACT_PROFILE = DirectOdmResourceProfile(
    name="compact",
    cpu="8",
    memory="96Gi",
    ephemeral_request="40Gi",
    ephemeral_limit="120Gi",
    gdal_cache_max_mib="4096",
)
_BALANCED_PROFILE = DirectOdmResourceProfile(
    name="balanced",
    cpu="16",
    memory="192Gi",
    ephemeral_request="75Gi",
    ephemeral_limit="225Gi",
    gdal_cache_max_mib="8192",
)
_HIGH_MEMORY_PROFILE = DirectOdmResourceProfile(
    name="high-memory",
    cpu="16",
    memory="192Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    gdal_cache_max_mib="8192",
)
_MAXIMUM_MEMORY_PROFILE = DirectOdmResourceProfile(
    name="maximum-memory",
    cpu="16",
    memory="1Ti",
    ephemeral_request="300Gi",
    ephemeral_limit="600Gi",
    gdal_cache_max_mib="8192",
)
_FULL_PROFILE = DirectOdmResourceProfile(
    name="full",
    cpu="32",
    memory="320Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    gdal_cache_max_mib="16384",
)


def direct_odm_resource_profile(entry: Mapping[str, Any]) -> DirectOdmResourceProfile:
    """Choose the smallest safe profile from an approved source inventory.

    Args:
        entry: Approved direct-ODM entry, including optional inventory facts and an explicit
            recovery-profile selection.

    Returns:
        The profile required for the entry's processing Job.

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
