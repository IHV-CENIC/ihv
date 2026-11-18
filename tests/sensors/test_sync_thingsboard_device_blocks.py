"""Protect complete block-sync admission, previews, and authenticated execution order."""

from pathlib import Path
import json
import sys

import pytest

from sensors.thingsboard import sync_thingsboard_device_blocks as command
from sensors.thingsboard import thingsboard_device_block_sync_execution as sync_execution
from sensors.thingsboard.thingsboard_device_block_sync_execution import DeviceBlockUpdate
from sensors.thingsboard.thingsboard_transport import ThingsBoardSession
from sensors.thingsboard.thingsboard_device_queries import DeviceSnapshot
from tests.support.thingsboard_test_support import patch_function_globals, probe_session


@pytest.fixture
def run_sync(monkeypatch, tmp_path, capsys):
    """Exercise the real command and execution with isolated device and HTTP sources."""

    def run(mapping, *, devices=None, attributes=None, args=(), fail=None):
        path = tmp_path / "mapping.json"
        path.write_text(json.dumps(mapping))
        original = path.read_bytes()
        session = probe_session()
        calls = []
        infos = (
            devices if devices is not None else [{"id": {"id": "device-1"}, "name": "soil"}]
        )

        def snapshot(config, page_size):
            calls.append(("snapshot", str(config), page_size))
            if fail == "snapshot":
                raise OSError("snapshot failed")
            return DeviceSnapshot(session, infos)

        def fetch(_session, *, current_device_id, keys):
            assert _session is session
            assert keys == ("dev_eui",)
            calls.append(("attributes", current_device_id))
            if fail == "attributes":
                raise ValueError("attributes failed")
            return (attributes or {}).get(current_device_id, {})

        def request(_session, **kwargs):
            assert _session is session
            calls.append(("request", kwargs))
            if fail == "write":
                raise OSError("write failed")

        def entity(_session, **kwargs):
            assert _session is session
            calls.append(("entity", kwargs))
            return {"label": "", "additionalInfo": {"preserved": 1}}

        monkeypatch.setattr(sys, "argv", ["sync", "--mapping", str(path), *args])
        monkeypatch.setattr(command, "load_device_snapshot", snapshot)
        monkeypatch.setattr(command, "_fetch_device_attributes", fetch)
        monkeypatch.setattr(sync_execution, "_session_request", request)
        monkeypatch.setattr(sync_execution, "_session_object_request", entity)
        status = command.main()
        output = capsys.readouterr()
        assert path.read_bytes() == original
        return status, output.out, output.err, calls

    return run


def mapping(record=None):
    """Build one named GIS mapping row without sharing mutable values between tests."""
    return {"by_device_name": {"soil": record or {}}, "by_dev_eui": {}}


def test_complete_preview_renders_optional_fields_without_writes(run_sync):
    """Show every optional update field and leave the authenticated sender unused."""
    status, out, err, calls = run_sync(
        mapping(
            {
                "block": "Cc",
                "label": "Soil Sensor - Cc",
                "description": "Soil sensor",
                "slope": "downslope",
                "fix": "RTK",
                "latitude": 38.45,
                "longitude": -122.89,
                "altitude_asl_m": 50.5,
            }
        )
    )
    assert status == 0 and err == ""
    assert "Matched devices: 1\nUnmatched live devices: 0\n" in out
    assert (
        "SERVER_SCOPE keys to delete before write: block_kind, block_resolution, "
        "block_source, gis_device_name, label, lat, lon\n" in out
    )
    assert (
        "- soil: block='Cc', entity_label='Soil Sensor - Cc', "
        "entity_description='Soil sensor', slope='downslope', fix='RTK', "
        "latitude=38.45, longitude=-122.89, altitude_asl_m=50.5\n" in out
    )
    assert out.endswith(
        "Dry run only. Re-run with --apply to write SERVER_SCOPE attributes.\n"
    )
    assert not any(call[0] in {"request", "entity"} for call in calls)


def test_apply_preserves_fields_cleanup_and_metadata_order(run_sync):
    """Delete stale keys, write managed fields, then read and write entity metadata."""
    status, out, err, calls = run_sync(
        mapping(
            {
                "block": "Cc",
                "label": "Soil",
                "description": "field sensor",
                "latitude": 1,
                "longitude": 2,
                "altitude_asl_m": 0,
            }
        ),
        args=("--apply",),
    )
    assert status == 0 and not err
    writes = [call[1] for call in calls if call[0] in {"request", "entity"}]
    assert [call["method"] for call in writes] == ["DELETE", "POST", "GET", "POST"]
    assert writes[1]["payload"] == {
        "block": "Cc",
        "latitude": 1,
        "longitude": 2,
        "location_source": "postgresql://gis.map_catalog_sensors",
        "altitude_asl_m": 0,
        "altitude_vertical_datum": "NAVD88",
    }
    assert writes[3]["payload"] == {
        "label": "Soil",
        "additionalInfo": {"preserved": 1, "description": "field sensor"},
    }
    assert out.endswith("Applied SERVER_SCOPE block attributes successfully.\n")


