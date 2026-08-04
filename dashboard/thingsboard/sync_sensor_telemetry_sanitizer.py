"""Install documented-sentinel sanitization ahead of ThingsBoard telemetry writes.

The branch-specific updater owns the sanitizer node and routing policy while shared rule-chain
owners supply graph insertion and live JavaScript test execution.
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
    rule_chain_connection_exists as _rule_chain_connection_exists,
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


MESSAGE_TYPE_SWITCH_NODE_NAME = "Message Type Switch"
SANITIZER_NODE_NAME = "Documented sensor sentinel sanitizer"
SAVE_TIMESERIES_NODE_NAME = "Save Timeseries"
RETIRED_TEROS_RULE_CHAIN_NODE_NAME = "TEROS-22"
RULE_CHAIN_INPUT_NODE_TYPE = "org.thingsboard.rule.engine.flow.TbRuleChainInputNode"
SCRIPT_PATH = Path(__file__).with_name("sensor_telemetry_sanitizer.js")


def load_sanitizer_script() -> str:
    """Return the versioned ThingsBoard transform script."""

    return SCRIPT_PATH.read_text(encoding="utf-8")


def _disconnect_retired_teros_branch(
    nodes: list[dict[str, Any]],
    connections: list[dict[str, Any]],
    *,
    save_index: int,
) -> bool:
    """Disconnect the obsolete post-save TEROS branch when it has the known shape.

    The legacy child transform receives every successfully saved telemetry message, uses an
    unrelated stale ``temperature`` key, and does not return the transform envelope required
    by ThingsBoard. Current TEROS telemetry is already stored through ``temp`` and
    ``matric_potential`` after passing through the canonical sanitizer.

    Args:
        nodes: Root rule-chain nodes in index order.
        connections: Mutable root rule-chain connection list.
        save_index: Index of the canonical ``Save Timeseries`` node.

    Returns:
        ``True`` when the known post-save connection was removed.

    Raises:
        ValueError: If the named node is duplicated, has a different type, or is connected
            through an unexpected route that requires operator review.
    """

    matches = [
        index
        for index, node in enumerate(nodes)
        if node.get("name") == RETIRED_TEROS_RULE_CHAIN_NODE_NAME
    ]
    if not matches:
        return False
    if len(matches) != 1:
        raise ValueError(
            f"Found duplicate rule nodes named {RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r}"
        )

    retired_index = matches[0]
    if nodes[retired_index].get("type") != RULE_CHAIN_INPUT_NODE_TYPE:
        raise ValueError(
            f"Rule node {RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r} has an unexpected type"
        )

    expected_connection = {
        "fromIndex": save_index,
        "toIndex": retired_index,
        "type": "Success",
    }
    inbound = [
        connection for connection in connections if connection.get("toIndex") == retired_index
    ]
    if any(connection != expected_connection for connection in inbound):
        raise ValueError(
            f"Rule node {RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r} has an unexpected inbound path"
        )
    if len(inbound) > 1:
        raise ValueError(
            f"Rule node {RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r} has duplicate inbound paths"
        )
    if not inbound:
        return False

    connections.remove(expected_connection)
    return True


def sanitizer_metadata_update(metadata: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Insert the sanitizer and disconnect the obsolete post-save TEROS branch.

    Args:
        metadata: Current ThingsBoard root rule-chain metadata.

    Returns:
        Deep-copied metadata plus whether nodes, scripts, or connections changed.

    Raises:
        ValueError: If the root-chain graph is malformed or lacks one replaceable save path.
    """

    updated = copy.deepcopy(metadata)
    rule_chain_id = updated.get("ruleChainId")
    nodes = updated.get("nodes")
    connections = updated.get("connections")
    if not isinstance(rule_chain_id, dict):
        raise ValueError("Rule-chain metadata has no object-shaped ruleChainId")
    if not isinstance(nodes, list) or not isinstance(connections, list):
        raise ValueError("Rule-chain metadata has no nodes/connections lists")

    switch_index = _rule_node_index(nodes, name=MESSAGE_TYPE_SWITCH_NODE_NAME)
    save_index = _rule_node_index(nodes, name=SAVE_TIMESERIES_NODE_NAME)
    matches = [
        index for index, node in enumerate(nodes) if node.get("name") == SANITIZER_NODE_NAME
    ]
    if len(matches) > 1:
        raise ValueError(f"Found duplicate rule nodes named {SANITIZER_NODE_NAME!r}")

    changed = False
    if matches:
        sanitizer_index = matches[0]
        sanitizer_node = nodes[sanitizer_index]
        if (
            sanitizer_node.get("type")
            != "org.thingsboard.rule.engine.transform.TbTransformMsgNode"
        ):
            raise ValueError(f"Rule node {SANITIZER_NODE_NAME!r} has an unexpected type")
        if sanitizer_node.get("configuration", {}).get("jsScript") != load_sanitizer_script():
            sanitizer_node.setdefault("configuration", {})["jsScript"] = (
                load_sanitizer_script()
            )
            changed = True
    else:
        sanitizer_index = len(nodes)
        nodes.append(
            _rule_chain_node(
                rule_chain_id=rule_chain_id,
                name=SANITIZER_NODE_NAME,
                node_type="org.thingsboard.rule.engine.transform.TbTransformMsgNode",
                configuration={
                    "jsScript": load_sanitizer_script(),
                    "scriptLang": "JS",
                    "tbelScript": "",
                },
                layout_x=520,
                layout_y=300,
            )
        )
        changed = True

    direct_connection = {
        "fromIndex": switch_index,
        "toIndex": save_index,
        "type": "Post telemetry",
    }
    if direct_connection in connections:
        connections.remove(direct_connection)
        changed = True
    elif not _rule_chain_connection_exists(
        connections,
        from_index=switch_index,
        to_index=sanitizer_index,
        relation_type="Post telemetry",
    ):
        raise ValueError("Root rule chain has no telemetry-save path to replace")

    required_connections = (
        (switch_index, sanitizer_index, "Post telemetry"),
        (sanitizer_index, save_index, "Success"),
    )
    changed = _append_missing_connections(connections, required_connections) or changed
    changed = (
        _disconnect_retired_teros_branch(
            nodes,
            connections,
            save_index=save_index,
        )
        or changed
    )
    return updated, changed


