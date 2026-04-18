"""Shared module-loading support for sorter regression tests."""

from __future__ import annotations

from pathlib import Path

from tests.test_ihv_module_loaders import load_module_from_path, repo_path


REPO_ROOT = repo_path()
MODULE_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "sort_unsorted_media_by_block.py"
if not MODULE_PATH.exists():
    MODULE_PATH = REPO_ROOT / "tmp" / "sort_unsorted_media_by_block.py"

KML_DIR = REPO_ROOT / "GIS" / "BLOCKS"
if not KML_DIR.exists():
    KML_DIR = REPO_ROOT / "GIS" / "_archive" / "BLOCKS"

ORCHESTRATION_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "orchestration.py"
SET_DATE_CACHE_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "set_date_cache.py"
SET_DATE_RESOLUTION_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "set_date_resolution.py"
MODELS_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "models.py"
REPORTING_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "reporting.py"
SCAN_DISCOVERY_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "scan_discovery.py"
SCAN_INVENTORY_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "scan_inventory.py"
SET_REPORTS_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "set_reports.py"

SORTER = load_module_from_path("sort_unsorted_media_by_block", MODULE_PATH)
ORCHESTRATION = load_module_from_path("ihv_sorter_orchestration", ORCHESTRATION_PATH)
GPS_ASSIGNMENT = ORCHESTRATION.GPS_ASSIGNMENT
GPS_LOCALIZATION = ORCHESTRATION.GPS_LOCALIZATION
GPS_PARSING = ORCHESTRATION.GPS_PARSING
RUNTIME = SORTER.RUNTIME
SET_DATE_CACHE = load_module_from_path(
    "ihv_sorter_set_date_cache",
    SET_DATE_CACHE_PATH,
)
SET_DATE_RESOLUTION = load_module_from_path(
    "ihv_sorter_set_date_resolution",
    SET_DATE_RESOLUTION_PATH,
)
MODELS = load_module_from_path("ihv_sorter_models", MODELS_PATH)
REPORTING = load_module_from_path("ihv_sorter_reporting", REPORTING_PATH)
SCAN_DISCOVERY = load_module_from_path(
    "ihv_sorter.scan_discovery",
    SCAN_DISCOVERY_PATH,
)
SCAN_INVENTORY = load_module_from_path(
    "ihv_sorter_scan_inventory",
    SCAN_INVENTORY_PATH,
)
SET_REPORTS = load_module_from_path("ihv_sorter_set_reports", SET_REPORTS_PATH)

__all__ = [
    "GPS_ASSIGNMENT",
    "GPS_LOCALIZATION",
    "GPS_PARSING",
    "KML_DIR",
    "MODELS",
    "MODULE_PATH",
    "ORCHESTRATION",
    "Path",
    "REPORTING",
    "REPO_ROOT",
    "RUNTIME",
    "SCAN_DISCOVERY",
    "SCAN_INVENTORY",
    "SET_DATE_CACHE",
    "SET_DATE_RESOLUTION",
    "SET_REPORTS",
    "SORTER",
]
