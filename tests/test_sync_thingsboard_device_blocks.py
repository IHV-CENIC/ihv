from __future__ import annotations

import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "tmp" / "sync_thingsboard_device_blocks.py"))

build_attribute_payload = SCRIPT_GLOBALS["build_attribute_payload"]
collect_updates = SCRIPT_GLOBALS["collect_updates"]


def test_build_attribute_payload_uses_expected_keys() -> None:
    payload = build_attribute_payload(
        {
            "block": "B North",
            "block_kind": "vineyard",
            "gis_device_name": "SE01-LS-dd92b",
            "resolution": "dev-eui-suffix",
            "label": "Soil Sensor - B North",
            "slope": "upslope",
        }
    )

    assert payload == {
        "block": "B North",
        "block_kind": "vineyard",
        "gis_device_name": "SE01-LS-dd92b",
        "block_resolution": "dev-eui-suffix",
        "block_source": "GIS/IHV Sensors.csv",
        "label": "Soil Sensor - B North",
        "slope": "upslope",
    }


def test_collect_updates_matches_mapped_devices_and_reports_unmatched() -> None:
    updates, unmatched = collect_updates(
        {
            "by_device_name": {
                "SE01-LS-1": {
                    "block": "Cc",
                    "block_kind": "vineyard",
                    "gis_device_name": "SE01-LS-1",
                    "resolution": "exact-device-name",
                    "label": "Soil Sensor - Cc",
                    "slope": "downslope",
                }
            }
        },
        [
            {"id": "device-1", "name": "SE01-LS-1"},
            {"id": "device-2", "name": "EM300-DI"},
        ],
    )

    assert unmatched == ["EM300-DI"]
    assert updates == [
        {
            "device_id": "device-1",
            "device_name": "SE01-LS-1",
            "attributes": {
                "block": "Cc",
                "block_kind": "vineyard",
                "gis_device_name": "SE01-LS-1",
                "block_resolution": "exact-device-name",
                "block_source": "GIS/IHV Sensors.csv",
                "label": "Soil Sensor - Cc",
                "slope": "downslope",
            },
        }
    ]
