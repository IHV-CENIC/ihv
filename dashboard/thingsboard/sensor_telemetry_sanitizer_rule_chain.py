"""Plan the idempotent sensor-sanitizer root rule-chain update.

This direct owner loads the checked-in transform, reconciles its rule node and required graph
connections, and removes the known obsolete TEROS child route. The synchronizer retains tenant
test input and exact messages, while the shared command and reconciliation owners handle common
CLI, authentication, snapshots, mutation, and status dispatch.
"""

from __future__ import annotations

import copy as _copy
from pathlib import Path as _Path
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    append_missing_connections as _append_missing_connections,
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


SANITIZER_NODE_NAME = "Documented sensor sentinel sanitizer"
RULE_CHAIN_INPUT_NODE_TYPE = "org.thingsboard.rule.engine.flow.TbRuleChainInputNode"
_MESSAGE_TYPE_SWITCH_NODE_NAME = "Message Type Switch"
_SAVE_TIMESERIES_NODE_NAME = "Save Timeseries"
_RETIRED_TEROS_RULE_CHAIN_NODE_NAME = "TEROS-22"
_SCRIPT_PATH = _Path(__file__).with_name("sensor_telemetry_sanitizer.js")


def load_sanitizer_script() -> str:
    """Load the checked-in ThingsBoard sentinel-sanitizer transform.

    Returns:
        JavaScript source for the canonical sensor sanitizer.

    Raises:
        OSError: If the checked-in script cannot be read.
    """

    return _SCRIPT_PATH.read_text(encoding="utf-8")


def _disconnect_retired_teros_branch(
    nodes: list[dict[str, _Any]],
    connections: list[dict[str, _Any]],
    *,
    save_index: int,
) -> bool:
    """Disconnect the obsolete post-save TEROS branch when it has the known shape.

    The retired child transform receives every successfully saved telemetry message, uses an
    unrelated stale ``temperature`` key, and omits the ThingsBoard transform envelope. Current
    TEROS telemetry is already stored through ``temp`` and ``matric_potential`` after the
    canonical sanitizer.

    Args:
        nodes: Root rule-chain nodes in index order.
        connections: Mutable root rule-chain connection list.
        save_index: Index of the canonical ``Save Timeseries`` node.

    Returns:
        ``True`` when the known post-save connection was removed.

    Raises:
        ValueError: If the named node is duplicated, has a different type, or uses an
            unexpected route that requires operator review.
    """

    matches = [
        index
        for index, node in enumerate(nodes)
        if node.get("name") == _RETIRED_TEROS_RULE_CHAIN_NODE_NAME
    ]
    if not matches:
        return False
    if len(matches) != 1:
        raise ValueError(
            f"Found duplicate rule nodes named {_RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r}"
        )

    retired_index = matches[0]
    if nodes[retired_index].get("type") != RULE_CHAIN_INPUT_NODE_TYPE:
        raise ValueError(
            f"Rule node {_RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r} has an unexpected type"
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
            f"Rule node {_RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r} has an unexpected inbound path"
        )
    if len(inbound) > 1:
        raise ValueError(
            f"Rule node {_RETIRED_TEROS_RULE_CHAIN_NODE_NAME!r} has duplicate inbound paths"
        )
    if not inbound:
        return False

    connections.remove(expected_connection)
    return True


def sanitizer_metadata_update(metadata: dict[str, _Any]) -> tuple[dict[str, _Any], bool]:
    """Build the idempotent sanitizer update for root rule-chain metadata.

    Args:
        metadata: Current ThingsBoard root rule-chain metadata.

    Returns:
        Deep-copied metadata plus whether nodes, scripts, or connections changed.

    Raises:
        OSError: If the checked-in sanitizer script cannot be read.
        ValueError: If the root-chain graph is malformed or lacks one replaceable save path.
    """

    updated = _copy.deepcopy(metadata)
    rule_chain_id = updated.get("ruleChainId")
    nodes = updated.get("nodes")
    connections = updated.get("connections")
    if not isinstance(rule_chain_id, dict):
        raise ValueError("Rule-chain metadata has no object-shaped ruleChainId")
    if not isinstance(nodes, list) or not isinstance(connections, list):
        raise ValueError("Rule-chain metadata has no nodes/connections lists")

    switch_index = _rule_node_index(nodes, name=_MESSAGE_TYPE_SWITCH_NODE_NAME)
    save_index = _rule_node_index(nodes, name=_SAVE_TIMESERIES_NODE_NAME)
    matches = [
        index for index, node in enumerate(nodes) if node.get("name") == SANITIZER_NODE_NAME
    ]
    if len(matches) > 1:
        raise ValueError(f"Found duplicate rule nodes named {SANITIZER_NODE_NAME!r}")

    script = load_sanitizer_script()
    changed = False
    if matches:
        sanitizer_index = matches[0]
        sanitizer_node = nodes[sanitizer_index]
        if (
            sanitizer_node.get("type")
            != "org.thingsboard.rule.engine.transform.TbTransformMsgNode"
        ):
            raise ValueError(f"Rule node {SANITIZER_NODE_NAME!r} has an unexpected type")
        if sanitizer_node.get("configuration", {}).get("jsScript") != script:
            sanitizer_node.setdefault("configuration", {})["jsScript"] = script
            changed = True
    else:
        sanitizer_index = len(nodes)
        nodes.append(
            _rule_chain_node(
                rule_chain_id=rule_chain_id,
                name=SANITIZER_NODE_NAME,
                node_type="org.thingsboard.rule.engine.transform.TbTransformMsgNode",
                configuration={
                    "jsScript": script,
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


__all__ = [
    "RULE_CHAIN_INPUT_NODE_TYPE",
    "SANITIZER_NODE_NAME",
    "load_sanitizer_script",
    "sanitizer_metadata_update",
]
