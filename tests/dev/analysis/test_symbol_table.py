"""Check how the symbol table resolves dotted names, paths, and text names to symbol IDs."""

import ast
from pathlib import Path

from dev.analysis.python_symbols import read_module
from dev.analysis.symbol_table import SymbolTable, text_candidates, typed_attribute
from dev.tools.python_source_facts import module_name


def _table(files: dict[str, str], links: dict[str, str] | None = None) -> SymbolTable:
    """Read each module source and build the table of their symbols and folder links."""

    symbols = []
    for file, source in files.items():
        name = module_name(Path(file))
        test = file.startswith("tests/")
        symbols.extend(read_module(name, file, ast.parse(source), test=test).symbols)
    return SymbolTable(symbols, links=links or {})


def test_dotted_names_follow_reexports_star_imports_and_attributes() -> None:
    """Reach the definition behind a package re-export and a star import."""

    table = _table(
        {
            "pkg/__init__.py": "from pkg.impl import run\n",
            "pkg/impl.py": "def run():\n    return 1\n",
            "pkg/star.py": "from pkg.impl import *\n",
        }
    )

    assert table.resolve("pkg.run") == ("pkg.impl:run", ())
    assert table.resolve("pkg.star.run") == ("pkg.impl:run", ())
    assert table.resolve("pkg.impl.run.cache") == ("pkg.impl:run", ("cache",))
    assert table.resolve("os.path") == (None, ())


def test_a_name_through_a_folder_link_resolves_in_the_folder_it_names() -> None:
    """Reach the module behind a linked folder, also through an import of the link."""

    table = _table(
        {
            "lib/real-tools/tool.py": "def used():\n    return 1\n",
            "tests/test_tool.py": "from lib.tools import tool\n",
        },
        links={"lib/tools": "lib/real-tools"},
    )

    assert table.resolve("lib.tools.tool.used") == ("lib.real-tools.tool:used", ())
    assert table.resolve("tests.test_tool.tool.used") == ("lib.real-tools.tool:used", ())
    assert table.resolve("lib.toolsmith.used") == (None, ())


def test_a_path_through_a_folder_link_names_the_file_in_the_folder() -> None:
    """Read a path through a linked folder as the file in its target folder."""

    table = _table(
        {
            "lib/real-tools/__init__.py": "",
            "tests/lib/tools/__init__.py": "",
        },
        links={"lib/tools": "lib/real-tools"},
    )

    assert table.targets("lib/tools/__init__.py", "text") == [("lib.real-tools", "text")]


def test_a_member_resolves_through_the_repository_bases_of_its_class() -> None:
    """Find an inherited method, and keep a base outside the repository as its name."""

    table = _table(
        {
            "pkg/base.py": (
                "import ast\n"
                "\n"
                "\n"
                "class Base:\n"
                "    def run(self):\n"
                "        return 1\n"
                "\n"
                "\n"
                "class Child(Base):\n"
                "    pass\n"
                "\n"
                "\n"
                "class Finder(ast.NodeVisitor):\n"
                "    pass\n"
            )
        }
    )

    assert table.resolve("pkg.base:Child.run") == ("pkg.base:Base.run", ())
    assert table.resolved_bases("pkg.base:Child") == ["pkg.base:Base"]
    assert table.resolved_bases("pkg.base:Finder") == ["ast.NodeVisitor"]


def test_a_sibling_module_resolves_only_for_code_in_its_folder() -> None:
    """Resolve ``helpers.assist`` for a script beside ``helpers.py`` and nowhere else."""

    table = _table(
        {
            "pkg/helpers.py": "def assist():\n    return 1\n",
            "pkg/cli.py": "def main():\n    return 1\n",
            "other/cli.py": "def main():\n    return 1\n",
        }
    )

    assert table.resolve("helpers.assist", importer="pkg.cli:main") == (
        "pkg.helpers:assist",
        (),
    )
    assert table.resolve("helpers.assist", importer="other.cli") == (None, ())
    assert table.resolve("helpers.assist") == (None, ())


def test_a_text_name_resolves_from_the_folder_of_the_text_file_and_its_ancestors() -> None:
    """Resolve a name that a container runs, such as ``shim.create``, nearest folder first."""

    table = _table(
        {
            "vision/cvat/shim.py": "app = None\n\n\ndef create():\n    return 1\n",
            "tools/run.py": "def go():\n    return 1\n",
            "tools/nested/run.py": "def go():\n    return 2\n",
        }
    )

    assert table.targets("shim.create", "text", importer="text:vision/cvat/Dockerfile") == [
        ("vision.cvat.shim:create", "text")
    ]
    assert table.targets("shim.create", "text", importer="text:vision/cvat/k8s/job.yaml") == [
        ("vision.cvat.shim:create", "text")
    ]
    assert table.targets("shim.create", "text", importer="text:other/Dockerfile") == []
    assert table.targets("run.go", "text", importer="text:tools/nested/run.sh") == [
        ("tools.nested.run:go", "text")
    ]


