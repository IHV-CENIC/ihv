"""Plan the idempotent ATMOS 41 root rule-chain branch.

This module owns checked-in script loading, fail-closed device filtering, consolidated
rule-node reconciliation, and required graph connections. The synchronizer retains tenant test
input and exact messages, while the shared command and reconciliation owners handle common CLI,
authentication, snapshots, mutation, and status dispatch.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    append_missing_connections as _append_missing_connections,
)
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    rule_chain_node as _rule_chain_node,
)
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    rule_node_index as _rule_node_index,
)


DEVICE_NAME = "SDI-12-LS-US915-3"
FILTER_NODE_NAME = "ATMOS 41 raw payload filter"
TRANSFORM_NODE_NAME = "ATMOS 41 Gen2 R0! normalizer"
SAVE_TIMESERIES_NODE_NAME = "Save Timeseries"
SCRIPT_PATH = Path(__file__).with_name("atmos41_telemetry_normalizer.js")


@dataclass(frozen=True)
class _RuleNodeSpec:
    """Describe one uniquely named JavaScript rule node and its layout.

    Attributes:
        name: Stable tenant-visible node name.
        node_type: Exact ThingsBoard rule-engine implementation class.
        script: Canonical JavaScript source.
        layout_x: Root-chain canvas x-coordinate.
        layout_y: Root-chain canvas y-coordinate.
    """

    name: str
    node_type: str
    script: str
    layout_x: int
    layout_y: int


def load_normalizer_script() -> str:
    """Load the checked-in ThingsBoard transform script.

    Returns:
        JavaScript source for the ATMOS 41 Gen2 normalizer.

    Raises:
        OSError: If the checked-in script cannot be read.
    """

    return SCRIPT_PATH.read_text(encoding="utf-8")


def normalize_filter_script() -> str:
    """Build the fail-closed routing condition for the sole ATMOS device.

    Returns:
        ThingsBoard JavaScript accepting only nonempty raw payloads from :data:`DEVICE_NAME`.
    """

    return (
        f'return metadata.deviceName === "{DEVICE_NAME}" && '
        'typeof msg.data_data_sum === "string" && msg.data_data_sum.length > 0;'
    )


def _node_specs() -> tuple[_RuleNodeSpec, _RuleNodeSpec]:
    """Build the canonical filter and transform specifications.

    Returns:
        Filter and transform node specifications in graph order.
    """

    return (
        _RuleNodeSpec(
            name=FILTER_NODE_NAME,
            node_type="org.thingsboard.rule.engine.filter.TbJsFilterNode",
            script=normalize_filter_script(),
            layout_x=940,
            layout_y=350,
        ),
        _RuleNodeSpec(
            name=TRANSFORM_NODE_NAME,
            node_type="org.thingsboard.rule.engine.transform.TbTransformMsgNode",
            script=load_normalizer_script(),
            layout_x=1200,
            layout_y=350,
        ),
    )


def _upsert_node(
    nodes: list[dict[str, Any]],
    *,
    rule_chain_id: dict[str, Any],
    spec: _RuleNodeSpec,
) -> tuple[int, bool]:
    """Reconcile one uniquely named rule node without changing unrelated settings.

    Args:
        nodes: Mutable copied root-chain node list.
        rule_chain_id: Object-shaped root rule-chain identifier.
        spec: Canonical node type, script, and layout.

    Returns:
        Stable node index and whether the node was added or its script changed.

    Raises:
        ValueError: If the node name is duplicated or its existing type is unexpected.
    """

    matches = [index for index, node in enumerate(nodes) if node.get("name") == spec.name]
    if len(matches) > 1:
        raise ValueError(f"Found duplicate rule nodes named {spec.name!r}")
    if matches:
        index = matches[0]
        node = nodes[index]
        if node.get("type") != spec.node_type:
            raise ValueError(f"Rule node {spec.name!r} has an unexpected type")
        if node.get("configuration", {}).get("jsScript") == spec.script:
            return index, False
        node.setdefault("configuration", {})["jsScript"] = spec.script
        return index, True
    index = len(nodes)
    nodes.append(
        _rule_chain_node(
            rule_chain_id=rule_chain_id,
            name=spec.name,
            node_type=spec.node_type,
            configuration={
                "jsScript": spec.script,
                "scriptLang": "JS",
                "tbelScript": "",
            },
            layout_x=spec.layout_x,
            layout_y=spec.layout_y,
        )
    )
    return index, True


def normalizer_metadata_update(metadata: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Build the idempotent ATMOS branch update for root-chain metadata.

    Args:
        metadata: Current ThingsBoard root rule-chain metadata.

    Returns:
        Deep-copied metadata plus whether nodes, scripts, or connections changed.

    Raises:
        OSError: If the checked-in normalizer script cannot be read.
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

    type_switch_index = _rule_node_index(nodes, name="Message Type Switch")
    save_timeseries_index = _rule_node_index(nodes, name=SAVE_TIMESERIES_NODE_NAME)
    filter_spec, transform_spec = _node_specs()
    filter_index, filter_changed = _upsert_node(
        nodes,
        rule_chain_id=rule_chain_id,
        spec=filter_spec,
    )
    transform_index, transform_changed = _upsert_node(
        nodes,
        rule_chain_id=rule_chain_id,
        spec=transform_spec,
    )
    expected_connections = (
        (type_switch_index, filter_index, "Post telemetry"),
        (filter_index, transform_index, "True"),
        (transform_index, save_timeseries_index, "Success"),
    )
    connections_changed = _append_missing_connections(connections, expected_connections)
    return updated, filter_changed or transform_changed or connections_changed


__all__ = [
    "DEVICE_NAME",
    "FILTER_NODE_NAME",
    "TRANSFORM_NODE_NAME",
    "load_normalizer_script",
    "normalize_filter_script",
    "normalizer_metadata_update",
]
