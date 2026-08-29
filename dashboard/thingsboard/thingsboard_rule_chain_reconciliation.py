"""Apply root-rule-chain plans through one snapshot-protected transaction.

Rule-chain modules own branch-specific graph planning, command modules own tenant test inputs
and operator messages, and the shared command owner handles common CLI dispatch. This module
owns the reusable authenticated read, dry-run/apply decision, recovery snapshot, and
root-metadata mutation lifecycle between those boundaries.
"""

from __future__ import annotations

from collections.abc import Callable as _Callable
from enum import StrEnum as _StrEnum
from pathlib import Path as _Path
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    fetch_root_rule_chain_metadata as _fetch_root_rule_chain_metadata,
)
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from dashboard.thingsboard.thingsboard_transport import session_request as _session_request
from scripts.json_helpers import write_json as _write_json

_MetadataUpdate = _Callable[
    [dict[str, _Any]],
    tuple[dict[str, _Any], bool],
]


class RuleChainReconciliationStatus(_StrEnum):
    """Describe the terminal state of one root-rule-chain reconciliation."""

    CURRENT = "current"
    READY = "ready"
    APPLIED = "applied"


def reconcile_root_rule_chain(
    session: _ThingsBoardSession,
    *,
    plan_update: _MetadataUpdate,
    apply: bool,
    snapshot_path: _Path | None,
) -> RuleChainReconciliationStatus:
    """Plan and optionally apply one snapshot-protected root-rule-chain update.

    Args:
        session: Authenticated ThingsBoard connection used for the read and optional write.
        plan_update: Pure branch-specific planner returning updated metadata and whether it
            differs from the current root rule chain.
        apply: Whether a changed plan may be persisted.
        snapshot_path: Required pre-change metadata destination when ``apply`` is true and the
            plan has changes.

    Returns:
        ``CURRENT`` when no change is needed, ``READY`` for a changed dry run, or ``APPLIED``
        after the recovery snapshot and metadata mutation succeed.

    Raises:
        OSError: If the snapshot cannot be written or the authenticated request fails.
        ValueError: If root metadata is invalid, planning fails, or a changed apply lacks a
            snapshot path.
    """

    metadata = _fetch_root_rule_chain_metadata(session)
    updated, changed = plan_update(metadata)
    if not changed:
        return RuleChainReconciliationStatus.CURRENT
    if not apply:
        return RuleChainReconciliationStatus.READY
    if snapshot_path is None:
        raise ValueError(
            "--apply requires --snapshot so the prior root rule chain is recoverable"
        )
    _write_json(snapshot_path, metadata, create_parents=True)
    _session_request(
        session,
        path="/api/ruleChain/metadata",
        method="POST",
        payload=updated,
    )
    return RuleChainReconciliationStatus.APPLIED


__all__ = ["RuleChainReconciliationStatus", "reconcile_root_rule_chain"]
