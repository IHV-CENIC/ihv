"""Keep each image's source list equal to what its Dockerfile copies and its Python imports.

Builders stage only the paths that a source list names. Every listed path must exist and reach
the image. Each list must name the import closure of the code that the image runs. The Dagster
and sorter lists must also stage the shared installers.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess

import pytest

from k8s.images.native_image_catalog import load_native_image_catalog


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


DAGSTER_SOURCES = REPOSITORY_ROOT / "ingestion/dagster/k8s/dagster-sources.list"
SORTER_SOURCES = REPOSITORY_ROOT / "ingestion/sorter/k8s/sort-unsorted-sources.list"


def test_service_image_build_contexts_stage_every_shared_installer() -> None:
    """Keep the canonical in-cluster contexts aligned with Dockerfile COPY inputs."""

    dagster_sources = DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    sorter_sources = SORTER_SOURCES.read_text(encoding="utf-8").splitlines()

    for installer_name in ("install_aws_cli.sh", "install_exiftool.sh"):
        assert f"dev/install/{installer_name}" in dagster_sources
        assert f"dev/install/{installer_name}" in sorter_sources
    assert "dev/install/install_rclone.sh" in sorter_sources


# Support images keep <name>-sources.list beside the Dockerfile, which is the name the support
# builder derives. Catalog images name their list in the sources column. The runtime builder
# stages the alert-audit-backup list under runtime/, and that Dockerfile copies runtime/. Rows
# can share a list, as api and stt do, because each row is checked against its own Dockerfile.
CONTEXT_PREFIXES = {"alert-audit-backup": "runtime/"}
SOURCE_LISTS = [
    pytest.param(
        "ingestion/dagster/k8s/Dockerfile.dagster",
        "ingestion/dagster/k8s/dagster-sources.list",
        "",
        id="dagster",
    ),
    pytest.param(
        "ingestion/sorter/k8s/Dockerfile.sort-unsorted",
        "ingestion/sorter/k8s/sort-unsorted-sources.list",
        "",
        id="sorter",
    ),
    pytest.param(
        "k8s/images/Dockerfile.image-archive-publisher",
        "k8s/images/image-archive-publisher-sources.list",
        "",
        id="publisher",
    ),
    *(
        pytest.param(
            entry.dockerfile,
            entry.sources_file,
            CONTEXT_PREFIXES.get(entry.component, ""),
            id=f"{entry.family}-{entry.component}",
        )
        for entry in load_native_image_catalog()
        if entry.sources_file is not None
    ),
]


def _copy_reaches(staged: str, source: str) -> bool:
    """Return whether one COPY source takes a staged path, or a file inside a staged folder.

    A source can name a file, a folder with or without a trailing slash, or a glob. A ``**``
    glob is refused, because Docker matches it within one folder and ``full_match`` does not.
    """
    assert "**" not in source, source
    base = source.removeprefix("./").rstrip("/")
    return (
        PurePosixPath(staged.rstrip("/")).full_match(base, case_sensitive=True)
        or staged.startswith(base + "/")
        or (staged.endswith("/") and base.startswith(staged))
    )


@pytest.mark.parametrize(("dockerfile", "source_list", "context_prefix"), SOURCE_LISTS)
def test_each_source_list_entry_reaches_its_image(
    dockerfile: str, source_list: str, context_prefix: str
) -> None:
    """Each listed path exists, and a COPY takes it, or a file inside it, into the image.

    Entries are sorted and unique, and a list never names its own Dockerfile, which every
    builder stages anyway. A path that ends in / is a staged folder, and it passes when a COPY
    takes any file inside it. A staged path that no COPY reaches would only bloat the context.
    """
    dockerfile_path = REPOSITORY_ROOT / dockerfile
    entries = (REPOSITORY_ROOT / source_list).read_text(encoding="utf-8").splitlines()
    copied = [
        source
        for line in dockerfile_path.read_text(encoding="utf-8")
        .replace("\\\n", " ")
        .splitlines()
        if line.startswith("COPY ") and "--from=" not in line
        for source in [t for t in shlex.split(line)[1:-1] if not t.startswith("--")]
    ]

    assert entries == sorted(set(entries))
    assert dockerfile not in entries
    for entry in entries:
        path = REPOSITORY_ROOT / entry
        assert path.is_dir() if entry.endswith("/") else path.is_file(), entry
    assert [
        entry
        for entry in entries
        if not any(_copy_reaches(context_prefix + entry, source) for source in copied)
    ] == []


# Files that an image carries for another image to import. The operations image carries the
# watcher scaling module for the Dagster pods. They copy it in from an init container and
# import its state module from their own image.
UNIMPORTED_PAYLOADS = {
    "operations": frozenset({"ingestion/dagster/dagster_upload_watcher_scaling.py"}),
}


def _failure_logging_components() -> set[str]:
    """Read the components that the runtime builder gives the failure-logging assets."""
    builder = (REPOSITORY_ROOT / "k8s/images/build_runtime_image_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    match = re.search(
        r'if \[\[ " ([a-z0-9 -]+) " == \*" \$\{FIELD_CAPTURE_COMPONENT\} "\*', builder
    )
    assert match is not None
    return set(match.group(1).split())


def _runtime_nodes(node: ast.AST) -> Iterator[ast.AST]:
    """Yield each node below ``node``, except the bodies of ``if TYPE_CHECKING:`` blocks."""
    for child in ast.iter_child_nodes(node):
        yield child
        if isinstance(child, ast.If) and "TYPE_CHECKING" in {
            getattr(child.test, "id", None),
            getattr(child.test, "attr", None),
        }:
            for other in child.orelse:
                yield other
                yield from _runtime_nodes(other)
        else:
            yield from _runtime_nodes(child)


def _repository_imports(path: str) -> set[str]:
    """Return the repository files that one Python file imports, from a static walk.

    The walk also reads imports inside functions, so a list stages a module that only one
    lazy path imports. It skips ``if TYPE_CHECKING:`` blocks, which never run. A name that
    resolves to no repository file is a third-party module.
    """
    package = PurePosixPath(path).parent.parts
    modules: set[str] = set()
    for node in _runtime_nodes(
        ast.parse((REPOSITORY_ROOT / path).read_text(encoding="utf-8"))
    ):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(package[: len(package) - node.level + 1]) if node.level else ""
            module = ".".join(part for part in (base, node.module or "") if part)
            modules.add(module)
            modules.update(f"{module}.{alias.name}" for alias in node.names)
    return {
        candidate
        for module in modules
        for candidate in (
            module.replace(".", "/") + ".py",
            module.replace(".", "/") + "/__init__.py",
        )
        if (REPOSITORY_ROOT / candidate).is_file()
    }


def _package_inits_with_code(path: str) -> set[str]:
    """Return each parent package ``__init__.py`` of one file that runs code on import.

    A list can leave out an ``__init__.py`` with only a docstring. Its package then imports
    as a namespace package, which acts the same while no installed package has that name.
    One with code must ship, or its package changes in the image.
    """
    parts = PurePosixPath(path).parent.parts
    inits = (
        PurePosixPath(*parts[:depth], "__init__.py").as_posix()
        for depth in range(1, len(parts) + 1)
    )
    return {
        init
        for init in inits
        if (REPOSITORY_ROOT / init).is_file()
        and any(
            not isinstance(node, ast.Expr | ast.ImportFrom)
            or (isinstance(node, ast.Expr) and not isinstance(node.value, ast.Constant))
            or (isinstance(node, ast.ImportFrom) and node.module != "__future__")
            for node in ast.parse((REPOSITORY_ROOT / init).read_text(encoding="utf-8")).body
        )
    }


def _direct_dependencies(path: str) -> set[str]:
    """Return the repository files that one staged Python file needs at import time."""
    return _repository_imports(path) | _package_inits_with_code(path)


def _failure_logging_asset_paths() -> list[str]:
    """Return the failure-logging asset paths that the builders add to some contexts."""
    return subprocess.run(
        [
            "bash",
            "-c",
            "source k8s/failure_logging/failure_logging_asset_paths.sh"
            " && failure_logging_asset_paths",
        ],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()


def _unstaged_imports(
    entries: list[str], exempt: frozenset[str] = frozenset()
) -> set[tuple[str, str]]:
    """Return each staged Python file and repository module pair that the entries miss.

    An entry that ends in ``/`` stages each Python file under that folder.
    """
    staged = {
        path.relative_to(REPOSITORY_ROOT).as_posix()
        for item in entries
        for path in (
            (REPOSITORY_ROOT / item).rglob("*.py")
            if item.endswith("/")
            else [REPOSITORY_ROOT / item]
        )
    }
    return {
        (source, module)
        for source in staged - exempt
        if source.endswith(".py")
        for module in _direct_dependencies(source) - staged
    }


def _import_closure(paths: set[str]) -> set[str]:
    """Return the given repository files and each file that they import, at any depth."""
    closure: set[str] = set()
    pending = list(paths)
    while pending:
        path = pending.pop()
        if path not in closure:
            closure.add(path)
            if path.endswith(".py"):
                pending.extend(_direct_dependencies(path))
    return closure


@pytest.mark.parametrize(
    "entry",
    [
        pytest.param(entry, id=f"{entry.family}-{entry.component}")
        for entry in load_native_image_catalog()
        if entry.sources_file is not None
    ],
)
def test_each_catalog_list_stages_the_modules_that_its_python_imports(entry) -> None:
    """A staged Python file that imports an unstaged repository module fails in its image.

    A parent package ``__init__.py`` that runs code must ship too. The runtime builder adds the
    failure-logging assets to some images, so they count as staged. The support lists have
    their own check below.
    """
    entries = (REPOSITORY_ROOT / entry.sources_file).read_text(encoding="utf-8").split()
    if entry.component in _failure_logging_components():
        entries += _failure_logging_asset_paths()
    exempt = UNIMPORTED_PAYLOADS.get(entry.component, frozenset())
    assert _unstaged_imports(entries, exempt) == set()


# The support builders stage <name>-sources.list beside each Dockerfile. Only the sorter
# context also gets the failure-logging assets.
SUPPORT_LISTS = {"dagster": (DAGSTER_SOURCES, False), "sorter": (SORTER_SOURCES, True)}


@pytest.mark.parametrize("name", sorted(SUPPORT_LISTS))
def test_each_support_list_stages_the_modules_that_its_python_imports(name: str) -> None:
    """Each staged Python file in a support image can import, also under a folder entry.

    A folder entry stages every file under it. So the Dagster list names the ``ingestion/``
    folders one by one and leaves out ``ingestion/sensors/``, which runs in its own image.
    """
    sources, with_failure_logging = SUPPORT_LISTS[name]
    entries = sources.read_text(encoding="utf-8").split()
    if with_failure_logging:
        entries += _failure_logging_asset_paths()
    assert _unstaged_imports(entries) == set()


def test_dagster_list_leaves_out_only_code_that_cannot_import_in_the_image() -> None:
    """The Dagster image ships the ingestion tree and GIS scripts for commands in its Pods.

    The list names each ``ingestion/`` folder and ``GIS/scripts/`` file one by one, so a new
    one needs its own line. The list leaves one out only when that code imports a repository
    module that the image does not stage, as ``ingestion/sensors/`` does.
    """
    entries = DAGSTER_SOURCES.read_text(encoding="utf-8").split()
    candidates = {
        f"ingestion/{path.name}/"
        for path in (REPOSITORY_ROOT / "ingestion").iterdir()
        if path.is_dir() and not path.name.startswith((".", "__"))
    } | {
        path.relative_to(REPOSITORY_ROOT).as_posix()
        for path in (REPOSITORY_ROOT / "GIS/scripts").glob("*.py")
    }
    omitted = sorted(candidates - set(entries))
    assert "ingestion/sensors/" in omitted
    assert [item for item in omitted if not _unstaged_imports([*entries, item])] == []


def test_sorter_list_names_the_closure_of_its_entrypoint_and_build_checks() -> None:
    """The sorter CronJob runs one module, so its list names only what that module needs.

    The list also names each module that a Dockerfile build check imports or finds, and each
    file that a Dockerfile ``COPY`` names. The builder adds the failure-logging modules.
    """
    dockerfile = (REPOSITORY_ROOT / "ingestion/sorter/k8s/Dockerfile.sort-unsorted").read_text(
        encoding="utf-8"
    )
    checked = {
        module.replace(".", "/") + ".py"
        for command in re.findall(r'python -c "([^"]+)"', dockerfile)
        for module in re.findall(r"import ([\w.]+)", command)
    } | set(re.findall(r"test -f /work/repo/(\S+)", dockerfile))
    # A standard-library or third-party import in a build check has no repository file.
    entrypoints = {"ingestion/sorter/sort_unsorted_media_by_block.py"} | {
        path
        for path in checked
        if (REPOSITORY_ROOT / path).is_file() and not path.startswith("k8s/failure_logging/")
    }
    copied = {
        source
        for source in re.findall(r"^COPY (\S+) ", dockerfile, re.MULTILINE)
        if not source.endswith("/")
    }
    assert set(SORTER_SOURCES.read_text(encoding="utf-8").split()) == (
        _import_closure(entrypoints) | copied
    )


def test_every_cvat_image_names_a_source_list() -> None:
    """The CVAT builder stages only the catalog list, so a CVAT row without one is an error."""
    assert [
        entry.component
        for entry in load_native_image_catalog()
        if entry.family == "cvat" and entry.sources_file is None
    ] == []
