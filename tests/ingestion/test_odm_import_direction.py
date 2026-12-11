"""Keep the shared sorting and workflow packages independent of the ODM pipeline."""

from __future__ import annotations

from tests.support.python_import_support import forbidden_imports


def test_sorting_and_workflows_do_not_import_the_odm_pipeline() -> None:
    """The ODM pipeline depends on sorting and workflows, never the reverse."""
    shared = ["ingestion/sorting", "ingestion/workflows"]
    assert forbidden_imports(shared, "ingestion.odm") == {}
