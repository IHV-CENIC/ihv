"""Keep each image's source list equal to what its Dockerfile copies and its Python imports.

Builders stage only the paths that a source list names. Every listed path must exist and reach
the image. Each list must name the import closure of the code that the image runs. The Dagster
and sorter lists must also stage the shared installers.
"""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path, PurePosixPath

import pytest
import yaml
from dev.tools.source_closure import import_closure, unstaged_imports
from k8s.images.native_image_catalog import load_native_image_catalog

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


DAGSTER_SOURCES = REPOSITORY_ROOT / "ingestion/deploy/dagster/k8s/dagster-sources.list"
SORTER_SOURCES = REPOSITORY_ROOT / "ingestion/deploy/sorter/k8s/sort-unsorted-sources.list"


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
        "ingestion/deploy/dagster/k8s/Dockerfile.dagster",
        "ingestion/deploy/dagster/k8s/dagster-sources.list",
        "",
        id="dagster",
    ),
    pytest.param(
        "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted",
        "ingestion/deploy/sorter/k8s/sort-unsorted-sources.list",
        "",
        id="sorter",
    ),
    pytest.param(
        "splat/review/Dockerfile.review",
        "splat/review/review-sources.list",
        "",
        id="splat-review",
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
    "operations": frozenset({"ingestion/dagster/upload_watcher/scaling.py"}),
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
    assert unstaged_imports(REPOSITORY_ROOT, entries, exempt) == set()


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
    assert unstaged_imports(REPOSITORY_ROOT, entries) == set()


def test_dagster_list_leaves_out_only_code_that_cannot_import_in_the_image() -> None:
    """The Dagster image ships the ingestion tree and GIS scripts for commands in its Pods.

    The list names each ``ingestion/`` folder and GIS command file one by one, so a new
    one needs its own line. The list leaves one out only when that code imports a repository
    module that the image does not stage, as ``ingestion/sensors/`` does. It also leaves out
    ``ingestion/deploy/``, whose image pins stay outside every build context.
    """
    entries = DAGSTER_SOURCES.read_text(encoding="utf-8").split()
    candidates = {
        f"ingestion/{path.name}/"
        for path in (REPOSITORY_ROOT / "ingestion").iterdir()
        if path.is_dir() and not path.name.startswith((".", "__"))
    } | {
        path.relative_to(REPOSITORY_ROOT).as_posix()
        for folder in ("gis/sensor_sheet", "gis/ugcs")
        for path in (REPOSITORY_ROOT / folder).glob("*.py")
    }
    omitted = sorted(candidates - set(entries))
    assert "ingestion/sensors/" in omitted
    assert "ingestion/deploy/" in omitted
    importable = [
        item
        for item in omitted
        if item != "ingestion/deploy/"
        and not unstaged_imports(REPOSITORY_ROOT, [*entries, item])
    ]
    assert importable == []


def test_sorter_list_names_the_closure_of_its_entrypoint_and_build_checks() -> None:
    """The sorter CronJob runs one module, so its list names only what that module needs.

    The list also names each module that a Dockerfile build check imports or finds, and each
    file that a Dockerfile ``COPY`` names. The builder adds the failure-logging and alerting
    modules.
    """
    dockerfile = (
        REPOSITORY_ROOT / "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"
    ).read_text(encoding="utf-8")
    checked = {
        module.replace(".", "/") + ".py"
        for command in re.findall(r'python -c "([^"]+)"', dockerfile)
        for module in re.findall(r"import ([\w.]+)", command)
    } | set(re.findall(r"test -f /work/repo/(\S+)", dockerfile))
    # A standard-library or third-party import in a build check has no repository file.
    entrypoints = {"ingestion/sorter/sort_unsorted_media_by_block.py"} | {
        path
        for path in checked
        if (REPOSITORY_ROOT / path).is_file()
        and not path.startswith(("k8s/failure_logging/", "k8s/alerting/"))
    }
    copied = {
        source
        for source in re.findall(r"^COPY (\S+) ", dockerfile, re.MULTILINE)
        if not source.endswith("/")
    }
    assert set(SORTER_SOURCES.read_text(encoding="utf-8").split()) == (
        import_closure(REPOSITORY_ROOT, entrypoints) | copied
    )


def test_every_cvat_image_names_a_source_list() -> None:
    """The CVAT builder stages only the catalog list, so a CVAT row without one is an error."""
    assert [
        entry.component
        for entry in load_native_image_catalog()
        if entry.family == "cvat" and entry.sources_file is None
    ] == []


def _module_commands() -> list[tuple[str, str, str]]:
    """Return each tracked manifest, image name, and module that a container runs with -m.

    Only containers whose image is a catalog row with a source list count. A Compose file,
    a placeholder image, or a public base image has no list to check against. A container
    whose ``PYTHONPATH`` names a mounted volume gets its modules from that volume, as the
    Dagster run-Pod health check does from its init container, so it does not count either.
    """
    lists: dict[str, list[list[str]]] = {}
    for entry in load_native_image_catalog():
        if entry.sources_file is None:
            continue
        staged = (REPOSITORY_ROOT / entry.sources_file).read_text(encoding="utf-8").split()
        if entry.component in _failure_logging_components():
            staged += _failure_logging_asset_paths()
        lists.setdefault(entry.name, []).append(staged)

    def containers(node: object):
        if isinstance(node, dict):
            if isinstance(node.get("image"), str):
                yield node
            for value in node.values():
                yield from containers(value)
        elif isinstance(node, list):
            for value in node:
                yield from containers(value)

    manifests = subprocess.run(
        ["git", "ls-files", "*.yaml", "*.yml", ":!tmp/**"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    found = []
    for manifest in manifests:
        text = (REPOSITORY_ROOT / manifest).read_text(encoding="utf-8")
        if " -m" not in text and "-m," not in text:
            continue
        for document in yaml.safe_load_all(text):
            for container in containers(document):
                name = container["image"].rsplit("/", 1)[-1].split("@")[0].split(":")[0]
                mounts = [mount["mountPath"] for mount in container.get("volumeMounts", [])]
                python_path = next(
                    (
                        str(variable.get("value", ""))
                        for variable in container.get("env", [])
                        if variable.get("name") == "PYTHONPATH"
                    ),
                    "",
                )
                if any(
                    folder == mount or folder.startswith(mount.rstrip("/") + "/")
                    for folder in python_path.split(":")
                    if folder
                    for mount in mounts
                ):
                    continue
                argv = [
                    str(word)
                    for word in [*container.get("command", []), *container.get("args", [])]
                ]
                found += [
                    (manifest, name, argv[index + 1])
                    for index, word in enumerate(argv[:-1])
                    if word == "-m" and name in lists
                ]
    return [(manifest, module, lists[name]) for manifest, name, module in found]


def test_each_manifest_module_command_is_staged_in_its_image() -> None:
    """A container that runs ``python -m`` finds the module among its image's listed files.

    A module is staged when its file, or its package ``__main__.py``, is a list entry or sits
    under a listed folder. A typo or a missing list line would otherwise fail only in the Pod.
    """
    commands = _module_commands()
    missing = []
    for manifest, module, staged_lists in commands:
        base = module.replace(".", "/")
        candidates = (f"{base}.py", f"{base}/__main__.py")
        if not any(
            entry == candidate or (entry.endswith("/") and candidate.startswith(entry))
            for staged in staged_lists
            for entry in staged
            for candidate in candidates
        ):
            missing.append((manifest, module))
    assert len(commands) > 20
    assert missing == []
