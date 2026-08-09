"""Coverage for safe ChirpStack history-query and reconciliation contracts."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

import pytest
from chirpstack_api.api import application_pb2, device_pb2, device_profile_pb2

from dashboard.chirpstack.client import ChirpStackSettings, load_settings
from dashboard.chirpstack import milesight_reliability_features
from dashboard.chirpstack.device_event_capture import ParsedDeviceEvent
from dashboard.chirpstack.milesight_dr2_pilot_execution import apply_dr2_pilot
from dashboard.chirpstack.milesight_dr2_pilot_planning import (
    PILOT_ADR_ALGORITHM_ID,
    PILOT_CANDIDATES,
    PILOT_PROFILE_NAME,
    PILOT_TARGET,
)
from dashboard.chirpstack.milesight_reliability_features import (
    FEATURE_COMMANDS,
    FEATURE_RESPONSES,
    TARGETS,
    apply_feature_to_device,
    milesight_feature_downlink,
)
from dashboard.chirpstack.history_recovery import (
    HistoricalRecord,
    MilesightFamily,
    decode_milesight_history,
    dragino_time_range_query,
    milesight_time_point_query,
    milesight_time_range_query,
    missing_thingsboard_records,
    parse_utc_timestamp,
)
from dashboard.chirpstack import sync_influxdb_integration_token as influx_sync
from dashboard.chirpstack.probe_milesight_history import (
    probe as probe_milesight_history,
    probe_range as probe_milesight_history_range,
)
from dashboard.chirpstack.reconcile_milesight_history import records_from_probe


class FakeInfluxIntegrationSynchronizer:
    """Keep cloned integration state for synchronization tests."""

    def __init__(self) -> None:
        self.current = {
            name: application_pb2.InfluxDbIntegration(
                application_id=f"application-{index}",
                endpoint="https://influx.example.test/api/v2/write",
                bucket="ihv",
                organization="Iron Horse Vineyards",
                token="stale",
                version=application_pb2.INFLUXDB_2,
            )
            for index, name in enumerate(("one", "two"), start=1)
        }

    def integrations(self) -> list[tuple[str, application_pb2.InfluxDbIntegration]]:
        """Return fresh protobuf copies like a live read."""

        result = []
        for name, integration in self.current.items():
            cloned = application_pb2.InfluxDbIntegration()
            cloned.CopyFrom(integration)
            result.append((name, cloned))
        return result

    def update_token(
        self,
        integration: application_pb2.InfluxDbIntegration,
        token: str,
    ) -> None:
        """Replace only the selected integration's token."""

        name = next(
            key
            for key, value in self.current.items()
            if value.application_id == integration.application_id
        )
        updated = application_pb2.InfluxDbIntegration()
        updated.CopyFrom(integration)
        updated.token = token
        self.current[name] = updated


class FakeEvent:
    """Provide the two fields consumed from a ChirpStack event log item."""

    def __init__(self, description: str, body: dict[str, object]) -> None:
        self.description = description
        self.body = json.dumps(body)


class FakeEventStream(list[FakeEvent]):
    """Track stream cancellation after deterministic event playback."""

    cancelled = False

    def cancel(self) -> None:
        """Record the expected bounded stream cleanup."""

        self.cancelled = True


class FakeChirpStackClient:
    """Return one matching confirmed delivery and no-data response."""

    queue_item_id = "matching-item"

    def __init__(self) -> None:
        no_data = base64.b64encode(bytes.fromhex("fc6b02")).decode()
        self.events = FakeEventStream(
            [
                FakeEvent("txack", {"queueItemId": "stale-item", "fCntDown": 1}),
                FakeEvent("txack", {"queueItemId": self.queue_item_id, "fCntDown": 2}),
                FakeEvent(
                    "up",
                    {
                        "time": "2099-01-01T00:00:00Z",
                        "data": no_data,
                        "fCnt": 3,
                        "fPort": 85,
                    },
                ),
                FakeEvent(
                    "ack",
                    {
                        "queueItemId": self.queue_item_id,
                        "acknowledged": True,
                        "fCntDown": 2,
                    },
                ),
            ]
        )

    def queue_count(self, dev_eui: str) -> int:
        """Report the required empty queue before and after capture."""

        return 0

    def stream_device_events(self, dev_eui: str, *, timeout: float) -> FakeEventStream:
        """Return deterministic event ordering with ACK after the application response."""

        return self.events

    def enqueue(self, dev_eui: str, query, *, confirmed: bool = False) -> str:
        """Require the proof path to request a confirmed downlink."""

        assert confirmed is True
        return self.queue_item_id

    def tenant_name(self) -> str:
        """Return a stable redacted tenant label."""

        return "tenant"