def test_sanitizer_script(
    session: ThingsBoardSession, *, message: dict[str, Any], device_name: str
) -> dict[str, Any]:
    """Run the checked-in sanitizer through the tenant test engine.

    Args:
        session: Authenticated ThingsBoard connection for the script request.
        message: Telemetry object containing sentinel candidates.
        device_name: Device identity used to select sanitizer policy.

    Returns:
        Object-shaped telemetry emitted by the sanitizer.

    Raises:
        ValueError: If the tenant engine reports an error or returns malformed output.
    """

    return _run_update_script_test(
        session,
        script=load_sanitizer_script(),
        message=message,
        metadata={"deviceName": device_name},
    )


def main() -> None:
    """Test, preview, or persist the scoped root-chain update."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("dashboard/thingsboard-credentials.secret.yaml")
    )
    parser.add_argument("--device-name", help="Device used with --test-message")
    parser.add_argument(
        "--test-message", help="JSON telemetry object to run through the script"
    )
    parser.add_argument(
        "--snapshot", type=Path, help="Required pre-change snapshot for --apply"
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    session = load_authenticated_session(args.config)
    if args.test_message is not None:
        if not args.device_name:
            raise ValueError("--test-message requires --device-name")
        message = json.loads(args.test_message)
        if not isinstance(message, dict):
            raise ValueError("--test-message must decode to a JSON object")
        result = test_sanitizer_script(session, message=message, device_name=args.device_name)
        print(json.dumps(result, indent=2))
        return

    metadata = _fetch_root_rule_chain_metadata(session)
    updated, changed = sanitizer_metadata_update(metadata)
    if not changed:
        print("Sensor telemetry sanitizer is already current")
        return
    if not args.apply:
        print("Sensor telemetry sanitizer update is ready; rerun with --apply to persist it")
        return
    if args.snapshot is None:
        raise ValueError(
            "--apply requires --snapshot so the prior root rule chain is recoverable"
        )
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    session_request(session, path="/api/ruleChain/metadata", method="POST", payload=updated)
    print(f"Applied sensor telemetry sanitizer; prior metadata saved to {args.snapshot}")


if __name__ == "__main__":
    main()
