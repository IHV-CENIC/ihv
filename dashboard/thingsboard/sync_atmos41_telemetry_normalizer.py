"""Test or install the narrowly scoped ATMOS 41 telemetry normalizer.

Rule-node reconciliation and graph planning belong to
:mod:`dashboard.thingsboard.atmos41_normalizer_rule_chain`. This command retains its
JavaScript-engine test input, graph planner, and exact messages while the shared command owner
handles authentication, common flags, output, and reconciliation dispatch.
"""

from __future__ import annotations

import argparse
from typing import Any

from dashboard.thingsboard import atmos41_normalizer_rule_chain
from dashboard.thingsboard.thingsboard_rule_chain_command import (
    RuleChainCommandMessages as _RuleChainCommandMessages,
)
from dashboard.thingsboard.thingsboard_rule_chain_command import (
    build_rule_chain_command as _build_rule_chain_command,
)
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    load_rule_chain_script as _load_rule_chain_script,
)
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    run_update_script_test as _run_update_script_test,
)
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession


def _normalizer_test_result(
    args: argparse.Namespace,
    session: ThingsBoardSession,
) -> dict[str, Any] | None:
    """Run the requested ATMOS tenant test or select reconciliation.

    Args:
        args: Parsed command arguments containing the optional raw response.
        session: Authenticated ThingsBoard connection for a requested test.

    Returns:
        Tenant test output, or ``None`` when no test was requested.

    Raises:
        OSError: If the checked-in normalizer script cannot be read.
        ValueError: If the tenant engine reports an error or returns malformed output.
    """

    if args.test_raw is None:
        return None
    return _run_update_script_test(
        session,
        script=_load_rule_chain_script("atmos41-normalizer"),
        message={"data_data_sum": args.test_raw},
        metadata={"deviceName": atmos41_normalizer_rule_chain.DEVICE_NAME},
    )


_parser = argparse.ArgumentParser(description=__doc__)
_parser.add_argument(
    "--test-raw",
    help="Run this raw R0! response through the live ThingsBoard JavaScript engine.",
)
main = _build_rule_chain_command(
    _parser,
    test_runner=_normalizer_test_result,
    plan_update=atmos41_normalizer_rule_chain.normalizer_metadata_update,
    messages=_RuleChainCommandMessages(
        current="ATMOS 41 normalizer is already current",
        ready="ATMOS 41 normalizer update is ready; rerun with --apply to persist it",
        applied_template="Applied ATMOS 41 normalizer; prior metadata saved to {snapshot}",
    ),
)


__all__ = ["main"]


if __name__ == "__main__":
    main()
