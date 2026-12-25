"""Checks for the I360 MediaSDK processor image and its in-cluster build path."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile
from tests.support.shell_script_test_support import write_executable


REPO_ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = REPO_ROOT / "map" / "k8s" / "Dockerfile.i360-media-sdk"
BUILD_SCRIPT = REPO_ROOT / "map" / "scripts" / "build_i360_media_sdk_image_in_k8s.sh"


def test_i360_mediasdk_dockerfile_packages_sdk_adapter_and_models() -> None:
    """The processor image carries the Linux SDK, compiled stitcher, and Python adapter."""

    source = DOCKERFILE.read_text(encoding="utf-8")

    # MediaSDK 3.2 bundles CUDA 11.7 and supports Ubuntu 22.04 with GCC 11 only.
    assert source.count("FROM nvidia/cuda:11.7.1-runtime-ubuntu22.04@sha256:") == 2
    assert "-devel-" not in source
    assert "COPY sdk/i360-sdk.zip /tmp/i360-sdk.zip" in source
    assert "Linux_CameraSDK-2.1.1" not in source
    assert "'MediaSDK-*-linux-amd64.deb'" in source
    assert 'dpkg-deb -x "${deb}" /' in source
    assert "COPY --from=sdk /opt/ /opt/" in source
    assert "xargs -a /opt/insta360/mediasdk-depends.txt apt-get install" in source
    assert 'SetStabDataOutputPath(output_path + ".stab")' in source
    assert "-DMEDIASDK_ROOT=/opt/insta360/mediasdk" in source
    assert "/opt/insta360/bin/ins_mediasdk_stitcher" in source
    assert "MediaSDK libraries not found" in source
    assert "ingestion.media.i360_media_sdk_adapter" in source
    assert "common/config/__init__.py /opt/ihv/common/config/__init__.py" in source
    assert "common/io/file_hashes.py /opt/ihv/common/io/file_hashes.py" in source
    assert "common/io/json_helpers.py /opt/ihv/common/io/json_helpers.py" in source
    assert "i360_media_sdk_command.py" not in source
    assert "i360_media_sdk_adapter.py" in source
    assert "i360_metadata_attachment.py" in source
    assert "i360_metadata_attachment_contracts.py" in source
    assert "i360_metadata_attachment_decoder.py" in source
    assert "i360_metadata_attachment_encoder.py" in source
    assert "i360_stitch_validation.py" in source
    assert "i360_metadata_attachment_codec.py" not in source
    assert "COPY dev/install/install_exiftool.sh" in source
    assert "sourceforge.net" not in source
    assert "I360_MEDIASDK_MODEL_ROOT=/opt/insta360/mediasdk/bin/models/" in source


def test_i360_mediasdk_build_script_uses_cluster_image_build_contract() -> None:
    """The build helper follows the existing in-cluster Kaniko/Skopeo contract."""

    source = BUILD_SCRIPT.read_text(encoding="utf-8")

    assert (
        "I360_SDK_ZIP_PATH:=/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/"
        "Linux_CameraSDK-2.2.4_MediaSDK-3.2.0.zip" in source
    )
    assert 'unzip -t "${I360_SDK_ZIP_PATH}"' in source
    assert "Dockerfile.i360-media-sdk" in source
    assert "common/config/__init__.py" in source
    assert "common/io/file_hashes.py" in source
    assert "common/io/json_helpers.py" in source
    assert "i360_media_sdk_command.py" not in source
    assert "i360_media_sdk_adapter.py" in source
    assert "i360_metadata_attachment.py" in source
    assert "i360_metadata_attachment_contracts.py" in source
    assert "i360_metadata_attachment_decoder.py" in source
    assert "i360_metadata_attachment_encoder.py" in source
    assert "i360_stitch_validation.py" in source
    assert "i360_metadata_attachment_codec.py" not in source
    assert "dev/install/install_exiftool.sh" in source
    assert 'k8s_image_build_publish "${root}"' in source
    assert "export MAP_I360_STITCH_IMAGE=${immutable_image}" in source


# The builder starts these through bash functions, so BASH_ENV can stand in for the
# cluster, the registry, and the S3 upload without a PATH that the builder controls.
CLUSTER_STUBS = r"""
kubectl() {
    case "$*" in
    *"wait --for=condition=complete"*) printf 'complete:0\n' ;;
    *"wait --for=condition=failed"*) sleep 30 ;;
    *" apply -f "*) printf 'job.batch/stub created\n' ;;
    esac
}
bash() {
    if [[ "${1:-}" == */upload_buildctx_from_archive.sh ]]; then
        cp "$ARCHIVE_PATH" "$STUB_ARCHIVE_COPY"
        return 0
    fi
    command bash "$@"
}
python3() {
    if [[ "$*" == *k8s.images.gitlab_registry* ]]; then
        printf 'sha256:%064d\n' 0
        return 0
    fi
    command python3 "$@"
}
"""


# The vendor zip holds one folder with the MediaSDK tarball beside the CameraSDK tarballs.
SDK_PACKAGE = "Linux_CameraSDK-2.2.4_MediaSDK-3.2.0/MediaSDK-3.2.0-20261026-linux64.tar_1.gz"


def _fixture_sdk_zip(tmp_path: Path, *members: str) -> Path:
    """Write a small SDK zip that holds the named members."""

    sdk = tmp_path / "sdk.zip"
    with zipfile.ZipFile(sdk, "w") as archive:
        archive.writestr("Linux_CameraSDK-2.2.4_MediaSDK-3.2.0/readme.txt", "fixture SDK")
        for member in members:
            archive.writestr(member, "fixture package")
    return sdk


def test_build_rejects_a_zip_without_the_mediasdk_package(tmp_path: Path) -> None:
    """Stop before the upload when the zip holds no MediaSDK tarball."""

    sdk = _fixture_sdk_zip(
        tmp_path, "Linux_CameraSDK-2.2.4_MediaSDK-3.2.0/CameraSDK-2.2.4-linux-x86_64.tar_1.gz"
    )
    stubs = tmp_path / "stubs.bash"
    stubs.write_text(CLUSTER_STUBS, encoding="utf-8")
    uploaded = tmp_path / "uploaded.tgz"
    env = {
        **os.environ,
        "BASH_ENV": str(stubs),
        "I360_SDK_ZIP_PATH": str(sdk),
        "STUB_ARCHIVE_COPY": str(uploaded),
        "TAG": "20261224-test",
        "KUBECONFIG": os.devnull,
    }

    result = subprocess.run(
        ["bash", str(BUILD_SCRIPT)], env=env, capture_output=True, text=True, check=False
    )

    assert result.returncode == 2
    assert "holds no MediaSDK-*-linux64 tarball" in result.stderr
    assert not uploaded.exists()


def test_build_context_holds_every_dockerfile_source(tmp_path: Path) -> None:
    """Upload a context that holds each file the Dockerfile copies."""

    sdk = _fixture_sdk_zip(tmp_path, SDK_PACKAGE)
    stubs = tmp_path / "stubs.bash"
    stubs.write_text(CLUSTER_STUBS, encoding="utf-8")
    uploaded = tmp_path / "uploaded.tgz"
    env = {
        **os.environ,
        "BASH_ENV": str(stubs),
        "I360_SDK_ZIP_PATH": str(sdk),
        "STUB_ARCHIVE_COPY": str(uploaded),
        "TAG": "20261209-test",
        "KUBECONFIG": os.devnull,
    }

    result = subprocess.run(
        ["bash", str(BUILD_SCRIPT)], env=env, capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
    sources = [
        line.split()[1]
        for line in DOCKERFILE.read_text(encoding="utf-8").splitlines()
        # A COPY --from line copies from an earlier stage, not from the context.
        if line.startswith("COPY ") and not line.startswith("COPY --from=")
    ]
    with tarfile.open(uploaded) as context:
        staged = {name.removeprefix("./") for name in context.getnames()}
    assert sources and set(sources) <= staged
    assert "map/k8s/Dockerfile.i360-media-sdk" in staged
    assert "sdk/i360-sdk.zip" in staged
    image = "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/ihv-map-i360-media-sdk"
    assert f"export MAP_I360_STITCH_IMAGE={image}@sha256:{0:064d}\n" in result.stdout


def test_staged_mediasdk_adapter_executes_without_command_stage_dependency(tmp_path) -> None:
    """Run the packaged adapter with a fixture SDK from an isolated source tree."""

    package = tmp_path / "ingestion/media"
    package.mkdir(parents=True)
    shutil.copyfile(
        REPO_ROOT / "ingestion/media/i360_media_sdk_adapter.py",
        package / "i360_media_sdk_adapter.py",
    )
    executable = tmp_path / "fixture-sdk"
    write_executable(
        executable, f"#!{sys.executable}\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n"
    )
    env = os.environ.copy()
    env["PYTHONPATH"] = str(tmp_path)
    env.pop("I360_MEDIASDK_MODEL_ROOT", None)
    env.pop("I360_AI_STITCHING_MODEL", None)

    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-m",
            "ingestion.media.i360_media_sdk_adapter",
            "--input",
            "single.insv",
            "--output",
            "stitched.mp4",
            "--output-size",
            "7680x3840",
            "--stitch-type",
            "optflow",
            "--encoding",
            "h264",
            "--output-bitrate",
            "50000000",
            "--sdk-binary",
            str(executable),
        ],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    assert json.loads(result.stdout) == [
        "-inputs",
        "single.insv",
        "-output",
        "stitched.mp4",
        "-stitch_type",
        "optflow",
        "-output_size",
        "7680x3840",
        "-bitrate",
        "50000000",
    ]
