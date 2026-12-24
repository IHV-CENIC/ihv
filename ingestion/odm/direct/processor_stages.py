"""Name the stage Jobs of a staged direct-ODM processor and their order.

An entry with ``workspace_mode: cephfs_staged`` runs ODM as one Kubernetes Job per stage group
on the West CephFS scratch claim. The other modes run one processor Job that reserves the peak
of the whole run. Each stage Job resumes ODM in the same workspace, so a later stage reads what
an earlier stage wrote, and a failed stage keeps the workspace for a retry of that stage.

The groups follow the ODM resume points that the processor script already uses: ``sparse`` ends
with the opensfm stage and the pose recipe, ``depthmaps`` runs the OpenMVS depth maps,
``dense`` fuses them and ends with odm_filterpoints and the geometry guard, and ``products``
reruns from odm_meshing. The split of the depth maps from their fusion is an edit of the
``ihv-odm`` image, ``IHV_OPENMVS_PHASE`` in ``ingestion/odm/image/patch_odm.py``. The sizes of
each group are in :func:`ingestion.odm.direct.batch_profiles.direct_odm_stage_profile`. The
measurements and the design are in ``tmp/tasks/map/odm-stage-split-1223/README.md``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

STAGED_WORKSPACE_MODE = "cephfs_staged"
MULTISPECTRAL_WORKSPACE_MODE_SETTING = "MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE"
PROCESSOR_STAGES = ("sparse", "depthmaps", "dense", "products")


def staged_processor(entry: Mapping[str, Any]) -> bool:
    """Return whether an approved entry runs its processor as stage Jobs.

    Args:
        entry: Approved direct-ODM entry.

    Returns:
        True when the entry's workspace mode is ``cephfs_staged``.
    """
    return entry.get("workspace_mode") == STAGED_WORKSPACE_MODE


def default_workspace_mode(asset_class: object) -> str:
    """Return the workspace mode of a newly approved entry whose set record names none.

    ``MAP_DIRECT_ODM_MULTISPECTRAL_WORKSPACE_MODE`` in the run launcher of ``dagster.yaml``
    picks the mode of multispectral entries: ``node_local``, the default, or
    ``cephfs_staged``. Other asset classes stay ``node_local``. Entries that are already
    approved keep their mode.

    Args:
        asset_class: Asset class of the set.

    Returns:
        ``node_local`` or ``cephfs_staged``.

    Raises:
        ValueError: If the setting names another mode.
    """
    if asset_class != "drone_multispectral":
        return "node_local"
    mode = os.environ.get(MULTISPECTRAL_WORKSPACE_MODE_SETTING, "").strip() or "node_local"
    if mode not in {"node_local", STAGED_WORKSPACE_MODE}:
        raise ValueError(
            f"{MULTISPECTRAL_WORKSPACE_MODE_SETTING} must be node_local or "
            f"{STAGED_WORKSPACE_MODE}, not {mode!r}"
        )
    return mode


def next_stage(stage: str) -> str | None:
    """Return the stage that follows a finished stage, or None after the last stage.

    Args:
        stage: One of :data:`PROCESSOR_STAGES`.

    Returns:
        The next stage name, or None when ``stage`` is the last stage.

    Raises:
        ValueError: If ``stage`` is not a processor stage.
    """
    position = PROCESSOR_STAGES.index(checked_stage(stage))
    return PROCESSOR_STAGES[position + 1] if position + 1 < len(PROCESSOR_STAGES) else None


def checked_stage(stage: object) -> str:
    """Return a processor stage name after a check.

    Args:
        stage: Value read from an execution record or a caller.

    Returns:
        The same stage name.

    Raises:
        ValueError: If the value is not one of :data:`PROCESSOR_STAGES`.
    """
    if stage not in PROCESSOR_STAGES:
        raise ValueError(f"unknown direct ODM processor stage: {stage!r}")
    return str(stage)


__all__ = [
    "MULTISPECTRAL_WORKSPACE_MODE_SETTING",
    "PROCESSOR_STAGES",
    "STAGED_WORKSPACE_MODE",
    "checked_stage",
    "default_workspace_mode",
    "next_stage",
    "staged_processor",
]
