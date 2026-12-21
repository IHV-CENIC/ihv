"""Check the symbols, scopes, and raw references that the reader gives for one module."""

import ast
from pathlib import Path
from typing import Any

from dev.analysis.python_symbols import ModuleFacts, read_module
from dev.tools.python_source_facts import module_name


def _read(source: str, *, file: str = "pkg/mod.py") -> ModuleFacts:
    """Read one module source as a production file of the given path."""

    return read_module(module_name(Path(file)), file, ast.parse(source), test=False)


def _symbols(facts: ModuleFacts) -> dict[str, dict[str, Any]]:
    """Return the symbol records by symbol ID."""

    return {row["symbol_id"]: row for row in facts.symbols}


def _candidates(facts: ModuleFacts, caller: str) -> set[str]:
    """Return the candidates of the raw references that one caller holds."""

    return {
        reference.candidate for reference in facts.references if reference.caller == caller
    }


def test_a_name_defined_again_gets_a_variant_id_that_names_the_first_definition() -> None:
    """Give a property setter and a conditional definition IDs that name the first one."""

    facts = _read(
        "import os\n"
        "\n"
        "\n"
        "class Box:\n"
        "    @property\n"
        "    def size(self):\n"
        "        return 1\n"
        "\n"
        "    @size.setter\n"
        "    def size(self, value):\n"
        "        self.resize(value)\n"
        "\n"
        "    def resize(self, value):\n"
        "        return value\n"
        "\n"
        "\n"
        'if os.environ.get("FAST"):\n'
        "    def load():\n"
        "        return 1\n"
        "else:\n"
        "    def load():\n"
        "        return 2\n"
    )
    symbols = _symbols(facts)

    assert len(symbols) == len(facts.symbols)
    assert symbols["pkg.mod:Box.size"]["variant_of"] is None
    setter = symbols["pkg.mod:Box.size@10"]
    assert setter["variant_of"] == "pkg.mod:Box.size"
    assert (setter["name"], setter["qualname"], setter["start_line"]) == (
        "size",
        "Box.size",
        9,
    )
    assert "pkg.mod:Box.resize" in _candidates(facts, "pkg.mod:Box.size@10")
    assert symbols["pkg.mod:load@21"]["variant_of"] == "pkg.mod:load"


def test_the_members_of_a_class_defined_again_take_the_variant_id() -> None:
    """Derive each member ID from the ID of its owner, so two class bodies never share IDs."""

    facts = _read(
        "class Box:\n"
        "    def open(self):\n"
        "        return 1\n"
        "\n"
        "\n"
        "class Box:\n"
        "    def open(self):\n"
        "        return self.close()\n"
        "\n"
        "    def close(self):\n"
        "        return 2\n"
    )
    symbols = _symbols(facts)

    assert symbols["pkg.mod:Box@6.open"]["parent"] == "pkg.mod:Box@6"
    assert symbols["pkg.mod:Box@6.open"]["variant_of"] is None
    assert _candidates(facts, "pkg.mod:Box@6.open") == {"pkg.mod:Box@6.close"}


def test_a_record_keeps_the_full_docstring() -> None:
    """Keep each paragraph of a docstring, without the indentation of the source."""

    facts = _read('def run():\n    """Run once.\n\n    Then stop.\n    """\n')

    assert _symbols(facts)["pkg.mod:run"]["docstring"] == "Run once.\n\nThen stop."


def test_only_an_equal_test_of_name_and_main_is_a_main_guard() -> None:
    """Accept either side order, and reject the negated guard that library code uses."""

    reversed_guard = _read(
        'def main():\n    return 1\n\n\nif "__main__" == __name__:\n    main()\n'
    )
    negated_guard = _read('if __name__ != "__main__":\n    pass\n')

    assert reversed_guard.symbols[0]["main_guard"] is True
    assert negated_guard.symbols[0]["main_guard"] is False
    assert negated_guard.symbols[0]["runs_on_import"] is False


def test_the_strings_of_all_are_not_references() -> None:
    """Skip each form that sets ``__all__``, because its strings only list the exports."""

    facts = _read(
        'def helper():\n    return 1\n\n\n__all__ = ["helper"]\n__all__ += ["other"]\n'
        '__all__: list[str] = ["third"]\n'
    )

    assert facts.references == []


def test_names_that_handlers_walruses_and_patterns_bind_hide_a_module_function() -> None:
    """Treat each name that ``except*``, ``:=``, and ``match`` bind as a local variable."""

    facts = _read(
        "def item():\n"
        "    return 1\n"
        "\n"
        "\n"
        "def handler():\n"
        "    try:\n"
        "        pass\n"
        "    except* ValueError as item:\n"
        "        found = item\n"
        "\n"
        "\n"
        "def walrus(values):\n"
        "    if (item := values[0]):\n"
        "        return item\n"
        "\n"
        "\n"
        "def matcher(value):\n"
        "    match value:\n"
        "        case [item, *rest]:\n"
        "            return item, rest\n"
        "        case {**item}:\n"
        "            return item\n"
    )

    for caller in ("pkg.mod:handler", "pkg.mod:walrus", "pkg.mod:matcher"):
        assert "pkg.mod:item" not in _candidates(facts, caller)


