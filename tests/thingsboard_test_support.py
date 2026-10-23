"""Shared helpers for ThingsBoard regression setup and export inspection.

The ThingsBoard regression tests often need to replace collaborators imported directly into
function globals. This module keeps that setup consistent and lets pytest's ``monkeypatch``
fixture own cleanup instead of each test restoring globals manually. Dashboard suites also
share strict traversal of the exported configuration and widget mappings.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

import pytest

from sensors.thingsboard.thingsboard_transport import ThingsBoardSession


@dataclass
class RecordingDashboardPayloadPreparer:
    """Return one prepared dashboard payload while recording preparation inputs.

    Attributes:
        prepared: Payload returned to the reconciliation workflow.
        calls: Shared orchestration log that receives the preparation call.
    """

    prepared: dict[str, object]
    calls: list[tuple[object, ...]]

    def __call__(
        self,
        payload: dict[str, object],
        *,
        existing_dashboard: dict[str, object] | None,
        preserve_live_weather_station_layout: bool,
    ) -> dict[str, object]:
        """Record exact preparation inputs and return the configured payload.

        Args:
            payload: Checked-in dashboard payload being reconciled.
            existing_dashboard: Current live dashboard payload, when updating.
            preserve_live_weather_station_layout: Whether live layout values must survive.

        Returns:
            The configured prepared dashboard payload.
        """

        self.calls.append(
            (
                "prepare",
                payload,
                existing_dashboard,
                preserve_live_weather_station_layout,
            )
        )
        return self.prepared


@dataclass
class RecordingThingsBoardSessionRequest:
    """Return queued responses while retaining typed-session request calls.

    Attributes:
        responses: Response values consumed in call order.
        calls: Session and keyword-argument pairs retained in call order.
    """

    responses: list[object]
    calls: list[tuple[object, dict[str, object]]] = field(default_factory=list, init=False)

    def __call__(self, session: object, **kwargs: object) -> object:
        """Record one request and return its next configured response.

        Args:
            session: Typed ThingsBoard session supplied by the caller.
            **kwargs: Request fields supplied by the caller.

        Returns:
            Next queued response value.

        Raises:
            IndexError: If the code under test issues more requests than configured.
        """

        self.calls.append((session, dict(kwargs)))
        return self.responses.pop(0)


def dashboard_widget_by_id(
    payload: dict[str, object],
    widget_id: str,
) -> dict[str, object]:
    """Return one exported dashboard widget selected by stable ID.

    Args:
        payload: ThingsBoard dashboard export to inspect.
        widget_id: Exact key in the exported widget mapping.

    Returns:
        The object-shaped widget payload.

    Raises:
        AssertionError: If the dashboard or selected widget has an invalid shape.
        KeyError: If the widget ID is absent.
    """

    widget = _dashboard_widgets(payload)[widget_id]
    assert isinstance(widget, dict)
    return widget


def dashboard_widget_by_title(
    payload: dict[str, object],
    title: str,
) -> dict[str, object]:
    """Return one exported dashboard widget selected by stable title.

    Args:
        payload: ThingsBoard dashboard export to inspect.
        title: Exact configured widget title.

    Returns:
        The matching object-shaped widget payload.

    Raises:
        AssertionError: If the dashboard has an invalid shape or no matching widget.
    """

    for widget in _dashboard_widgets(payload).values():
        if not isinstance(widget, dict):
            continue
        config = widget.get("config")
        if isinstance(config, dict) and config.get("title") == title:
            return widget
    raise AssertionError(f"Dashboard widget {title!r} was not found")


def patch_function_globals(
    monkeypatch: pytest.MonkeyPatch,
    target: Callable[..., object],
    replacements: Mapping[str, object],
) -> dict[str, Any]:
    """Patch selected globals on a function under pytest monkeypatch cleanup.

    Args:
        monkeypatch: Active pytest monkeypatch fixture that records cleanup actions.
        target: Function whose ``__globals__`` mapping owns the imported collaborators.
        replacements: Global names and replacement objects to install for the test.

    Returns:
        The target function's globals mapping, so tests can make direct assertions about
        untouched collaborators when needed.

    Examples:
        >>> patch_function_globals(monkeypatch, collect_inventory, {"fetch_dashboards": fake})
        {...}
    """

    globals_dict = target.__globals__
    for name, replacement in replacements.items():
        monkeypatch.setitem(globals_dict, name, replacement)
    return globals_dict


def probe_session(
    *,
    base_url: str = "https://thingsboard.example.invalid",
    token: str | None = "Bearer test",
    auth_mode: str = "token",
    has_refresh_token: bool = False,
) -> ThingsBoardSession:
    """Build an authenticated ThingsBoard session for transport and client tests.

    The defaults describe the unreachable tenant every probe suite uses, so a test
    that does not care about connection details can call this with no arguments and
    still compare the session by value against recorded request calls.

    Args:
        base_url: Normalized tenant base URL the session addresses.
        token: Value of the ``X-Authorization`` header. Pass None for a session with
            no headers, which suits a test that replaces the transport itself.
        auth_mode: Authentication path the headers came from.
        has_refresh_token: Whether the session's JWT carries a refresh token.

    Returns:
        A frozen session carrying the requested connection details.

    Examples:
        >>> probe_session(auth_mode="access-token")
        ThingsBoardSession(base_url='https://thingsboard.example.invalid', ...)
    """

    return ThingsBoardSession(
        base_url=base_url,
        headers={} if token is None else {"X-Authorization": token},
        ssl_context=None,
        auth_mode=auth_mode,
        has_refresh_token=has_refresh_token,
    )


def _dashboard_widgets(payload: dict[str, object]) -> dict[str, object]:
    """Return the object-shaped widget mapping from a dashboard export."""

    configuration = payload["configuration"]
    assert isinstance(configuration, dict)
    widgets = configuration["widgets"]
    assert isinstance(widgets, dict)
    return widgets


__all__ = [
    "RecordingDashboardPayloadPreparer",
    "RecordingThingsBoardSessionRequest",
    "dashboard_widget_by_id",
    "dashboard_widget_by_title",
    "patch_function_globals",
    "probe_session",
]


def collect_variable_inventory(
    monkeypatch: pytest.MonkeyPatch, definitions: list[dict[str, Any]]
) -> dict[str, Any]:
    """Collect complete variable inventories through isolated authenticated dashboard reads.

    Args:
        monkeypatch: Fixture that restores the replaced source adapters after the test.
        definitions: Full dashboard definitions returned in the supplied order.

    Returns:
        Complete public inventory with private redaction and aggregation applied.
    """
    from pathlib import Path
    from types import SimpleNamespace

    from sensors.thingsboard import thingsboard_variables

    session = SimpleNamespace(
        base_url="https://thingsboard.example.invalid",
        auth_mode="token",
        has_refresh_token=False,
    )
    monkeypatch.setattr(
        thingsboard_variables, "_load_authenticated_session", lambda _: session
    )
    monkeypatch.setattr(
        thingsboard_variables,
        "_fetch_all_dashboards",
        lambda current, *, page_size: [
            {"id": str(index)} for index in range(len(definitions))
        ],
    )
    monkeypatch.setattr(
        thingsboard_variables,
        "_fetch_dashboard",
        lambda current, *, dashboard_id: definitions[int(dashboard_id)],
    )
    return thingsboard_variables.collect_inventory(Path("fixture.yaml"), 25)
