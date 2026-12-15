"""Coverage for safe ChirpStack history-query and reconciliation contracts."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from sensors.chirpstack import client as chirpstack_client
from sensors.chirpstack import history_recovery
from sensors.chirpstack.client import (
    ChirpStackApplicationClient,
    ChirpStackDeviceClient,
    ChirpStackSettings,
    load_settings,
)
from sensors.chirpstack.history_recovery import (
    HistoricalRecord,
    MilesightFamily,
    Sdi12HistoryEntry,
    decode_milesight_history,
    decode_sdi12_history,
    decode_sdi12_observation,
    decode_se01_history,
    dragino_time_range_query,
    dragino_uplink_interval_command,
    format_utc_timestamp_ms,
    milesight_time_point_query,
    milesight_time_range_query,
    missing_thingsboard_records,
    parse_utc_timestamp,
)
from sensors.chirpstack.milesight.history.reconcile_history import records_from_probe
from common.values import time_helpers


def test_application_client_owns_authenticated_channel_and_stub(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Construct the application-service transport once at its shared owner."""

    channel = object()
    applications = object()
    insecure_channel = Mock(return_value=channel)
    application_stub = Mock(return_value=applications)
    monkeypatch.setattr(chirpstack_client.grpc, "insecure_channel", insecure_channel)
    monkeypatch.setattr(
        chirpstack_client.application_pb2_grpc,
        "ApplicationServiceStub",
        application_stub,
    )
    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")

    client = ChirpStackApplicationClient(settings)

    assert client.settings is settings
    assert client.channel is channel
    assert client.applications is applications
    insecure_channel.assert_called_once_with("chirpstack:8080")
    application_stub.assert_called_once_with(channel)


def test_application_client_owns_authenticated_rpc_invocation() -> None:
    """Attach bearer metadata and the bounded default deadline at one transport owner."""

    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    client = object.__new__(ChirpStackApplicationClient)
    client.settings = settings
    request = object()
    response = object()
    operation = Mock(return_value=response)

    assert client.call_rpc(operation, request) is response
    operation.assert_called_once_with(
        request,
        metadata=settings.metadata,
        timeout=20,
    )

    operation.reset_mock()
    assert client.call_rpc(operation, request, timeout=3.5) is response
    operation.assert_called_once_with(
        request,
        metadata=settings.metadata,
        timeout=3.5,
    )


def test_device_client_adds_device_and_tenant_stubs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Construct shared device and tenant services once at their direct owner."""

    channel = object()
    devices = object()
    tenants = object()
    monkeypatch.setattr(chirpstack_client.grpc, "insecure_channel", Mock(return_value=channel))
    monkeypatch.setattr(
        chirpstack_client.application_pb2_grpc,
        "ApplicationServiceStub",
        Mock(),
    )
    device_stub = Mock(return_value=devices)
    tenant_stub = Mock(return_value=tenants)
    monkeypatch.setattr(chirpstack_client.device_pb2_grpc, "DeviceServiceStub", device_stub)
    monkeypatch.setattr(chirpstack_client.tenant_pb2_grpc, "TenantServiceStub", tenant_stub)

    client = ChirpStackDeviceClient(
        ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    )

    assert client.devices is devices
    assert client.tenants is tenants
    device_stub.assert_called_once_with(channel)
    tenant_stub.assert_called_once_with(channel)


def test_milesight_queries_use_documented_little_endian_timestamps() -> None:
    """Build FPort 85 time-point and range commands without timezone drift."""

    start = parse_utc_timestamp("2022-10-28T06:15:00Z")
    end = parse_utc_timestamp("2022-10-28T07:45:00+00:00")

    assert milesight_time_point_query(start).payload == bytes.fromhex("fd6b64735b63")
    query = milesight_time_range_query(start, end)
    assert query.f_port == 85
    assert query.payload == bytes.fromhex("fd6c64735b637c885b63")
    assert query.maximum_records == 300


def test_recovery_timestamp_reuses_strict_shared_parser() -> None:
    """Keep recovery-window parsing on the operational aware-UTC owner."""

    assert history_recovery._parse_aware_rfc3339_utc is time_helpers.parse_aware_rfc3339_utc


def test_dragino_query_uses_big_endian_timestamps_and_bounded_interval() -> None:
    """Encode the vendor's ``0x31`` datalog command exactly."""

    query = dragino_time_range_query(0x68253B6E, 0x68253E23, uplink_interval=5)

    assert query.f_port == 2
    assert query.payload == bytes.fromhex("3168253b6e68253e2305")
    with pytest.raises(ValueError, match="between 5 and 255"):
        dragino_time_range_query(1, 2, uplink_interval=4)


