"""Regression tests for shared device-block-map wrapper helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from sensors.thingsboard import sync_thingsboard_device_blocks, thingsboard_telemetry_keys
from sensors.thingsboard.thingsboard_device_queries import DeviceSnapshot
from GIS.scripts.coordinate_parsing import (
    parse_canonical_lon_lat_pairs,
    parse_first_canonical_coordinate_pair,
)
from GIS.scripts.enrich_sensor_sheet import (
    load_thingsboard_devices as enrich_load_thingsboard_devices,
)
from GIS.scripts.text_normalization import normalize_eui_hint, normalize_optional_text
from common.values.text_values import collapsed_text
from tests.support.thingsboard_test_support import patch_function_globals, probe_session


def test_normalize_helpers_trim_values() -> None:
    """Normalize optional GIS and EUI hint values while collapsing placeholders."""
    assert normalize_optional_text("  B   North ") == "B North"
    assert normalize_optional_text("-") is None
    assert normalize_eui_hint(" dd933 ") == "dd933"
    assert normalize_eui_hint("not seen") is None


def test_telemetry_key_cli_does_not_retain_shared_inventory_runtime() -> None:
    """Keep GIS and sync consumers off the telemetry-key command module."""
    retired_names = {
        "DeviceAttributeRecord",
        "DeviceSnapshot",
        "collect_inventory",
        "device_id",
        "device_name",
        "fetch_device_attributes",
        "fetch_device_infos",
        "fetch_timeseries_keys",
        "load_device_attribute_records",
        "load_device_snapshot",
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
        assert collapsed_text(raw_value) == expected

    eui_cases: dict[str | None, str | None] = {
        None: None,
        " dd933 ": "dd933",
        "NOT SEEN": None,
    }

    for raw_hint, expected_hint in eui_cases.items():
        assert normalize_eui_hint(raw_hint) == expected_hint


def test_enrichment_uses_canonical_shared_device_queries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Read enrichment attributes and telemetry through their direct source adapters."""
    patch_function_globals(
        monkeypatch,
        enrich_load_thingsboard_devices,
        {
            "load_device_snapshot": lambda _path, _size: DeviceSnapshot(
                session=probe_session(
                    base_url="https://example.test", auth_mode="access-token"
                ),
                device_infos=[
                    {"id": {"id": "device-1"}, "name": "SE01-LS-1"},
                    {"id": {"id": "device-2"}, "name": "EM500-PP-4842"},
                ],
            ),
            "fetch_device_attributes": lambda _session, *, current_device_id, keys: (
                {
                    "device_name": "SE01-LS-1",
                    "dev_eui": "A8404166AB5C5EFB",
                    "latitude": 38.4601,
                    "longitude": -122.8905,
                }
                if current_device_id == "device-1"
                else {
                    "device_name": "EM500-PP-4842",
                    "dev_eui": "24E1240000000001",
                    "latitude": 38.4602,
                    "longitude": -122.8906,
                }
            ),
            "fetch_latest_timeseries_values": (
                lambda _session, *, device_id, keys: {"data_FIRMWARE_VERSION": "1.3.2"}
            ),
        },
    )
    config_path = Path("sensors/thingsboard-credentials.secret.yaml")
    enrich_by_name, enrich_by_dev_eui = enrich_load_thingsboard_devices(
        config_path,
        50,
    )
    assert enrich_by_name["SE01-LS-1"]["thingsboard_coords"] == ("lat=38.4601, lon=-122.8905")
    assert enrich_by_name["SE01-LS-1"]["firmware_version"] == "1.3.2"
    assert enrich_by_dev_eui["24e1240000000001"]["device_name"] == "EM500-PP-4842"
    assert "load_live_devices" not in sync_thingsboard_device_blocks.__dict__
    assert "api_request" not in sync_thingsboard_device_blocks.__dict__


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
