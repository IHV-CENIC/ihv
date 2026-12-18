"""Behavior tests for the shared ThingsBoard reference-device lifecycle owner."""

from __future__ import annotations

from typing import Any

import pytest

from sensors.thingsboard import thingsboard_reference_device as reference_device
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession
from tests.support.thingsboard_test_support import probe_session


def test_reference_device_lifecycle_is_idempotent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Create, reuse, annotate, authenticate, and publish one exact named device."""

    profile = reference_device.ReferenceDeviceProfile(
        name="Reference device",
        label="Reference label",
        device_type="reference",
        description="Shared lifecycle test device.",
    )
    device: dict[str, Any] | None = None
    is_public = False
    calls: list[tuple[str, str, object | None]] = []

    def request(
        _session: ThingsBoardSession,
        *,
        path: str,
        method: str,
        payload: object | None = None,
    ) -> object:
        nonlocal device, is_public
        calls.append((path, method, payload))
        if path.startswith("/api/tenant/devices?"):
            return device
        if path == "/api/device":
            device = {"id": {"id": "device-id"}, "name": profile.name}
            return device
        if path.endswith("/credentials"):
            return {
                "credentialsType": "ACCESS_TOKEN",
                "credentialsId": "device-token",
            }
        if path == "/api/device/info/device-id":
            return {"customerIsPublic": is_public}
        if path == "/api/customer/public/device/device-id":
            is_public = True
            return None
        return None

    monkeypatch.setattr(reference_device, "session_request", request)
    session = probe_session(
        base_url="https://thingsboard.example.test", auth_mode="test", token=None
    )

    created_device, created = reference_device.ensure_device(session, profile=profile)
    existing_device, existing_created = reference_device.ensure_device(
        session,
        profile=profile,
    )
    current_device_id = reference_device.device_id(created_device)
    reference_device.update_server_attributes(
        session,
        current_device_id=current_device_id,
        attributes={"source": "test"},
    )
    token = reference_device.access_token(
        session,
        current_device_id=current_device_id,
    )
    public_assignment_created = reference_device.ensure_device_public(
        session,
        current_device_id=current_device_id,
    )
    repeated_public_assignment = reference_device.ensure_device_public(
        session,
        current_device_id=current_device_id,
    )

    assert reference_device.__all__ == [
        "ReferenceDeviceProfile",
        "access_token",
        "create_device",
        "device_id",
        "ensure_device",
        "ensure_device_public",
        "find_device",
        "require_device_id",
        "update_server_attributes",
    ]
    assert created is True
    assert existing_created is False
    assert existing_device is created_device
    assert current_device_id == "device-id"
    assert token == "device-token"
    assert public_assignment_created is True
    assert repeated_public_assignment is False
    assert calls == [
        ("/api/tenant/devices?deviceName=Reference%20device", "GET", None),
        (
            "/api/device",
            "POST",
            {
                "name": "Reference device",
                "type": "reference",
                "label": "Reference label",
                "additionalInfo": {
                    "gateway": False,
                    "overwriteActivityTime": False,
                    "description": "Shared lifecycle test device.",
                },
            },
        ),
        ("/api/tenant/devices?deviceName=Reference%20device", "GET", None),
        (
            "/api/plugins/telemetry/DEVICE/device-id/attributes/SERVER_SCOPE",
            "POST",
            {"source": "test"},
        ),
        ("/api/device/device-id/credentials", "GET", None),
        ("/api/device/info/device-id", "GET", None),
        ("/api/customer/public/device/device-id", "POST", None),
        ("/api/device/info/device-id", "GET", None),
    ]


@pytest.mark.parametrize(
    ("answer", "outcome"),
    [
        ({"id": {"id": "apogee-id"}, "name": "Apogee"}, "apogee-id"),
        (None, "ThingsBoard device 'Apogee' does not exist"),
        ({"name": "Apogee"}, "ThingsBoard reference device has no ID"),
    ],
)
def test_require_device_id_reads_one_exact_name(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any] | None, outcome: str
) -> None:
    """Resolve a required device in one exact-name request, and name a missing device."""

    paths: list[str] = []

    def request(_session: ThingsBoardSession, *, path: str, method: str) -> object:
        paths.append(path)
        return answer

    monkeypatch.setattr(reference_device, "session_request", request)
    session = probe_session(
        base_url="https://thingsboard.example.test", auth_mode="test", token=None
    )

    if answer is not None and "id" in answer:
        assert reference_device.require_device_id(session, device_name="Apogee") == outcome
    else:
        with pytest.raises(ValueError, match=outcome):
            reference_device.require_device_id(session, device_name="Apogee")
    assert paths == ["/api/tenant/devices?deviceName=Apogee"]
