"""Test or install the documented sensor-sentinel sanitizer.

Rule-node reconciliation and graph planning belong to
:mod:`dashboard.thingsboard.sensor_telemetry_sanitizer_rule_chain`. The shared reconciliation
owner handles root metadata and snapshot-protected mutation; this command retains
authentication setup, JavaScript-engine test inputs, CLI flags, output, and exit flow.
"""

from __future__ import annotations

import argparse as _argparse
import json as _json
from pathlib import Path as _Path
from typing import Any as _Any

from dashboard.thingsboard import sensor_telemetry_sanitizer_rule_chain as _rule_chain
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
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
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    run_update_script_test as _run_update_script_test,
)
from dashboard.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH


def test_sanitizer_script(
    session: _ThingsBoardSession,
    *,
    message: dict[str, _Any],
    device_name: str,
) -> dict[str, _Any]:
    """Execute the checked-in sanitizer through the tenant test engine.

    Args:
        session: Authenticated ThingsBoard connection for the script request.
        message: Telemetry object containing sentinel candidates.
        device_name: Device identity used to select sanitizer policy.

    Returns:
        Object-shaped telemetry emitted by the sanitizer.

    Raises:
        OSError: If the checked-in transform script cannot be read.
        ValueError: If the tenant engine reports an error or returns malformed output.
    """

    return _run_update_script_test(
        session,
        script=_rule_chain.load_sanitizer_script(),
        message=message,
        metadata={"deviceName": device_name},
    )


def main() -> None:
    """Test or install the sensor sanitizer from command-line arguments.

    Applying a rule-chain change requires a local snapshot of the prior metadata. Dry runs and
    tenant-side JavaScript tests do not mutate the rule chain.

    Raises:
        OSError: If the checked-in script or requested snapshot cannot be read or written.
        ValueError: If arguments or the tenant rule-chain contract are invalid.
    """

    parser = _argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=_Path,
        default=THINGSBOARD_CREDENTIALS_PATH,
        help="ThingsBoard credentials file (default: %(default)s)",
    )
    parser.add_argument("--device-name", help="Device used with --test-message")
    parser.add_argument(
        "--test-message",
        help="JSON telemetry object to run through the live ThingsBoard JavaScript engine.",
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
    args = parser.parse_args()

    session = _load_authenticated_session(args.config)
    if args.test_message is not None:
        if not args.device_name:
            raise ValueError("--test-message requires --device-name")
        message = _json.loads(args.test_message)
        if not isinstance(message, dict):
            raise ValueError("--test-message must decode to a JSON object")
        result = test_sanitizer_script(
            session,
            message=message,
            device_name=args.device_name,
        )
        print(_json.dumps(result, indent=2))
        return

    status = _reconcile_root_rule_chain(
        session,
        plan_update=_rule_chain.sanitizer_metadata_update,
        apply=args.apply,
        snapshot_path=args.snapshot,
    )
    if status is _RuleChainReconciliationStatus.CURRENT:
        print("Sensor telemetry sanitizer is already current")
        return
    if status is _RuleChainReconciliationStatus.READY:
        print("Sensor telemetry sanitizer update is ready; rerun with --apply to persist it")
        return
    print(f"Applied sensor telemetry sanitizer; prior metadata saved to {args.snapshot}")


__all__ = ["main", "test_sanitizer_script"]


if __name__ == "__main__":
    main()
