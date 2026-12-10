"""Regression coverage for container builds, installers, and publication paths."""

from __future__ import annotations

import ast
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess

import pytest

from k8s.images.native_image_catalog import load_native_image_catalog


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


DAGSTER_SOURCES = REPOSITORY_ROOT / "ingestion/dagster/k8s/dagster-sources.list"
SORTER_SOURCES = REPOSITORY_ROOT / "ingestion/sorter/k8s/sort-unsorted-sources.list"


def test_dagster_copies_the_operator_cli_batch_transport() -> None:
    """Keep context-only CLI imports consistent with the final image filesystem."""
    source = (REPOSITORY_ROOT / "ingestion/dagster/k8s/Dockerfile.dagster").read_text()
    staged = DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    assert {"k8s/jobs/kubectl_batch_api.py", "common/io/kubectl.py"} <= set(staged)
    for directory in ("common", "k8s"):
        assert f"COPY {directory}/ /workspace/{directory}/" in source


def test_cvat_operator_checks_use_the_shared_curl_image_owner() -> None:
    """Keep CVAT smoke Pods on one immutable curl image default."""

    for relative_path in (
        "yolo/scripts/activate_cvat_yolo26_model.sh",
        "yolo/scripts/check_cvat.sh",
    ):
        source = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")
        assert 'source "${repo_root}/k8s/images/k8s_runtime_images.sh"' in source
        assert '--image="${K8S_CURL_IMAGE}"' in source
        assert "curlimages/curl:" not in source


def test_splat_images_have_no_alternate_github_publisher() -> None:
    """Keep Splat image publication on the checked-in in-cluster path."""

    assert not (REPOSITORY_ROOT / ".github/workflows/splat-images.yml").exists()

    readme = (REPOSITORY_ROOT / "splat/README.md").read_text(encoding="utf-8")
    assert "./splat/images/build_images_in_k8s.sh" in readme
    assert ".github/workflows/splat-images.yml" not in readme

    source = (REPOSITORY_ROOT / "splat/images/build_images_in_k8s.sh").read_text(
        encoding="utf-8"
    )
    assert "render_splat_image_build_job" in source
    assert "IMAGE_ARCHIVE_PUBLISHER_IMAGE" in source
    assert '"${wait_job_helper}"' in source


@pytest.mark.parametrize(
    "relative_path",
    (
        "ingestion/sorter/k8s/Dockerfile.sort-unsorted",
        "ingestion/dagster/k8s/Dockerfile.dagster",
        "splat/images/splat-trainer/Dockerfile",
    ),
)
def test_aws_cli_v2_images_do_not_install_stale_distro_packages(
    relative_path: str,
) -> None:
    """Keep AWS CLI v2 runtimes independent from old Debian and Ubuntu packages."""

    source = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")

    assert "\n      awscli \\" not in source


def test_sam3_mirror_separates_model_download_from_aws_cli_v2() -> None:
    """Keep the Python model client and current AWS CLI in distinct containers."""

    source = (REPOSITORY_ROOT / "yolo/k8s/sam3-mirror-job.yaml").read_text(encoding="utf-8")

    assert "initContainers:\n        - name: download" in source
    assert "containers:\n        - name: mirror" in source
    assert "awscli==" not in source


