from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timezone
import inspect
import json
from pathlib import Path
from threading import Event
import time
from typing import Any, cast
from uuid import UUID

from fastapi.testclient import TestClient
import pytest
import yaml

from dashboard.chirpstack import sync_postgres_http_integration as integration_sync
from dashboard.chirpstack.application_integrations import ChirpStackIntegrationClient
from map.sensor_ingestion import backfill_influx as sensor_backfill
from map.sensor_ingestion import backfill_reports
from map.sensor_ingestion import contracts as sensor_contracts
from map.sensor_ingestion import influx_history, influx_history_queries
from map.sensor_ingestion import merge_backfill_reports
from map.sensor_ingestion import repository as sensor_repository
from map.sensor_ingestion.api import create_app
from map.sensor_ingestion.contracts import (
    historical_deduplication_id,
    uplink_from_http_event,
)
from map.sensor_ingestion.event_records import (
    historical_event_payload,
    project_event,
    reconcile_uplink_identities,
)
from map.sensor_ingestion.influx_history import count_influx_uplinks, read_influx_window
from map.sensor_ingestion.backfill_reports import merge_report_parts
from map.sensor_ingestion.repository import (
    SensorRepository,
    WatchdogHeartbeatStatus,
)
from map.sensor_ingestion.repository_writes import (
    reuse_existing_deduplication_ids,
    write_event,
    write_events,
    write_uplinks,
)
from map.postgres_runtime import PostgresSettings
from map.sensor_ingestion.schema import initialize_sensor_schema
from map.sensor_ingestion.settings import SensorIngestionSettings
from scripts.time_helpers import parse_rfc3339_ns


REPO_ROOT = Path(__file__).resolve().parents[1]


def _payload() -> dict[str, Any]:
    return {
        "deduplicationId": "30270303-19fc-49fc-99a0-0d0d09374a1c",
        "time": "2026-08-20T06:01:02.123456789Z",
        "deviceInfo": {
            "tenantId": "7161e400-2e8f-4b5f-9b04-9481f09ddcbb",
            "tenantName": "IHV",
            "applicationId": "a511c18f-3f42-448d-894e-ebd34ded80de",
            "applicationName": "SDI-12-LS",
            "deviceProfileId": "c5618790-7705-475f-a5ea-5e87816e90ee",
            "deviceProfileName": "SDI-12",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "A8404111F05C5EF9",
            "tags": {"block": "Block 1"},
        },
        "devAddr": "01a2B3c4",
        "adr": True,
        "dr": 3,
        "fCnt": 9921,
        "fPort": 2,
        "confirmed": False,
        "data": "AQID",
        "object": {"BatV": 3.42, "temperature": 19.4},
        "rxInfo": [{"rssi": -91, "snr": 8.5}],
        "txInfo": {"frequency": 902500000},
    }


def _settings() -> SensorIngestionSettings:
    return SensorIngestionSettings.from_env(
        {
            "SENSOR_INGESTION_TOKEN": "integration-secret",
            "SENSOR_INGESTION_POSTGRES_HOST": "postgres",
            "SENSOR_INGESTION_POSTGRES_DATABASE": "ihv-cenic",
            "SENSOR_INGESTION_POSTGRES_USER": "ihv-cenic",
            "SENSOR_INGESTION_POSTGRES_PASSWORD": "database-secret",
        }
    )


def test_runtime_settings_bound_postgres_connection_and_operations() -> None:
    settings = _settings()

    assert isinstance(settings.postgres, PostgresSettings)
    assert settings.postgres_connect_timeout_seconds == 5
    assert settings.postgres_statement_timeout_ms == 10_000
    assert settings.postgres_lock_timeout_ms == 5_000


