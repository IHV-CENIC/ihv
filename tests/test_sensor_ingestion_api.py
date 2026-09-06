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

from map.sensor_ingestion.api import create_app
from map.sensor_ingestion.repository import SensorRepository, WatchdogHeartbeatStatus
from tests.sensor_ingestion_support import ingestion_settings, uplink_payload


class _FakeRepository:
    """Record writes, pings, and the staged watchdog heartbeat for the HTTP app."""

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
    repository.heartbeat = WatchdogHeartbeatStatus(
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
