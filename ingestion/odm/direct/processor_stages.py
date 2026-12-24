"""Name the stage Jobs of a staged direct-ODM processor and their order.

An entry with ``workspace_mode: cephfs_staged`` runs ODM as one Kubernetes Job per stage group
on the West CephFS scratch claim. The other modes run one processor Job that reserves the peak
of the whole run. Each stage Job resumes ODM in the same workspace, so a later stage reads what
an earlier stage wrote, and a failed stage keeps the workspace for a retry of that stage.

The groups follow the ODM resume points that the processor script already uses: ``sparse``
ends with the opensfm stage and the pose recipe, ``dense`` ends with odm_filterpoints and the
geometry guard, and ``products`` reruns from odm_meshing. The sizes of each group are in
:func:`ingestion.odm.direct.batch_profiles.direct_odm_stage_profile`. The measurements and the
design are in ``tmp/tasks/map/odm-stage-split-1223/README.md``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

STAGED_WORKSPACE_MODE = "cephfs_staged"
PROCESSOR_STAGES = ("sparse", "dense", "products")


def staged_processor(entry: Mapping[str, Any]) -> bool:
    """Return whether an approved entry runs its processor as stage Jobs.

    Args:
        entry: Approved direct-ODM entry.

    Returns:
        True when the entry's workspace mode is ``cephfs_staged``.
    """
    return entry.get("workspace_mode") == STAGED_WORKSPACE_MODE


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
    "PROCESSOR_STAGES",
    "STAGED_WORKSPACE_MODE",
    "checked_stage",
    "next_stage",
    "staged_processor",
]
