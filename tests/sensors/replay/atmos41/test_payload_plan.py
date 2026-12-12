"""Tests for the bounded ATMOS 41 InfluxDB payload backfill."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.replay.atmos41 import payload_plan as atmos41_payload_plan


def _payload() -> dict[str, list[dict[str, object]]]:
    """Build one retained ATMOS41 telemetry payload keyed by ThingsBoard field name."""

    timestamp = atmos41_payload_plan.FIRST_RETAINED_TIMESTAMP_MS
    return {
        "data_BatV": [{"ts": timestamp, "value": "3.384"}],
        "data_EXTI_Trigger": [{"ts": timestamp, "value": "FALSE"}],
        "data_Node_type": [{"ts": timestamp, "value": "SDI12-LS"}],
        "data_Payver": [{"ts": timestamp, "value": "1"}],
        "data_data_sum": [{"ts": timestamp, "value": '0+1+"quoted"\r'}],
        "f_port": [{"ts": timestamp, "value": "2"}],
    }


def test_line_protocol_preserves_payload_types_and_canonical_tags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render recoverable packet fields without inventing uplink-frequency tags."""

    monkeypatch.setattr(atmos41_payload_plan, "EXPECTED_PACKET_COUNT", 1)
    monkeypatch.setattr(
        atmos41_payload_plan,
        "LAST_RETAINED_TIMESTAMP_MS",
        atmos41_payload_plan.FIRST_RETAINED_TIMESTAMP_MS,
    )

    lines = atmos41_payload_plan.build_line_protocol(_payload())

    assert len(lines) == 5
    assert all("application_name=SDI-12-LS" in line for line in lines)
    assert all("dev_eui=a8404166ab5c5efb" in line for line in lines)
    assert all("device_name=SDI-12-LS-US915-3" in line for line in lines)
    assert all("f_port=2" in line for line in lines)
    assert all("frequency=" not in line for line in lines)
    assert any("value=3.384 " in line for line in lines)
    assert any('value="FALSE" ' in line for line in lines)
    assert any('value="0+1+\\"quoted\\"" ' in line for line in lines)
    assert all("\r" not in line for line in lines)


def test_source_validation_requires_complete_timestamp_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject a partial key rather than writing an incomplete historical packet."""

    monkeypatch.setattr(atmos41_payload_plan, "EXPECTED_PACKET_COUNT", 1)
    monkeypatch.setattr(
        atmos41_payload_plan,
        "LAST_RETAINED_TIMESTAMP_MS",
        atmos41_payload_plan.FIRST_RETAINED_TIMESTAMP_MS,
    )
    payload = _payload()
    payload["data_BatV"] = []

    with pytest.raises(ValueError, match="exact timestamp parity"):
        atmos41_payload_plan.validate_source_rows(payload)


def test_source_validation_rejects_noncanonical_fport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the reconstructed packet tag set fixed to the observed FPort contract."""

    monkeypatch.setattr(atmos41_payload_plan, "EXPECTED_PACKET_COUNT", 1)
    monkeypatch.setattr(
        atmos41_payload_plan,
        "LAST_RETAINED_TIMESTAMP_MS",
        atmos41_payload_plan.FIRST_RETAINED_TIMESTAMP_MS,
    )
    payload = _payload()
    payload["f_port"][0]["value"] = "3"

    with pytest.raises(ValueError, match="FPort 2"):
        atmos41_payload_plan.validate_source_rows(payload)


def test_report_records_excluded_unrecoverable_uplink_contract() -> None:
    """Keep the missing frequency tag and counter-only packet explicit in the audit."""

    report = atmos41_payload_plan.build_report(
        apply=True,
        line_count=52_430,
        statuses=[204] * 21,
    )

    assert report["write_batch_count"] == 21
    assert report["write_http_statuses"] == [204]
    assert "frequency" in report["excluded"]["device_uplink"]
    assert "70675" in next(iter(key for key in report["excluded"] if "70675" in key))


def test_recovery_plan_has_no_live_service_dependencies_or_command_exports() -> None:
    """Keep deterministic recovery policy directly importable without live clients."""

    repository = Path(__file__).resolve().parents[4]
    plan_source = (repository / "sensors/replay/atmos41/payload_plan.py").read_text(
        encoding="utf-8"
    )
    command_source = (repository / "sensors/replay/atmos41/backfill_influx.py").read_text(
        encoding="utf-8"
    )

    assert "import grpc" not in plan_source
    assert "urllib" not in plan_source
    assert "load_authenticated_session" not in plan_source
    assert "def build_line_protocol(" not in command_source
    assert "def validate_source_rows(" not in command_source
    assert "def build_report(" not in command_source