def test_repository_reuses_one_policy_bound_connection_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Preserve sensor identity and deadlines across initial connection and reconnect."""

    initial = _RetryConnection(_RetryCursor())
    replacement = _RetryConnection(_RetryCursor())
    connections = iter((initial, replacement))
    connect_calls: list[tuple[PostgresSettings, dict[str, object]]] = []

    def open_connection(settings: PostgresSettings, **kwargs: object) -> _RetryConnection:
        connect_calls.append((settings, kwargs))
        return next(connections)

    monkeypatch.setattr(sensor_repository, "open_postgres_connection", open_connection)
    settings = _settings().postgres
    repository = SensorRepository.from_settings(
        settings,
        connect_timeout_seconds=7,
        statement_timeout_ms=11_000,
        lock_timeout_ms=6_000,
    )
    initial.closed = 1

    assert "_open_connection" not in SensorRepository.__dict__
    assert repository.connection is replacement
    assert connect_calls == [
        (
            settings,
            {
                "application_name": "ihv-sensor-ingestion",
                "connect_timeout": 7,
                "statement_timeout_ms": 11_000,
                "lock_timeout_ms": 6_000,
            },
        ),
        (
            settings,
            {
                "application_name": "ihv-sensor-ingestion",
                "connect_timeout": 7,
                "statement_timeout_ms": 11_000,
                "lock_timeout_ms": 6_000,
            },
        ),
    ]


def test_rfc3339_parser_preserves_nanosecond_identity() -> None:
    observed_at, observed_at_ns = parse_rfc3339_ns("2026-08-20T06:01:02.123456789Z")

    assert observed_at.tzinfo == timezone.utc
    assert observed_at.microsecond == 123456
    assert observed_at_ns == 1_787_205_662_123_456_789
    assert not hasattr(sensor_contracts, "parse_rfc3339_ns")
    assert not hasattr(sensor_contracts, "_text")
    assert not hasattr(sensor_backfill, "_timestamp")


def test_http_uplink_normalization_validates_identity_and_types() -> None:
    uplink = uplink_from_http_event(_payload())

    assert uplink.deduplication_id == UUID("30270303-19fc-49fc-99a0-0d0d09374a1c")
    assert uplink.dev_eui == "a8404111f05c5ef9"
    assert uplink.data == b"\x01\x02\x03"
    assert uplink.object == {"BatV": 3.42, "temperature": 19.4}
    assert uplink.sources == ("chirpstack_http",)


def test_historical_identity_is_replay_stable() -> None:
    first = historical_deduplication_id("a8404111f05c5ef9", 123456789)
    second = historical_deduplication_id("a8404111f05c5ef9", 123456789)

    assert first == second
    assert first != historical_deduplication_id("a8404111f05c5ef9", 123456790)


def test_raw_event_projection_is_stable_and_searchable() -> None:
    payload = {
        "time": "2026-08-20T06:01:02.123456789Z",
        "queueItemId": "queue-item-42",
        "deviceInfo": {
            "applicationName": "SDI-12-LS",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "a8404111f05c5ef9",
        },
    }

    projection = project_event("ack", payload)

    assert projection == project_event("ack", payload)
    assert projection != project_event("ack", {**payload, "queueItemId": "queue-item-43"})
    assert projection.observed_at_ns == 1_787_205_662_123_456_789
    assert projection.dev_eui == "a8404111f05c5ef9"
    assert projection.device_name == "SDI-12-LS-US915-1"
    assert projection.application_name == "SDI-12-LS"


def test_historical_event_projection_preserves_replay_fields() -> None:
    uplink = replace(uplink_from_http_event(_payload()), raw_event=None)

    assert historical_event_payload(uplink) == {
        "time": "2026-08-20T06:01:02.123456Z",
        "deviceInfo": {
            "applicationName": "SDI-12-LS",
            "deviceName": "SDI-12-LS-US915-1",
            "devEui": "a8404111f05c5ef9",
        },
        "fCnt": 9921,
        "fPort": 2,
        "object": {"BatV": 3.42, "temperature": 19.4},
        "historical": True,
    }


class _FakeRepository:
    def __init__(self) -> None:
        self.uplinks: list[Any] = []
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.pings = 0
        self.closed = False
        self.heartbeat: WatchdogHeartbeatStatus | None = None

    def ping(self) -> None:
        self.pings += 1

    def write_uplink(self, uplink: object) -> None:
        self.uplinks.append(uplink)

    def write_raw_event(
        self,
        event: str,
        payload: dict[str, Any],
        *,
        source: str = "chirpstack_http",
    ) -> UUID:
        self.events.append((event, payload))
        return UUID("5ef64cc4-30de-4e1f-96c2-1abc333c61b3")

    def latest_watchdog_heartbeat(self, watchdog_id: str) -> WatchdogHeartbeatStatus | None:
        assert watchdog_id == "chirpstack-archive"
        return self.heartbeat

    def close(self) -> None:
        self.closed = True


def test_http_endpoint_fails_closed_and_persists_uplink() -> None:
    repository = _FakeRepository()
    app = create_app(
        _settings(),
        cast(SensorRepository, repository),
    )

    with TestClient(app) as client:
        unauthorized = client.post(
            "/chirpstack-integration?event=up",
            json=_payload(),
        )
        accepted = client.post(
            "/chirpstack-integration?event=up",
            headers={"Authorization": "Bearer integration-secret"},
            json=_payload(),
        )
        preflight = client.get(
            "/chirpstack-integration",
            headers={"Authorization": "Bearer integration-secret"},
        )

    assert unauthorized.status_code == 401
    assert accepted.status_code == 204
    assert preflight.status_code == 204
    assert len(repository.uplinks) == 1
    assert repository.pings == 1
    assert repository.closed is True


def test_process_liveness_is_independent_from_database_readiness() -> None:
    class UnavailableRepository(_FakeRepository):
        def ping(self) -> None:
            self.pings += 1
            raise TimeoutError("database did not respond")

    repository = UnavailableRepository()
    app = create_app(_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        liveness = client.get("/livez")
        readiness = client.get("/readyz")

    assert liveness.status_code == 200
    assert liveness.json() == {"status": "ok"}
    assert readiness.status_code == 503
    assert readiness.json() == {"detail": "database unavailable"}
    assert repository.pings == 1


def test_blocking_database_write_does_not_block_process_liveness() -> None:
    class BlockingRepository(_FakeRepository):
        def __init__(self) -> None:
            super().__init__()
            self.started = Event()
            self.release = Event()

        def write_uplink(self, uplink: object) -> None:
            self.started.set()
            if not self.release.wait(timeout=2):
                raise TimeoutError("test did not release database write")
            super().write_uplink(uplink)

    repository = BlockingRepository()
    app = create_app(_settings(), cast(SensorRepository, repository))
    headers = {"Authorization": "Bearer integration-secret"}

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as executor:
        write = executor.submit(
            client.post,
            "/chirpstack-integration?event=up",
            headers=headers,
            json=_payload(),
        )
        assert repository.started.wait(timeout=1)
        started_at = time.monotonic()
        liveness = client.get("/livez")
        elapsed_seconds = time.monotonic() - started_at
        repository.release.set()
        accepted = write.result(timeout=2)

    assert liveness.status_code == 200
    assert elapsed_seconds < 0.5
    assert accepted.status_code == 204


def test_watchdog_heartbeat_is_authenticated_persisted_and_read_by_server_age() -> None:
    from datetime import datetime, timezone

    repository = _FakeRepository()
    payload = {
        "watchdogId": "chirpstack-archive",
        "time": "2026-08-21T23:06:45.955165Z",
        "healthy": True,
        "failedChecks": [],
    }
    repository.heartbeat = WatchdogHeartbeatStatus(
        payload=payload,
        received_at=datetime(2026, 8, 21, 23, 6, 46, tzinfo=timezone.utc),
        age_seconds=12.5,
    )
    app = create_app(_settings(), cast(SensorRepository, repository))
    headers = {"Authorization": "Bearer integration-secret"}

    with TestClient(app) as client:
        unauthorized = client.post("/chirpstack-integration/watchdog-heartbeat", json=payload)
        accepted = client.post(
            "/chirpstack-integration/watchdog-heartbeat",
            headers=headers,
            json=payload,
        )
        status_response = client.get(
            "/chirpstack-integration/watchdog-heartbeat",
            headers=headers,
            params={"watchdog_id": "chirpstack-archive"},
        )

    assert unauthorized.status_code == 401
    assert accepted.status_code == 204
    assert repository.events == [("watchdog_heartbeat", payload)]
    assert status_response.status_code == 200
    assert status_response.json() == {
        "watchdogId": "chirpstack-archive",
        "observedAt": "2026-08-21T23:06:45.955165Z",
        "receivedAt": "2026-08-21T23:06:46+00:00",
        "ageSeconds": 12.5,
        "healthy": True,
        "failedChecks": [],
    }


@pytest.mark.parametrize(
    "payload",
    [
        {
            "watchdogId": "BAD ID",
            "time": "2026-08-21T23:06:45Z",
            "healthy": True,
            "failedChecks": [],
        },
        {
            "watchdogId": "chirpstack-archive",
            "time": "not-time",
            "healthy": True,
            "failedChecks": [],
        },
        {
            "watchdogId": "chirpstack-archive",
            "time": "2026-08-21T23:06:45Z",
            "healthy": "yes",
            "failedChecks": [],
        },
        {
            "watchdogId": "chirpstack-archive",
            "time": "2026-08-21T23:06:45Z",
            "healthy": True,
            "failedChecks": [""],
        },
    ],
)
def test_watchdog_heartbeat_rejects_invalid_contract(payload: dict[str, Any]) -> None:
    repository = _FakeRepository()
    app = create_app(_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        response = client.post(
            "/chirpstack-integration/watchdog-heartbeat",
            headers={"Authorization": "Bearer integration-secret"},
            json=payload,
        )

    assert response.status_code == 422
    assert repository.events == []


class _SchemaCursor:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def execute(self, query: str) -> None:
        self.queries.append(query)


def test_schema_owns_exact_time_and_query_indexes() -> None:
    cursor = _SchemaCursor()

    initialize_sensor_schema(cursor)
    source = "\n".join(cursor.queries).lower()

    assert "create schema if not exists chirpstack" in source
    assert "observed_at_ns bigint not null" in source
    assert "unique (dev_eui, observed_at_ns)" in source
    assert "chirpstack_uplinks_time_idx" in source
    assert "chirpstack_watchdog_heartbeat_received_idx" in source
    assert "where event_type = 'watchdog_heartbeat'" in source
    assert "autovacuum_analyze_scale_factor = 0.01" in source
    assert "autovacuum_analyze_threshold = 1000" in source
    assert source.rindex("analyze chirpstack.events") > source.index(
        "chirpstack_watchdog_heartbeat_received_idx"
    )
    assert "using gin (sources)" in source
    assert "using gin (object jsonb_path_ops)" in source


def test_deployment_uses_dedicated_image_secrets_and_ingress() -> None:
    manifest = (REPO_ROOT / "map/k8s/sensor-ingestion.yaml").read_text()
    dockerfile = (REPO_ROOT / "map/k8s/Dockerfile.sensor-ingestion").read_text()
    build_script = (REPO_ROOT / "map/scripts/build_field_capture_image_in_k8s.sh").read_text()
    deploy_script = (REPO_ROOT / "map/scripts/deploy_map_stack.sh").read_text()

    assert manifest.count("image: __MAP_SENSOR_INGESTION_IMAGE__") == 2
    assert "name: map-sensor-ingestion-runtime" in manifest
    assert "name: map-postgis-credentials" in manifest
    assert "path: /chirpstack-integration" in manifest
    deployment = next(
        document
        for document in yaml.safe_load_all(manifest)
        if document and document["kind"] == "Deployment"
    )
    assert deployment["spec"]["replicas"] == 2
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    assert container["readinessProbe"]["httpGet"]["path"] == "/readyz"
    assert container["readinessProbe"]["timeoutSeconds"] == 15
    assert container["livenessProbe"]["httpGet"]["path"] == "/livez"
    node_terms = deployment["spec"]["template"]["spec"]["affinity"]["nodeAffinity"][
        "requiredDuringSchedulingIgnoredDuringExecution"
    ]["nodeSelectorTerms"]
    assert {
        "key": "kubernetes.io/hostname",
        "operator": "NotIn",
        "values": ["bak-hpc2.csub.edu"],
    } in node_terms[0]["matchExpressions"]
    assert deployment["spec"]["template"]["spec"]["affinity"]["podAntiAffinity"] == {
        "requiredDuringSchedulingIgnoredDuringExecution": [
            {
                "labelSelector": {"matchLabels": {"app": "map-sensor-ingestion"}},
                "topologyKey": "kubernetes.io/hostname",
            }
        ]
    }
    disruption_budget = next(
        document
        for document in yaml.safe_load_all(manifest)
        if document and document["kind"] == "PodDisruptionBudget"
    )
    assert disruption_budget["spec"] == {
        "minAvailable": 1,
        "selector": {"matchLabels": {"app": "map-sensor-ingestion"}},
    }
    assert "${FIELD_CAPTURE_COMPONENT:=api}" in build_script
    assert "sensor)" in build_script
    for dependency in (
        "dashboard/http_transport.py",
        "dashboard/influxdb/query_transport.py",
        "dashboard/influxdb/sensor_notebook.py",
        "dashboard/influxdb/sensor_notebook_sources.py",
        "map/postgres_runtime.py",
        "scripts/environment.py",
        "scripts/json_helpers.py",
        "scripts/numeric_values.py",
        "scripts/time_helpers.py",
    ):
        assert dependency in dockerfile
        assert dependency in build_script
    assert "MAP_SENSOR_INGESTION_IMAGE" in deploy_script
    assert "sensor-ingestion.yaml" in deploy_script


def test_influx_window_merges_typed_payload_with_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_rows(
        _base_url: str,
        _token: str,
        _org: str,
        query: str,
        *,
        timeout: int,
    ) -> Any:
        assert timeout == 300
        common = {
            "time": "2026-08-20T06:01:02.123456789Z",
            "application_name": "SDI-12-LS",
            "device_name": "SDI-12-LS-US915-1",
            "dev_eui": "a8404111f05c5ef9",
        }
        if 'r._measurement == "device_uplink"' in query:
            for field, value in (("f_cnt", "9921"), ("rssi", "-91"), ("snr", "8.5")):
                yield {
                    **common,
                    "dr": "3",
                    "frequency": "902500000",
                    "f_port": "2",
                    "field": field,
                    "value": value,
                }
        else:
            yield {
                **common,
                "f_port": "2",
                "measurement": "device_frmpayload_data_BatV",
                "value": "3.42",
                "value_type": "float",
            }

    monkeypatch.setattr(
        "map.sensor_ingestion.influx_history.stream_flux_csv_rows",
        fake_rows,
    )

    uplinks = read_influx_window(
        base_url="https://influx.example",
        token="secret",
        org="IHV",
        bucket="ihv",
        start="2026-08-20T06:00:00Z",
        stop="2026-08-20T07:00:00Z",
    )

    assert len(uplinks) == 1
    assert uplinks[0].object == {"BatV": 3.42}
    assert uplinks[0].f_cnt == 9921
    assert uplinks[0].f_port == 2
    assert uplinks[0].rx_info == ({"rssi": -91, "snr": 8.5},)
    assert uplinks[0].sources == ("influxdb", "thingsboard_reconciled")


def test_influx_numeric_parsers_share_conversion_and_keep_typed_errors() -> None:
    """Reuse numeric conversion without weakening integer or float validation."""
    assert 'return float(value or "")' in inspect.getsource(influx_history._number)
    for parser in (influx_history._integer, influx_history._float):
        assert "_number(value, name)" in inspect.getsource(parser)
        with pytest.raises(ValueError, match="Influx field must be numeric"):
            parser("not-a-number", "field")

    assert influx_history._integer("42.0", "field") == 42
    with pytest.raises(ValueError, match="Influx field must be an exact integer"):
        influx_history._integer("nan", "field")
    with pytest.raises(ValueError, match="Influx field must be an exact integer"):
        influx_history._integer("2.5", "field")

    assert influx_history._float("2.5", "field") == 2.5
    with pytest.raises(ValueError, match="Influx field must be finite"):
        influx_history._float("inf", "field")


def test_influx_history_queries_have_one_direct_owner() -> None:
    """Keep Flux source construction separate from transport and row materialization."""
    metadata = influx_history_queries.metadata_query(
        "ihv",
        "2026-08-20T06:00:00Z",
        "2026-08-20T07:00:00Z",
        device_name='sensor "one"',
    )
    payload = influx_history_queries.payload_query(
        "ihv",
        "2026-08-20T06:00:00Z",
        "2026-08-20T07:00:00Z",
    )
    count = influx_history_queries.uplink_count_query(
        "ihv",
        "2026-08-20T06:00:00Z",
        "2026-08-20T07:00:00Z",
    )

    assert 'r.device_name == "sensor \\"one\\""' in metadata
    assert "f_port: r.f_port" in metadata
    assert influx_history_queries.PAYLOAD_MEASUREMENT_PREFIX in payload
    assert '|> unique(column: "identity")' in count
    assert not hasattr(influx_history, "_metadata_query")
    assert not hasattr(influx_history, "_payload_query")


def test_influx_window_preserves_fport_without_decoded_payload(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep packet metadata actionable when the historical codec object is empty."""

    def fake_rows(
        _base_url: str,
        _token: str,
        _org: str,
        query: str,
        *,
        timeout: int,
    ) -> Any:
        assert timeout == 300
        if 'r._measurement == "device_uplink"' not in query:
            return
        assert "f_port: r.f_port" in query
        yield {
            "time": "2026-08-20T08:00:44.630216Z",
            "application_name": "SE01-LS-2",
            "device_name": "SE01-LS-2",
            "dev_eui": "a84041d4915dcaab",
            "dr": "3",
            "frequency": "902500000",
            "f_port": "3",
            "field": "f_cnt",
            "value": "39339",
        }

    monkeypatch.setattr(
        "map.sensor_ingestion.influx_history.stream_flux_csv_rows",
        fake_rows,
    )

    uplinks = read_influx_window(
        base_url="https://influx.example",
        token="secret",
        org="IHV",
        bucket="ihv",
        start="2026-08-20T08:00:00Z",
        stop="2026-08-20T09:00:00Z",
    )

    assert len(uplinks) == 1
    assert uplinks[0].f_cnt == 39339
    assert uplinks[0].f_port == 3
    assert uplinks[0].object == {}


