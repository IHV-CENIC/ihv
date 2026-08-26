"""Test or install the narrowly scoped ATMOS 41 telemetry normalizer.

Rule-node reconciliation and graph planning belong to
:mod:`dashboard.thingsboard.atmos41_normalizer_rule_chain`. The shared reconciliation owner
handles root metadata and snapshot-protected mutation; this command retains authentication
setup, JavaScript-engine test inputs, CLI flags, output, and exit flow.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard import atmos41_normalizer_rule_chain
from dashboard.thingsboard.thingsboard_auth import load_authenticated_session
from dashboard.thingsboard.thingsboard_rule_chain_reconciliation import (
    RuleChainReconciliationStatus as _RuleChainReconciliationStatus,
)
from dashboard.thingsboard.thingsboard_rule_chain_reconciliation import (
    reconcile_root_rule_chain as _reconcile_root_rule_chain,
)
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    run_update_script_test as _run_update_script_test,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def test_normalizer_script(
    session: ThingsBoardSession, *, raw_response: str
) -> dict[str, Any]:
    """Execute the checked-in ATMOS transform through the tenant test engine.

    Args:
        session: Authenticated ThingsBoard connection for the script request.
        raw_response: Dragino ``R0!`` response supplied as ``data_data_sum``.

    Returns:
        Object-shaped telemetry emitted by the normalizer.

    Raises:
        OSError: If the checked-in transform script cannot be read.
        ValueError: If the tenant engine reports an error or returns malformed output.
    """

    return _run_update_script_test(
        session,
        script=atmos41_normalizer_rule_chain.load_normalizer_script(),
        message={"data_data_sum": raw_response},
        metadata={"deviceName": atmos41_normalizer_rule_chain.DEVICE_NAME},
    )


def main() -> None:
    """Test or install the ATMOS normalizer from command-line arguments.

    Applying a rule-chain change requires a local snapshot of the prior metadata. Dry runs and
    tenant-side JavaScript tests do not mutate the rule chain.

    Raises:
        OSError: If the checked-in script or requested snapshot cannot be read or written.
        ValueError: If an apply lacks a snapshot or the tenant rule-chain contract is invalid.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
        help="ThingsBoard credentials file (default: %(default)s)",
    )
    parser.add_argument(
        "--snapshot",
        type=Path,
        help="Write the pre-change root-chain JSON before --apply.",
    )
    parser.add_argument(
        "--test-raw",
        help="Run this raw R0! response through the live ThingsBoard JavaScript engine.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist the idempotent root-chain update.",
    )
    args = parser.parse_args()

    session = load_authenticated_session(args.config)
    if args.test_raw is not None:
        result = test_normalizer_script(session, raw_response=args.test_raw)
        print(json.dumps(result, indent=2))
        return
    status = _reconcile_root_rule_chain(
        session,
        plan_update=atmos41_normalizer_rule_chain.normalizer_metadata_update,
        apply=args.apply,
        snapshot_path=args.snapshot,
    )
    if status is _RuleChainReconciliationStatus.CURRENT:
        print("ATMOS 41 normalizer is already current")
        return
    if status is _RuleChainReconciliationStatus.READY:
        print("ATMOS 41 normalizer update is ready; rerun with --apply to persist it")
        return
    print(f"Applied ATMOS 41 normalizer; prior metadata saved to {args.snapshot}")


__all__ = ["main", "test_normalizer_script"]


if __name__ == "__main__":
    main()