def test_dragino_interval_command_uses_documented_uint24_seconds() -> None:
    """Encode the 30-second and five-minute fleet cadence commands exactly."""

    assert dragino_uplink_interval_command(30).payload == bytes.fromhex("0100001e")
    assert dragino_uplink_interval_command(300).payload == bytes.fromhex("0100012c")
    with pytest.raises(ValueError, match="between 5 and 16777215"):
        dragino_uplink_interval_command(4)


def test_query_planning_rejects_ambiguous_or_invalid_timestamps() -> None:
    """Fail before queueing a shifted, inverted, or overflowing recovery window."""

    with pytest.raises(ValueError, match="include a timezone"):
        parse_utc_timestamp("2026-08-01T12:00:00")
    with pytest.raises(ValueError, match="must not precede"):
        milesight_time_range_query(2, 1)
    with pytest.raises(ValueError, match="32-bit"):
        milesight_time_point_query(0x1_0000_0000)


def test_report_timestamp_formatting_preserves_millisecond_evidence() -> None:
    """Render report instants once without shifting or truncating their Unix value."""

    assert format_utc_timestamp_ms(1_785_955_355_200) == "2026-08-05T18:42:35.200000Z"
    assert format_utc_timestamp_ms(None) is None


def test_decodes_em500_co2_history_at_embedded_timestamp() -> None:
    """Map a vendor example to the existing ThingsBoard metric keys."""

    records = decode_milesight_history(
        MilesightFamily.EM500_CO2,
        bytes.fromhex("20ce0d755b63c9036427010175"),
    )

    assert records == [
        HistoricalRecord(
            timestamp_ms=1_666_938_125_000,
            values={
                "data_co2": 969,
                "data_pressure": 1008.4,
                "data_temperature": 25.7,
                "data_humidity": 58.5,
            },
        )
    ]


def test_decodes_em500_pp_history_and_rejects_other_payload_shapes() -> None:
    """Decode signed pressure and fail closed on normal or truncated uplinks."""

    assert decode_milesight_history(
        MilesightFamily.EM500_PP,
        bytes.fromhex("20ce0d755b630a00"),
    ) == [
        HistoricalRecord(
            timestamp_ms=1_666_938_125_000,
            values={"data_pressure": 10},
        )
    ]
    with pytest.raises(ValueError, match="channel header"):
        decode_milesight_history(MilesightFamily.EM500_PP, bytes.fromhex("01750d755b630a00"))


def test_decodes_se01_history_at_embedded_timestamp() -> None:
    """Recover canonical soil keys from single- and multi-record FPort 3 payloads."""

    assert decode_se01_history(bytes.fromhex("03fd0adc000e806a86fbac")) == [
        HistoricalRecord(
            timestamp_ms=1_787_231_148_000,
            values={
                "data_water_SOIL": 10.21,
                "data_temp_SOIL": 27.8,
                "data_conduct_SOIL": 14,
            },
        )
    ]
    assert (
        len(decode_se01_history(bytes.fromhex("05840a25002c806a86abff05840a1b002c806a86b0af")))
        == 2
    )
    assert decode_se01_history(bytes(11)) == []
    with pytest.raises(ValueError, match="Unsupported SE01 history mode"):
        decode_se01_history(bytes.fromhex("03fd0adc000e848a86fbac"))


def test_decodes_archived_se01_fport3_frames_at_device_time() -> None:
    """Use embedded time and the conductivity scale of the matching FPort 2 bytes."""

    # FPort 2 at 06:01:51 carried 0x05a7, 0x0860, 0x0022 and reported 14.47, 21.44, 34.
    assert decode_se01_history(bytes.fromhex("05a708600022806abb58f4")) == [
        HistoricalRecord(
            timestamp_ms=1_790_662_900_000,
            values={
                "data_water_SOIL": 14.47,
                "data_temp_SOIL": 21.44,
                "data_conduct_SOIL": 34,
            },
        )
    ]
    two_entries = bytes.fromhex("03b4097b000a806abb347703b4097b000a806abb35a3")
    assert decode_se01_history(two_entries) == [
        HistoricalRecord(
            timestamp_ms=1_790_653_559_000,
            values={
                "data_water_SOIL": 9.48,
                "data_temp_SOIL": 24.27,
                "data_conduct_SOIL": 10,
            },
        ),
        HistoricalRecord(
            timestamp_ms=1_790_653_859_000,
            values={
                "data_water_SOIL": 9.48,
                "data_temp_SOIL": 24.27,
                "data_conduct_SOIL": 10,
            },
        ),
    ]


