"""Keep the shared ThingsBoard modules below the workflow folders."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import forbidden_imports

FAMILIES = ("gdd", "rainfall", "apogee_uv", "rule_chains", "upgrade_backup", "kafka")
GDD_CALENDAR = "sensors.thingsboard.gdd.daily_contract"


@pytest.mark.parametrize("family", FAMILIES)
def test_only_the_family_folder_imports_its_modules(family: str) -> None:
    """Transport, telemetry, and device modules serve every folder, so none imports one.

    Rolling rainfall is the one exception. It reads the ATMOS 41 device ID and the day length
    from the GDD calendar contract.
    """
    found = forbidden_imports(["sensors/thingsboard"], f"sensors.thingsboard.{family}")
    offenders = {}
    for path, names in found.items():
        if path.startswith(f"sensors/thingsboard/{family}/"):
            continue
        if path.startswith("sensors/thingsboard/rainfall/"):
            names = [name for name in names if not name.startswith(GDD_CALENDAR)]
        if names:
            offenders[path] = names
    assert offenders == {}
