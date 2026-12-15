"""Keep the shared ThingsBoard modules below the workflow folders."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import REPO_ROOT, forbidden_imports

THINGSBOARD = REPO_ROOT / "sensors" / "thingsboard"
FAMILIES = sorted(
    folder.name
    for folder in THINGSBOARD.iterdir()
    if folder.is_dir() and any(folder.rglob("*.py"))
)
DIAGNOSTICS = "sensors/thingsboard/diagnostics/"
GDD_CALENDAR = "sensors.thingsboard.gdd.daily_contract"


def test_the_family_list_finds_the_workflow_folders() -> None:
    """Fail if the folder scan finds nothing, so the direction test cannot pass empty."""
    assert {"gdd", "rainfall", "weather_gov", "diagnostics"} <= set(FAMILIES)


@pytest.mark.parametrize("family", FAMILIES)
def test_only_the_family_folder_imports_its_modules(family: str) -> None:
    """Transport, telemetry, and device modules serve every folder, so none imports one.

    Two callers are exempt. The diagnostics folder investigates the production workflows, so
    it can import any of them. Rolling rainfall reads the ATMOS 41 device ID and the day length
    from the GDD calendar contract.
    """
    found = forbidden_imports(["sensors/thingsboard"], f"sensors.thingsboard.{family}")
    offenders = {}
    for path, names in found.items():
        if path.startswith((f"sensors/thingsboard/{family}/", DIAGNOSTICS)):
            continue
        if path.startswith("sensors/thingsboard/rainfall/"):
            names = [name for name in names if not name.startswith(GDD_CALENDAR)]
        if names:
            offenders[path] = names
    assert offenders == {}
