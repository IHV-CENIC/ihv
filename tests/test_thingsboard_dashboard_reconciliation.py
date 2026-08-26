"""Tests for shared checked-in ThingsBoard dashboard reconciliation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dashboard.thingsboard import thingsboard_dashboard_reconciliation as owner
from dashboard.thingsboard.thingsboard_transport import ThingsBoardSession


def _session() -> ThingsBoardSession:
    """Return a non-networked authenticated-session fixture."""
    return ThingsBoardSession(
        base_url="https://thingsboard.example.invalid",
        headers={"X-Authorization": "Bearer test"},
        ssl_context=None,
        auth_mode="token",
        has_refresh_token=False,
    )


def test_load_dashboard_export_retains_source_payload_and_normalized_title(
    tmp_path: Path,
) -> None:
    """Keep checked-in source evidence paired with validated dashboard content."""
    dashboard_path = tmp_path / "weather.json"
    payload = {"title": "  Weather Station  ", "configuration": {"widgets": {}}}
    dashboard_path.write_text(json.dumps(payload), encoding="utf-8")

    export = owner.load_dashboard_export(dashboard_path)

    assert export == owner.DashboardExport(
        source_path=dashboard_path,
        title="Weather Station",
        payload=payload,
    )


def test_save_dashboard_export_creates_without_fetching_live_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prepare a create against no live dashboard and return its saved identity."""
    session = _session()
    export = owner.DashboardExport(Path("new.json"), "New dashboard", {"title": "New"})
    prepared = {"title": "New", "name": "New"}
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        owner,
        "_fetch_dashboard",
        lambda *_args, **_kwargs: pytest.fail("create must not fetch a live dashboard"),
    )

    def prepare_dashboard_payload(
        payload: dict[str, object],
        *,
        existing_dashboard: dict[str, object] | None,
        preserve_live_weather_station_layout: bool,
    ) -> dict[str, object]:
        calls.append(
            (
                "prepare",
                payload,
                existing_dashboard,
                preserve_live_weather_station_layout,
            )
        )
        return prepared

    monkeypatch.setattr(owner, "_prepare_dashboard_payload", prepare_dashboard_payload)
    monkeypatch.setattr(
        owner,
        "_save_dashboard",
        lambda current_session, *, payload: (
            calls.append(("save", current_session, payload)) or {"id": {"id": "dash-new"}}
        ),
    )

    saved_id = owner.save_dashboard_export(
        session,
        export,
        existing_dashboard_id=None,
        preserve_live_weather_station_layout=True,
    )

    assert saved_id == "dash-new"
    assert calls == [
        ("prepare", export.payload, None, True),
        ("save", session, prepared),
    ]


def test_save_dashboard_export_fetches_live_content_before_an_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compose fetch, layout-aware preparation, save, and ID extraction in order."""
    session = _session()
    export = owner.DashboardExport(Path("updated.json"), "Updated", {"title": "Updated"})
    existing = {"id": {"id": "dash-1"}, "title": "Old"}
    prepared = {**existing, "title": "Updated"}
    calls: list[tuple[object, ...]] = []

    def fetch_dashboard(
        current_session: ThingsBoardSession,
        *,
        dashboard_id: str,
    ) -> dict[str, object]:
        calls.append(("fetch", current_session, dashboard_id))
        return existing

    def prepare_dashboard_payload(
        payload: dict[str, object],
        *,
        existing_dashboard: dict[str, object] | None,
        preserve_live_weather_station_layout: bool,
    ) -> dict[str, object]:
        calls.append(
            (
                "prepare",
                payload,
                existing_dashboard,
                preserve_live_weather_station_layout,
            )
        )
        return prepared

    monkeypatch.setattr(owner, "_fetch_dashboard", fetch_dashboard)
    monkeypatch.setattr(owner, "_prepare_dashboard_payload", prepare_dashboard_payload)
    monkeypatch.setattr(
        owner,
        "_save_dashboard",
        lambda current_session, *, payload: (
            calls.append(("save", current_session, payload)) or {"id": {"id": "dash-1"}}
        ),
    )

    saved_id = owner.save_dashboard_export(
        session,
        export,
        existing_dashboard_id="dash-1",
        preserve_live_weather_station_layout=False,
    )

    assert saved_id == "dash-1"
    assert calls == [
        ("fetch", session, "dash-1"),
        ("prepare", export.payload, existing, False),
        ("save", session, prepared),
    ]