def test_influx_count_uses_one_grouped_source_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_rows(
        _base_url: str,
        _token: str,
        _org: str,
        query: str,
        *,
        timeout: int,
    ) -> Any:
        assert timeout == 300
        assert 'set: ["f_cnt", "rssi", "snr"]' in query
        assert (
            'strings.hasPrefix(v: r._measurement, prefix: "device_frmpayload_data_")' in query
        )
        assert '|> unique(column: "identity")' in query
        assert "|> group()" in query
        yield {"count": "42"}

    monkeypatch.setattr(
        "map.sensor_ingestion.influx_history.stream_flux_csv_rows",
        fake_rows,
    )

    assert (
        count_influx_uplinks(
            base_url="https://influx.example",
            token="secret",
            org="IHV",
            bucket="ihv",
            start="2026-08-20T06:00:00Z",
            stop="2026-08-20T07:00:00Z",
        )
        == 42
    )


def test_existing_backfill_windows_can_be_forced_through_metadata_refresh() -> None:
    """Count parity must not hide newly reconciled payload fields or FPort tags."""

    assert sensor_backfill._reuse_existing_window(42, 42, refresh_existing=False) is True
    assert sensor_backfill._reuse_existing_window(42, 42, refresh_existing=True) is False
    assert sensor_backfill._reuse_existing_window(41, 42, refresh_existing=False) is False


