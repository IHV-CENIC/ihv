"""Tests for the bounded ATMOS 41 InfluxDB payload backfill."""

from __future__ import annotations

import pytest

from dashboard.chirpstack import backfill_atmos41_influx


def _payload() -> dict[str, list[dict[str, object]]]:
    timestamp = backfill_atmos41_influx.FIRST_RETAINED_TIMESTAMP_MS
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

    monkeypatch.setattr(backfill_atmos41_influx, "EXPECTED_PACKET_COUNT", 1)
    monkeypatch.setattr(
        backfill_atmos41_influx,
        "LAST_RETAINED_TIMESTAMP_MS",
        backfill_atmos41_influx.FIRST_RETAINED_TIMESTAMP_MS,
    )

    lines = backfill_atmos41_influx.build_line_protocol(_payload())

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

    monkeypatch.setattr(backfill_atmos41_influx, "EXPECTED_PACKET_COUNT", 1)
    monkeypatch.setattr(
        backfill_atmos41_influx,
        "LAST_RETAINED_TIMESTAMP_MS",
        backfill_atmos41_influx.FIRST_RETAINED_TIMESTAMP_MS,
    )
    payload = _payload()
    payload["data_BatV"] = []

    with pytest.raises(ValueError, match="exact timestamp parity"):
        backfill_atmos41_influx.validate_source_rows(payload)


def test_source_validation_rejects_noncanonical_fport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the reconstructed packet tag set fixed to the observed FPort contract."""

    monkeypatch.setattr(backfill_atmos41_influx, "EXPECTED_PACKET_COUNT", 1)
    monkeypatch.setattr(
        backfill_atmos41_influx,
        "LAST_RETAINED_TIMESTAMP_MS",
        backfill_atmos41_influx.FIRST_RETAINED_TIMESTAMP_MS,
    )
    payload = _payload()
    payload["f_port"][0]["value"] = "3"

    with pytest.raises(ValueError, match="FPort 2"):
        backfill_atmos41_influx.validate_source_rows(payload)


def test_report_records_excluded_unrecoverable_uplink_contract() -> None:
    """Keep the missing frequency tag and counter-only packet explicit in the audit."""

    report = backfill_atmos41_influx.build_report(
        apply=True,
        line_count=52_430,
        statuses=[204] * 21,
    )

    assert report["write_batch_count"] == 21
    assert report["write_http_statuses"] == [204]
    assert "frequency" in report["excluded"]["device_uplink"]
    assert "70675" in next(iter(key for key in report["excluded"] if "70675" in key))
