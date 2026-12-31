"""Regression coverage for container builds, installers, and publication paths."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from dev.tools import check_exiftool_pin
from tests.support.shell_script_test_support import write_executable

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


DAGSTER_SOURCES = REPOSITORY_ROOT / "ingestion/deploy/dagster/k8s/dagster-sources.list"
EXIFTOOL_INSTALLER = REPOSITORY_ROOT / "dev/install/install_exiftool.sh"
# Each shared installer holds its own pin, so an update changes one file. The value names the
# tools whose calls a stub records, so a refusal test can prove that nothing was downloaded.
SHARED_INSTALLERS = {
    "install_aws_cli.sh": ("curl",),
    "install_exiftool.sh": ("curl",),
    "install_npm.sh": ("npm",),
    "install_rclone.sh": ("curl",),
}
# The images that run each installer. A Dockerfile outside these sets that repeats a pin as an
# ARG must repeat it exactly. The Splat trainer does, because its context cannot reach
# dev/install/.
INSTALLER_DOCKERFILES = {
    "install_aws_cli.sh": {
        "ingestion/deploy/dagster/k8s/Dockerfile.dagster",
        "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted",
        "splat/images/colmap-runner/Dockerfile",
    },
    "install_exiftool.sh": {
        "ingestion/deploy/dagster/k8s/Dockerfile.dagster",
        "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted",
        "k8s/ci/Dockerfile.ci-check",
        "map/k8s/Dockerfile.i360-media-sdk",
    },
    "install_npm.sh": {"map/k8s/Dockerfile.better-auth", "map/k8s/Dockerfile.frontend"},
    "install_rclone.sh": {"ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"},
}
_INSTALLER_PIN = re.compile(r"^([a-z0-9_]+_(?:version|sha256))=(\S+)$", re.MULTILINE)


def _installer_pins(name: str) -> dict[str, str]:
    """Return the version and SHA-256 lines that one shared installer sets."""

    text = (REPOSITORY_ROOT / "dev/install" / name).read_text(encoding="utf-8")
    found = _INSTALLER_PIN.findall(text)
    assert len(found) == len(dict(found)), f"{name} sets a pin twice"
    return dict(found)


def _tracked_dockerfiles() -> list[str]:
    """Return the tracked Dockerfiles outside temporary task folders."""

    listed = subprocess.run(
        ["git", "ls-files", "*Dockerfile*", ":!tmp/**"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    return [path for path in listed if Path(path).name.startswith("Dockerfile")]


def test_dagster_copies_the_operator_cli_batch_transport() -> None:
    """Keep context-only CLI imports consistent with the final image filesystem."""
    source = (REPOSITORY_ROOT / "ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text()
    staged = DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    assert {"ingestion/kubernetes/kubectl_batch_api.py", "common/io/kubectl.py"} <= set(staged)
    for directory in ("common", "k8s"):
        assert f"COPY {directory}/ /workspace/{directory}/" in source


def test_cvat_operator_checks_use_the_shared_curl_image_owner() -> None:
    """Keep CVAT smoke Pods on one immutable curl image default."""

    for relative_path in (
        "vision/cvat/scripts/activate_cvat_yolo26_model.sh",
        "vision/cvat/scripts/check_cvat.sh",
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
    assert '"${wait_job_helper}"' in source


@pytest.mark.parametrize(
    "relative_path",
    (
        "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted",
        "ingestion/deploy/dagster/k8s/Dockerfile.dagster",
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

    source = (REPOSITORY_ROOT / "vision/k8s/sam3-mirror-job.yaml").read_text(encoding="utf-8")

    assert "initContainers:\n        - name: download" in source
    assert "containers:\n        - name: mirror" in source
    assert "awscli==" not in source


def test_service_images_share_checksum_verified_exiftool_installer() -> None:
    """Keep the ExifTool download on sources that keep every production release."""

    installer = EXIFTOOL_INSTALLER.read_text(encoding="utf-8")

    assert "sha256sum --check --strict" in installer
    # SourceForge and exiftool.org keep only recent releases, so the pin comes from CPAN, with
    # BackPAN as the permanent archive of every CPAN release.
    assert "https://cpan.metacpan.org/authors/id/E/EX/EXIFTOOL/" in installer
    assert "https://backpan.perl.org/authors/id/E/EX/EXIFTOOL/" in installer
    assert "sourceforge.net" not in installer
    check_exiftool_pin.read_pin(installer)
    assert "dev/install/install_exiftool.sh" in DAGSTER_SOURCES.read_text(encoding="utf-8")
    assert "cpanm" not in (
        REPOSITORY_ROOT / "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"
    ).read_text(encoding="utf-8")


def test_dockerfiles_run_shared_installers_without_repeating_their_pins() -> None:
    """Keep each third-party tool pin in its installer, not in the Dockerfiles that use it."""

    users: dict[str, set[str]] = {name: set() for name in SHARED_INSTALLERS}
    for relative_path in _tracked_dockerfiles():
        dockerfile = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")
        for name in SHARED_INSTALLERS:
            pins = _installer_pins(name)
            if f"COPY dev/install/{name} /usr/local/src/{name}\n" in dockerfile:
                users[name].add(relative_path)
                run_step = (
                    f"RUN sh /usr/local/src/{name} \\\n    && rm -f /usr/local/src/{name}\n"
                )
                assert dockerfile.count(run_step) == 1, (relative_path, name)
                for variable in pins:
                    assert f"ARG {variable.upper()}=" not in dockerfile, (
                        relative_path,
                        variable,
                    )
            for variable, value in pins.items():
                for copied in re.findall(rf"^ARG {variable.upper()}=(\S+)$", dockerfile, re.M):
                    assert copied == value, (relative_path, variable)

    assert users == INSTALLER_DOCKERFILES


@pytest.mark.parametrize(("name", "tools"), sorted(SHARED_INSTALLERS.items()))
def test_shared_installers_refuse_arguments_before_any_download(
    tmp_path: Path, name: str, tools: tuple[str, ...]
) -> None:
    """A build that still passes a version must stop, because the installer owns the pin."""

    stub_bin = tmp_path / "bin"
    stub_bin.mkdir()
    calls = tmp_path / "tool-calls"
    for tool in tools:
        stub = stub_bin / tool
        write_executable(stub, f'#!/bin/sh\necho "$0 $@" >> "{calls}"\nexit 1\n')

    result = subprocess.run(
        ["/bin/sh", str(REPOSITORY_ROOT / "dev/install" / name), "1.0", "0" * 64],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        env={"PATH": f"{stub_bin}:/usr/bin:/bin"},
    )

    assert result.returncode == 2, result.stderr
    assert "takes no arguments" in result.stderr
    assert not calls.exists()
    assert _installer_pins(name)


def test_service_images_share_checksum_verified_aws_cli_installer() -> None:
    """Keep the AWS CLI v2 download and its staged build inputs in one owner."""

    installer = (REPOSITORY_ROOT / "dev/install/install_aws_cli.sh").read_text(
        encoding="utf-8"
    )
    colmap_stager = (REPOSITORY_ROOT / "splat/scripts/stage_colmap_context.sh").read_text(
        encoding="utf-8"
    )
    trainer = (REPOSITORY_ROOT / "splat/images/splat-trainer/Dockerfile").read_text(
        encoding="utf-8"
    )

    assert "sha256sum --check --strict" in installer
    # The COLMAP base can already hold an AWS CLI, so the installer replaces it in place.
    assert '"${source_path}/install" --update' in installer
    assert "dev/install/install_aws_cli.sh" in colmap_stager
    # The trainer builds from its own folder, so it repeats the pin. The rule above keeps the
    # repeated values equal to the installer's.
    assert "ARG AWS_CLI_VERSION=" in trainer


def test_dagster_uses_rasterio_wheels_without_gdal_build_headers() -> None:
    """Keep the service image free of the unnecessary GDAL compiler package."""

    dagster = (REPOSITORY_ROOT / "ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text(
        encoding="utf-8"
    )

    assert "gdal-bin" in dagster
    assert "libgdal-dev" not in dagster


def test_sorter_uses_checksum_verified_current_rclone_installer() -> None:
    """Keep the sorter independent from Debian's lagging rclone package."""

    installer = (REPOSITORY_ROOT / "dev/install/install_rclone.sh").read_text(encoding="utf-8")
    sorter = (
        REPOSITORY_ROOT / "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted"
    ).read_text(encoding="utf-8")

    assert "sha256sum --check --strict" in installer
    assert sorter.count("dev/install/install_rclone.sh") == 1
    assert "\n      rclone \\" not in sorter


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
    assert "ingestion/deploy/sorter/k8s/Dockerfile.sort-unsorted" in paths
    assert "notebooks/images/Dockerfile.yolo-jupyterhub" in paths
    assert "ingestion/sensors/k8s/Dockerfile.sensor-ingestion" in paths
    assert "map/k8s/Dockerfile.frontend.dockerignore" not in paths
    assert "splat/images/splat-trainer/Dockerfile.patch" not in paths


def test_dagster_workspace_scaffold_creates_moved_package_parents(tmp_path) -> None:
    """The real directory setup must permit package marker creation before COPY."""
    import shlex

    source = (REPOSITORY_ROOT / "ingestion/deploy/dagster/k8s/Dockerfile.dagster").read_text()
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
    assert not (tmp_path / "workspace/map").exists()
    assert (tmp_path / "workspace/common/config/__init__.py").is_file()
