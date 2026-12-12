"""Keep the shared GIS helpers below the GIS commands, ingestion, and sensors."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports

USERS = (
    "GIS.field_capture",
    "GIS.kmz",
    "GIS.sensor_sheet",
    "GIS.ugcs",
    "ingestion",
    "map",
    "sensors",
    "storage",
)


def test_gis_common_imports_none_of_its_users() -> None:
    """GIS commands, ingestion, and sensors import these helpers, never the reverse."""
    offenders = {
        package: found
        for package in USERS
        if (found := forbidden_imports(["GIS/common"], package))
    }
    assert offenders == {}
