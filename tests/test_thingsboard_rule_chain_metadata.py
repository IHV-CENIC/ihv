"""Regression coverage for shared ThingsBoard root-rule-chain metadata primitives."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession
from dashboard.thingsboard.thingsboard_rule_chain_metadata import (
    append_missing_connections,
    fetch_root_rule_chain_metadata,
    rule_chain_connection_exists,
    rule_chain_node,
    rule_node_index,
)
from tests.thingsboard_test_support import patch_function_globals


def test_rule_chain_metadata_primitives_preserve_node_and_connection_contracts() -> None:
    """Build canonical node metadata and inspect exact directed graph connections."""
    nodes = [{"name": "Save Timeseries"}, {"name": "Message Type Switch"}]
    connections = [{"fromIndex": 1, "toIndex": 0, "type": "Post telemetry"}]

    assert rule_node_index(nodes, name="Save Timeseries") == 0
    assert rule_chain_connection_exists(
        connections,
        from_index=1,
        to_index=0,
        relation_type="Post telemetry",
    )
    assert not rule_chain_connection_exists(
        connections,
        from_index=1,
        to_index=0,
        relation_type="Success",
    )
    assert append_missing_connections(
        connections,
        ((1, 0, "Post telemetry"), (0, 1, "Success")),
    )
    assert connections[-1] == {"fromIndex": 0, "toIndex": 1, "type": "Success"}
    assert not append_missing_connections(connections, ((0, 1, "Success"),))
    assert rule_chain_node(
        rule_chain_id={"id": "root"},
        name="Shared transform",
        node_type="org.thingsboard.rule.engine.transform.TbTransformMsgNode",
        configuration={"jsScript": "return msg;"},
        layout_x=520,
        layout_y=300,
    ) == {
        "ruleChainId": {"id": "root"},
        "type": "org.thingsboard.rule.engine.transform.TbTransformMsgNode",
        "name": "Shared transform",
        "debugSettings": {"failuresEnabled": False, "allEnabled": False},
        "singletonMode": False,
        "queueName": None,
        "configurationVersion": 1,
        "configuration": {"jsScript": "return msg;"},
        "externalId": None,
        "additionalInfo": {"description": None, "layoutX": 520, "layoutY": 300},
    }
    with pytest.raises(ValueError, match="Expected exactly one rule node"):
        rule_node_index(nodes, name="Missing")


def test_fetch_root_rule_chain_metadata_uses_the_authenticated_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read the uniquely named root and its metadata through one session owner."""
    session = ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )
    calls: list[tuple[ThingsBoardSession, str, str, str]] = []
    expected_metadata = {"ruleChainId": {"id": "root-id"}, "nodes": []}

    def fake_session_request(
        current_session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        error_message: str,
    ) -> dict[str, object]:
        """Return the staged root page and metadata while recording request coordinates."""
        calls.append((current_session, path, method, error_message))
        if path.startswith("/api/ruleChains?"):
            return {
                "data": [{"name": "Root Rule Chain", "root": True, "id": {"id": "root-id"}}]
            }
        return expected_metadata

    patch_function_globals(
        monkeypatch,
        fetch_root_rule_chain_metadata,
        {"_session_object_request": fake_session_request},
    )

    assert fetch_root_rule_chain_metadata(session) == expected_metadata
    assert calls == [
        (
            session,
            "/api/ruleChains?pageSize=100&page=0&sortProperty=name&sortOrder=ASC",
            "GET",
            "ThingsBoard did not return a rule-chain page",
        ),
        (
            session,
            "/api/ruleChain/root-id/metadata",
            "GET",
            "ThingsBoard root rule-chain metadata is not an object",
        ),
    ]


def test_synchronizers_use_the_shared_rule_chain_owners() -> None:
    """Prevent local graph, reconciliation, and cross-synchronizer owners from returning."""
    owner_source = Path("dashboard/thingsboard/thingsboard_rule_chain_metadata.py").read_text(
        encoding="utf-8"
    )
    reconciliation_source = Path(
        "dashboard/thingsboard/thingsboard_rule_chain_reconciliation.py"
    ).read_text(encoding="utf-8")
    command_owner_source = Path(
        "dashboard/thingsboard/thingsboard_rule_chain_command.py"
    ).read_text(encoding="utf-8")
    normalizer_plan_source = Path(
        "dashboard/thingsboard/atmos41_normalizer_rule_chain.py"
    ).read_text(encoding="utf-8")
    normalizer_command_source = Path(
        "dashboard/thingsboard/sync_atmos41_telemetry_normalizer.py"
    ).read_text(encoding="utf-8")
    sanitizer_plan_source = Path(
        "dashboard/thingsboard/sensor_telemetry_sanitizer_rule_chain.py"
    ).read_text(encoding="utf-8")
    sanitizer_command_source = Path(
        "dashboard/thingsboard/sync_sensor_telemetry_sanitizer.py"
    ).read_text(encoding="utf-8")

    for source in (normalizer_plan_source, sanitizer_plan_source):
        assert "def _node_index" not in source
        assert "def _new_node" not in source
        assert "append_missing_connections as _append_missing_connections" in source
        assert "rule_chain_node as _rule_chain_node" in source
        assert "rule_node_index as _rule_node_index" in source
    for source in (normalizer_command_source, sanitizer_command_source):
        assert "build_rule_chain_command as _build_rule_chain_command" in source
        assert "run_update_script_test as _run_update_script_test" in source
        assert "reconcile_root_rule_chain as _reconcile_root_rule_chain" not in source
        assert "fetch_root_rule_chain_metadata" not in source
        assert "/api/ruleChain/testScript" not in source
        assert "/api/ruleChain/metadata" not in source
    assert "reconcile_root_rule_chain as _reconcile_root_rule_chain" in command_owner_source
    assert "load_authenticated_session as _load_authenticated_session" in command_owner_source
    assert "rule_chain_connection_exists as _rule_chain_connection_exists" not in (
        normalizer_plan_source
    )
    assert (
        "rule_chain_connection_exists as _rule_chain_connection_exists"
        in sanitizer_plan_source
    )
    assert "sync_atmos41_telemetry_normalizer import" not in sanitizer_plan_source
    assert "def sanitizer_metadata_update" not in sanitizer_command_source
    assert "def fetch_root_rule_chain_metadata" not in normalizer_plan_source
    assert "def reconcile_root_rule_chain" in reconciliation_source
    assert "fetch_root_rule_chain_metadata as _fetch_root_rule_chain_metadata" in (
        reconciliation_source
    )
    for symbol in (
        "append_missing_connections",
        "fetch_root_rule_chain_metadata",
        "rule_chain_connection_exists",
        "rule_chain_node",
        "rule_node_index",
    ):
        assert f'"{symbol}"' in owner_source
