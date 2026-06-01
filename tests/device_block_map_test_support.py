"""Shared bootstrap helpers for split device-block-map regression modules."""

from __future__ import annotations

from pathlib import Path
import runpy

from scripts.device_block_map_payload import select_preferred_device_record


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(str(REPO_ROOT / "scripts" / "generate_device_block_map.py"))
COMPARE_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "compare_sensor_locations.py")
)
ENRICH_GLOBALS = runpy.run_path(str(REPO_ROOT / "scripts" / "enrich_sensor_sheet.py"))
SYNC_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "sync_thingsboard_device_blocks.py")
)

compare_parse_latlon = COMPARE_GLOBALS["parse_latlon"]
enrich_load_thingsboard_devices = ENRICH_GLOBALS["load_thingsboard_devices"]
enrich_parse_coordinate_pairs = ENRICH_GLOBALS["parse_coordinate_pairs"]
normalize_text = SCRIPT_GLOBALS["normalize_text"]
normalize_block = SCRIPT_GLOBALS["normalize_block"]
normalize_eui_hint = SCRIPT_GLOBALS["normalize_eui_hint"]
enrich_normalize_eui_hint = ENRICH_GLOBALS["normalize_eui_hint"]
enrich_normalize_text = ENRICH_GLOBALS["normalize_text"]
enrich_fetch_device_attributes = ENRICH_GLOBALS["fetch_device_attributes"]
enrich_attribute_keys = ENRICH_GLOBALS["THINGSBOARD_ATTRIBUTE_KEYS"]
fetch_device_attributes = SCRIPT_GLOBALS["fetch_device_attributes"]
load_live_devices = SCRIPT_GLOBALS["load_live_devices"]
parse_canonical_coordinates = SCRIPT_GLOBALS["parse_canonical_coordinates"]
collect_mapping = SCRIPT_GLOBALS["collect_mapping"]
resolve_entry = SCRIPT_GLOBALS["resolve_entry"]
sync_load_live_devices = SYNC_GLOBALS["load_live_devices"]
