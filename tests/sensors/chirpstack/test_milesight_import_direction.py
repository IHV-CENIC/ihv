"""Keep the shared ChirpStack modules below the Milesight device folder.

Inside ``milesight/``, the root holds the shared fleet policy, the settings rollout, and the
fleet command. Each subfolder holds one workflow.
"""

from __future__ import annotations

import pytest

from tests.support.python_import_support import REPO_ROOT, forbidden_imports

MILESIGHT = REPO_ROOT / "sensors" / "chirpstack" / "milesight"
WORKFLOWS = sorted(
    folder.name
    for folder in MILESIGHT.iterdir()
    if folder.is_dir() and any(folder.glob("*.py"))
)
FLEET_COMMAND = "sensors/chirpstack/milesight/reliability.py"


def test_no_shared_chirpstack_module_imports_milesight() -> None:
    """Dragino, TEROS 22, and the recovery tools share the root modules with Milesight."""
    found = forbidden_imports(["sensors/chirpstack"], "sensors.chirpstack.milesight")
    offenders = {
        path: names
        for path, names in found.items()
        if not path.startswith("sensors/chirpstack/milesight/")
    }
    assert offenders == {}


def test_the_workflow_list_finds_the_milesight_folders() -> None:
    """Fail if the folder scan finds nothing, so the direction test cannot pass empty."""
    assert set(WORKFLOWS) == {"device_profiles", "dr2_pilot", "history", "status"}


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_only_the_workflow_folder_imports_its_modules(workflow: str) -> None:
    """No workflow imports another, and the shared root imports none of them.

    The fleet command ``reliability.py`` is the one exception. Its ``dr2-pilot`` operation
    runs the DR2 pilot plan and assignment.
    """
    package = f"sensors.chirpstack.milesight.{workflow}"
    found = forbidden_imports(["sensors/chirpstack/milesight"], package)
    offenders = {
        path: names
        for path, names in found.items()
        if not path.startswith(f"sensors/chirpstack/milesight/{workflow}/")
        and not (path == FLEET_COMMAND and workflow == "dr2_pilot")
    }
    assert offenders == {}
