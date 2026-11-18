"""Run ThingsBoard rule-chain commands through one authenticated lifecycle.

Own shared credentials, tenant-test dispatch, root reads, dry-run classification,
recovery snapshots, metadata mutation and terminal messages. Branch-specific graph
planners and authenticated transport retain their independent contracts."""

from __future__ import annotations
import argparse as _argparse
from collections.abc import Callable as _Callable, Sequence as _Sequence
from dataclasses import dataclass as _dataclass
import json as _json
from pathlib import Path as _Path
from typing import Any as _Any, Protocol
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH as _THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session as _load_authenticated_session,
)
from sensors.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
    session_request as _session_request,
)
from enum import StrEnum as _StrEnum
from sensors.thingsboard.thingsboard_rule_chain_metadata import (
    fetch_root_rule_chain_metadata as _fetch_root_rule_chain_metadata,
)
from common.io.json_helpers import write_json as _write_json


_MetadataUpdate = _Callable[
    [dict[str, _Any]],
    tuple[dict[str, _Any], bool],
]


_TestRunner = _Callable[
    [_argparse.Namespace, _ThingsBoardSession],
    dict[str, _Any] | None,
]


class RuleChainCommand(Protocol):
    """Callable command with optional command-line arguments."""

    def __call__(self, argv: _Sequence[str] | None = None) -> None:
        """Run with supplied arguments or the process command line."""
        ...


@_dataclass(frozen=True)
class RuleChainCommandMessages:
    """Hold the exact terminal messages selected by shared command dispatch.

    Attributes:
        current: Message emitted when the tenant graph already matches the plan.
        ready: Message emitted when a dry run finds a pending graph update.
        applied_template: Message emitted after mutation. ``{snapshot}`` is replaced with the
            parsed recovery-snapshot path.
    """

    current: str
    ready: str
    applied_template: str


def build_rule_chain_command(
    parser: _argparse.ArgumentParser,
    *,
    test_runner: _TestRunner,
    plan_update: _MetadataUpdate,
    messages: RuleChainCommandMessages,
) -> RuleChainCommand:
    """Build a tenant-test or snapshot-protected reconciliation command.

    The caller-owned parser supplies branch-specific tenant test arguments. This owner adds the
    common ThingsBoard credentials, recovery snapshot, and apply flags before returning a
    command that authenticates once and selects the shared test or reconciliation lifecycle.

    Args:
        parser: Parser already configured with branch-specific test arguments.
        test_runner: Branch-specific test dispatcher returning an object result, or ``None``
            when the command should reconcile the rule chain.
        plan_update: Pure branch-specific root-rule-chain graph planner.
        messages: Exact branch-specific current, ready, and applied messages.

    Returns:
        Command accepting optional arguments and returning after test output or reconciliation.

    Raises:
        OSError: If credentials, scripts, snapshots, or tenant requests fail.
        ValueError: If test input or root-rule-chain state is invalid, or a changed apply lacks
            a recovery snapshot.
    """

    parser.add_argument(
        "--config",
        type=_Path,
        default=_THINGSBOARD_CREDENTIALS_PATH,
        help="ThingsBoard credentials file (default: %(default)s)",
    )
    parser.add_argument(
        "--snapshot",
        type=_Path,
        help="Write the pre-change root-chain JSON before --apply.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist the idempotent root-chain update.",
    )

    def run_rule_chain_command(argv: _Sequence[str] | None = None) -> None:
        """Run the configured tenant test or rule-chain reconciliation."""

        args = parser.parse_args(argv)
        session = _load_authenticated_session(args.config)
        test_result = test_runner(args, session)
        if test_result is not None:
            print(_json.dumps(test_result, indent=2))
            return

        status = _reconcile_root_rule_chain(
            session,
            plan_update=plan_update,
            apply=args.apply,
            snapshot_path=args.snapshot,
        )
        if status is _RuleChainReconciliationStatus.CURRENT:
            print(messages.current)
            return
        if status is _RuleChainReconciliationStatus.READY:
            print(messages.ready)
            return
        print(messages.applied_template.format(snapshot=args.snapshot))

    return run_rule_chain_command


class _RuleChainReconciliationStatus(_StrEnum):
    """Describe the terminal state of one root-rule-chain reconciliation."""

    CURRENT = "current"
    READY = "ready"
    APPLIED = "applied"


def _reconcile_root_rule_chain(
    session: _ThingsBoardSession,
    *,
    plan_update: _MetadataUpdate,
    apply: bool,
    snapshot_path: _Path | None,
) -> _RuleChainReconciliationStatus:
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
        return _RuleChainReconciliationStatus.CURRENT
    if not apply:
        return _RuleChainReconciliationStatus.READY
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
    return _RuleChainReconciliationStatus.APPLIED


__all__ = ["RuleChainCommandMessages", "build_rule_chain_command"]
