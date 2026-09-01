"""Regression coverage for the ATMOS 41 Gen2 R0! ThingsBoard normalizer."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from dashboard.thingsboard import atmos41_normalizer_rule_chain as rule_chain
from dashboard.thingsboard import sync_atmos41_telemetry_normalizer as command
from dashboard.thingsboard.thingsboard_rule_chain_scripts import load_rule_chain_script


SCRIPT_PATH = Path("dashboard/thingsboard/atmos41_telemetry_normalizer.js")
RAW_R0 = "0+1004.1+0.000+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."


def run_normalizer(*, message: dict[str, object], device_name: str) -> dict[str, object]:
    """Execute the checked-in ThingsBoard JavaScript with Node for one fixture.

    Args:
        message: Telemetry payload supplied to the rule-chain transform.
        device_name: ThingsBoard device name supplied as metadata.

    Returns:
        Object-shaped JavaScript transform result.
    """

    runner = "\n".join(
        (
            SCRIPT_PATH.read_text(encoding="utf-8").replace(
                "return normalizeAtmos41Telemetry(msg, metadata, msgType);", ""
            ),
            "const input = JSON.parse(process.argv[1]);",
            "console.log(JSON.stringify(normalizeAtmos41Telemetry("
            "input.msg, input.metadata, input.msgType)));",
        )
    )
    result = subprocess.run(
        [
            "node",
            "--input-type=commonjs",
            "--eval",
            runner,
            json.dumps(
                {
                    "msg": message,
                    "metadata": {"deviceName": device_name},
                    "msgType": "POST_TELEMETRY_REQUEST",
                }
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    assert isinstance(payload, dict)
    return payload


def test_normalizer_emits_the_full_gen2_r0_contract_and_preserves_zeroes() -> None:
    """Decode the live-shaped raw sample through all full Gen2 measurements."""

    result = run_normalizer(
        message={"data_data_sum": RAW_R0},
        device_name="SDI-12-LS-US915-3",
    )
    message = result["msg"]
    assert isinstance(message, dict)
    assert message == {
        "data_data_sum": RAW_R0,
        "Solar": 1004.1,
        "Precipitation": 0,
        "atmos41Precipitation": 0,
        "Strikes": 0,
        "StrikeDistance": 0,
        "windSpeed": 2.31,
        "windDirection": 95.5,
        "gustWindSpeed": 3.65,
        "airTemperature": 26.2,
        "vaporPressure": 1.89,
        "atmosphericPressure": 100.79,
        "relativeHumidityFraction": 0.55,
        "relativeHumidity": 55,
        "humiditySensorTemperature": 28.9,
        "xOrientation": 0,
        "yOrientation": -1.5,
        "northWindSpeed": -0.22,
        "eastWindSpeed": 2,
    }


def test_normalizer_leaves_other_devices_untouched() -> None:
    """Keep the root-chain branch fail-closed for every non-ATMOS device."""

    result = run_normalizer(
        message={"data_data_sum": RAW_R0},
        device_name="SDI-12-LS-US915-2",
    )
    assert result["msg"] == {"data_data_sum": RAW_R0}


def test_normalizer_does_not_emit_documented_atmos_error_codes_as_measurements() -> None:
    """Keep documented sensor error sentinels out of normalized measurement keys."""

    raw_with_errors = (
        "0+1004.1-9999+0+0+2.31+95.5+3.65+26.2+1.89+100.79-9990+28.9+0.0-1.5+0-0.22+2."
    )
    result = run_normalizer(
        message={"data_data_sum": raw_with_errors},
        device_name="SDI-12-LS-US915-3",
    )
    message = result["msg"]
    assert "Precipitation" not in message
    assert "atmos41Precipitation" not in message
    assert "relativeHumidity" not in message
    assert "relativeHumidityFraction" not in message
    assert message["Solar"] == 1004.1
    assert message["airTemperature"] == 26.2
    assert message["atmos41MeasurementErrorCodes"] == "-9999,-9990"


def test_completed_atmos_cleanup_surfaces_stay_retired() -> None:
    """Prevent completed ATMOS migration and replay tooling from returning."""

    retired_owners = (
        "atmos41_backfill.py",
        "atmos41_calculated_fields.py",
        "atmos41_legacy_reconciliation.py",
        "atmos41_replay_planning.py",
        "backfill_atmos41_telemetry.py",
    )
    source_directory = Path("dashboard/thingsboard")
    production_source = "\n".join(
        path.read_text(encoding="utf-8") for path in source_directory.glob("*.py")
    )
    assert all(not (source_directory / name).exists() for name in retired_owners)
    assert "atmos41_calculated_fields" not in production_source
    assert "atmos41_legacy_reconciliation" not in production_source
    assert "backfill_atmos41_telemetry" not in production_source
    assert "--retire-legacy-calculated-fields" not in production_source
    assert "ATMOS 41 24-hour rainfall history" not in production_source
    assert "ATMOS 41 24-hour rainfall total" not in production_source


def test_rule_chain_update_is_idempotent_and_preserves_existing_flow() -> None:
    """Route only the normalized ATMOS branch directly into the existing saver."""

    metadata = {
        "ruleChainId": {"entityType": "RULE_CHAIN", "id": "root"},
        "version": 1,
        "firstNodeIndex": 0,
        "nodes": [
            {"name": "Save Timeseries", "type": "save", "configuration": {}},
            {"name": "Message Type Switch", "type": "switch", "configuration": {}},
        ],
        "connections": [{"fromIndex": 1, "toIndex": 0, "type": "Post telemetry"}],
    }

    updated, changed = rule_chain.normalizer_metadata_update(metadata)
    assert changed is True
    names = [node["name"] for node in updated["nodes"]]
    assert names.count(rule_chain.FILTER_NODE_NAME) == 1
    assert names.count(rule_chain.TRANSFORM_NODE_NAME) == 1
    assert {tuple(connection.items()) for connection in updated["connections"]} >= {
        (("fromIndex", 1), ("toIndex", 0), ("type", "Post telemetry")),
        (("fromIndex", 1), ("toIndex", 2), ("type", "Post telemetry")),
        (("fromIndex", 2), ("toIndex", 3), ("type", "True")),
        (("fromIndex", 3), ("toIndex", 0), ("type", "Success")),
    }

    repeated, repeated_changed = rule_chain.normalizer_metadata_update(updated)
    assert repeated == updated
    assert repeated_changed is False


def test_rule_chain_update_reconciles_both_node_scripts_through_one_policy() -> None:
    """Repair filter and transform drift without replacing their existing nodes."""

    metadata = {
        "ruleChainId": {"entityType": "RULE_CHAIN", "id": "root"},
        "nodes": [
            {"name": "Save Timeseries", "type": "save", "configuration": {}},
            {"name": "Message Type Switch", "type": "switch", "configuration": {}},
        ],
        "connections": [],
    }
    installed, _changed = rule_chain.normalizer_metadata_update(metadata)
    installed_nodes = installed["nodes"]
    for node in installed_nodes:
        if node["name"] in {
            rule_chain.FILTER_NODE_NAME,
            rule_chain.TRANSFORM_NODE_NAME,
        }:
            node["configuration"]["jsScript"] = "return false;"

    reconciled, changed = rule_chain.normalizer_metadata_update(installed)

    assert changed is True
    scripts = {
        node["name"]: node["configuration"].get("jsScript") for node in reconciled["nodes"]
    }
    assert scripts[rule_chain.FILTER_NODE_NAME] == rule_chain.normalize_filter_script()
    assert scripts[rule_chain.TRANSFORM_NODE_NAME] == load_rule_chain_script(
        "atmos41-normalizer"
    )


def test_normalizer_command_delegates_rule_chain_plan_ownership() -> None:
    """Keep node reconciliation and graph policy out of tenant command orchestration."""

    command_source = Path(command.__file__).read_text(encoding="utf-8")
    plan_source = Path(rule_chain.__file__).read_text(encoding="utf-8")

    assert command.__all__ == ["main"]
    assert not hasattr(command, "test_normalizer_script")
    assert not hasattr(rule_chain, "load_normalizer_script")
    for moved_definition in (
        "def load_normalizer_script(",
        "def normalize_filter_script(",
        "def normalizer_metadata_update(",
    ):
        assert moved_definition not in command_source
    assert (
        "plan_update=atmos41_normalizer_rule_chain.normalizer_metadata_update"
        in command_source
    )
    assert "class _RuleNodeSpec:" in plan_source
    assert "def _upsert_node(" in plan_source
