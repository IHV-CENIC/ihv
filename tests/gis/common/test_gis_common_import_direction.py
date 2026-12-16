"""Keep the shared GIS helpers below the GIS commands, and each command folder separate."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import REPO_ROOT, forbidden_imports

COMMAND_FOLDERS = sorted(
    folder.name
    for folder in (REPO_ROOT / "gis").iterdir()
    if folder.is_dir() and folder.name != "common" and any(folder.rglob("*.py"))
)
USERS = (
    *(f"gis.{folder}" for folder in COMMAND_FOLDERS),
    "ingestion",
    "map",
    "sensors",
    "storage",
)


def test_the_folder_list_finds_the_gis_commands() -> None:
    """Fail if the folder scan finds nothing, so the direction tests cannot pass empty."""
    assert {"field_capture", "kmz", "sensor_sheet", "ugcs"} <= set(COMMAND_FOLDERS)


def test_gis_common_imports_none_of_its_users() -> None:
    """GIS commands, ingestion, and sensors import these helpers, never the reverse."""
    offenders = {
        package: found
        for package in USERS
        if (found := forbidden_imports(["gis/common"], package))
    }
    assert offenders == {}


@pytest.mark.parametrize("folder", COMMAND_FOLDERS)
def test_no_other_gis_folder_imports_a_command_folder(folder: str) -> None:
    """A helper that two command folders share belongs in ``gis/common/``."""
    found = forbidden_imports(["gis"], f"gis.{folder}")
    offenders = {
        path: names for path, names in found.items() if not path.startswith(f"gis/{folder}/")
    }
    assert offenders == {}