class FakeRangeChirpStackClient(FakeChirpStackClient):
    """Return a range acceptance, three bounded records, and delivery ACK."""

    def __init__(self) -> None:
        accepted = base64.b64encode(bytes.fromhex("fc6c00")).decode()
        readings = b"".join(
            b"\x20\xce" + timestamp.to_bytes(4, "little") + bytes.fromhex("c9036427010175")
            for timestamp in (1_666_938_125, 1_666_938_725, 1_666_939_325)
        )
        history = base64.b64encode(readings).decode()
        self.events = FakeEventStream(
            [
                FakeEvent("txack", {"queueItemId": self.queue_item_id, "fCntDown": 4}),
                FakeEvent(
                    "up",
                    {
                        "time": "2099-01-01T00:00:00Z",
                        "data": accepted,
                        "fCnt": 5,
                        "fPort": 85,
                    },
                ),
                FakeEvent(
                    "up",
                    {
                        "time": "2099-01-01T00:00:01Z",
                        "data": history,
                        "fCnt": 6,
                        "fPort": 85,
                    },
                ),
                FakeEvent(
                    "ack",
                    {
                        "queueItemId": self.queue_item_id,
                        "acknowledged": True,
                        "fCntDown": 4,
                    },
                ),
            ]
        )


class FakeReliabilityManager:
    """Keep a complete in-memory fleet and cloned device profiles."""

    source_profile_id = "source-profile"
    pilot_profile_id = "pilot-profile"

    def __init__(self) -> None:
        self.source = device_profile_pb2.DeviceProfile(
            id=self.source_profile_id,
            tenant_id="tenant",
            name="EM500-CO2 shared",
            description="source",
            supports_otaa=True,
            adr_algorithm_id="default",
            payload_codec_script="function decodeUplink() {}",
        )
        self.devices = {
            target.name: device_pb2.Device(
                dev_eui=target.dev_eui,
                name=target.name,
                application_id="application",
                device_profile_id=(
                    self.source_profile_id
                    if target.family == "em500-co2"
                    else "pressure-profile"
                ),
                join_eui="24e124c0002a0001",
            )
            for target in TARGETS
        }
        self.profiles = {
            self.source_profile_id: self.source,
            "pressure-profile": device_profile_pb2.DeviceProfile(
                id="pressure-profile",
                tenant_id="tenant",
                name="EM500-PP",
                supports_otaa=True,
                adr_algorithm_id="default",
            ),
        }
        self.created = 0
        self.deleted: list[str] = []
        self.updated: list[str] = []
        self.updated_profiles: list[str] = []
        self.fail_verification_after_update = False

    def inventory(self, expected_devices: dict[str, str]):
        """Return fresh protobuf copies for the exact requested fleet."""

        assert expected_devices == {target.name: target.dev_eui for target in TARGETS}
        result = {}
        for name in expected_devices:
            cloned = device_pb2.Device()
            device = self.devices[name]
            cloned.CopyFrom(device)
            result[name] = cloned
        return result

    def queue_count(self, dev_eui: str) -> int:
        """Report empty queues."""

        if self.fail_verification_after_update and self.updated:
            return 1
        return 0

    def get_profile(self, profile_id: str):
        """Return a fresh profile copy."""

        cloned = device_profile_pb2.DeviceProfile()
        cloned.CopyFrom(self.profiles[profile_id])
        return cloned

    def named_profiles(self, name: str):
        """Return exact-name profile copies."""

        return [
            self.get_profile(profile_id)
            for profile_id, profile in self.profiles.items()
            if profile.name == name
        ]

    def adr_algorithms(self) -> dict[str, str]:
        """Expose the registered custom pilot algorithm."""

        return {PILOT_ADR_ALGORITHM_ID: "Default ADR with DR2 ceiling"}

    def create_profile(self, profile) -> str:
        """Create the deterministic pilot profile."""

        cloned = device_profile_pb2.DeviceProfile()
        cloned.CopyFrom(profile)
        cloned.id = self.pilot_profile_id
        self.profiles[self.pilot_profile_id] = cloned
        self.created += 1
        return self.pilot_profile_id

    def update_device(self, device) -> None:
        """Persist a fresh device copy."""

        cloned = device_pb2.Device()
        cloned.CopyFrom(device)
        self.devices[device.name] = cloned
        self.updated.append(device.name)

    def delete_profile(self, profile_id: str) -> None:
        """Remove a newly created profile during guarded rollback."""

        del self.profiles[profile_id]
        self.deleted.append(profile_id)

    def update_profile(self, profile) -> None:
        """Persist a fresh profile copy."""

        cloned = device_profile_pb2.DeviceProfile()
        cloned.CopyFrom(profile)
        self.profiles[profile.id] = cloned
        self.updated_profiles.append(profile.id)


