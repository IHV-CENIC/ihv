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


ROOT_RULE_CHAIN_NAME = "Root Rule Chain"
DEVICE_NAME = "SDI-12-LS-US915-3"
FILTER_NODE_NAME = "ATMOS 41 raw payload filter"
TRANSFORM_NODE_NAME = "ATMOS 41 Gen2 R0! normalizer"
SAVE_TIMESERIES_NODE_NAME = "Save Timeseries"
SCRIPT_PATH = Path(__file__).with_name("atmos41_telemetry_normalizer.js")

RETIRED_ROLLING_NODES = {
    "ATMOS 41 24-hour rainfall history": (
        "org.thingsboard.rule.engine.metadata.TbGetTelemetryNode"
    ),
    "ATMOS 41 24-hour rainfall total": (
        "org.thingsboard.rule.engine.transform.TbTransformMsgNode"
    ),
}

LEGACY_CALCULATED_FIELD_CONFIGURATIONS = {
    "solar": {
        "type": "SCRIPT",
        "arguments": {
            "solar": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = solar;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            '    "Solar": parts[1]\n'
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
    "windSpeed": {
        "type": "SCRIPT",
        "arguments": {
            "windSpeed": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = windSpeed;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            "    windSpeed: parts[5]\n"
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
    "windDirection": {
        "type": "SCRIPT",
        "arguments": {
            "windDirection": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = windDirection;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            "    windDirection: parts[6]\n"
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
    "airTemperature": {
        "type": "SCRIPT",
        "arguments": {
            "airTemperature": {
                "refEntityKey": {"key": "data_data_sum", "type": "TS_LATEST"},
                "defaultValue": "",
            }
        },
        "expression": (
            "var inputString = airTemperature;\n"
            "var parts = inputString.split('\\\\+');\n"
            "return {\n"
            "    airTemperature: parts[8]\n"
            "};"
        ),
        "output": {"name": "", "type": "TIME_SERIES"},
    },
}


def load_normalizer_script() -> str:
    """Return the checked-in ThingsBoard transform script."""

    return SCRIPT_PATH.read_text(encoding="utf-8")


def normalize_filter_script() -> str:
    """Return the fail-closed routing condition for the sole ATMOS device."""

    return (
        f'return metadata.deviceName === "{DEVICE_NAME}" && '
        'typeof msg.data_data_sum === "string" && msg.data_data_sum.length > 0;'
    )


def _node_index(nodes: list[dict[str, Any]], *, name: str) -> int:
    """Return the unique node index for ``name`` or fail without changing a chain."""

    matches = [index for index, node in enumerate(nodes) if node.get("name") == name]
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one rule node named {name!r}; found {len(matches)}"
        )
    return matches[0]


def _new_node(
    *,
    rule_chain_id: dict[str, Any],
    name: str,
    node_type: str,
    configuration: dict[str, Any],
    layout_x: int,
    layout_y: int,
) -> dict[str, Any]:
    """Build one metadata node accepted by ThingsBoard's rule-chain API."""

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


def _connection_exists(
    connections: list[dict[str, Any]],
    *,
    from_index: int,
    to_index: int,
    relation_type: str,
) -> bool:
    """Return whether an equivalent directed rule-chain relation already exists."""

    return any(
        connection.get("fromIndex") == from_index
        and connection.get("toIndex") == to_index
        and connection.get("type") == relation_type
        for connection in connections
    )


def _retire_rolling_rainfall_nodes(
    metadata: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Remove only the obsolete persisted-rainfall branch and remap its graph indexes."""

    nodes = metadata["nodes"]
    connections = metadata["connections"]
    retired_indexes: set[int] = set()
    for name, expected_type in RETIRED_ROLLING_NODES.items():
        matches = [index for index, node in enumerate(nodes) if node.get("name") == name]
        if len(matches) > 1:
            raise ValueError(f"Found duplicate retired rule nodes named {name!r}")
        if matches:
            index = matches[0]
            if nodes[index].get("type") != expected_type:
                raise ValueError(f"Retired rule node {name!r} has an unexpected type")
            retired_indexes.add(index)

    if not retired_indexes:
        return nodes, connections, False

    retained_nodes = [node for index, node in enumerate(nodes) if index not in retired_indexes]
    index_map = {
        old_index: new_index
        for new_index, old_index in enumerate(
            index for index in range(len(nodes)) if index not in retired_indexes
        )
    }
    retained_connections: list[dict[str, Any]] = []
    for connection in connections:
        from_index = connection.get("fromIndex")
        to_index = connection.get("toIndex")
        if not isinstance(from_index, int) or not isinstance(to_index, int):
            raise ValueError("Rule-chain connection has non-integer node indexes")
        if from_index in retired_indexes or to_index in retired_indexes:
            continue
        remapped = copy.deepcopy(connection)
        remapped["fromIndex"] = index_map[from_index]
        remapped["toIndex"] = index_map[to_index]
        retained_connections.append(remapped)

    first_node_index = metadata.get("firstNodeIndex")
    if isinstance(first_node_index, int):
        if first_node_index in retired_indexes:
            raise ValueError("The retired rainfall branch cannot be the root rule-chain entry")
        metadata["firstNodeIndex"] = index_map[first_node_index]
    return retained_nodes, retained_connections, True


def fetch_atmos41_calculated_fields(session: ThingsBoardSession) -> list[dict[str, Any]]:
    """Fetch every calculated field scoped to the ATMOS 41 device."""

    page = session_request(
        session,
        path=(
            "/api/DEVICE/a4302a80-afca-11f0-b774-495d95d2e440/calculatedFields"
            "?pageSize=100&page=0&sortProperty=name&sortOrder=ASC"
        ),
        method="GET",
    )
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise ValueError("ThingsBoard did not return the ATMOS calculated-field list")
    if page.get("hasNext") is True:
        raise ValueError("ATMOS calculated-field page is unexpectedly incomplete")
    return [field for field in page["data"] if isinstance(field, dict)]


def legacy_atmos41_calculated_fields(
    fields: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Return exact duplicate decoders and same-named fields safe retirement must retain."""

    duplicate_decoders: list[dict[str, Any]] = []
    unrecognized_names: list[str] = []
    for field in fields:
        name = field.get("name")
        if name not in LEGACY_CALCULATED_FIELD_CONFIGURATIONS:
            continue
        if field.get("configuration") == LEGACY_CALCULATED_FIELD_CONFIGURATIONS[name]:
            duplicate_decoders.append(field)
        else:
            unrecognized_names.append(str(name))
    return duplicate_decoders, sorted(unrecognized_names)


def retire_legacy_atmos41_calculated_fields(
    session: ThingsBoardSession,
    *,
    fields: list[dict[str, Any]],
) -> list[str]:
    """Delete only exact legacy decoder definitions, retaining all telemetry history."""

    duplicate_decoders, unrecognized_names = legacy_atmos41_calculated_fields(fields)
    if unrecognized_names:
        raise ValueError(
            "Refusing to delete same-named ATMOS calculated fields with unexpected "
            f"definitions: {', '.join(unrecognized_names)}"
        )
    retired_ids: list[str] = []
    for field in duplicate_decoders:
        field_id = field.get("id", {}).get("id")
        if not isinstance(field_id, str) or not field_id:
            raise ValueError(f"Legacy ATMOS calculated field {field.get('name')!r} has no ID")
        session_request(
            session,
            path=f"/api/calculatedField/{field_id}",
            method="DELETE",
        )
        retired_ids.append(field_id)
    return retired_ids


def normalizer_metadata_update(metadata: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Return an idempotent root-chain update and whether it changes the chain."""

    updated = copy.deepcopy(metadata)
    rule_chain_id = updated.get("ruleChainId")
    if not isinstance(rule_chain_id, dict):
        raise ValueError("Rule-chain metadata has no object-shaped ruleChainId")

    nodes = updated.get("nodes")
    connections = updated.get("connections")
    if not isinstance(nodes, list) or not isinstance(connections, list):
        raise ValueError("Rule-chain metadata has no nodes/connections lists")

    nodes, connections, changed = _retire_rolling_rainfall_nodes(updated)
    updated["nodes"] = nodes
    updated["connections"] = connections
    type_switch_index = _node_index(nodes, name="Message Type Switch")
    save_timeseries_index = _node_index(nodes, name=SAVE_TIMESERIES_NODE_NAME)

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
            _new_node(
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
            _new_node(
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
    for from_index, to_index, relation_type in expected_connections:
        if not _connection_exists(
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


def fetch_root_rule_chain_metadata(session: ThingsBoardSession) -> dict[str, Any]:
    """Fetch root-chain metadata, failing if the tenant does not have one root chain."""

    page = session_request(
        session,
        path="/api/ruleChains?pageSize=100&page=0&sortProperty=name&sortOrder=ASC",
        method="GET",
    )
    if not isinstance(page, dict) or not isinstance(page.get("data"), list):
        raise ValueError("ThingsBoard did not return a rule-chain page")
    roots = [item for item in page["data"] if item.get("root") is True]
    if len(roots) != 1 or roots[0].get("name") != ROOT_RULE_CHAIN_NAME:
        raise ValueError("Expected exactly one root rule chain named 'Root Rule Chain'")
    root_id = roots[0].get("id", {}).get("id")
    if not isinstance(root_id, str) or not root_id:
        raise ValueError("Root rule chain has no ID")
    metadata = session_request(
        session,
        path=f"/api/ruleChain/{root_id}/metadata",
        method="GET",
    )
    if not isinstance(metadata, dict):
        raise ValueError("ThingsBoard root rule-chain metadata is not an object")
    return metadata


def test_normalizer_script(
    session: ThingsBoardSession, *, raw_response: str
) -> dict[str, Any]:
    """Execute the checked-in transform through the tenant's JavaScript engine."""

    response = session_request(
        session,
        path="/api/ruleChain/testScript?scriptLang=JS",
        method="POST",
        payload={
            "script": load_normalizer_script(),
            "scriptType": "update",
            "argNames": ["msg", "metadata", "msgType"],
            "msg": json.dumps({"data_data_sum": raw_response}),
            "metadata": {"deviceName": DEVICE_NAME},
            "msgType": "POST_TELEMETRY_REQUEST",
        },
    )
    if not isinstance(response, dict):
        raise ValueError("ThingsBoard script test did not return an object")
    if response.get("error"):
        raise ValueError(f"ThingsBoard script test failed: {response['error']}")
    output = response.get("output")
    if not isinstance(output, str):
        raise ValueError("ThingsBoard script test did not return output text")
    decoded = json.loads(output)
    if not isinstance(decoded, dict):
        raise ValueError("ThingsBoard script test output is not an object")
    return decoded


def main() -> None:
    """Print the prospective change or apply it after taking a local snapshot."""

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
        help="Write the pre-change root-chain or calculated-field JSON before --apply.",
    )
    parser.add_argument(
        "--test-raw",
        help="Run this raw R0! response through the live ThingsBoard JavaScript engine.",
    )
    parser.add_argument(
        "--retire-legacy-calculated-fields",
        action="store_true",
        help="Audit and retire exact duplicate ATMOS calculated-field decoders.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Persist the idempotent root-chain update.",
    )
    args = parser.parse_args()

    session = load_authenticated_session(args.config)
    if args.test_raw is not None:
        if args.retire_legacy_calculated_fields:
            raise ValueError("--test-raw cannot be combined with calculated-field retirement")
        result = test_normalizer_script(session, raw_response=args.test_raw)
        print(json.dumps(result, indent=2))
        return
    if args.retire_legacy_calculated_fields:
        fields = fetch_atmos41_calculated_fields(session)
        duplicate_decoders, unrecognized_names = legacy_atmos41_calculated_fields(fields)
        names = [field["name"] for field in duplicate_decoders]
        if unrecognized_names:
            raise ValueError(
                "Refusing to retire unexpected same-named ATMOS calculated fields: "
                f"{', '.join(unrecognized_names)}"
            )
        if not names:
            print("No duplicate ATMOS calculated-field decoders remain")
            return
        if not args.apply:
            print(
                "Duplicate ATMOS calculated-field decoders ready to retire: "
                + ", ".join(names)
            )
            return
        if args.snapshot is None:
            raise ValueError(
                "--apply requires --snapshot so the prior calculated-field definitions "
                "are recoverable"
            )
        args.snapshot.parent.mkdir(parents=True, exist_ok=True)
        args.snapshot.write_text(json.dumps(fields, indent=2) + "\n", encoding="utf-8")
        retire_legacy_atmos41_calculated_fields(session, fields=fields)
        print(
            "Retired duplicate ATMOS calculated-field decoders; "
            f"prior definitions saved to {args.snapshot}"
        )
        return
    metadata = fetch_root_rule_chain_metadata(session)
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