def test_empty_managed_payload_still_deletes_omitted_keys(run_sync):
    """Clear all managed keys without sending an empty attribute POST."""
    status, _, _, calls = run_sync(mapping(), args=("--apply",))
    assert status == 0
    requests = [call[1] for call in calls if call[0] == "request"]
    assert (
        "?keys=block_kind,block_resolution,block_source,gis_device_name,label,lat,lon,block,slope,fix,latitude,longitude,location_source,altitude_asl_m,altitude_vertical_datum"
        in requests[0]["path"]
    )
    assert not any("/attributes/" in call["path"] for call in requests)


def test_identity_exclusions_eui_match_and_target_selection(run_sync):
    """Read identities in tenant order, exclude ignored devices, and match an EUI alias."""
    status, out, err, calls = run_sync(
        {"by_device_name": {}, "by_dev_eui": {"eui-two": {"block": "I"}}},
        devices=[
            {"id": {"id": "one"}, "name": "other"},
            {"id": {"id": "two"}, "name": "alias"},
            {"id": {"id": "ignored"}, "name": "RS485-LS-US915"},
            {"name": "missing-id"},
        ],
        attributes={"two": {"dev_eui": "EUI-TWO"}},
        args=("--device-name", "alias"),
    )
    assert status == 0 and not err
    assert "- alias: block='I'" in out
    assert [call[1] for call in calls if call[0] == "attributes"] == ["one", "two", "ignored"]
    assert "- other" not in out


def test_unmatched_devices_are_sorted_in_preview(run_sync):
    """Report unmatched names in the same sorted order used for mapped devices."""
    status, out, _, _ = run_sync(
        {"by_device_name": {}, "by_dev_eui": {}},
        devices=[{"id": {"id": name}, "name": name} for name in ["z", "a"]],
    )
    assert status == 0
    assert "Matched devices: 0\nUnmatched live devices: 2" in out
    assert "Unmatched live devices:\n- a\n- z\n" in out


@pytest.mark.parametrize("failure", ["snapshot", "attributes", "write", "target", "mapping"])
def test_admission_and_write_failures_remain_distinct(run_sync, failure):
    """Preserve the failure status, phase message, and no-write admission guard."""
    args = ("--apply", "--device-name", "missing") if failure == "target" else ("--apply",)
    status, _, err, calls = run_sync(
        {} if failure == "mapping" else mapping(), args=args, fail=failure
    )
    assert status == 1
    assert (
        "ThingsBoard block sync write failed:" in err
        if failure == "write"
        else "ThingsBoard block sync failed:" in err
    )
    if failure != "write":
        assert not any(call[0] in {"request", "entity"} for call in calls)


def test_complete_sync_retires_partial_stage_modules():
    """Retain the typed execution seam while removing the three partial plan interfaces."""
    owner = Path(command.__file__)
    for stage in ["inventory", "plan", "preview"]:
        assert not owner.with_name("thingsboard_device_block_sync_" + stage + ".py").exists()
    assert sync_execution.__all__ == ["DeviceBlockUpdate", "apply_device_block_updates"]


def test_device_block_sync_uses_the_authenticated_session_transport(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep block-sync reads and writes on the typed session request boundary."""
    calls: list[tuple[ThingsBoardSession, dict[str, object]]] = []

    def fake_session_request(
        session: ThingsBoardSession,
        **kwargs: object,
    ) -> dict[str, object] | None:
        """Record the request and provide the device entity needed for its label update."""
        calls.append((session, dict(kwargs)))
        if kwargs["path"] == "/api/device/device-1" and kwargs["method"] == "GET":
            return {
                "id": {"entityType": "DEVICE", "id": "device-1"},
                "name": "SE01-LS-1",
                "type": "default",
                "label": "",
                "version": 3,
            }
        return None

    session = probe_session()
    patch_function_globals(
        monkeypatch,
        sync_execution.apply_device_block_updates,
        {
            "_session_object_request": fake_session_request,
            "_session_request": fake_session_request,
        },
    )

    sync_execution.apply_device_block_updates(
        session,
        [
            DeviceBlockUpdate(
                device_id="device-1",
                device_name="SE01-LS-1",
                entity_label="Soil Sensor - Cc",
                entity_description="Soil sensor",
                attributes={"block": "Cc"},
                attribute_delete_keys=("block", "latitude"),
            )
        ],
    )

    assert calls == [
        (
            session,
            {
                "path": (
                    "/api/plugins/telemetry/DEVICE/device-1/SERVER_SCOPE?keys=block,latitude"
                ),
                "method": "DELETE",
            },
        ),
        (
            session,
            {
                "path": "/api/plugins/telemetry/DEVICE/device-1/attributes/SERVER_SCOPE",
                "method": "POST",
                "payload": {"block": "Cc"},
            },
        ),
        (
            session,
            {
                "path": "/api/device/device-1",
                "method": "GET",
                "error_message": ("ThingsBoard device payload for device-1 was not an object"),
            },
        ),
        (
            session,
            {
                "path": "/api/device",
                "method": "POST",
                "payload": {
                    "id": {"entityType": "DEVICE", "id": "device-1"},
                    "name": "SE01-LS-1",
                    "type": "default",
                    "label": "Soil Sensor - Cc",
                    "additionalInfo": {"description": "Soil sensor"},
                    "version": 3,
                },
            },
        ),
    ]
    assert not hasattr(command, "session_request")
    assert not hasattr(command, "write_attributes")
    assert not hasattr(command, "delete_attributes")
    assert not hasattr(command, "write_device_entity_label")