class FakeReliabilityClient:
    """Return correlated command receipt and optional fresh rejoin evidence."""

    feature = "data-storage"

    def __init__(self, settings) -> None:
        payloads = [
            FakeEvent("txack", {"queueItemId": "item", "fCntDown": 7}),
            FakeEvent(
                "ack",
                {"queueItemId": "item", "fCntDown": 7, "acknowledged": True},
            ),
        ]
        response = FEATURE_RESPONSES[self.feature]
        payloads.append(
            FakeEvent(
                "up",
                {
                    "time": "2999-01-01T00:00:00Z",
                    "data": base64.b64encode(response).decode("ascii"),
                },
            )
        )
        self.events = FakeEventStream(payloads)

    def queue_count(self, dev_eui: str) -> int:
        """Report an idle queue."""

        return 0

    def stream_device_events(self, dev_eui: str, *, timeout: float):
        """Return deterministic correlated events."""

        return self.events

    def enqueue(self, dev_eui: str, query, *, confirmed: bool = False) -> str:
        """Require the documented command and confirmed delivery."""

        assert confirmed is True
        assert query == milesight_feature_downlink(self.feature)
        return "item"


def test_milesight_queries_use_documented_little_endian_timestamps() -> None:
    """Build FPort 85 time-point and range commands without timezone drift."""

    start = parse_utc_timestamp("2022-10-28T06:15:00Z")
    end = parse_utc_timestamp("2022-10-28T07:45:00+00:00")

    assert milesight_time_point_query(start).payload == bytes.fromhex("fd6b64735b63")
    query = milesight_time_range_query(start, end)
    assert query.f_port == 85
    assert query.payload == bytes.fromhex("fd6c64735b637c885b63")
    assert query.maximum_records == 300


def test_milesight_reliability_commands_match_documented_fport_85_payloads() -> None:
    """Keep storage, retransmission, and Rejoin Mode as separate auditable settings."""

    assert milesight_feature_downlink("data-storage").payload.hex() == "ff6801"
    assert milesight_feature_downlink("data-retransmission").payload.hex() == "ff6901"
    assert milesight_feature_downlink("rejoin-mode").payload.hex() == ("7e05090050da01017e")
    assert {milesight_feature_downlink(feature).f_port for feature in FEATURE_COMMANDS} == {85}
    with pytest.raises(ValueError, match="Unsupported Milesight"):
        milesight_feature_downlink("unknown")


def test_dr2_pilot_clones_profile_and_changes_only_unit_5() -> None:
    """Constrain unit 5 without penalizing the seven devices on the shared profile."""

    manager = FakeReliabilityManager()

    report = apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert report["pilot_profile_name"] == PILOT_PROFILE_NAME
    assert report["dr_ceiling"] == {"source": "adr_algorithm", "max_dr": 2}
    assert report["inherited_supported_uplink_data_rates"] == []
    assert report["profile_created"] is True
    assert report["device_updated"] is True
    assert manager.updated == [PILOT_TARGET.name]
    assert manager.devices[PILOT_TARGET.name].device_profile_id == manager.pilot_profile_id
    assert {
        manager.devices[target.name].device_profile_id
        for target in TARGETS
        if target.family == "em500-co2" and target != PILOT_TARGET
    } == {manager.source_profile_id}
    pilot = manager.profiles[manager.pilot_profile_id]
    assert list(pilot.supported_uplink_data_rates) == list(
        manager.source.supported_uplink_data_rates
    )
    assert pilot.adr_algorithm_id == PILOT_ADR_ALGORITHM_ID
    assert pilot.payload_codec_script == manager.source.payload_codec_script

    repeated = apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert repeated["profile_created"] is False
    assert repeated["device_updated"] is False
    assert manager.created == 1
    assert manager.updated == [PILOT_TARGET.name]