def test_backfill_reports_have_one_shared_direct_owner() -> None:
    """Keep producer and merger report construction out of their I/O CLIs."""
    window = backfill_reports.build_window_report(
        start="2026-01-01T00:00:00Z",
        stop="2026-01-02T00:00:00Z",
        uplink_count=4,
        payload_count=3,
        reused_existing_rows=False,
        refreshed_existing_rows=True,
    )
    report = backfill_reports.build_backfill_report(
        apply=False,
        refresh_existing=True,
        window_start="2026-01-01T00:00:00Z",
        window_end="2026-01-02T00:00:00Z",
        device_name="sensor-1",
        uplink_count=4,
        payload_count=3,
        persisted_uplink_count=None,
        distinct_device_count=None,
        persisted_earliest=None,
        persisted_latest=None,
        windows=[window],
    )

    assert window["uplinks_without_decoded_payload"] == 1
    assert window["refreshed_existing_rows"] is True
    assert report["schema_version"] == 1
    assert report["device_name"] == "sensor-1"
    assert report["persisted_uplink_count"] is None
    assert report["credentials_in_report"] is False
    assert json.loads(json.dumps(report)) == report
    assert not hasattr(sensor_backfill, "build_backfill_report")
    assert not hasattr(merge_backfill_reports, "merge_report_parts")
    assert not hasattr(merge_backfill_reports, "_read_report")


