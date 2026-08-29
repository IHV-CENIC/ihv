"""Test or install the documented sensor-sentinel sanitizer.

Rule-node reconciliation and graph planning belong to
:mod:`dashboard.thingsboard.sensor_telemetry_sanitizer_rule_chain`. The shared reconciliation
owner handles root metadata and snapshot-protected mutation; this command retains its
JavaScript-engine test inputs, validation, graph planner, and exact messages while the shared
command owner handles authentication, common flags, output, and reconciliation dispatch.
"""

from __future__ import annotations

import argparse as _argparse
import json as _json
from typing import Any as _Any

from dashboard.thingsboard import sensor_telemetry_sanitizer_rule_chain as _rule_chain
from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from dashboard.thingsboard.thingsboard_rule_chain_command import (
    RuleChainCommandMessages as _RuleChainCommandMessages,
)
from dashboard.thingsboard.thingsboard_rule_chain_command import (
    build_rule_chain_command as _build_rule_chain_command,
)
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    run_update_script_test as _run_update_script_test,
)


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


def _sanitizer_test_result(
    args: _argparse.Namespace,
    session: _ThingsBoardSession,
) -> dict[str, _Any] | None:
    """Validate and run the requested sanitizer tenant test.

    Args:
        args: Parsed command arguments containing the optional JSON test message and device.
        session: Authenticated ThingsBoard connection for a requested test.

    Returns:
        Tenant test output, or ``None`` when no test was requested.

    Raises:
        ValueError: If a test lacks a device or its message is not a JSON object.
    """

    if args.test_message is None:
        return None
    if not args.device_name:
        raise ValueError("--test-message requires --device-name")
    message = _json.loads(args.test_message)
    if not isinstance(message, dict):
        raise ValueError("--test-message must decode to a JSON object")
    return test_sanitizer_script(
        session,
        message=message,
        device_name=args.device_name,
    )


_parser = _argparse.ArgumentParser(description=__doc__)
_parser.add_argument("--device-name", help="Device used with --test-message")
_parser.add_argument(
    "--test-message",
    help="JSON telemetry object to run through the live ThingsBoard JavaScript engine.",
)
main = _build_rule_chain_command(
    _parser,
    test_runner=_sanitizer_test_result,
    plan_update=_rule_chain.sanitizer_metadata_update,
    messages=_RuleChainCommandMessages(
        current="Sensor telemetry sanitizer is already current",
        ready=("Sensor telemetry sanitizer update is ready; rerun with --apply to persist it"),
        applied_template=(
            "Applied sensor telemetry sanitizer; prior metadata saved to {snapshot}"
        ),
    ),
)


__all__ = ["main", "test_sanitizer_script"]


if __name__ == "__main__":
    main()