def test_dr2_pilot_can_extend_only_to_allowlisted_weak_nodes() -> None:
    """Reuse one verified profile for units 6 and 8 without changing other peers."""

    manager = FakeReliabilityManager()
    apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]
    extension = tuple(item for item in PILOT_CANDIDATES if item != PILOT_TARGET)

    report = apply_dr2_pilot(  # type: ignore[arg-type]
        manager,
        apply=True,
        targets=extension,
    )

    assert report["profile_created"] is False
    assert report["updated_devices"] == [item.name for item in extension]
    assert manager.created == 1
    assert manager.updated == [item.name for item in PILOT_CANDIDATES]
    assert {manager.devices[item.name].device_profile_id for item in PILOT_CANDIDATES} == {
        manager.pilot_profile_id
    }
    assert {
        manager.devices[target.name].device_profile_id
        for target in TARGETS
        if target.family == "em500-co2" and target not in PILOT_CANDIDATES
    } == {manager.source_profile_id}

    with pytest.raises(ValueError, match="limited to"):
        apply_dr2_pilot(  # type: ignore[arg-type]
            manager,
            apply=False,
            targets=(TARGETS[0],),
        )


def test_dr2_pilot_reconciles_an_outdated_profile_before_reuse() -> None:
    """Refresh a stale clone while keeping the ADR plugin as its only rate constraint."""

    manager = FakeReliabilityManager()
    apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]
    manager.source.measurements["temperature"].name = "Temperature"
    manager.source.measurements["history_1_temperature"].name = "History temperature"
    manager.profiles[manager.pilot_profile_id].supported_uplink_data_rates.extend([0, 1, 2])

    planned = apply_dr2_pilot(manager, apply=False)  # type: ignore[arg-type]
    assert planned["profile_reconciliation_required"] is True
    assert planned["profile_reconciliation_fields"] == [
        "measurements",
        "supported_uplink_data_rates",
    ]

    report = apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert report["profile_reconciled"] is True
    assert report["profile_restored"] is False
    assert report["device_updated"] is False
    assert manager.updated_profiles == [manager.pilot_profile_id]
    pilot = manager.profiles[manager.pilot_profile_id]
    assert list(pilot.supported_uplink_data_rates) == []
    assert set(pilot.measurements) == {"temperature", "history_1_temperature"}


def test_dr2_pilot_rolls_back_profile_and_device_after_failed_verification() -> None:
    """Restore the source assignment and remove a new profile after a failed proof."""

    manager = FakeReliabilityManager()
    manager.fail_verification_after_update = True

    with pytest.raises(ValueError, match="queue non-empty"):
        apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]

    assert manager.devices[PILOT_TARGET.name].device_profile_id == manager.source_profile_id
    assert manager.pilot_profile_id not in manager.profiles
    assert manager.deleted == [manager.pilot_profile_id]


def test_dr2_pilot_restores_a_reconciled_profile_after_failed_extension() -> None:
    """Restore both selected devices and a stale existing profile after failed proof."""

    manager = FakeReliabilityManager()
    apply_dr2_pilot(manager, apply=True)  # type: ignore[arg-type]
    original_pilot = manager.get_profile(manager.pilot_profile_id)
    manager.source.measurements["history_1_temperature"].name = "History temperature"
    manager.updated.clear()
    manager.fail_verification_after_update = True
    extension = tuple(item for item in PILOT_CANDIDATES if item != PILOT_TARGET)

    with pytest.raises(ValueError, match="queue non-empty"):
        apply_dr2_pilot(  # type: ignore[arg-type]
            manager,
            apply=True,
            targets=extension,
        )

    assert all(
        manager.devices[item.name].device_profile_id == manager.source_profile_id
        for item in extension
    )
    assert manager.profiles[manager.pilot_profile_id].SerializeToString(
        deterministic=True
    ) == original_pilot.SerializeToString(deterministic=True)
    assert manager.updated_profiles == [manager.pilot_profile_id, manager.pilot_profile_id]


def test_se0x_codec_patch_is_exact_and_idempotent() -> None:
    """Declare only the implicit locals required by strict JavaScript."""

    from dashboard.chirpstack.se0x_codec_compatibility import patch_codec_script

    source = "function decodeUplink(input) {\n\tvar value;\n\ttype = input.bytes[0];\n}\n"
    expected = (
        "function decodeUplink(input) {\n"
        "\tvar value;\n"
        "\tvar type, i, j, k;\n"
        "\ttype = input.bytes[0];\n"
        "}\n"
    )

    assert patch_codec_script(source) == expected
    assert patch_codec_script(expected) == expected


