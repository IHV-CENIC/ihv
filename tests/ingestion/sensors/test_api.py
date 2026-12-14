"""Validate the sensor-ingestion HTTP app: fail-closed writes, liveness, and heartbeats."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Event
import time
from typing import Any, cast
from uuid import UUID

from fastapi.testclient import TestClient
import pytest

from ingestion.sensors.api import create_app
from ingestion.sensors.repository import SensorRepository, WatchdogHeartbeatStatus
from tests.support.sensor_ingestion_support import ingestion_settings, uplink_payload


class _FakeRepository:
    """Record writes, pings, and the staged watchdog heartbeat for the HTTP app."""

    def __init__(self) -> None:
        self.uplinks: list[Any] = []
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.event_sources: list[str] = []
        self.pings = 0
        self.closed = False
        self.heartbeats: dict[str, WatchdogHeartbeatStatus] = {}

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
        self.event_sources.append(source)
        return UUID("5ef64cc4-30de-4e1f-96c2-1abc333c61b3")

    def latest_watchdog_heartbeat(self, watchdog_id: str) -> WatchdogHeartbeatStatus | None:
        return self.heartbeats.get(watchdog_id)

    def close(self) -> None:
        self.closed = True


def test_http_endpoint_fails_closed_and_persists_uplink() -> None:
    """Reject an unauthenticated post, and persist the uplink for an authorized one."""

    repository = _FakeRepository()
    app = create_app(
        ingestion_settings(),
        cast(SensorRepository, repository),
    )

    with TestClient(app) as client:
        unauthorized = client.post(
            "/chirpstack-integration?event=up",
            json=uplink_payload(),
        )
        accepted = client.post(
            "/chirpstack-integration?event=up",
            headers={"Authorization": "Bearer integration-secret"},
            json=uplink_payload(),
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
    """Keep liveness healthy while readiness reports the database is unavailable."""

    class UnavailableRepository(_FakeRepository):
        def ping(self) -> None:
            self.pings += 1
            raise TimeoutError("database did not respond")

    repository = UnavailableRepository()
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        liveness = client.get("/livez")
        readiness = client.get("/readyz")

    assert liveness.status_code == 200
    assert liveness.json() == {"status": "ok"}
    assert readiness.status_code == 503
    assert readiness.json() == {"detail": "database unavailable"}
    assert repository.pings == 1


def test_blocking_database_write_does_not_block_process_liveness() -> None:
    """Answer liveness while a database write is still blocked."""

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
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))
    headers = {"Authorization": "Bearer integration-secret"}

    with TestClient(app) as client, ThreadPoolExecutor(max_workers=1) as executor:
        write = executor.submit(
            client.post,
            "/chirpstack-integration?event=up",
            headers=headers,
            json=uplink_payload(),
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
    """Require a token for the heartbeat, persist it, and report its server-side age."""

    repository = _FakeRepository()
    payload = {
        "watchdogId": "chirpstack-archive",
        "time": "2026-08-21T23:06:45.955165Z",
        "healthy": True,
        "failedChecks": [],
    }
    repository.heartbeats["chirpstack-archive"] = WatchdogHeartbeatStatus(
        payload=payload,
        received_at=datetime(2026, 8, 21, 23, 6, 46, tzinfo=timezone.utc),
        age_seconds=12.5,
    )
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))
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
    assert repository.event_sources == ["mac_studio_watchdog"]
    assert status_response.status_code == 200
    assert status_response.json() == {
        "watchdogId": "chirpstack-archive",
        "observedAt": "2026-08-21T23:06:45.955165Z",
        "receivedAt": "2026-08-21T23:06:46+00:00",
        "ageSeconds": 12.5,
        "healthy": True,
        "failedChecks": [],
        "failures": None,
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
        {
            "watchdogId": "chirpstack-archive",
            "time": "2026-08-21T23:06:45Z",
            "healthy": False,
            "failedChecks": ['Delivery "thingsboard"'],
        },
    ],
)
def test_watchdog_heartbeat_rejects_invalid_contract(payload: dict[str, Any]) -> None:
    """Return 422 and store nothing for a heartbeat that breaks the contract."""

    repository = _FakeRepository()
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        response = client.post(
            "/chirpstack-integration/watchdog-heartbeat",
            headers={"Authorization": "Bearer integration-secret"},
            json=payload,
        )

    assert response.status_code == 422
    assert repository.events == []


@pytest.mark.parametrize(
    "path",
    ["/chirpstack-integration?event=up", "/chirpstack-integration/watchdog-heartbeat"],
    ids=["uplink", "watchdog"],
)
@pytest.mark.parametrize(
    "body,headers,expected_status,detail",
    [
        (b"{", {"Authorization": "wrong"}, 401, "valid integration bearer token required"),
        (b"{}", {"Content-Length": "invalid"}, 400, "invalid content length"),
        (b"{}", {"Content-Length": "999999999"}, 413, "event body is too large"),
        (b" " * 1_048_577, {"Content-Length": "1"}, 413, "event body is too large"),
        (b"{", {}, 400, "event body must be JSON"),
        (b"[]", {}, 400, "event body must be an object"),
    ],
    ids=["auth-first", "invalid-length", "announced-limit", "actual-limit", "json", "object"],
)
def test_write_routes_share_authorization_and_body_limits(
    path: str,
    body: bytes,
    headers: dict[str, str],
    expected_status: int,
    detail: str,
) -> None:
    """Reject unusable writes before either route can call its repository owner."""

    repository = _FakeRepository()
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))
    with TestClient(app) as client:
        response = client.post(
            path,
            content=body,
            headers={"Authorization": "Bearer integration-secret", **headers},
        )
    assert response.status_code == expected_status
    assert response.json() == {"detail": detail}
    assert repository.uplinks == []
    assert repository.events == []
    assert repository.closed is True


def test_sensor_api_preserves_route_order_and_disabled_schema() -> None:
    """Keep the complete HTTP surface in order while hiding API documentation."""

    app = create_app(ingestion_settings(), cast(SensorRepository, _FakeRepository()))
    assert [(route.path, route.methods) for route in app.routes] == [
        ("/livez", {"GET"}),
        ("/readyz", {"GET"}),
        ("/chirpstack-integration", {"POST"}),
        ("/chirpstack-integration/watchdog-heartbeat", {"POST"}),
        ("/chirpstack-integration/watchdog-heartbeat", {"GET"}),
        ("/metrics", {"GET"}),
        ("/chirpstack-integration", {"GET"}),
    ]
    assert all(route.include_in_schema is False for route in app.routes)


def _failing_heartbeat(**overrides: Any) -> dict[str, Any]:
    """Build a heartbeat with two failed checks and their failure detail."""

    payload: dict[str, Any] = {
        "watchdogId": "chirpstack-archive",
        "time": "2026-12-14T06:39:35Z",
        "healthy": False,
        "failedChecks": ["delivery-thingsboard", "archive-backup"],
        "failures": [
            {
                "name": "delivery-thingsboard",
                "summary": "thingsboard over 15 min: failing_rows=145",
                "exitCode": None,
            },
            {
                "name": "archive-backup",
                "summary": "backup failed with exit code 3",
                "exitCode": 3,
            },
        ],
    }
    payload.update(overrides)
    return payload


def test_watchdog_heartbeat_keeps_and_returns_failure_detail() -> None:
    """Store the summary and exit code of each failed check, and return them on read."""

    repository = _FakeRepository()
    payload = _failing_heartbeat()
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))
    headers = {"Authorization": "Bearer integration-secret"}

    with TestClient(app) as client:
        accepted = client.post(
            "/chirpstack-integration/watchdog-heartbeat", headers=headers, json=payload
        )
        repository.heartbeats["chirpstack-archive"] = WatchdogHeartbeatStatus(
            payload=repository.events[0][1],
            received_at=datetime(2026, 12, 14, 6, 39, 36, tzinfo=timezone.utc),
            age_seconds=4.0,
        )
        status_response = client.get(
            "/chirpstack-integration/watchdog-heartbeat",
            headers=headers,
            params={"watchdog_id": "chirpstack-archive"},
        )

    assert accepted.status_code == 204
    assert status_response.json()["failures"] == payload["failures"]


@pytest.mark.parametrize(
    "failures",
    [
        "not a list",
        [{"name": "delivery-thingsboard", "summary": "x", "exitCode": None}],
        [
            {"name": "archive-backup", "summary": "x", "exitCode": 3},
            {"name": "delivery-thingsboard", "summary": "x", "exitCode": None},
        ],
        [
            {"name": "delivery-thingsboard", "summary": "x" * 301, "exitCode": None},
            {"name": "archive-backup", "summary": "x", "exitCode": 3},
        ],
        [
            {"name": "delivery-thingsboard", "summary": "x", "exitCode": True},
            {"name": "archive-backup", "summary": "x", "exitCode": "3"},
        ],
        [
            {"name": "delivery-thingsboard", "summary": "x", "exitCode": None, "extra": 1},
            {"name": "archive-backup", "summary": "x", "exitCode": 3},
        ],
    ],
    ids=["type", "count", "order", "summary", "exit-code", "keys"],
)
def test_watchdog_heartbeat_rejects_failure_detail_that_breaks_the_contract(
    failures: object,
) -> None:
    """Failure detail must name the failed checks in order, with bounded fields."""

    repository = _FakeRepository()
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))
    with TestClient(app) as client:
        response = client.post(
            "/chirpstack-integration/watchdog-heartbeat",
            headers={"Authorization": "Bearer integration-secret"},
            json=_failing_heartbeat(failures=failures),
        )

    assert response.status_code == 422
    assert repository.events == []


def test_metrics_export_heartbeat_age_and_failed_checks_without_text() -> None:
    """Export only names, ages, and exit codes, so no free text reaches Prometheus."""

    repository = _FakeRepository()
    repository.heartbeats["chirpstack-archive"] = WatchdogHeartbeatStatus(
        payload=_failing_heartbeat(time="2026-12-14T06:39:36Z"),
        received_at=datetime(2026, 12, 14, 6, 39, 36, tzinfo=timezone.utc),
        age_seconds=42.5,
    )
    repository.heartbeats["chirpstack-archive-backup"] = WatchdogHeartbeatStatus(
        payload=_failing_heartbeat(watchdogId="not valid!"),
        received_at=datetime(2026, 12, 14, 6, 39, 36, tzinfo=timezone.utc),
        age_seconds=42.5,
    )
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain; version=0.0.4")
    samples = [line for line in response.text.splitlines() if not line.startswith("#")]
    archive = 'watchdog_id="chirpstack-archive"'
    assert samples == [
        f"ihv_watchdog_heartbeat_age_seconds{{{archive}}} 42.5",
        f'ihv_watchdog_check_failing{{{archive},check="delivery-thingsboard"}} 1',
        f'ihv_watchdog_check_failing{{{archive},check="archive-backup"}} 1',
        f'ihv_watchdog_check_exit_code{{{archive},check="archive-backup"}} 3',
    ]
    assert "failing_rows" not in response.text


@pytest.mark.parametrize(
    ("observed_at", "expected"),
    [
        pytest.param("2026-12-14T06:30:36Z", "543.0", id="observed-9-minutes-before-receipt"),
        pytest.param("2026-12-14T06:40:36Z", "3.0", id="mac-clock-ahead"),
    ],
)
def test_metrics_age_counts_from_the_mac_observation(observed_at: str, expected: str) -> None:
    """Export the dead-man's observation age, so a delayed heartbeat does not look fresh."""

    repository = _FakeRepository()
    repository.heartbeats["chirpstack-archive"] = WatchdogHeartbeatStatus(
        payload=_failing_heartbeat(time=observed_at),
        received_at=datetime(2026, 12, 14, 6, 39, 36, tzinfo=timezone.utc),
        age_seconds=3,
    )
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        text = client.get("/metrics").text

    age = 'ihv_watchdog_heartbeat_age_seconds{watchdog_id="chirpstack-archive"}'
    assert f"{age} {expected}" in text.splitlines()


def test_metrics_name_failed_checks_from_heartbeats_without_failure_detail() -> None:
    """A heartbeat from before the failure detail still exports its failed checks."""

    repository = _FakeRepository()
    payload = _failing_heartbeat()
    del payload["failures"]
    repository.heartbeats["chirpstack-archive"] = WatchdogHeartbeatStatus(
        payload=payload,
        received_at=datetime(2026, 12, 14, 6, 39, 36, tzinfo=timezone.utc),
        age_seconds=3,
    )
    app = create_app(ingestion_settings(), cast(SensorRepository, repository))

    with TestClient(app) as client:
        text = client.get("/metrics").text

    assert 'check="archive-backup"} 1' in text
    assert "ihv_watchdog_check_exit_code{" not in text
