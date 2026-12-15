"""Keep the shared ThingsBoard modules at the folder root independent of the workflows."""

from __future__ import annotations

import pytest

from tests.support.python_import_support import REPO_ROOT, forbidden_imports

THINGSBOARD = REPO_ROOT / "sensors" / "thingsboard"
WORKFLOWS = sorted(
    folder.name
    for folder in THINGSBOARD.iterdir()
    if folder.is_dir() and any(folder.rglob("*.py"))
)


def test_the_workflow_list_finds_the_subfolders() -> None:
    """Fail if the folder scan finds nothing, so the direction test cannot pass empty."""
    assert {"gdd", "rainfall", "weather_gov"} <= set(WORKFLOWS)


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_root_modules_do_not_import_a_workflow(workflow: str) -> None:
    """Every workflow shares the root modules, so no root module imports a workflow."""
    found = forbidden_imports(
        ["sensors/thingsboard"], f"sensors.thingsboard.{workflow}", recursive=False
    )
    assert found == {}