def test_custom_adr_plugin_caps_only_adr_enabled_requests_at_dr2() -> None:
    """Execute the deployed module contract instead of trusting its source text."""

    plugin = Path("dashboard/chirpstack/adr_plugins/default_dr2_cap.js")
    assert "Re-audit the complete algorithm" in plugin.read_text(encoding="utf-8")
    runner = """
import fs from 'node:fs';
const source = fs.readFileSync(process.argv[1], 'utf8');
const url = 'data:text/javascript;base64,' + Buffer.from(source).toString('base64');
const plugin = await import(url);
const req = JSON.parse(fs.readFileSync(0, 'utf8'));
const result = {id: plugin.id(), name: plugin.name(), result: plugin.handle(req)};
process.stdout.write(JSON.stringify(result));
"""
    request = {
        "adr": True,
        "dr": 3,
        "txPowerIndex": 8,
        "nbTrans": 2,
        "maxTxPowerIndex": 14,
        "requiredSnrForDr": -7.5,
        "installationMargin": 10,
        "maxDr": 4,
        "uplinkHistory": [],
    }

    def run(adr: bool) -> dict[str, object]:
        request["adr"] = adr
        completed = subprocess.run(
            ["node", "--input-type=module", "-e", runner, str(plugin)],
            input=json.dumps(request),
            text=True,
            capture_output=True,
            check=True,
        )
        return json.loads(completed.stdout)

    capped = run(True)
    assert capped["id"] == PILOT_ADR_ALGORITHM_ID
    assert capped["result"] == {"dr": 2, "txPowerIndex": 8, "nbTrans": 1}
    assert run(False)["result"] == {"dr": 3, "txPowerIndex": 8, "nbTrans": 2}


@pytest.mark.parametrize(
    ("feature", "status", "fresh_join"),
    [
        ("data-storage", "enabled-and-acknowledged", False),
        ("data-retransmission", "enabled-and-acknowledged", False),
        ("rejoin-mode", "enabled-and-acknowledged", False),
    ],
)
def test_feature_apply_correlates_ack_and_device_response(
    monkeypatch,
    feature: str,
    status: str,
    fresh_join: bool,
) -> None:
    """Prove radio receipt without conflating a Rejoin reply with a fresh join."""

    FakeReliabilityClient.feature = feature
    monkeypatch.setattr(
        milesight_reliability_features,
        "ChirpStackClient",
        FakeReliabilityClient,
    )

    report = apply_feature_to_device(
        settings=ChirpStackSettings("http://example.test:8080", "key", "tenant"),
        target=TARGETS[0],
        feature=feature,
        capture_timeout=30,
    )

    assert report["status"] == status
    assert report["confirmed_acknowledged"] is True
    assert report["fresh_join_observed"] is fresh_join
    assert report["feature_echo_observed"] is True
    assert report["queue_items_after_capture"] == 0
    assert [item["description"] for item in report["delivery_events"]] == [
        "txack",
        "ack",
    ]


def test_dragino_query_uses_big_endian_timestamps_and_bounded_interval() -> None:
    """Encode the vendor's ``0x31`` datalog command exactly."""

    query = dragino_time_range_query(0x68253B6E, 0x68253E23, uplink_interval=5)

    assert query.f_port == 2
    assert query.payload == bytes.fromhex("3168253b6e68253e2305")
    with pytest.raises(ValueError, match="between 5 and 255"):
        dragino_time_range_query(1, 2, uplink_interval=4)


def test_query_planning_rejects_ambiguous_or_invalid_timestamps() -> None:
    """Fail before queueing a shifted, inverted, or overflowing recovery window."""

    with pytest.raises(ValueError, match="include a timezone"):
        parse_utc_timestamp("2026-08-01T12:00:00")
    with pytest.raises(ValueError, match="must not precede"):
        milesight_time_range_query(2, 1)
    with pytest.raises(ValueError, match="32-bit"):
        milesight_time_point_query(0x1_0000_0000)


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