def test_decodes_first_two_vendor_sdi12_history_entries_without_losing_sensor_bytes() -> None:
    """Keep the first two vendor entries' times, batteries, and raw responses."""

    payload = bytes.fromhex(
        "68253B6E 12 0C7801F10D302B312E31372B32362E390D0A "
        "68253C5D 12 0C7801F10D302B312E31372B32372E340D0A"
    )
    assert decode_sdi12_history(payload) == [
        Sdi12HistoryEntry(
            timestamp_ms=1_747_270_510_000,
            battery_mv=3_192,
            payload_version=1,
            sensor_payload=bytes.fromhex("F10D302B312E31372B32362E390D0A"),
        ),
        Sdi12HistoryEntry(
            timestamp_ms=1_747_270_749_000,
            battery_mv=3_192,
            payload_version=1,
            sensor_payload=bytes.fromhex("F10D302B312E31372B32372E340D0A"),
        ),
    ]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        (b"", "empty"),
        (bytes.fromhex("68253B6E"), "incomplete header"),
        (bytes.fromhex("00000000120C7801") + bytes(15), "timestamp is zero"),
        (bytes.fromhex("68253B6E020C78"), "entry length"),
        (bytes.fromhex("68253B6E120C7801"), "truncated"),
    ],
)
def test_sdi12_history_rejects_invalid_entry_boundaries(payload: bytes, message: str) -> None:
    """Reject partial or impossible entries before a sink can assign receive time."""

    with pytest.raises(ValueError, match=message):
        decode_sdi12_history(payload)


@pytest.mark.parametrize(
    ("device_name", "live_uplink", "expected"),
    [
        (
            "SDI-12-LS-US915-4",
            "0d3e01f10b092d3539302e342033322e",
            {
                "data_EXTI_Trigger": "FALSE",
                "data_BatV": 3.39,
                "data_Payver": 1,
                "data_data_sum": "-590.4 32.",
                "data_Node_type": "SDI12-LS",
            },
        ),
        (
            "SDI-12-LS-US915-5",
            "0d5001f10a092d3633302e31203239",
            {
                "data_EXTI_Trigger": "FALSE",
                "data_BatV": 3.408,
                "data_Payver": 1,
                "data_data_sum": "-630.1 29",
                "data_Node_type": "SDI12-LS",
            },
        ),
        (
            "SDI-12-LS-US915-6",
            "0d5c01f11230092d302e303134342035370d384e380d0a",
            {
                "data_EXTI_Trigger": "FALSE",
                "data_BatV": 3.42,
                "data_Payver": 1,
                "data_data_sum": "0-0.0144 57\r8N8\r\n",
                "data_uv_a_irradiance_w_m2": -0.0144,
                "data_Node_type": "SDI12-LS",
            },
        ),
    ],
)
def test_sdi12_history_matches_deployed_profile_outputs(
    device_name: str, live_uplink: str, expected: dict[str, int | float | str]
) -> None:
    """Decode retained unit 4–6 bytes at an embedded time with live profile keys."""

    body = bytes.fromhex(live_uplink)
    history = (1_747_270_510).to_bytes(4, "big") + bytes([len(body)]) + body
    entry = decode_sdi12_history(history)[0]

    assert decode_sdi12_observation(device_name, entry) == HistoricalRecord(
        timestamp_ms=1_747_270_510_000,
        values=expected,
    )


def test_sdi12_history_rejects_unqualified_or_malformed_sensor_responses() -> None:
    """Fail before writing a partial or unexpected SDI history observation."""

    entry = Sdi12HistoryEntry(1_000, 3_400, 1, bytes.fromhex("F103302B31"))
    with pytest.raises(ValueError, match="Unsupported SDI-12 history device"):
        decode_sdi12_observation("SDI-12-LS-US915-3", entry)
    with pytest.raises(ValueError, match="history version"):
        decode_sdi12_observation(
            "SDI-12-LS-US915-6", Sdi12HistoryEntry(1_000, 3_400, 2, entry.sensor_payload)
        )
    with pytest.raises(ValueError, match="invalid F1 length"):
        decode_sdi12_observation(
            "SDI-12-LS-US915-6", Sdi12HistoryEntry(1_000, 3_400, 1, b"\xf1\x04" + b"0+1")
        )
    with pytest.raises(ValueError, match="invalid character"):
        decode_sdi12_observation(
            "SDI-12-LS-US915-6", Sdi12HistoryEntry(1_000, 3_400, 1, b"\xf1\x02\x000")
        )
    with pytest.raises(ValueError, match="no UV-A measurement"):
        decode_sdi12_observation(
            "SDI-12-LS-US915-6", Sdi12HistoryEntry(1_000, 3_400, 1, b"\xf1\x04\x09bad")
        )


