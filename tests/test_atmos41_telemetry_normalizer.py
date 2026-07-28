"""Regression coverage for the ATMOS 41 Gen2 R0! ThingsBoard normalizer."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

import dashboard.thingsboard.atmos41_calculated_fields as atmos41_calculated_fields
from dashboard.thingsboard.atmos41_calculated_fields import (
    LEGACY_CALCULATED_FIELD_CONFIGURATIONS,
    legacy_atmos41_calculated_fields,
    retire_legacy_atmos41_calculated_fields,
)
from dashboard.thingsboard.sync_atmos41_telemetry_normalizer import (
    FILTER_NODE_NAME,
    TRANSFORM_NODE_NAME,
    normalizer_metadata_update,
)


SCRIPT_PATH = Path("dashboard/thingsboard/atmos41_telemetry_normalizer.js")
RAW_R0 = "0+1004.1+0.000+0+0+2.31+95.5+3.65+26.2+1.89+100.79+0.55+28.9+0.0-1.5+0-0.22+2."


def run_normalizer(*, message: dict[str, object], device_name: str) -> dict[str, object]:
    """Execute the checked-in ThingsBoard JavaScript with Node for one fixture."""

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


def test_legacy_calculated_field_audit_selects_only_exact_duplicate_decoders() -> None:
    """Avoid deleting a same-named field unless it matches the audited legacy decoder."""

    fields = [
        {"id": {"id": name}, "name": name, "configuration": configuration}
        for name, configuration in LEGACY_CALCULATED_FIELD_CONFIGURATIONS.items()
    ]
    fields.append(
        {
            "id": {"id": "custom"},
            "name": "airTemperature",
            "configuration": {"type": "SCRIPT", "expression": "custom"},
        }
    )

    duplicate_decoders, unrecognized_names = legacy_atmos41_calculated_fields(fields)

    assert [field["name"] for field in duplicate_decoders] == [
        "solar",
        "windSpeed",
        "windDirection",
        "airTemperature",
    ]
    assert unrecognized_names == ["airTemperature"]


def test_legacy_calculated_field_retirement_deletes_each_exact_decoder_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the guarded retirement owner from issuing duplicate destructive requests."""

    fields = [
        {"id": {"id": name}, "name": name, "configuration": configuration}
        for name, configuration in LEGACY_CALCULATED_FIELD_CONFIGURATIONS.items()
    ]
    requests: list[dict[str, object]] = []

    def fake_request(_: object, **kwargs: object) -> object:
        requests.append(kwargs)
        return {}

    monkeypatch.setattr(atmos41_calculated_fields, "session_request", fake_request)

    assert retire_legacy_atmos41_calculated_fields(object(), fields=fields) == [
        "solar",
        "windSpeed",
        "windDirection",
        "airTemperature",
    ]
    assert requests == [
        {"path": f"/api/calculatedField/{name}", "method": "DELETE"}
        for name in ("solar", "windSpeed", "windDirection", "airTemperature")
    ]

    normalizer_source = Path(
        "dashboard/thingsboard/sync_atmos41_telemetry_normalizer.py"
    ).read_text(encoding="utf-8")
    owner_source = Path("dashboard/thingsboard/atmos41_calculated_fields.py").read_text(
        encoding="utf-8"
    )
    assert "def retire_legacy_atmos41_calculated_fields" not in normalizer_source
    assert "LEGACY_CALCULATED_FIELD_CONFIGURATIONS" not in normalizer_source
    assert (
        "atmos41_calculated_fields.retire_legacy_atmos41_calculated_fields"
        in normalizer_source
    )
    assert "def retire_legacy_atmos41_calculated_fields" in owner_source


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

    updated, changed = normalizer_metadata_update(metadata)
    assert changed is True
    names = [node["name"] for node in updated["nodes"]]
    assert names.count(FILTER_NODE_NAME) == 1
    assert names.count(TRANSFORM_NODE_NAME) == 1
    assert {tuple(connection.items()) for connection in updated["connections"]} >= {
        (("fromIndex", 1), ("toIndex", 0), ("type", "Post telemetry")),
        (("fromIndex", 1), ("toIndex", 2), ("type", "Post telemetry")),
        (("fromIndex", 2), ("toIndex", 3), ("type", "True")),
        (("fromIndex", 3), ("toIndex", 0), ("type", "Success")),
    }

    repeated, repeated_changed = normalizer_metadata_update(updated)
    assert repeated == updated
    assert repeated_changed is False


def test_rule_chain_update_retires_the_persisted_rolling_rainfall_branch() -> None:
    """Restore the direct normalizer path when replacing the old rolling-total branch."""

    metadata = {
        "ruleChainId": {"entityType": "RULE_CHAIN", "id": "root"},
        "version": 1,
        "firstNodeIndex": 1,
        "nodes": [
            {"name": "Save Timeseries", "type": "save", "configuration": {}},
            {"name": "Message Type Switch", "type": "switch", "configuration": {}},
            {
                "name": FILTER_NODE_NAME,
                "type": "org.thingsboard.rule.engine.filter.TbJsFilterNode",
                "configuration": {},
            },
            {
                "name": TRANSFORM_NODE_NAME,
                "type": "org.thingsboard.rule.engine.transform.TbTransformMsgNode",
                "configuration": {},
            },
            {
                "name": "ATMOS 41 24-hour rainfall history",
                "type": "org.thingsboard.rule.engine.metadata.TbGetTelemetryNode",
                "configuration": {},
            },
            {
                "name": "ATMOS 41 24-hour rainfall total",
                "type": "org.thingsboard.rule.engine.transform.TbTransformMsgNode",
                "configuration": {},
            },
        ],
        "connections": [
            {"fromIndex": 1, "toIndex": 0, "type": "Post telemetry"},
            {"fromIndex": 1, "toIndex": 2, "type": "Post telemetry"},
            {"fromIndex": 2, "toIndex": 3, "type": "True"},
            {"fromIndex": 3, "toIndex": 4, "type": "Success"},
            {"fromIndex": 4, "toIndex": 5, "type": "Success"},
            {"fromIndex": 5, "toIndex": 0, "type": "Success"},
        ],
    }

    updated, changed = normalizer_metadata_update(metadata)

    assert changed is True
    assert updated["firstNodeIndex"] == 1
    assert [node["name"] for node in updated["nodes"]] == [
        "Save Timeseries",
        "Message Type Switch",
        FILTER_NODE_NAME,
        TRANSFORM_NODE_NAME,
    ]
    assert {tuple(connection.items()) for connection in updated["connections"]} >= {
        (("fromIndex", 1), ("toIndex", 0), ("type", "Post telemetry")),
        (("fromIndex", 1), ("toIndex", 2), ("type", "Post telemetry")),
        (("fromIndex", 2), ("toIndex", 3), ("type", "True")),
        (("fromIndex", 3), ("toIndex", 0), ("type", "Success")),
    }
