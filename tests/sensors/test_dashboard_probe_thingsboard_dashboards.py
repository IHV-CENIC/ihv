"""ThingsBoard dashboard-read client paging and typed-transport regressions."""

from __future__ import annotations

import pytest

from sensors.dashboard.thingsboard import thingsboard_dashboards
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.support.thingsboard_test_support import (
    RecordingThingsBoardSessionRequest,
    patch_function_globals,
    probe_session,
)


def test_thingsboard_dashboard_client_uses_the_typed_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Fetch dashboard pages through the direct dashboard-read client."""

    request = RecordingThingsBoardSessionRequest([{"data": [], "hasNext": False}])

    patch_function_globals(
        monkeypatch,
        thingsboard_dashboards.fetch_dashboards,
        {"_session_object_request": request},
    )

    session = probe_session()
    payload = thingsboard_dashboards.fetch_dashboards(
        session,
        page_size=25,
        page=2,
    )

    assert payload == {"data": [], "hasNext": False}
    assert request.calls == [
        (
            session,
            {
                "path": "/api/tenant/dashboards?pageSize=25&page=2",
                "method": "GET",
                "error_message": ("ThingsBoard dashboard list did not return a page payload"),
            },
        )
    ]


def test_thingsboard_dashboard_client_collects_all_tenant_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep full dashboard traversal in the direct dashboard-read client."""
    calls: list[tuple[ThingsBoardSession, int, int]] = []

    def fake_fetch_dashboards(
        session: ThingsBoardSession,
        *,
        page_size: int,
        page: int,
    ) -> dict[str, object]:
        """Return two staged dashboard pages while recording their request coordinates."""
        calls.append((session, page_size, page))
        if page == 0:
            return {
                "data": [
                    {"title": "Sensors Map", "id": {"id": "dash-1"}},
                ],
                "hasNext": True,
            }
        return {
            "data": [
                {"title": "Water Sensors", "id": {"id": "dash-2"}},
            ],
            "hasNext": False,
        }

    session = probe_session()
    patch_function_globals(
        monkeypatch,
        thingsboard_dashboards.fetch_all_dashboards,
        {"fetch_dashboards": fake_fetch_dashboards},
    )

    dashboards = thingsboard_dashboards.fetch_all_dashboards(session, page_size=1)

    assert dashboards == [
        {"title": "Sensors Map", "id": {"id": "dash-1"}},
        {"title": "Water Sensors", "id": {"id": "dash-2"}},
    ]
    assert calls == [(session, 1, 0), (session, 1, 1)]
