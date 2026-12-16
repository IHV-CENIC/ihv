"""Regression coverage for container builds, installers, and publication paths."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

from dev.tools import check_exiftool_pin


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


DAGSTER_SOURCES = REPOSITORY_ROOT / "ingestion/dagster/k8s/dagster-sources.list"
EXIFTOOL_INSTALLER = REPOSITORY_ROOT / "dev/install/install_exiftool.sh"
EXIFTOOL_IMAGE_DOCKERFILES = (
    "ingestion/dagster/k8s/Dockerfile.dagster",
    "ingestion/sorter/k8s/Dockerfile.sort-unsorted",
    "map/k8s/Dockerfile.i360-media-sdk",
)
EXIFTOOL_COPY_STEP = (
    "COPY dev/install/install_exiftool.sh /usr/local/src/install_exiftool.sh\n"
)
EXIFTOOL_RUN_STEP = (
    "RUN sh /usr/local/src/install_exiftool.sh \\\n"
    "    && rm -f /usr/local/src/install_exiftool.sh\n"
)


def test_dagster_copies_the_operator_cli_batch_transport() -> None:
    """Keep context-only CLI imports consistent with the final image filesystem."""
    source = (REPOSITORY_ROOT / "ingestion/dagster/k8s/Dockerfile.dagster").read_text()
    staged = DAGSTER_SOURCES.read_text(encoding="utf-8").splitlines()
    assert {"ingestion/kubernetes/kubectl_batch_api.py", "common/io/kubectl.py"} <= set(staged)
    for directory in ("common", "k8s"):
        assert f"COPY {directory}/ /workspace/{directory}/" in source


def test_cvat_operator_checks_use_the_shared_curl_image_owner() -> None:
    """Keep CVAT smoke Pods on one immutable curl image default."""

    for relative_path in (
        "vision/scripts/activate_cvat_yolo26_model.sh",
        "vision/scripts/check_cvat.sh",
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

    source = (REPOSITORY_ROOT / "vision/k8s/sam3-mirror-job.yaml").read_text(encoding="utf-8")

    assert "initContainers:\n        - name: download" in source
    assert "containers:\n        - name: mirror" in source
    assert "awscli==" not in source


def test_service_images_share_checksum_verified_exiftool_installer() -> None:
    """Keep the ExifTool pin, download, and installation in one repo-level owner."""

    installer = EXIFTOOL_INSTALLER.read_text(encoding="utf-8")

    assert "sha256sum --check --strict" in installer
    # SourceForge and exiftool.org keep only recent releases, so the pin comes from CPAN, with
    # BackPAN as the permanent archive of every CPAN release.
    assert "https://cpan.metacpan.org/authors/id/E/EX/EXIFTOOL/" in installer
    assert "https://backpan.perl.org/authors/id/E/EX/EXIFTOOL/" in installer
    assert "sourceforge.net" not in installer
    # The installer sets the one pin, so an update changes one file.
    check_exiftool_pin.read_pin(installer)
    for relative_path in EXIFTOOL_IMAGE_DOCKERFILES:
        dockerfile = (REPOSITORY_ROOT / relative_path).read_text(encoding="utf-8")
        assert dockerfile.count(EXIFTOOL_COPY_STEP) == 1, relative_path
        assert dockerfile.count(EXIFTOOL_RUN_STEP) == 1, relative_path
        assert "EXIFTOOL_" not in dockerfile, relative_path
    assert "dev/install/install_exiftool.sh" in DAGSTER_SOURCES.read_text(encoding="utf-8")
    assert "cpanm" not in (REPOSITORY_ROOT / EXIFTOOL_IMAGE_DOCKERFILES[1]).read_text(
        encoding="utf-8"
    )


def test_exiftool_installer_refuses_arguments_before_any_download(tmp_path: Path) -> None:
    """A build that still passes a version must stop, because the installer owns the pin."""

    stub_bin = tmp_path / "bin"
    stub_bin.mkdir()
    curl_calls = tmp_path / "curl-calls"
    curl = stub_bin / "curl"
    curl.write_text(f'#!/bin/sh\necho "$@" >> "{curl_calls}"\nexit 1\n', encoding="utf-8")
    curl.chmod(0o755)

    result = subprocess.run(
        ["/bin/sh", str(EXIFTOOL_INSTALLER), "13.59", "0" * 64],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        env={"PATH": f"{stub_bin}:/usr/bin:/bin"},
    )

    assert result.returncode == 2
    assert "takes no arguments" in result.stderr
    assert not curl_calls.exists()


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
    assert not (tmp_path / "workspace/map").exists()
    assert (tmp_path / "workspace/common/config/__init__.py").is_file()
