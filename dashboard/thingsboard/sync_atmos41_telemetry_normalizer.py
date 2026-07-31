"""Install the narrowly scoped ATMOS 41 raw-telemetry normalizer.

The Dragino SDI-12-LS uplink for the ATMOS station already reaches ThingsBoard
as ``data_data_sum``.  This helper adds a filter and transform branch to the
root rule chain which applies the checked-in JavaScript only to
``SDI-12-LS-US915-3`` and sends the normalized message through the existing
``Save Timeseries`` node.  The original telemetry path is preserved.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

from dashboard.thingsboard.thingsboard_api import (
    ThingsBoardSession,
    load_authenticated_session,
    session_request,
)
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    append_missing_connections as _append_missing_connections,
)
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    fetch_root_rule_chain_metadata as _fetch_root_rule_chain_metadata,
)
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    rule_chain_node as _rule_chain_node,
)
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    rule_node_index as _rule_node_index,
)
from dashboard.thingsboard.thingsboard_rule_chain_scripts import (
    run_update_script_test as _run_update_script_test,
)


DEVICE_NAME = "SDI-12-LS-US915-3"
FILTER_NODE_NAME = "ATMOS 41 raw payload filter"
TRANSFORM_NODE_NAME = "ATMOS 41 Gen2 R0! normalizer"
SAVE_TIMESERIES_NODE_NAME = "Save Timeseries"
SCRIPT_PATH = Path(__file__).with_name("atmos41_telemetry_normalizer.js")


def load_normalizer_script() -> str:
    """Load the checked-in ThingsBoard transform script.

    Returns:
        JavaScript source for the ATMOS 41 Gen2 normalizer.
    """

    return SCRIPT_PATH.read_text(encoding="utf-8")


def normalize_filter_script() -> str:
    """Build the fail-closed routing condition for the sole ATMOS device.

    Returns:
        ThingsBoard JavaScript that accepts only nonempty raw payloads from
        :data:`DEVICE_NAME`.
    """

    return (
        f'return metadata.deviceName === "{DEVICE_NAME}" && '
        'typeof msg.data_data_sum === "string" && msg.data_data_sum.length > 0;'
    )


def normalizer_metadata_update(metadata: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Build the idempotent ATMOS branch update for root-chain metadata.

    Args:
        metadata: Current ThingsBoard root rule-chain metadata.

    Returns:
        Deep-copied metadata plus whether nodes, scripts, or connections changed.

    Raises:
        ValueError: If the root-chain graph is malformed or has ambiguous required nodes.
    """

    updated = copy.deepcopy(metadata)
    rule_chain_id = updated.get("ruleChainId")
    if not isinstance(rule_chain_id, dict):
        raise ValueError("Rule-chain metadata has no object-shaped ruleChainId")

    nodes = updated.get("nodes")
    connections = updated.get("connections")
    if not isinstance(nodes, list) or not isinstance(connections, list):
        raise ValueError("Rule-chain metadata has no nodes/connections lists")

    changed = False
    type_switch_index = _rule_node_index(nodes, name="Message Type Switch")
    save_timeseries_index = _rule_node_index(nodes, name=SAVE_TIMESERIES_NODE_NAME)

    filter_matches = [
        index for index, node in enumerate(nodes) if node.get("name") == FILTER_NODE_NAME
    ]
    if len(filter_matches) > 1:
        raise ValueError(f"Found duplicate rule nodes named {FILTER_NODE_NAME!r}")
    if filter_matches:
        filter_index = filter_matches[0]
        filter_node = nodes[filter_index]
        if filter_node.get("type") != "org.thingsboard.rule.engine.filter.TbJsFilterNode":
            raise ValueError(f"Rule node {FILTER_NODE_NAME!r} has an unexpected type")
        expected_filter = normalize_filter_script()
        if filter_node.get("configuration", {}).get("jsScript") != expected_filter:
            filter_node.setdefault("configuration", {})["jsScript"] = expected_filter
            changed = True
    else:
        filter_index = len(nodes)
        nodes.append(
            _rule_chain_node(
                rule_chain_id=rule_chain_id,
                name=FILTER_NODE_NAME,
                node_type="org.thingsboard.rule.engine.filter.TbJsFilterNode",
                configuration={
                    "jsScript": normalize_filter_script(),
                    "scriptLang": "JS",
                    "tbelScript": "",
                },
                layout_x=940,
                layout_y=350,
            )
        )
        changed = True

    transform_matches = [
        index for index, node in enumerate(nodes) if node.get("name") == TRANSFORM_NODE_NAME
    ]
    if len(transform_matches) > 1:
        raise ValueError(f"Found duplicate rule nodes named {TRANSFORM_NODE_NAME!r}")
    if transform_matches:
        transform_index = transform_matches[0]
        transform_node = nodes[transform_index]
        if (
            transform_node.get("type")
            != "org.thingsboard.rule.engine.transform.TbTransformMsgNode"
        ):
            raise ValueError(f"Rule node {TRANSFORM_NODE_NAME!r} has an unexpected type")
        script = load_normalizer_script()
        if transform_node.get("configuration", {}).get("jsScript") != script:
            transform_node.setdefault("configuration", {})["jsScript"] = script
            changed = True
    else:
        transform_index = len(nodes)
        nodes.append(
            _rule_chain_node(
                rule_chain_id=rule_chain_id,
                name=TRANSFORM_NODE_NAME,
                node_type="org.thingsboard.rule.engine.transform.TbTransformMsgNode",
                configuration={
                    "jsScript": load_normalizer_script(),
                    "scriptLang": "JS",
                    "tbelScript": "",
                },
                layout_x=1200,
                layout_y=350,
            )
        )
        changed = True

    expected_connections = (
        (type_switch_index, filter_index, "Post telemetry"),
        (filter_index, transform_index, "True"),
        (transform_index, save_timeseries_index, "Success"),
    )
    changed = _append_missing_connections(connections, expected_connections) or changed

    return updated, changed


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
        ValueError: If the tenant engine reports an error or returns malformed output.
    """

    return _run_update_script_test(
        session,
        script=load_normalizer_script(),
        message={"data_data_sum": raw_response},
        metadata={"deviceName": DEVICE_NAME},
    )


def main() -> None:
    """Test or install the ATMOS normalizer from command-line arguments.

    Applying a rule-chain change requires a local snapshot of the prior metadata. Dry runs and
    tenant-side JavaScript tests do not mutate the rule chain.

    Raises:
        ValueError: If an apply lacks a snapshot or the tenant rule-chain contract is invalid.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("dashboard/thingsboard-credentials.secret.yaml"),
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
    metadata = _fetch_root_rule_chain_metadata(session)
    updated, changed = normalizer_metadata_update(metadata)
    if not changed:
        print("ATMOS 41 normalizer is already current")
        return
    if not args.apply:
        print("ATMOS 41 normalizer update is ready; rerun with --apply to persist it")
        return
    if args.snapshot is None:
        raise ValueError(
            "--apply requires --snapshot so the prior root rule chain is recoverable"
        )
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    session_request(
        session,
        path="/api/ruleChain/metadata",
        method="POST",
        payload=updated,
    )
    print(f"Applied ATMOS 41 normalizer; prior metadata saved to {args.snapshot}")


if __name__ == "__main__":
    main()