def test_influx_token_requires_a_dedicated_secret() -> None:
    """Do not silently reuse the independent operator authentication surface."""

    with pytest.raises(ValueError, match="CHIRPSTACK_INFLUXDB_TOKEN is required"):
        influx_sync._required_token("CHIRPSTACK_INFLUXDB_TOKEN", {})
    assert (
        influx_sync._required_token(
            "CHIRPSTACK_INFLUXDB_TOKEN",
            {"CHIRPSTACK_INFLUXDB_TOKEN": "rotated"},
        )
        == "rotated"
    )


def test_influx_token_sync_preflights_then_updates_and_verifies(monkeypatch) -> None:
    """Change only validated integrations and verify their refreshed credentials."""

    synchronizer = FakeInfluxIntegrationSynchronizer()
    probes: list[str] = []

    def probe(
        integration: application_pb2.InfluxDbIntegration,
        *,
        token: str,
    ) -> int:
        probes.append(token)
        assert integration.version == application_pb2.INFLUXDB_2
        return 204 if token == "rotated" else 401

    monkeypatch.setattr(influx_sync, "probe_v2_token", probe)

    result = influx_sync.synchronize(
        synchronizer=synchronizer,  # type: ignore[arg-type]
        token="rotated",
        apply=True,
    )

    assert result == {
        "apply": True,
        "application_count": 2,
        "integration_version": "INFLUXDB_2",
        "preflight_http_statuses": [204],
        "updated_applications": 2,
        "post_apply_http_statuses": [204],
    }
    assert {item.token for item in synchronizer.current.values()} == {"rotated"}
    assert probes == ["rotated", "rotated", "rotated", "rotated"]


def test_influx_token_sync_refuses_failed_preflight(monkeypatch) -> None:
    """Make no ChirpStack changes when the proposed token cannot write to InfluxDB."""

    synchronizer = FakeInfluxIntegrationSynchronizer()
    monkeypatch.setattr(influx_sync, "probe_v2_token", lambda *args, **kwargs: 401)

    with pytest.raises(ValueError, match="preflight: 401"):
        influx_sync.synchronize(
            synchronizer=synchronizer,  # type: ignore[arg-type]
            token="wrong",
            apply=True,
        )

    assert {item.token for item in synchronizer.current.values()} == {"stale"}


def test_influx_token_sync_rolls_back_failed_post_apply_verification(
    monkeypatch,
) -> None:
    """Restore every original token if refreshed integrations fail verification."""

    synchronizer = FakeInfluxIntegrationSynchronizer()
    probe_count = 0

    def probe(*_args, **_kwargs) -> int:
        nonlocal probe_count
        probe_count += 1
        return 204 if probe_count <= 2 else 401

    monkeypatch.setattr(influx_sync, "probe_v2_token", probe)

    with pytest.raises(ValueError, match="Post-apply integration verification failed"):
        influx_sync.synchronize(
            synchronizer=synchronizer,  # type: ignore[arg-type]
            token="rotated",
            apply=True,
        )

    assert {item.token for item in synchronizer.current.values()} == {"stale"}


def test_confirmed_probe_correlates_delivery_and_waits_for_device_ack() -> None:
    """Ignore stale events and retain the ACK that follows a terminal device response."""

    client = FakeChirpStackClient()

    report = probe_milesight_history(
        client=client,  # type: ignore[arg-type]
        dev_eui="24e124126f015410",
        family=MilesightFamily.EM500_CO2,
        timestamp=1785801957,
        capture_timeout=30,
        confirmed=True,
    )

    assert report["stream_status"] == "no-data"
    assert report["confirmed_acknowledged"] is True
    assert [item["description"] for item in report["delivery_events"]] == [
        "txack",
        "ack",
    ]
    assert report["uplinks"][0]["data"] == "fc6b02"
    assert client.events.cancelled is True


def test_probe_rejects_retained_uplinks_that_predate_its_queue_item() -> None:
    """Do not combine a fresh queue ACK with an old application response."""

    started = datetime(2026, 8, 4, 1, 0, tzinfo=timezone.utc)

    stale = ParsedDeviceEvent("up", {"time": "2026-08-04T00:59:59.999999999Z"})
    fresh = ParsedDeviceEvent("up", {"time": "2026-08-04T01:00:00.000000001Z"})
    malformed = ParsedDeviceEvent("up", {"time": "not-a-timestamp"})
    missing = ParsedDeviceEvent("up", {})

    assert stale.is_fresh_since(started) is False
    assert fresh.is_fresh_since(started) is True
    assert malformed.is_fresh_since(started) is False
    assert missing.is_fresh_since(started) is False


