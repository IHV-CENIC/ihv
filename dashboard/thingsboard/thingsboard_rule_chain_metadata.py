"""Own shared root-rule-chain discovery and metadata graph primitives.

The ATMOS 41 normalizer and documented-sentinel sanitizer each update a
different branch of the same ThingsBoard root rule chain. This module keeps
their shared API reads and graph-shape mechanics in one direct owner while the
callers retain their branch-specific routing policies.
"""

from __future__ import annotations

from collections.abc import Sequence as _Sequence
from typing import Any as _Any

from dashboard.thingsboard.thingsboard_transport import (
    ThingsBoardSession as _ThingsBoardSession,
)
from dashboard.thingsboard.thingsboard_transport import (
    session_object_request as _session_object_request,
)


ROOT_RULE_CHAIN_NAME = "Root Rule Chain"


def rule_node_index(nodes: list[dict[str, _Any]], *, name: str) -> int:
    """Return the unique index of a named rule-chain node.

    Args:
        nodes: Rule-chain metadata nodes returned by ThingsBoard.
        name: Exact node name expected exactly once.

    Returns:
        Zero-based index of the named node in ``nodes``.

    Raises:
        ValueError: If the named node is absent or occurs more than once.
    """
    matches = [index for index, node in enumerate(nodes) if node.get("name") == name]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one rule node named {name!r}; found {len(matches)}"
        )
    return matches[0]


def rule_chain_node(
    *,
    rule_chain_id: dict[str, _Any],
    name: str,
    node_type: str,
    configuration: dict[str, _Any],
    layout_x: int,
    layout_y: int,
) -> dict[str, _Any]:
    """Build one metadata node accepted by ThingsBoard's rule-chain API.

    Args:
        rule_chain_id: Object-shaped identifier from root-chain metadata.
        name: Human-readable node name.
        node_type: Fully qualified ThingsBoard rule-node type.
        configuration: Node configuration persisted by ThingsBoard.
        layout_x: Canvas x-coordinate retained for the rule-chain editor.
        layout_y: Canvas y-coordinate retained for the rule-chain editor.

    Returns:
        Complete rule-chain node metadata with the supplied identity and layout.
    """
    return {
        "ruleChainId": rule_chain_id,
        "type": node_type,
        "name": name,
        "debugSettings": {"failuresEnabled": False, "allEnabled": False},
        "singletonMode": False,
        "queueName": None,
        "configurationVersion": 1,
        "configuration": configuration,
        "externalId": None,
        "additionalInfo": {"description": None, "layoutX": layout_x, "layoutY": layout_y},
    }


def rule_chain_connection_exists(
    connections: list[dict[str, _Any]],
    *,
    from_index: int,
    to_index: int,
    relation_type: str,
) -> bool:
    """Return whether an equivalent directed rule-chain relation already exists.

    Args:
        connections: Rule-chain metadata connections returned by ThingsBoard.
        from_index: Source node index.
        to_index: Destination node index.
        relation_type: ThingsBoard relation type between the nodes.

    Returns:
        ``True`` when a connection has all three requested coordinates.
    """
    return any(
        connection.get("fromIndex") == from_index
        and connection.get("toIndex") == to_index
        and connection.get("type") == relation_type
        for connection in connections
    )


def append_missing_connections(
    connections: list[dict[str, _Any]],
    required_connections: _Sequence[tuple[int, int, str]],
) -> bool:
    """Append rule-chain relations that are not already represented.

    Args:
        connections: Mutable rule-chain connection list to update in place.
        required_connections: Source index, destination index, and relation type tuples.

    Returns:
        ``True`` when at least one missing relation was appended.
    """

    changed = False
    for from_index, to_index, relation_type in required_connections:
        if rule_chain_connection_exists(
            connections,
            from_index=from_index,
            to_index=to_index,
            relation_type=relation_type,
        ):
            continue
        connections.append(
            {"fromIndex": from_index, "toIndex": to_index, "type": relation_type}
        )
        changed = True
    return changed


def fetch_root_rule_chain_metadata(session: _ThingsBoardSession) -> dict[str, _Any]:
    """Fetch the sole root rule-chain metadata object for an authenticated tenant.

    Args:
        session: Authenticated ThingsBoard connection used for both read requests.

    Returns:
        Object-shaped metadata for the tenant's uniquely named root rule chain.

    Raises:
        ValueError: If ThingsBoard returns a malformed page, an unexpected root chain, or
            non-object metadata.
    """
    page = _session_object_request(
        session,
        path="/api/ruleChains?pageSize=100&page=0&sortProperty=name&sortOrder=ASC",
        method="GET",
        error_message="ThingsBoard did not return a rule-chain page",
    )
    if not isinstance(page.get("data"), list):
        raise ValueError("ThingsBoard did not return a rule-chain page")
    roots = [item for item in page["data"] if item.get("root") is True]
    if len(roots) != 1 or roots[0].get("name") != ROOT_RULE_CHAIN_NAME:
        raise ValueError("Expected exactly one root rule chain named 'Root Rule Chain'")
    root_id = roots[0].get("id", {}).get("id")
    if not isinstance(root_id, str) or not root_id:
        raise ValueError("Root rule chain has no ID")
    return _session_object_request(
        session,
        path=f"/api/ruleChain/{root_id}/metadata",
        method="GET",
        error_message="ThingsBoard root rule-chain metadata is not an object",
    )


__all__ = [
    "ROOT_RULE_CHAIN_NAME",
    "append_missing_connections",
    "fetch_root_rule_chain_metadata",
    "rule_chain_connection_exists",
    "rule_chain_node",
    "rule_node_index",
]
