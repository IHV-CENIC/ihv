"""Regression tests for shared device-block-map wrapper helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from dashboard.thingsboard.sync_thingsboard_device_blocks import (
    load_live_devices as sync_load_live_devices,
)
from dashboard.thingsboard import thingsboard_telemetry_keys
from dashboard.thingsboard.thingsboard_api import ThingsBoardSession
from dashboard.thingsboard.thingsboard_device_inventory import (
    DeviceInventorySession,
    load_device_attribute_records,
)
from GIS.scripts.coordinate_parsing import (
    parse_canonical_lon_lat_pairs,
    parse_first_canonical_coordinate_pair,
)
from GIS.scripts.enrich_sensor_sheet import (
    THINGSBOARD_ATTRIBUTE_KEYS as enrich_attribute_keys,
    load_thingsboard_devices as enrich_load_thingsboard_devices,
)
from GIS.scripts.generate_device_block_map import (
    DEVICE_BLOCK_ATTRIBUTE_KEYS as device_map_attribute_keys,
    load_live_devices,
)
from GIS.scripts.text_normalization import normalize_block, normalize_eui_hint, normalize_text
from tests.thingsboard_test_support import patch_function_globals


def test_normalize_helpers_trim_values() -> None:
    """Normalize block and EUI hint values while collapsing placeholders."""
    assert normalize_block("  B   North ") == "B North"
    assert normalize_block("-") is None
    assert normalize_eui_hint(" dd933 ") == "dd933"
    assert normalize_eui_hint("not seen") is None


def test_telemetry_key_cli_does_not_retain_shared_inventory_runtime() -> None:
    """Keep GIS and sync consumers off the telemetry-key command module."""
    retired_names = {
        "DeviceAttributeRecord",
        "DeviceInfoSession",
        "collect_inventory",
        "device_id",
        "device_name",
        "fetch_device_attributes",
        "fetch_device_infos",
        "fetch_timeseries_keys",
        "load_device_attribute_records",
        "load_device_info_session",
    }

    assert not retired_names.intersection(thingsboard_telemetry_keys.__dict__)


def test_shared_text_helpers_keep_device_map_and_enrichment_aligned() -> None:
    """Keep the shared text-normalization contract stable for GIS helper scripts."""
    text_cases: dict[str | None, str] = {
        None: "",
        "  B   North ": "B North",
        "\nSE0X-LS-2\tSOIL 3\n": "SE0X-LS-2 SOIL 3",
    }

    for raw_value, expected in text_cases.items():
        assert normalize_text(raw_value) == expected

    eui_cases: dict[str | None, str | None] = {
        None: None,
        " dd933 ": "dd933",
        "NOT SEEN": None,
    }

    for raw_hint, expected_hint in eui_cases.items():
        assert normalize_eui_hint(raw_hint) == expected_hint


def test_shared_attribute_record_loader_accepts_key_contracts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep caller-selected attribute keys on the shared telemetry loader."""
    calls: list[tuple[ThingsBoardSession, str, tuple[str, ...]]] = []

    def fake_fetch_device_attributes(
        session: ThingsBoardSession,
        *,
        current_device_id: str,
        keys: tuple[str, ...],
    ) -> dict[str, object]:
        """Stub device attribute fetch that records calls and returns sample attributes."""
        calls.append((session, current_device_id, keys))
        return {
            "device_name": "SE01-LS-2",
            "dev_eui": "A8404166AB5C5EFB",
            "application_name": "soil-sensors",
            "latitude": 38.4601,
        }

    def fake_load_device_inventory_session(
        config_path: Path,
        page_size: int,
    ) -> DeviceInventorySession:
        """Stub inventory loader with one authenticated ThingsBoard device."""
        assert config_path == Path("dashboard/thingsboard-credentials.secret.yaml")
        assert page_size == 50
        return DeviceInventorySession(
            session=ThingsBoardSession(
                base_url="https://example.test",
                ssl_context=None,
                headers={"X-Authorization": "Bearer test"},
                auth_mode="access-token",
                has_refresh_token=False,
            ),
            device_infos=[{"id": {"id": "device-1"}, "name": "SE01-LS-2"}],
        )

    patch_function_globals(
        monkeypatch,
        load_device_attribute_records,
        {
            "fetch_device_attributes": fake_fetch_device_attributes,
            "load_device_inventory_session": fake_load_device_inventory_session,
        },
    )

    device_map_records = load_device_attribute_records(
        Path("dashboard/thingsboard-credentials.secret.yaml"),
        50,
        attribute_keys=device_map_attribute_keys,
    )
    enrich_records = load_device_attribute_records(
        Path("dashboard/thingsboard-credentials.secret.yaml"),
        50,
        attribute_keys=enrich_attribute_keys,
    )

    assert calls[0][0].base_url == "https://example.test"
    assert calls[0][1:] == ("device-1", device_map_attribute_keys)
    assert device_map_records[0]["attributes"]["application_name"] == "soil-sensors"

    assert calls[1][1:] == ("device-1", enrich_attribute_keys)
    assert enrich_records[0]["attributes"]["latitude"] == 38.4601


