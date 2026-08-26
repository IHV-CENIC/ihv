"""Coverage for safe ChirpStack history-query and reconciliation contracts."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest
from chirpstack_api.api import application_pb2

from dashboard.chirpstack import client as chirpstack_client
from dashboard.chirpstack.client import (
    ApplicationIntegrationInventory,
    ChirpStackApplicationClient,
    ChirpStackDeviceClient,
    ChirpStackSettings,
    load_settings,
)
from dashboard.chirpstack.history_recovery import (
    HistoricalRecord,
    MilesightFamily,
    decode_milesight_history,
    decode_se01_history,
    dragino_time_range_query,
    dragino_uplink_interval_command,
    format_utc_timestamp_ms,
    milesight_time_point_query,
    milesight_time_range_query,
    missing_thingsboard_records,
    parse_utc_timestamp,
)
from dashboard.chirpstack.reconcile_milesight_history import records_from_probe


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


def test_application_client_owns_integration_inventory_traversal() -> None:
    """Read tenant applications and their integration kinds at the shared owner."""

    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    applications = Mock()
    applications.List.return_value = application_pb2.ListApplicationsResponse(
        result=[
            application_pb2.ApplicationListItem(id="application-2", name="Zeta"),
            application_pb2.ApplicationListItem(id="application-1", name="Alpha"),
        ]
    )
    applications.ListIntegrations.side_effect = [
        application_pb2.ListIntegrationsResponse(
            result=[
                application_pb2.IntegrationListItem(kind=application_pb2.INFLUX_DB),
                application_pb2.IntegrationListItem(kind=application_pb2.HTTP),
            ]
        ),
        application_pb2.ListIntegrationsResponse(
            result=[application_pb2.IntegrationListItem(kind=application_pb2.MQTT_GLOBAL)]
        ),
    ]
    client = object.__new__(ChirpStackApplicationClient)
    client.settings = settings
    client.applications = applications

    inventory = client.application_integration_inventory()

    assert inventory == [
        ApplicationIntegrationInventory(
            application_name="Zeta",
            application_id="application-2",
            integration_kind_numbers=(application_pb2.INFLUX_DB, application_pb2.HTTP),
        ),
        ApplicationIntegrationInventory(
            application_name="Alpha",
            application_id="application-1",
            integration_kind_numbers=(application_pb2.MQTT_GLOBAL,),
        ),
    ]
    assert inventory[0].integration_kind_names == ("HTTP", "INFLUX_DB")
    applications.List.assert_called_once_with(
        application_pb2.ListApplicationsRequest(limit=100, tenant_id="tenant"),
        metadata=settings.metadata,
        timeout=20,
    )
    assert [
        call.args[0].application_id for call in applications.ListIntegrations.call_args_list
    ] == ["application-2", "application-1"]


def test_application_client_owns_integration_detail_and_mutation_transport() -> None:
    """Build every authenticated integration request at the shared client boundary."""

    settings = ChirpStackSettings("http://chirpstack:8080", "key", "tenant")
    applications = Mock()
    influx = application_pb2.InfluxDbIntegration(application_id="application-1")
    http = application_pb2.HttpIntegration(application_id="application-2")
    applications.GetInfluxDbIntegration.return_value.integration = influx
    applications.GetHttpIntegration.return_value.integration = http
    client = object.__new__(ChirpStackApplicationClient)
    client.settings = settings
    client.applications = applications

    assert client.get_influxdb_integration("application-1") is influx
    client.update_influxdb_integration(influx)
    assert client.get_http_integration("application-2") is http
    client.create_http_integration(http)
    client.update_http_integration(http)
    client.delete_http_integration("application-2")

    assert (
        applications.GetInfluxDbIntegration.call_args.args[0].application_id == "application-1"
    )
    assert applications.UpdateInfluxDbIntegration.call_args.args[0].integration == influx
    assert applications.GetHttpIntegration.call_args.args[0].application_id == "application-2"
    assert applications.CreateHttpIntegration.call_args.args[0].integration == http
    assert applications.UpdateHttpIntegration.call_args.args[0].integration == http
    assert (
        applications.DeleteHttpIntegration.call_args.args[0].application_id == "application-2"
    )
    for method_name in (
        "GetInfluxDbIntegration",
        "UpdateInfluxDbIntegration",
        "GetHttpIntegration",
        "CreateHttpIntegration",
        "UpdateHttpIntegration",
        "DeleteHttpIntegration",
    ):
        call = getattr(applications, method_name).call_args
        assert call.kwargs == {"metadata": settings.metadata, "timeout": 20}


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
    """Recover typed soil values from single- and multi-record FPort 3 payloads."""

    assert decode_se01_history(bytes.fromhex("03fd0adc000e806a86fbac")) == [
        HistoricalRecord(
            timestamp_ms=1_787_231_148_000,
            values={"water_SOIL": 10.21, "temp_SOIL": 27.8, "conduct_SOIL": 1.4},
        )
    ]
    assert (
        len(decode_se01_history(bytes.fromhex("05840a25002c806a86abff05840a1b002c806a86b0af")))
        == 2
    )
    assert decode_se01_history(bytes(11)) == []
    with pytest.raises(ValueError, match="Unsupported SE01 history mode"):
        decode_se01_history(bytes.fromhex("03fd0adc000e848a86fbac"))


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