class _StatsCursor:
    def __init__(self) -> None:
        self.query = ""
        self.executions: list[tuple[str, object]] = []

    def __enter__(self) -> _StatsCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, query: str, parameters: object) -> None:
        self.query = query
        self.executions.append((query, parameters))

    def fetchone(self) -> tuple[Any, ...]:
        if "count(distinct dev_eui)" in self.query:
            return 25, "earliest", "latest"
        return 42, 41


class _StatsConnection:
    closed = False

    def __init__(self) -> None:
        self.stats_cursor = _StatsCursor()

    def cursor(self) -> _StatsCursor:
        return self.stats_cursor

    def __enter__(self) -> _StatsConnection:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def test_repository_resume_stats_require_influx_provenance() -> None:
    connection = _StatsConnection()
    repository = SensorRepository(cast(Any, connection))

    assert repository.historical_window_stats("start", "stop") == (42, 41)
    assert "sources @> array['influxdb']::text[]" in connection.stats_cursor.query
    assert connection.stats_cursor.executions[-1][1] == ("start", "stop")
    assert repository.historical_range_metadata("start", "stop") == (
        25,
        "earliest",
        "latest",
    )
    assert "count(distinct dev_eui)" in connection.stats_cursor.query
    assert connection.stats_cursor.executions[-1][1] == ("start", "stop")