def test_service_images_share_checksum_verified_exiftool_installer() -> None:
    """Keep ExifTool download and installation logic in one repo-level owner."""

    installer = (REPOSITORY_ROOT / "dev/install/install_exiftool.sh").read_text(
        encoding="utf-8"
    )
    dagster = (REPOSITORY_ROOT / "ingestion/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )
    sorter = (REPOSITORY_ROOT / "ingestion/sorter/k8s/Dockerfile.sort-unsorted").read_text(
        encoding="utf-8"
    )

    assert "sha256sum --check --strict" in installer
    assert dagster.count("dev/install/install_exiftool.sh") == 1
    assert sorter.count("dev/install/install_exiftool.sh") == 1
    assert "dev/install/install_exiftool.sh" in DAGSTER_SOURCES.read_text(encoding="utf-8")
    assert "cpanm" not in sorter


def test_service_images_share_checksum_verified_aws_cli_installer() -> None:
    """Keep common AWS CLI v2 installation and staged build inputs in one owner."""

    installer = (REPOSITORY_ROOT / "dev/install/install_aws_cli.sh").read_text(
        encoding="utf-8"
    )
    dagster = (REPOSITORY_ROOT / "ingestion/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )
    sorter = (REPOSITORY_ROOT / "ingestion/sorter/k8s/Dockerfile.sort-unsorted").read_text(
        encoding="utf-8"
    )

    assert "sha256sum --check --strict" in installer
    assert dagster.count("dev/install/install_aws_cli.sh") == 1
    assert sorter.count("dev/install/install_aws_cli.sh") == 1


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


def _repository_imports(path: str) -> set[str]:
    """Return the repository files that one Python file imports, from a static walk.

    The walk also reads imports inside functions, so a list stages a module that only one
    lazy path imports. A name that resolves to no repository file is a third-party module.
    """
    package = PurePosixPath(path).parent.parts
    modules: set[str] = set()
    for node in ast.walk(ast.parse((REPOSITORY_ROOT / path).read_text(encoding="utf-8"))):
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
    failure-logging assets to some images, so they count as staged. The Dagster and sorter
    support lists stage whole script folders, and some of those scripts never run in the image,
    so this check reads catalog lists only.
    """
    entries = (REPOSITORY_ROOT / entry.sources_file).read_text(encoding="utf-8").split()
    if entry.component in _failure_logging_components():
        entries += subprocess.run(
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
    staged = {
        path.relative_to(REPOSITORY_ROOT).as_posix()
        for item in entries
        for path in (
            (REPOSITORY_ROOT / item).rglob("*.py")
            if item.endswith("/")
            else [REPOSITORY_ROOT / item]
        )
    }
    assert {
        (source, module)
        for source in staged - UNIMPORTED_PAYLOADS.get(entry.component, frozenset())
        if source.endswith(".py")
        for module in (_repository_imports(source) | _package_inits_with_code(source)) - staged
    } == set()


def test_every_cvat_image_names_a_source_list() -> None:
    """The CVAT builder stages only the catalog list, so a CVAT row without one is an error."""
    assert [
        entry.component
        for entry in load_native_image_catalog()
        if entry.family == "cvat" and entry.sources_file is None
    ] == []


def test_dagster_uses_rasterio_wheels_without_gdal_build_headers() -> None:
    """Keep the service image free of the unnecessary GDAL compiler package."""

    dagster = (REPOSITORY_ROOT / "ingestion/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )

    assert "gdal-bin" in dagster
    assert "libgdal-dev" not in dagster


def test_sorter_uses_checksum_verified_current_rclone_installer() -> None:
    """Keep the sorter independent from Debian's lagging rclone package."""

    installer = (REPOSITORY_ROOT / "dev/install/install_rclone.sh").read_text(encoding="utf-8")
    sorter = (REPOSITORY_ROOT / "ingestion/sorter/k8s/Dockerfile.sort-unsorted").read_text(
        encoding="utf-8"
    )

    assert "sha256sum --check --strict" in installer
    assert sorter.count("dev/install/install_rclone.sh") == 1
    assert "\n      rclone \\" not in sorter
    assert "RCLONE_VERSION" not in sorter


def test_make_discovers_every_nested_dockerfile() -> None:
    """Ensure the Hadolint pathspec equals the independently discovered tracked files."""

    make_result = subprocess.run(
        ["make", "--no-print-directory", "--silent", "-f", "-", "print-dockerfiles"],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
        text=True,
        input=(
            "include Makefile\n"
            ".PHONY: print-dockerfiles\n"
            "print-dockerfiles:\n"
            "\t@git ls-files -- $(DOCKERFILE_PATHS)\n"
        ),
    )
    tracked_result = subprocess.run(
        [
            "git",
            "ls-files",
        ],
        cwd=REPOSITORY_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    paths = set(make_result.stdout.splitlines())
    expected = {
        relative_path
        for relative_path in tracked_result.stdout.splitlines()
        if Path(relative_path).name.startswith("Dockerfile")
        and not relative_path.endswith(".dockerignore")
        and not relative_path.endswith(".patch")
    }

    assert paths == expected
    assert "ingestion/sorter/k8s/Dockerfile.sort-unsorted" in paths
    assert "notebooks/images/Dockerfile.yolo-jupyterhub" in paths
    assert "ingestion/sensors/k8s/Dockerfile.sensor-ingestion" in paths
    assert "map/k8s/Dockerfile.frontend.dockerignore" not in paths
    assert "splat/images/splat-trainer/Dockerfile.patch" not in paths


def test_dagster_workspace_scaffold_creates_moved_package_parents(tmp_path) -> None:
    """The real directory setup must permit package marker creation before COPY."""
    import shlex

    source = (REPOSITORY_ROOT / "ingestion/dagster/k8s/Dockerfile.dagster").read_text()
    instruction = next(
        line.removeprefix("RUN ")
        for line in source.replace("\\\n", " ").splitlines()
        if line.startswith("RUN mkdir -p /workspace/")
    )
    tokens = shlex.split(instruction)
    assert tokens[:2] == ["mkdir", "-p"] and "touch" in tokens
    for token in tokens:
        assert token in {"mkdir", "-p", "&&", "touch"} or token.startswith(
            ("/workspace/", "/var/lib/map-ingestion")
        )
    command = instruction.replace("/workspace/", str(tmp_path / "workspace") + "/")
    command = command.replace("/var/lib/map-ingestion", str(tmp_path / "state"))
    subprocess.run(["sh", "-c", command], check=True)
    assert (tmp_path / "workspace/map/postgres/__init__.py").is_file()
    assert (tmp_path / "workspace/common/config/__init__.py").is_file()