def test_confirmed_range_probe_is_hard_limited_and_captures_bounded_records() -> None:
    """Accept only a 20-minute range and wait for its three possible observations."""

    client = FakeRangeChirpStackClient()
    start = 1_666_938_125
    report = probe_milesight_history_range(
        client=client,  # type: ignore[arg-type]
        dev_eui="24e124126f015410",
        family=MilesightFamily.EM500_CO2,
        start=start,
        end=start + 20 * 60,
        capture_timeout=30,
        confirmed=True,
    )

    assert (
        report["query_payload"]
        == milesight_time_range_query(start, start + 20 * 60).payload.hex()
    )
    assert report["stream_status"] == "history-received"
    assert report["confirmed_acknowledged"] is True
    assert len(report["decoded_records"]) == 3
    with pytest.raises(ValueError, match="must not exceed 20 minutes"):
        probe_milesight_history_range(
            client=client,  # type: ignore[arg-type]
            dev_eui="24e124126f015410",
            family=MilesightFamily.EM500_CO2,
            start=start,
            end=start + 20 * 60 + 1,
            capture_timeout=30,
            confirmed=True,
        )


def test_live_history_proof_correlates_query_delivery_and_no_data_response() -> None:
    """Protect the credential-free live proof against contradictory evidence drift."""

    proof = json.loads(
        Path("dashboard/chirpstack/reconciliation/em500-co2-1-history-proof.json").read_text(
            encoding="utf-8"
        )
    )
    original = proof["original_unconfirmed_query"]
    repeated = proof["repeat_confirmed_query"]

    assert (
        original["payload"]
        == milesight_time_point_query(original["query_timestamp"]).payload.hex()
    )
    assert original["application_response_observed"] is False
    assert (
        repeated["payload"]
        == milesight_time_point_query(repeated["query_timestamp"]).payload.hex()
    )
    assert (
        repeated["thingsboard_observation"]["timestamp_ms"] // 1000
        == repeated["query_timestamp"]
    )
    assert repeated["device_ack"]["acknowledged"] is True
    assert repeated["device_ack"]["f_cnt_down"] == repeated["gateway_txack"]["f_cnt_down"]
    assert repeated["application_response"]["payload"] == "fc6b02"


def test_live_fleet_proof_bounds_and_correlates_every_no_data_range() -> None:
    """Protect all nine point-plus-range results against evidence drift."""

    proof = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/milesight-fleet-history-proof.json"
        ).read_text(encoding="utf-8")
    )

    assert len(proof["point_queries"]) == 9
    assert len(proof["range_queries"]) == 9
    assert {item["name"] for item in proof["point_queries"]} == {
        item["name"] for item in proof["range_queries"]
    }
    for item in proof["point_queries"]:
        assert (
            item["query_payload"]
            == milesight_time_point_query(item["query_timestamp"]).payload.hex()
        )
        assert item["device_ack"]["acknowledged"] is True
        assert (
            item["application_response"].get("data")
            or item["application_response"].get("payload")
        ) == "fc6b02"
    for item in proof["range_queries"]:
        assert item["query_end"] - item["query_start"] == 20 * 60
        assert item["maximum_possible_records"] == 3
        assert (
            item["query_payload"]
            == milesight_time_range_query(item["query_start"], item["query_end"]).payload.hex()
        )
        assert item["device_ack"]["acknowledged"] is True
        assert item["device_ack"]["queue_item_id"] == item["queue_item_id"]
        assert item["gateway_txack"]["queue_item_id"] == item["queue_item_id"]
        assert item["device_ack"]["f_cnt_down"] == item["gateway_txack"]["f_cnt_down"]
        assert item["application_response"]["data"] == "fc6c02"
        assert item["queue_items_after_capture"] == 0