def test_repository_historical_readers_share_optional_device_scope() -> None:
    connection = _StatsConnection()
    repository = SensorRepository(cast(Any, connection))

    assert repository.historical_window_stats(
        "start", "stop", device_name="SDI-12-LS-US915-1"
    ) == (42, 41)
    assert repository.historical_range_metadata(
        "start", "stop", device_name="SDI-12-LS-US915-1"
    ) == (25, "earliest", "latest")

    assert len(connection.stats_cursor.executions) == 2
    for query, parameters in connection.stats_cursor.executions:
        assert "where observed_at >= %s and observed_at < %s" in query
        assert "sources @> array['influxdb']::text[]" in query
        assert "and device_name = %s" in query
        assert parameters == ("start", "stop", "SDI-12-LS-US915-1")


class _RetryCursor:
    def __init__(self, failure: BaseException | None = None) -> None:
        self.failure = failure
        self.executions = 0

    def __enter__(self) -> _RetryCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, _query: str) -> int:
        self.executions += 1
        if self.failure is not None:
            raise self.failure
        return 42


class _RetryConnection:
    def __init__(self, cursor: _RetryCursor) -> None:
        self.closed = 0
        self.retry_cursor = cursor

    def __enter__(self) -> _RetryConnection:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def cursor(self) -> _RetryCursor:
        return self.retry_cursor

    def close(self) -> None:
        self.closed = 1