def test_sdi12_history_preserves_trigger_and_omits_battery_sentinel() -> None:
    """Match the live profile's status flag and invalid battery guard."""

    record = decode_sdi12_observation(
        "SDI-12-LS-US915-4",
        Sdi12HistoryEntry(1_000, 0x8000 | 7_200, 1, b"\xf1\x0a\x09-630.1 29"),
    )

    assert record.values["data_EXTI_Trigger"] == "TRUE"
    assert "data_BatV" not in record.values


def test_missing_plan_is_timestamp_idempotent_and_merges_duplicate_replays() -> None:
    """Write only absent key/timestamp pairs once across repeated device uploads."""

    record = HistoricalRecord(
        timestamp_ms=1_000,
        values={"data_co2": 500, "data_humidity": 40.0},
    )
    existing = {"data_co2": [{"ts": 1_000, "value": "500"}]}

    assert missing_thingsboard_records([record, record], existing) == [
        {"ts": 1_000, "values": {"data_humidity": 40.0}}
    ]
    with pytest.raises(ValueError, match="Conflicting recovered values"):
        missing_thingsboard_records(
            [record, HistoricalRecord(1_000, {"data_co2": 501})],
            {},
        )


def test_missing_plan_rejects_stored_value_conflicts() -> None:
    """Do not treat a matching timestamp as proof that a value agrees."""

    record = HistoricalRecord(1_000, {"data_co2": 500})
    with pytest.raises(ValueError, match="Conflicting stored value for data_co2 at 1000"):
        missing_thingsboard_records([record], {"data_co2": [{"ts": 1_000, "value": "501"}]})
    with pytest.raises(ValueError, match="Conflicting stored values for data_co2 at 1000"):
        missing_thingsboard_records(
            [record],
            {"data_co2": [{"ts": 1_000, "value": "500"}, {"ts": 1_000, "value": 501}]},
        )
    with pytest.raises(ValueError, match="Invalid stored value for data_co2 at 1000"):
        missing_thingsboard_records(
            [record], {"data_co2": [{"ts": 1_000, "value": "not-a-number"}]}
        )


def test_missing_plan_compares_raw_sdi_text_without_numeric_coercion() -> None:
    """Keep an exact raw response while planning only absent numeric fields."""

    record = HistoricalRecord(
        1_000,
        {"data_data_sum": "0-0.0144 57\r8N8\r\n", "data_uv_a_irradiance_w_m2": -0.0144},
    )
    existing = {"data_data_sum": [{"ts": 1_000, "value": "0-0.0144 57\r8N8\r\n"}]}

    assert missing_thingsboard_records([record], existing) == [
        {"ts": 1_000, "values": {"data_uv_a_irradiance_w_m2": -0.0144}}
    ]
    with pytest.raises(ValueError, match="Conflicting stored value for data_data_sum"):
        missing_thingsboard_records(
            [record], {"data_data_sum": [{"ts": 1_000, "value": "0-0.0144 57"}]}
        )


def test_probe_report_redecodes_raw_uplink_instead_of_trusting_derived_values() -> None:
    """Use captured bytes as reconciliation authority."""

    report = {
        "uplinks": [
            {"data": "fc6b00"},
            {
                "data": "20ce0d755b63c9036427010175",
                "object": {"history": [{"timestamp": 1, "co2": -1}]},
            },
        ]
    }

    assert (
        records_from_probe(report, family=MilesightFamily.EM500_CO2)[0].values["data_co2"]
        == 969
    )


def test_client_settings_prefer_process_values_and_validate_endpoint(tmp_path: Path) -> None:
    """Load local secrets literally while allowing deployment overrides."""

    env_file = tmp_path / ".env"
    env_file.write_text(
        "CHIRPSTACK_API_URL=http://file.example:8080/\n"
        "CHIRPSTACK_API_KEY=file-key\n"
        "CHIRPSTACK_TENANT_ID=file-tenant\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file, environ={"CHIRPSTACK_API_KEY": "process-key"})

    assert settings.api_key == "process-key"
    assert settings.endpoint == "file.example:8080"
    with pytest.raises(ValueError, match="host and port"):
        _ = ChirpStackSettings("not-a-url", "key", "tenant").endpoint
