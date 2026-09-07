"""Compose ThingsBoard rule-chain commands through one authenticated lifecycle.

Rule-chain commands retain their tenant test arguments, test-input validation, graph planners,
and exact operator messages. This module owns their shared credentials, snapshot and apply
arguments, authenticated session setup, canonical test-result output, reconciliation dispatch,
and terminal status selection.
"""

from __future__ import annotations

import argparse as _argparse
from collections.abc import Callable as _Callable, Sequence as _Sequence
from dataclasses import dataclass as _dataclass
import json as _json
from pathlib import Path as _Path
from typing import Any as _Any, Protocol

from dashboard.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH as _THINGSBOARD_CREDENTIALS_PATH,
)
from dashboard.thingsboard.thingsboard_auth import (
    load_authenticated_session as _load_authenticated_session,
)
from dashboard.thingsboard.thingsboard_rule_chain_reconciliation import (
    RuleChainReconciliationStatus as _RuleChainReconciliationStatus,
)
from dashboard.thingsboard.thingsboard_rule_chain_reconciliation import (
    reconcile_root_rule_chain as _reconcile_root_rule_chain,
)
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)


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


__all__ = ["RuleChainCommandMessages", "build_rule_chain_command"]