def test_repository_retries_one_complete_transaction_after_disconnect() -> None:
    import psycopg2

    broken = _RetryConnection(_RetryCursor(psycopg2.OperationalError("disconnected")))
    recovered = _RetryConnection(_RetryCursor())
    reconnects = 0

    def reconnect() -> _RetryConnection:
        nonlocal reconnects
        reconnects += 1
        return recovered

    repository = SensorRepository(cast(Any, broken), _reconnect=reconnect)

    result = repository._run_transaction(lambda cursor: cursor.execute("select 1"))

    assert result == 42
    assert broken.closed == 1
    assert recovered.retry_cursor.executions == 1
    assert reconnects == 1


class _ExistingIdentityCursor:
    def __init__(self, rows: list[tuple[str, int, int | None, UUID]]) -> None:
        self.rows = rows
        self.query = ""

    def execute(self, query: str, _parameters: object) -> None:
        self.query = query

    def fetchall(self) -> list[tuple[str, int, int | None, UUID]]:
        return self.rows


def test_raw_event_writer_preserves_live_source_conflict_policy() -> None:
    payload = _payload()
    event = project_event("ack", payload)
    cursor = _ExistingIdentityCursor([])

    write_event(
        cast(Any, cursor),
        event_id=event.event_id,
        event_type="ack",
        observed_at=event.observed_at,
        observed_at_ns=event.observed_at_ns,
        dev_eui=event.dev_eui,
        device_name=event.device_name,
        application_name=event.application_name,
        payload=payload,
        sources=("chirpstack_http",),
    )

    assert "insert into chirpstack.events" in cursor.query
    assert "'chirpstack_http' = any(excluded.sources)" in cursor.query
    assert "array_agg(distinct source order by source)" in cursor.query


def test_historical_overlap_reuses_stored_identity_and_preserves_live_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uplink = uplink_from_http_event(_payload())
    live_id = UUID("c9473544-0dc9-4d3d-b23a-6fc868eab1c7")
    historical = replace(uplink, sources=("influxdb", "thingsboard_reconciled"))
    cursor = _ExistingIdentityCursor(
        [(uplink.dev_eui, uplink.observed_at_ns + 112_000_000, uplink.f_cnt, live_id)]
    )

    resolved = reuse_existing_deduplication_ids(cast(Any, cursor), [historical])

    assert resolved[0].deduplication_id == live_id
    assert "observed_at_ns between %s and %s" in cursor.query
    assert "sources" not in cursor.query

    queries: list[str] = []

    def capture_query(
        _cursor: object,
        query: str,
        _rows: object,
        *,
        page_size: int,
    ) -> None:
        assert page_size == 1_000
        queries.append(query)

    monkeypatch.setattr("psycopg2.extras.execute_values", capture_query)
    write_events(None, resolved)
    write_uplinks(None, resolved)

    assert "'chirpstack_http' = any(excluded.sources)" in queries[0]
    assert "tenant_id = coalesce(excluded.tenant_id" in queries[1]
    assert "rx_info = case" in queries[1]
    assert not hasattr(sensor_repository, "_reuse_existing_deduplication_ids")
    assert not hasattr(sensor_repository, "_write_events")
    assert not hasattr(sensor_repository, "_write_uplinks")