def test_device_loader_callers_use_canonical_shared_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep current ThingsBoard device loaders on the canonical live-device helpers."""
    attribute_calls: list[tuple[Path, int, tuple[str, ...]]] = []
    session_calls: list[tuple[Path, int]] = []

    def fake_load_device_inventory_session(
        config_path: Path,
        page_size: int,
    ) -> DeviceInventorySession:
        """Stub inventory loader that records calls and returns sample devices."""
        session_calls.append((config_path, page_size))
        return DeviceInventorySession(
            session=ThingsBoardSession(
                base_url="https://example.test",
                ssl_context=None,
                headers={"X-Authorization": "Bearer test"},
                auth_mode="access-token",
                has_refresh_token=False,
            ),
            device_infos=[
                {"id": {"id": "device-1"}, "name": "SE01-LS-1"},
                {"id": {"id": "device-2"}, "name": "EM300-DI"},
            ],
        )

    def fake_load_device_attribute_records(
        config_path: Path,
        page_size: int,
        *,
        attribute_keys: tuple[str, ...],
    ) -> list[dict[str, object]]:
        """Stub device attribute records loader that records calls and returns
        sample records."""
        attribute_calls.append((config_path, page_size, attribute_keys))
        return [
            {
                "device_id": "device-1",
                "device_name": "SE01-LS-1",
                "attributes": {
                    "device_name": "SE01-LS-1",
                    "dev_eui": "A8404166AB5C5EFB",
                    "application_name": "soil-sensors",
                    "latitude": 38.4601,
                    "longitude": -122.8905,
                },
            },
            {
                "device_id": "device-2",
                "device_name": "EM300-DI",
                "attributes": {
                    "device_name": "EM300-DI",
                    "dev_eui": "24E1240000000001",
                    "application_name": "pulse-counters",
                    "latitude": 38.4602,
                    "longitude": -122.8906,
                },
            },
        ]

    patch_function_globals(
        monkeypatch,
        load_live_devices,
        {"load_device_attribute_records": fake_load_device_attribute_records},
    )
    patch_function_globals(
        monkeypatch,
        enrich_load_thingsboard_devices,
        {"load_device_attribute_records": fake_load_device_attribute_records},
    )
    patch_function_globals(
        monkeypatch,
        sync_load_live_devices,
        {"load_device_inventory_session": fake_load_device_inventory_session},
    )

    config_path = Path("dashboard/thingsboard-credentials.secret.yaml")
    device_map_devices = load_live_devices(config_path, 50)
    enrich_by_name, enrich_by_dev_eui = enrich_load_thingsboard_devices(
        config_path,
        50,
    )
    sync_base_url, sync_ssl_context, sync_headers, sync_devices = sync_load_live_devices(
        config_path, 50
    )

    assert attribute_calls == [
        (config_path, 50, device_map_attribute_keys),
        (config_path, 50, enrich_attribute_keys),
    ]
    assert session_calls == [(config_path, 50)]
    assert device_map_devices == [
        {
            "device_name": "EM300-DI",
            "dev_eui": "24e1240000000001",
            "application_name": "pulse-counters",
        },
        {
            "device_name": "SE01-LS-1",
            "dev_eui": "a8404166ab5c5efb",
            "application_name": "soil-sensors",
        },
    ]
    assert enrich_by_name["SE01-LS-1"]["thingsboard_coords"] == ("lat=38.4601, lon=-122.8905")
    assert enrich_by_dev_eui["24e1240000000001"]["device_name"] == "EM300-DI"
    assert sync_base_url == "https://example.test"
    assert sync_ssl_context is None
    assert sync_headers == {"X-Authorization": "Bearer test"}
    assert sync_devices == [
        {"id": "device-1", "name": "SE01-LS-1"},
        {"id": "device-2", "name": "EM300-DI"},
    ]


def test_parse_first_canonical_coordinate_pair_reads_first_pair() -> None:
    """Extract the first latitude/longitude pair from a mixed sensor string."""
    assert parse_first_canonical_coordinate_pair(
        "Sensor A: lat=38.46017148, lon=-122.890502608 | Sensor B: lat=38.1, lon=-122.2"
    ) == (38.46017148, -122.890502608)


def test_shared_coordinate_parsers_keep_gis_helpers_aligned() -> None:
    """Keep canonical coordinate parsing aligned across device-map and GIS helpers."""
    raw_value = (
        "Sensor A: lat=38.46017148, lon=-122.890502608 | Sensor B: lat=38.1, lon=-122.2"
    )

    assert parse_first_canonical_coordinate_pair(raw_value) == (
        38.46017148,
        -122.890502608,
    )
    assert parse_canonical_lon_lat_pairs(raw_value) == [
        (-122.890502608, 38.46017148),
        (-122.2, 38.1),
    ]