def test_a_method_body_does_not_see_the_names_of_its_class_body() -> None:
    """Resolve a name in a method to the module, past a class attribute of that name."""

    facts = _read(
        "def helper():\n"
        "    return 1\n"
        "\n"
        "\n"
        "class Box:\n"
        "    helper = 2\n"
        "\n"
        "    def run(self):\n"
        "        return helper()\n"
    )

    assert _candidates(facts, "pkg.mod:Box.run") == {"pkg.mod:helper"}


def test_relative_and_star_imports_give_absolute_candidates() -> None:
    """Turn ``from .`` and ``from ..`` imports, and star imports, into absolute names."""

    facts = _read(
        "from . import sibling\n"
        "from ..base import Base\n"
        "from .tools import *\n"
        "\n"
        "\n"
        "def run():\n"
        "    return sibling.go(), Base(), tool()\n",
        file="pkg/sub/mod.py",
    )
    module = facts.symbols[0]

    assert module["aliases"] == {"sibling": ["pkg.sub.sibling"], "Base": ["pkg.base.Base"]}
    assert module["star_imports"] == ["pkg.sub.tools"]
    assert _candidates(facts, "pkg.sub.mod:run") == {
        "pkg.sub.sibling.go",
        "pkg.base.Base",
        "pkg.sub.tools.tool",
    }


def test_a_code_hash_stays_when_an_older_python_lacks_an_empty_field() -> None:
    """Hash only the fields that hold a value, so a new empty AST field keeps each hash."""

    source = "class Box:\n    def get(self, x=1):\n        return [x]\n"
    older = ast.parse(source)
    for node in ast.walk(older):
        if getattr(node, "type_params", None) == []:
            del node.type_params

    current = _symbols(_read(source))
    without_field = _symbols(read_module("pkg.mod", "pkg/mod.py", older, test=False))

    assert {key: row["code_hash"] for key, row in current.items()} == {
        key: row["code_hash"] for key, row in without_field.items()
    }


def test_a_decorator_name_resolves_through_the_import_that_binds_it() -> None:
    """Name ``@fixture`` and ``@pt.fixture`` as ``pytest.fixture``, so a pattern finds both."""

    facts = _read(
        "from pytest import fixture\n"
        "import pytest as pt\n"
        "from dagster import asset as dagster_asset\n"
        "from . import registry\n"
        "\n"
        "\n"
        "def local(function):\n"
        "    return function\n"
        "\n"
        "\n"
        "@fixture\n"
        "def box():\n"
        "    return 1\n"
        "\n"
        "\n"
        "@pt.fixture(scope='module')\n"
        "def crate():\n"
        "    return 2\n"
        "\n"
        "\n"
        "@dagster_asset\n"
        "@registry.register\n"
        "@local\n"
        "@staticmethod\n"
        "def table():\n"
        "    return 3\n"
    )

    symbols = _symbols(facts)
    assert symbols["pkg.mod:box"]["decorators"] == ["pytest.fixture"]
    assert symbols["pkg.mod:crate"]["decorators"] == ["pytest.fixture"]
    assert symbols["pkg.mod:table"]["decorators"] == [
        "dagster.asset",
        "pkg.registry.register",
        "local",
        "staticmethod",
    ]


def test_an_annotated_parameter_gives_typed_candidates_for_its_attributes() -> None:
    """Name the type of a parameter before ``?.`` in each attribute chain of the parameter.

    A union with ``None``, ``Optional``, and a string annotation name their types. A generic
    container, a parameter without an annotation, and ``*args`` keep ``?.name``.
    """

    facts = _read(
        "from typing import Any, Optional\n"
        "from pkg.shapes import Box\n"
        "import pkg.shapes as shapes\n"
        "\n"
        "\n"
        "class Crate:\n"
        "    def open(self):\n"
        "        return 1\n"
        "\n"
        "\n"
        "def run(\n"
        "    box: Box,\n"
        "    crate: 'Crate',\n"
        "    lid: Optional[shapes.Lid],\n"
        "    either: Box | None,\n"
        "    items: list[Box],\n"
        "    loose,\n"
        "    anything: Any,\n"
        "    *rest: Box,\n"
        "):\n"
        "    box.size.grow()\n"
        "    crate.open()\n"
        "    lid.close()\n"
        "    either.size\n"
        "    items.pop()\n"
        "    loose.shut()\n"
        "    anything.seal()\n"
        "    rest.count()\n"
        "    return box\n"
    )
    body = {
        (reference.line, reference.candidate, reference.kind)
        for reference in facts.references
        if reference.caller == "pkg.mod:run" and reference.line > 20
    }

    assert body == {
        (21, "pkg.shapes.Box?.size.grow", "call"),
        (22, "pkg.mod:Crate?.open", "call"),
        (23, "pkg.shapes.Lid?.close", "call"),
        (24, "pkg.shapes.Box?.size", "read"),
        (25, "?.pop", "call"),
        (26, "?.shut", "call"),
        (27, "typing.Any?.seal", "call"),
        (28, "?.count", "call"),
    }