def test_historical_overlap_does_not_guess_between_ambiguous_live_frames() -> None:
    uplink = replace(
        uplink_from_http_event(_payload()),
        sources=("influxdb", "thingsboard_reconciled"),
    )
    stored_rows = [
        (
            uplink.dev_eui,
            uplink.observed_at_ns - 100_000_000,
            uplink.f_cnt,
            UUID("c9473544-0dc9-4d3d-b23a-6fc868eab1c7"),
        ),
        (
            uplink.dev_eui,
            uplink.observed_at_ns + 100_000_000,
            uplink.f_cnt,
            UUID("3d440495-2c01-4815-936e-27410c5830d6"),
        ),
    ]

    resolved = reconcile_uplink_identities([uplink], stored_rows)

    assert resolved[0].deduplication_id == uplink.deduplication_id


def test_influx_retry_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0
    delays: list[int] = []

    def operation() -> int:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise OSError("transient")
        return 42

    monkeypatch.setattr(sensor_backfill.time, "sleep", delays.append)

    assert sensor_backfill._with_retry(operation, "test") == 42
    assert attempts == 3
    assert delays == [1, 2]


def test_backfill_report_merge_requires_contiguous_verified_parts() -> None:
    def part(start: str, stop: str, count: int) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "apply": True,
            "window_start": start,
            "window_end": stop,
            "uplink_count": count,
            "uplinks_with_payload_count": count - 1,
            "persisted_uplink_count": count,
            "credentials_in_report": False,
            "windows": [{"start": start, "stop": stop, "uplinks": count}],
        }

    first = part("2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z", 42)
    second = part("2026-02-01T00:00:00Z", "2026-03-01T00:00:00Z", 58)

    report = merge_report_parts([second, first])

    assert report["uplink_count"] == 100
    assert report["uplinks_with_payload_count"] == 98
    assert report["uplinks_without_decoded_payload_count"] == 2
    assert report["merged_part_count"] == 2
    assert report["credentials_in_report"] is False
    assert json.loads(json.dumps(report)) == report

    second["window_start"] = "2026-02-02T00:00:00Z"
    with pytest.raises(ValueError, match="not contiguous"):
        merge_report_parts([first, second])


class _FakeSynchronizer:
    def __init__(self) -> None:
        self.created: list[Any] = []
        self.updated: list[Any] = []

    def http_integrations(self) -> list[tuple[str, str, Any, tuple[str, ...]]]:
        if self.created:
            return [
                (
                    "application",
                    "7d1f11d6-b8ec-4d5b-b3f4-29661390405f",
                    self.created[0],
                    ("HTTP", "INFLUX_DB", "MQTT_GLOBAL", "THINGS_BOARD"),
                )
            ]
        return [
            (
                "application",
                "7d1f11d6-b8ec-4d5b-b3f4-29661390405f",
                None,
                ("INFLUX_DB", "MQTT_GLOBAL", "THINGS_BOARD"),
            )
        ]

    def create_http_integration(self, integration: object) -> None:
        self.created.append(integration)

    def update_http_integration(self, integration: object) -> None:
        self.updated.append(integration)

    def delete_http_integration(self, application_id: str) -> None:
        raise AssertionError(application_id)


def test_http_integration_sync_creates_and_rereads(monkeypatch: pytest.MonkeyPatch) -> None:
    synchronizer = _FakeSynchronizer()
    monkeypatch.setattr(integration_sync, "_preflight", lambda endpoint, token: 204)

    report = integration_sync.synchronize(
        synchronizer=cast(ChirpStackIntegrationClient, synchronizer),
        endpoint="https://map.example/chirpstack-integration",
        token="secret",
        apply=True,
    )

    assert report["created"] == 1
    assert report["verified"] == 1
    assert report["integration_kinds_after"]["application"] == [
        "HTTP",
        "INFLUX_DB",
        "MQTT_GLOBAL",
        "THINGS_BOARD",
    ]
    assert report["token_in_report"] is False
    assert "secret" not in str(report)