def test_live_reliability_rollout_proves_every_device_setting_response() -> None:
    """Protect the nine-device setting and isolated pilot evidence against drift."""

    proof = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/milesight-reliability-rollout.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["fleet"] == {"active_milesight_targets": 9}
    assert set(proof["features"]) == set(FEATURE_COMMANDS)
    for feature, detail in proof["features"].items():
        assert detail["command"] == FEATURE_COMMANDS[feature].hex()
        assert detail["expected_device_response"] == FEATURE_RESPONSES[feature].hex()
        assert detail["verified_targets"] == 9
        assert len(detail["results"]) == 9
        for item in detail["results"]:
            assert item["verified"] is True
            assert item["device_ack"]["acknowledged"] is True
            assert item["device_ack"]["queue_item_id"] == item["queue_item_id"]
            assert item["gateway_txack"]["queue_item_id"] == item["queue_item_id"]
            assert item["device_response"]["data"] == detail["expected_device_response"]
            assert item["queue_items_after_capture"] == 0
    pilot = proof["unit_5_dr2_pilot"]
    assert pilot["device"] == {
        "dev_eui": PILOT_TARGET.dev_eui,
        "name": PILOT_TARGET.name,
    }
    assert pilot["dr_ceiling"] == {"source": "adr_algorithm", "max_dr": 2}
    assert pilot["inherited_supported_uplink_data_rates"] == []
    assert all(count == 0 for count in pilot["peer_queues_after"].values())


def test_live_sensor_delivery_audit_separates_active_fleet_from_exceptions() -> None:
    """Keep current sink claims bounded to devices that are actually active."""

    proof = json.loads(
        Path("dashboard/chirpstack/reconciliation/sensor-delivery-audit.json").read_text(
            encoding="utf-8"
        )
    )

    assert {
        key: proof["fleet"][key]
        for key in (
            "configured_devices",
            "active_devices",
            "inactive_devices",
            "active_chirpstack_current",
            "active_thingsboard_current",
        )
    } == {
        "configured_devices": 27,
        "active_devices": 25,
        "inactive_devices": 2,
        "active_chirpstack_current": 25,
        "active_thingsboard_current": 25,
    }
    assert proof["fleet"]["maximum_chirpstack_to_thingsboard_lag_milliseconds"] <= 1000
    assert proof["sinks"]["chirpstack"]["receiving_all_active"] is True
    assert proof["sinks"]["thingsboard"]["receiving_all_active"] is True
    assert proof["sinks"]["influxdb"] == {
        "receiving_all_active": False,
        "verification": "failed",
        "integration_version": "INFLUXDB_2",
        "application_count": 11,
        "distinct_contracts": 1,
        "integration_token_probe_http_status": 401,
        "operator_query_error": "HTTP 401",
        "latest_per_device": "unavailable-because-authorization-failed",
    }
    assert {(item["name"], item["reason"]) for item in proof["inactive_exceptions"]} == {
        ("EM300-DI", "stale-not-current"),
        ("Seismic Sensor", "never-joined"),
    }


def test_influx_token_creation_attempt_records_no_partial_mutation() -> None:
    """Preserve the failed least-privilege attempt without retaining a token."""

    proof = json.loads(
        Path(
            "dashboard/chirpstack/reconciliation/influxdb-token-creation-attempt.json"
        ).read_text(encoding="utf-8")
    )

    assert proof["result"] == "operator-credentials-cannot-create-authorizations"
    assert proof["bucket"] == "ihv"
    assert proof["target_permission"] == {
        "action": "write",
        "resource_type": "buckets",
    }
    assert proof["creation_http_status"] == 401
    assert proof["authorization_created"] is False
    assert proof["application_integrations_updated"] == 0
    assert proof["token_in_report"] is False


def test_chirpstack_upgrade_proof_has_no_old_account_runtime_dependency() -> None:
    """Retain version, owner, recovery, and health boundaries without credentials."""

    proof = json.loads(
        Path("dashboard/chirpstack/reconciliation/chirpstack-upgrade.json").read_text(
            encoding="utf-8"
        )
    )

    assert proof["upgrade"]["from_version"] == "4.13.0"
    assert proof["upgrade"]["to_version"] == "4.19.0"
    assert proof["runtime_owner"]["user"] == "ihv"
    assert proof["runtime_owner"]["admin"] is True
    assert proof["runtime_owner"]["legacy_user_docker_desktop_autostart_disabled"] is True
    assert "johngraham" not in json.dumps(proof["runtime_owner"])
    assert proof["backup"]["owner"] == "ihv:staff"
    assert proof["backup"]["source_copy_byte_verified"] is True
    assert proof["post_upgrade"]["containers_running"] == 7
    assert proof["post_upgrade"]["tenant_api"] == "healthy"
    assert proof["post_upgrade"]["custom_adr_algorithm"]["id"] == (PILOT_ADR_ALGORITHM_ID)
    assert proof["post_upgrade"]["custom_adr_algorithm"]["registered"] is True
    assert proof["host"]["automatic_login_user"] == "ihv"
    assert proof["host"]["automatic_login_reboot_verified"] is False
