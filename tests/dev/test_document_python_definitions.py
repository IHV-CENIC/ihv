"""Check that mapped documentation edits preserve code and validate before writing."""

import ast
import json
from pathlib import Path

import pytest

from dev.tools.document_python_definitions import document_source, main


def test_async_and_class_docstrings_escape_user_text() -> None:
    """Quotes and newlines in documentation must remain inert string contents."""
    source = "async def read():\n    return 42\n\nclass Owner:\n    pass\n"
    summaries = {"read": 'Read "quotes"\nand return data.', "Owner": "Owner of data."}
    after, matched = document_source(source, summaries)
    assert matched == set(summaries)
    assert [ast.get_docstring(node, clean=False) for node in ast.parse(after).body] == list(
        summaries.values()
    )
    assert document_source(after, summaries)[0] == after


def test_unmatched_mapping_prevents_partial_writes(tmp_path: Path) -> None:
    """An invalid mapping must leave every file unchanged even with --apply."""
    source = "def read():\n    return 42\n"
    path = tmp_path / "source.py"
    path.write_text(source)
    mapping = tmp_path / "mapping.json"
    mapping.write_text(json.dumps({"read": "Read a value.", "missing": "Missing definition."}))
    with pytest.raises(ValueError, match="Unmatched"):
        main([str(mapping), str(path), "--apply"])
    assert path.read_text() == source


def test_conflicting_existing_docstring_is_rejected() -> None:
    """The insertion tool must not overwrite existing documentation."""
    with pytest.raises(ValueError, match="different docstring"):
        document_source('def read():\n    """Existing."""\n    return 1\n', {"read": "New."})


@pytest.mark.parametrize(
    "source,name",
    [
        ("class Owner:\n    @property\n    def value(self):\n        return 1\n", "Owner"),
        (
            "def outer():\n    @decorate(\n        1\n    )\n    def inner():\n        pass\n",
            "outer",
        ),
        (
            "class Owner:\n    @(\n        property\n    )\n"
            "    def value(self):\n        return 1\n",
            "Owner",
        ),
    ],
)
def test_docstring_precedes_first_statement_decorators(source, name) -> None:
    """Insert before the complete decorated statement, preserving its decorator binding."""

    after, matched = document_source(source, {name: "Document the definition."})
    definition = ast.parse(after).body[0]
    assert matched == {name}
    assert ast.get_docstring(definition) == "Document the definition."
    assert len(definition.body[1].decorator_list) == 1
