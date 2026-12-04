"""Keep each failure runtime file list closed over the code that its files load.

The image, the runtime ZIP, the Mac external monitor, and both ChirpStack deploys copy fixed
lists. A module that a list misses passes the unit tests and fails only when a Pod or host
sends an alert. These checks read the lists the way the deploys do.
"""

from __future__ import annotations

import ast
from pathlib import Path
import re
import sys

import pytest

from k8s.failure_logging.failure_logging_runtime import ASSET_LISTS, ROOT, asset_inventory

BUILD_SCRIPT = ROOT / "k8s/images/build_runtime_image_in_k8s.sh"
FIRST_PARTY = frozenset({"common", "k8s"})
MODULE_NAME = re.compile(r"^(?:common|k8s)(?:\.[A-Za-z_][A-Za-z0-9_]*)+$")
SHELL_MODULE = re.compile(r"-m\s+((?:common|k8s)(?:\.[A-Za-z_][A-Za-z0-9_]*)+)")
SHELL_FILE = re.compile(r"\b[A-Za-z0-9_]+\.(?:sh|py)\b")
# Third-party modules that a listed file imports only inside a function. Each caller of that
# function must run where the package is installed.
LAZY_THIRD_PARTY = {
    # Only Kubernetes Python client callers install this TLS context, and that client
    # brings urllib3.
    "k8s/runtime/k8s_service_account.py": frozenset({"urllib3"}),
}


def _image_extra_files() -> list[str]:
    """Return the files that the runtime image build stages beside the full list."""

    text = BUILD_SCRIPT.read_text(encoding="utf-8")
    block = text.split('if [[ "${FIELD_CAPTURE_COMPONENT}" == "failure-runtime" ]]; then', 1)[
        1
    ]
    files = re.findall(
        r'"([A-Za-z0-9_/]+\.py)"', block.split("failure_logging_runtime.py", 1)[0]
    )
    assert files, "The runtime image build stages no extra file"
    return files


def _shipped(list_name: str) -> list[str]:
    """Return the files that one list puts on a host, with the image's extra files."""

    paths = asset_inventory(list_name)
    return (
        paths + _image_extra_files() if list_name == "failure_logging_asset_paths" else paths
    )


def _module_file(name: str) -> str | None:
    """Return the repository file of a first-party module, or None for a package attribute."""

    path = Path(*name.split("."))
    for candidate in (path.with_suffix(".py"), path / "__init__.py"):
        if (ROOT / candidate).is_file():
            return candidate.as_posix()
    return None


def _docstring_only(path: str) -> bool:
    """Return whether a file holds nothing but an optional docstring."""

    body = ast.parse((ROOT / path).read_text(encoding="utf-8")).body
    return all(
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
        for node in body
    )


def _python_loads(path: str) -> tuple[set[str], set[str], set[str]]:
    """Return first-party module names, eager third-party names, and lazy third-party names."""

    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    in_function = {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for child in ast.walk(node)
    }
    first: set[str] = set()
    eager: set[str] = set()
    lazy: set[str] = set()
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module, f"{path} uses a relative import"
            names = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if MODULE_NAME.match(node.value):
                first.add(node.value)
            continue
        for name in names:
            top = name.split(".")[0]
            if top in FIRST_PARTY:
                first.add(name)
            elif top != "__future__" and top not in sys.stdlib_module_names:
                (lazy if id(node) in in_function else eager).add(top)
    return first, eager, lazy


def _shell_lines(path: str) -> list[str]:
    """Return the lines of a shell script that are not comments."""

    text = (ROOT / path).read_text(encoding="utf-8")
    return [line for line in text.splitlines() if not line.lstrip().startswith("#")]


@pytest.mark.parametrize("list_name", ASSET_LISTS)
def test_asset_list_names_each_existing_file_once(list_name: str) -> None:
    """List every file once and only files that exist."""

    paths = asset_inventory(list_name)
    assert paths
    assert len(paths) == len(set(paths))
    assert [path for path in paths if not (ROOT / path).is_file()] == []


@pytest.mark.parametrize("list_name", ASSET_LISTS)
def test_asset_list_holds_every_first_party_module_its_files_load(list_name: str) -> None:
    """Find each imported, named, or shell-called first-party module in the same list.

    A package ``__init__.py`` that holds only a docstring can stay out of the list. The ZIP
    builder writes an empty one, and the hosts load the folder as a namespace package.
    """

    paths = _shipped(list_name)
    listed = set(paths)
    missing: set[tuple[str, str]] = set()
    for path in paths:
        if path.endswith(".py"):
            names = _python_loads(path)[0]
        else:
            names = {m for line in _shell_lines(path) for m in SHELL_MODULE.findall(line)}
        for name in names:
            needed = _module_file(name)
            if needed is None or needed in listed:
                continue
            if needed.endswith("__init__.py") and _docstring_only(needed):
                continue
            missing.add((path, needed))
    assert sorted(missing) == []


@pytest.mark.parametrize("list_name", ASSET_LISTS)
def test_asset_list_python_needs_only_the_standard_library(list_name: str) -> None:
    """Run in any application's Python image, except for the reviewed lazy imports."""

    found: dict[str, tuple[set[str], set[str]]] = {}
    for path in _shipped(list_name):
        if path.endswith(".py"):
            _, eager, lazy = _python_loads(path)
            if eager or lazy:
                found[path] = (eager, lazy)
    assert {path: eager for path, (eager, _) in found.items() if eager} == {}
    assert {path: lazy for path, (_, lazy) in found.items()} == {
        path: set(names) for path, names in LAZY_THIRD_PARTY.items() if path in found
    }


@pytest.mark.parametrize("list_name", ASSET_LISTS)
def test_asset_list_holds_every_file_its_shell_scripts_run(list_name: str) -> None:
    """Find each script or Python file that a listed shell script names in the same list."""

    paths = _shipped(list_name)
    names = {Path(path).name for path in paths}
    missing = {
        (path, name)
        for path in paths
        if path.endswith(".sh")
        for line in _shell_lines(path)
        for name in SHELL_FILE.findall(line)
        if name not in names
    }
    assert sorted(missing) == []


def test_lazy_third_party_allowlist_names_listed_files() -> None:
    """Keep the allowlist free of files that no list ships."""

    shipped = {path for name in ASSET_LISTS for path in _shipped(name)}
    assert set(LAZY_THIRD_PARTY) <= shipped
