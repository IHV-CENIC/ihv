"""Regression tests for the promoted ThingsBoard dashboard compare helper."""

from __future__ import annotations

import json
import runpy
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_GLOBALS = runpy.run_path(
    str(REPO_ROOT / "scripts" / "compare_thingsboard_dashboard_exports.py")
)

compare_dashboards = SCRIPT_GLOBALS["compare_dashboards"]


def write_dashboard(path: Path, payload: dict[str, object]) -> None:
    """Write one dashboard payload to disk as JSON."""
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def test_compare_dashboards_ignores_live_only_fields(tmp_path: Path) -> None:
    """Treat tracked and live dashboards as matching when only server fields differ."""
    tracked_path = tmp_path / "tracked.json"
    live_path = tmp_path / "live.json"

    write_dashboard(
        tracked_path,
        {
            "title": "Device Health",
            "name": "Device Health",
            "configuration": {"widgets": {"w1": {}}},
            "mobileHide": False,
        },
    )
    write_dashboard(
        live_path,
        {
            "title": "Device Health",
            "name": "Device Health",
            "configuration": {"widgets": {"w1": {}}},
            "mobileHide": False,
            "createdTime": 123,
            "tenantId": {"id": "tenant"},
        },
    )

    matches, result = compare_dashboards(tracked_path, live_path)

    assert matches is True
    assert result == {
        "tracked": str(tracked_path),
        "live": str(live_path),
        "matches": True,
    }


def test_compare_dashboards_reports_repo_controlled_differences(tmp_path: Path) -> None:
    """Report the repo-controlled field names that actually differ."""
    tracked_path = tmp_path / "tracked.json"
    live_path = tmp_path / "live.json"

    write_dashboard(
        tracked_path,
        {
            "title": "Device Health",
            "configuration": {"widgets": {"w1": {}}},
            "resources": {"resolved": True},
        },
    )
    write_dashboard(
        live_path,
        {
            "title": "Device Health v2",
            "configuration": {"widgets": {"w2": {}}},
            "resources": {"resolved": True},
        },
    )

    matches, result = compare_dashboards(tracked_path, live_path)

    assert matches is False
    assert result["matches"] is False
    assert result["differing_fields"] == ["configuration", "title"]