def test_a_path_names_the_file_beside_the_text_or_one_tracked_suffix() -> None:
    """Prefer the file beside the text, then the longest suffix, and drop an unclear name."""

    table = _table(
        {
            "pkg/tools/runner.py": "def go():\n    return 1\n",
            "pkg/jobs/runner.py": "def go():\n    return 2\n",
            "pkg/solo.py": "def go():\n    return 3\n",
        }
    )

    def modules(path: str, importer: str) -> list[str]:
        return [callee for callee, _ in table.targets(path, "text", importer=importer)]

    assert modules("runner.py", "text:pkg/tools/run.sh") == ["pkg.tools.runner"]
    assert modules("runner.py", "text:Makefile") == []
    assert modules("jobs/runner.py", "text:Makefile") == ["pkg.jobs.runner"]
    assert modules("/app/pkg/jobs/runner.py", "text:Dockerfile") == ["pkg.jobs.runner"]
    assert modules("solo.py", "text:Makefile") == ["pkg.solo"]


def test_targets_keep_known_attribute_names_and_only_module_imports() -> None:
    """Turn an unresolved attribute into ``?.name``, and drop an import of a function."""

    table = _table(
        {"pkg/impl.py": "def run():\n    return 1\n\n\ndef cache():\n    return 2\n"}
    )

    assert table.targets("pkg.impl.run.cache", "call") == [
        ("pkg.impl:run", "read"),
        ("?.cache", "call"),
    ]
    assert table.targets("pkg.impl.run.missing", "call") == [("pkg.impl:run", "read")]
    assert table.targets("?.run", "call") == [("?.run", "call")]
    assert table.targets("?.missing", "call") == []
    assert table.targets("pkg.impl", "import") == [("pkg.impl", "import")]
    assert table.targets("pkg.impl.run", "import") == []


def test_text_candidates_read_targets_imports_dotted_names_and_paths() -> None:
    """Find each form of code name that commands and configuration files use."""

    assert "pkg.api.app" in text_candidates('CMD ["uvicorn", "pkg.api:app"]')
    assert text_candidates("from pkg.job import handler, other") >= {
        "pkg.job",
        "pkg.job.handler",
        "pkg.job.other",
    }
    assert "tools/run.py" in text_candidates("python3 tools/run.py --fast")


def test_a_folder_match_in_a_text_file_must_name_code_to_its_last_part() -> None:
    """Drop ``dagster.yaml`` and ``run.sh``, which name files, but keep ``shim.create``.

    A name with a top package keeps its other parts as attributes. A name that ends in
    ``.sh`` is the path of a script, so it names no Python module.
    """

    table = _table(
        {
            "ingestion/dagster/__init__.py": "",
            "vision/cvat/shim.py": "def create():\n    return 1\n",
            "vision/cvat/run.py": "def go():\n    return 1\n",
        }
    )

    assert table.targets("dagster.yaml", "text", importer="text:ingestion/k8s/job.yaml") == []
    assert table.targets("run.sh", "text", importer="text:vision/cvat/Dockerfile") == []
    assert table.targets("shim.create", "text", importer="text:vision/cvat/Dockerfile") == [
        ("vision.cvat.shim:create", "text")
    ]
    assert table.targets("vision.cvat.run.yaml", "text", importer="text:ci.yaml") == [
        ("vision.cvat.run", "read")
    ]
    assert table.targets("vision.cvat.run.sh", "text", importer="text:ci.yaml") == []


def test_a_typed_attribute_resolves_through_its_class_or_stays_unknown() -> None:
    """Resolve the attributes of a value of our class, and keep ``?.name`` for other types.

    A ``Protocol`` keeps ``?.name`` as well, because a class that has the method does not
    need to inherit from the protocol. A test fake has the methods of a class without its
    base, so each test-suite symbol with the name stays a target too.
    """

    table = _table(
        {
            "pkg/shapes.py": (
                "from typing import Protocol\n"
                "\n"
                "\n"
                "class Base:\n"
                "    def grow(self):\n"
                "        return 1\n"
                "\n"
                "\n"
                "class Box(Base):\n"
                "    def size(self):\n"
                "        return 2\n"
                "\n"
                "\n"
                "class Opener(Protocol):\n"
                "    def open(self): ...\n"
                "\n"
                "\n"
                "def helper():\n"
                "    return 3\n"
            ),
            "tests/test_shapes.py": (
                "class FakeBox:\n    def size(self):\n        return 4\n"
            ),
        }
    )

    def targets(type_name: str, *attributes: str) -> list[tuple[str, str]]:
        return table.targets(typed_attribute(type_name, list(attributes)), "call")

    assert targets("pkg.shapes.Box", "size") == [
        ("pkg.shapes:Box.size", "call"),
        ("tests.test_shapes:FakeBox.size", "call"),
    ]
    assert targets("pkg.shapes:Box", "grow") == [("pkg.shapes:Base.grow", "call")]
    assert targets("pkg.shapes.Box", "width", "grow") == [
        ("pkg.shapes:Box", "read"),
        ("?.grow", "call"),
    ]
    assert targets("typing.Any", "size", "grow") == [("?.size", "read"), ("?.grow", "call")]
    assert targets("pkg.shapes.helper", "grow") == [("?.grow", "call")]
    assert targets("pkg.shapes.Box", "missing") == [("pkg.shapes:Box", "read")]
    assert targets("pkg.shapes.Opener", "open") == [
        ("pkg.shapes:Opener.open", "call"),
        ("?.open", "call"),
    ]
