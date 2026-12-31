"""Select resource reservations for approved direct-ODM source inventories.

This module is the sole owner of the named CPU, memory, scratch-storage, and GDAL-cache
profiles used by the direct-ODM processor. Source-copy reservations belong to the
transfer owner.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from common.values.numeric_values import nonnegative_int_or_none as _nonnegative_int
from ingestion.odm.direct.processor_stages import checked_stage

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

    file_count = _processed_file_count(entry)
    total_size = _nonnegative_int(entry.get("total_size"))
    if file_count is None:
        return _LARGEST_CLASS
    if file_count <= 512 and total_size is not None and total_size <= 8 * _GIBIBYTE:
        return _SMALL_MULTISPECTRAL_PROFILE
    for max_files, profile in _FILE_CLASSES:
        if file_count <= max_files:
            return profile
    return _LARGEST_CLASS


def _processed_file_count(entry: Mapping[str, Any]) -> int | None:
    """Return the processed band-file count of an entry, else its file count, else None."""

    return _nonnegative_int(entry.get("processing_file_count")) or _nonnegative_int(
        entry.get("file_count")
    )


@dataclass(frozen=True)
class _Line:
    """A memory line in GiB: ``intercept + slope * files / 1000``."""

    intercept: float
    slope: float

    def at(self, files: int) -> float:
        """Return the memory of the line at a processed file count, in GiB."""

        return self.intercept + self.slope * files / 1000


@dataclass(frozen=True)
class _StageFit:
    """The fitted peak-memory envelope and the CPU of one processor stage.

    The envelope is ``line``, held under ``tail`` when the measured peaks of the stage grow
    more slowly at large file counts. A flat tail is a plateau. The request adds 20% to the
    envelope, rounds up to 4 GiB, and stays between ``floor`` and ``cap``. The cap also bounds
    a retry after an OOM kill.
    """

    line: _Line
    tail: _Line | None
    floor: int
    cap: int
    small_cpu: str
    cpu: str


# Each stage Job of a staged multispectral processor reserves memory as a continuous function
# of its processed band-file count. Each envelope is the line, held under the tail where one
# is set, that lies over every peak RSS of the stage with the least area from 288 files to the
# largest measured count.
# NRP Prometheus measured the peaks on the December 23 reruns. A limit cannot reclaim RSS, but
# it can reclaim the page cache that the working set adds. Points (files, peak RSS in GiB):
#   sparse     (288, 6.6) (1,492, 13.7) (1,640, 14.9) (6,604, 14.5), 16 runs
#   depthmaps  (288, 2.5) (2,012, 7.1) (5,148, 10.5) (7,812, 9.4), 17 runs
#   dense      (288, 2.5) (1,524, 27.7) (5,148, 96.8) (5,536, 97.3) (7,812, 137.8), 17 runs
#   products   (288, 10.9) (1,468, 79.2) (1,880, 53.5) (6,604, 72.6), 14 runs
# Later runs added two products points: (1,040, 21.0), and (8,252, 126.0) from the Cd group
# that was OOM killed at 96 GiB in odm_orthophoto on December 30. The products tail runs from
# the 1,468 point to the 8,252 point, in place of the plateau at 79.2.
# The dense peaks are the peaks of the fusion, which the depthmaps stage leaves to dense.
# The reruns ran the sparse pass with triangulation. The production sparse pass is incremental
# first, which these runs did not measure. An OOM retry raises a stage up to its cap.
_HEADROOM = 1.2
_ROUND_GIB = 4
_SMALL_SET_FILES = 512
_STAGE_FITS = {
    "sparse": _StageFit(
        _Line(4.83, 6.139), _Line(14.9, 0), floor=8, cap=64, small_cpu="4", cpu="8"
    ),
    "depthmaps": _StageFit(
        _Line(4.92, 1.085), _Line(10.5, 0), floor=8, cap=64, small_cpu="8", cpu="16"
    ),
    "dense": _StageFit(_Line(-1.36, 19.067), None, floor=8, cap=256, small_cpu="4", cpu="8"),
    "products": _StageFit(
        _Line(-5.77, 57.881), _Line(69.073, 6.899), floor=16, cap=192, small_cpu="4", cpu="8"
    ),
}


def checked_stage_memory_gib(overrides: Mapping[str, Any]) -> dict[str, int]:
    """Return the stage memory overrides of an entry after a check of each stage and value.

    Args:
        overrides: The ``odm_stage_memory_gib`` of an entry, from stage name to GiB.

    Returns:
        The same overrides as a new dict.

    Raises:
        ValueError: If a name is not a processor stage, or a value is not a positive integer.
    """

    checked: dict[str, int] = {}
    for stage, gib in overrides.items():
        if type(gib) is not int or gib <= 0:
            raise ValueError(f"stage memory must be a positive integer: {stage}={gib!r}")
        checked[checked_stage(stage)] = gib
    return checked


def direct_odm_stage_profile(entry: Mapping[str, Any], stage: str) -> DirectOdmResourceProfile:
    """Choose the reservation of one stage Job of a staged multispectral processor.

    The memory is a continuous function of ``processing_file_count``, else ``file_count``:
    the fitted envelope of the stage plus 20%, rounded up to 4 GiB, between the floor and the
    cap of the stage. An entry without a count gets the cap. The CPU steps once, for sets of up
    to 512 files. An optional ``odm_stage_memory_gib`` mapping from stage name to a positive
    integer can raise the memory of that stage, for example after an OOM kill. The stage takes
    the larger of the two, so an override from an older, lower fit never lowers a newer fit.

    Args:
        entry: Approved direct-ODM entry of a ``drone_multispectral`` set.
        stage: One of the processor stages, ``sparse``, ``depthmaps``, ``dense``, or
            ``products``.

    Returns:
        The CPU, memory, scratch, and GDAL-cache reservation of that stage Job.

    Raises:
        ValueError: If the entry is not multispectral, the stage is unknown, or the memory
            overrides are not valid for :func:`checked_stage_memory_gib`.
    """

    if entry.get("asset_class") != "drone_multispectral":
        raise ValueError("staged processor sizes come from multispectral runs only")
    fit = _STAGE_FITS[checked_stage(stage)]
    file_count = _processed_file_count(entry)
    memory_gib = fit.cap
    if file_count is not None:
        envelope = fit.line.at(file_count)
        if fit.tail is not None:
            envelope = min(envelope, fit.tail.at(file_count))
        rounded = math.ceil(envelope * _HEADROOM / _ROUND_GIB) * _ROUND_GIB
        memory_gib = min(fit.cap, max(fit.floor, rounded))
    override = checked_stage_memory_gib(entry.get("odm_stage_memory_gib") or {}).get(stage)
    if override is not None:
        memory_gib = max(memory_gib, override)
    small = file_count is not None and file_count <= _SMALL_SET_FILES
    cpu = fit.small_cpu if small else fit.cpu
    few = cpu == "4"
    return DirectOdmResourceProfile(
        name=f"{stage}-{memory_gib}gi",
        cpu=cpu,
        memory=f"{memory_gib}Gi",
        ephemeral_request="40Gi" if few else "75Gi",
        ephemeral_limit="120Gi" if few else "225Gi",
        gdal_cache_max_mib="4096" if few else "8192",
    )


def direct_odm_stage_memory_cap_gib(stage: str) -> int:
    """Return the largest memory in GiB that a stage Job may request, after any OOM retry.

    Raises:
        ValueError: If the stage is unknown.
    """

    return _STAGE_FITS[checked_stage(stage)].cap
