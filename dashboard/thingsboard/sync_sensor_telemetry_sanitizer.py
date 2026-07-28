"""Install documented-sentinel sanitization ahead of ThingsBoard telemetry writes."""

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
from dashboard.thingsboard.sync_atmos41_telemetry_normalizer import (
    fetch_root_rule_chain_metadata,
)


MESSAGE_TYPE_SWITCH_NODE_NAME = "Message Type Switch"
SANITIZER_NODE_NAME = "Documented sensor sentinel sanitizer"
SAVE_TIMESERIES_NODE_NAME = "Save Timeseries"
SCRIPT_PATH = Path(__file__).with_name("sensor_telemetry_sanitizer.js")


def load_sanitizer_script() -> str:
    """Return the versioned ThingsBoard transform script."""

    return SCRIPT_PATH.read_text(encoding="utf-8")


def _node_index(nodes: list[dict[str, Any]], *, name: str) -> int:
    matches = [index for index, node in enumerate(nodes) if node.get("name") == name]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one rule node named {name!r}; found {len(matches)}"
        )
    return matches[0]


def _new_node(
    *, rule_chain_id: dict[str, Any], layout_x: int, layout_y: int
) -> dict[str, Any]:
    return {
        "ruleChainId": rule_chain_id,
        "type": "org.thingsboard.rule.engine.transform.TbTransformMsgNode",
        "name": SANITIZER_NODE_NAME,
        "debugSettings": {"failuresEnabled": False, "allEnabled": False},
        "singletonMode": False,
        "queueName": None,
        "configurationVersion": 1,
        "configuration": {
            "jsScript": load_sanitizer_script(),
            "scriptLang": "JS",
            "tbelScript": "",
        },
        "externalId": None,
        "additionalInfo": {"description": None, "layoutX": layout_x, "layoutY": layout_y},
    }


def _has_connection(
    connections: list[dict[str, Any]], *, from_index: int, to_index: int, relation_type: str
) -> bool:
    return any(
        connection.get("fromIndex") == from_index
        and connection.get("toIndex") == to_index
        and connection.get("type") == relation_type
        for connection in connections
    )


def sanitizer_metadata_update(metadata: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Insert the sanitizer in the only root telemetry-save path idempotently."""

    updated = copy.deepcopy(metadata)
    rule_chain_id = updated.get("ruleChainId")
    nodes = updated.get("nodes")
    connections = updated.get("connections")
    if not isinstance(rule_chain_id, dict):
        raise ValueError("Rule-chain metadata has no object-shaped ruleChainId")
    if not isinstance(nodes, list) or not isinstance(connections, list):
        raise ValueError("Rule-chain metadata has no nodes/connections lists")

    switch_index = _node_index(nodes, name=MESSAGE_TYPE_SWITCH_NODE_NAME)
    save_index = _node_index(nodes, name=SAVE_TIMESERIES_NODE_NAME)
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
        nodes.append(_new_node(rule_chain_id=rule_chain_id, layout_x=520, layout_y=300))
        changed = True

    direct_connection = {
        "fromIndex": switch_index,
        "toIndex": save_index,
        "type": "Post telemetry",
    }
    if direct_connection in connections:
        connections.remove(direct_connection)
        changed = True
    elif not _has_connection(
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
    for from_index, to_index, relation_type in required_connections:
        if not _has_connection(
            connections,
            from_index=from_index,
            to_index=to_index,
            relation_type=relation_type,
        ):
            connections.append(
                {"fromIndex": from_index, "toIndex": to_index, "type": relation_type}
            )
            changed = True
    return updated, changed


def test_sanitizer_script(
    session: ThingsBoardSession, *, message: dict[str, Any], device_name: str
) -> dict[str, Any]:
    """Run the checked-in transform through the tenant JavaScript engine."""

    response = session_request(
        session,
        path="/api/ruleChain/testScript?scriptLang=JS",
        method="POST",
        payload={
            "script": load_sanitizer_script(),
            "scriptType": "update",
            "argNames": ["msg", "metadata", "msgType"],
            "msg": json.dumps(message),
            "metadata": {"deviceName": device_name},
            "msgType": "POST_TELEMETRY_REQUEST",
        },
    )
    if not isinstance(response, dict) or response.get("error"):
        raise ValueError(f"ThingsBoard script test failed: {response}")
    output = response.get("output")
    if not isinstance(output, str):
        raise ValueError("ThingsBoard script test did not return output text")
    result = json.loads(output)
    if not isinstance(result, dict):
        raise ValueError("ThingsBoard script test output is not an object")
    return result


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
        result = test_sanitizer_script(
            session, message=message, device_name=args.device_name
        )
        print(json.dumps(result, indent=2))
        return

    metadata = fetch_root_rule_chain_metadata(session)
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
