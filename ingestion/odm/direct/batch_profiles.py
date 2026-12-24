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


def _file_class(name: str, memory: str) -> DirectOdmResourceProfile:
    """Return a 16-CPU processor profile with the memory of one file-count class."""

    return DirectOdmResourceProfile(
        name=name,
        cpu="16",
        memory=memory,
        ephemeral_request="75Gi",
        ephemeral_limit="225Gi",
        gdal_cache_max_mib="8192",
    )


# Multispectral memory comes from the processed band-file count. NRP refuses our new Pods and
# Jobs while more than 4 of our Pods use under 20% of their memory request, and ODM peaks at 5
# to 30 times its median. So each class sits about 20% above the highest peak that NRP
# Prometheus measured for its counts on the December 23 reruns: 12 GiB at 288 files, 80 GiB at
# 1,468, 85 GiB at 2,012, 109 GiB at 5,536 before meshing, and 204 GiB at 6,604.
_SMALL_MULTISPECTRAL_PROFILE = DirectOdmResourceProfile(
    name="compact-multispectral",
    cpu="8",
    memory="48Gi",
    ephemeral_request="40Gi",
    ephemeral_limit="120Gi",
    gdal_cache_max_mib="4096",
)
_FILE_CLASSES = (
    (1600, _file_class("files-1600", "96Gi")),
    (2600, _file_class("files-2600", "112Gi")),
    (5600, _file_class("files-5600", "144Gi")),
)
_LARGEST_CLASS = _file_class("files-above-5600", "240Gi")
# Other asset classes keep the size tiers of before December 23. Their images hold about 4
# times the pixels of one multispectral band, so the multispectral peaks do not apply to them.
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
_FULL_PROFILE = DirectOdmResourceProfile(
    name="full",
    cpu="32",
    memory="320Gi",
    ephemeral_request="100Gi",
    ephemeral_limit="300Gi",
    gdal_cache_max_mib="16384",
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


def direct_odm_resource_profile(entry: Mapping[str, Any]) -> DirectOdmResourceProfile:
    """Choose the processor profile of an approved source inventory.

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

    if entry.get("asset_class") == "drone_multispectral":
        return _multispectral_profile(entry)
    file_count = _nonnegative_int(entry.get("file_count"))
    total_size = _nonnegative_int(entry.get("total_size"))
    if file_count is None or total_size is None:
        return _FULL_PROFILE
    if file_count <= 512 and total_size <= 8 * _GIBIBYTE:
        return _COMPACT_PROFILE
    if file_count <= 1200 and total_size <= 16 * _GIBIBYTE:
        return _BALANCED_PROFILE
    return _FULL_PROFILE


def _multispectral_profile(entry: Mapping[str, Any]) -> DirectOdmResourceProfile:
    """Return the memory class of a multispectral entry from its processed band-file count."""

    file_count = _nonnegative_int(entry.get("processing_file_count")) or _nonnegative_int(
        entry.get("file_count")
    )
    total_size = _nonnegative_int(entry.get("total_size"))
    if file_count is None:
        return _LARGEST_CLASS
    if file_count <= 512 and total_size is not None and total_size <= 8 * _GIBIBYTE:
        return _SMALL_MULTISPECTRAL_PROFILE
    for max_files, profile in _FILE_CLASSES:
        if file_count <= max_files:
            return profile
    return _LARGEST_CLASS
