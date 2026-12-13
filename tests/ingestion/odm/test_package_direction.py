"""Keep the ODM folders in layers: survey areas, then direct batches, then sorted products."""

from __future__ import annotations

import ast

import pytest

from dev.tools.python_source_facts import imported_names
from tests.support.python_import_support import REPO_ROOT, forbidden_imports


@pytest.mark.parametrize(
    ("folder", "forbidden"),
    [
        ("ingestion/odm/sorted", "ingestion.odm.direct"),
        ("ingestion/odm/sorted", "ingestion.odm.survey"),
        ("ingestion/odm/direct", "ingestion.odm.survey"),
        ("ingestion/odm/direct", "ingestion.odm.runner"),
        ("ingestion/odm/survey", "ingestion.odm.runner"),
    ],
)
def test_lower_folders_never_import_higher_ones(folder: str, forbidden: str) -> None:
    """A survey area starts direct batches, and a batch publishes sorted products.

    The runner advances both, so no folder imports it.
    """
    assert forbidden_imports([folder], forbidden) == {}


def test_area_names_is_a_leaf() -> None:
    """The survey route names serve ``survey/`` and ``direct/``, so they import neither."""
    path = REPO_ROOT / "ingestion/odm/area_names.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = imported_names(ast.walk(tree), ("ingestion", "odm"))
    assert [name for name in names if name.startswith("ingestion.")] == []
