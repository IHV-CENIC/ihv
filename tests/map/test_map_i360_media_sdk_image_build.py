"""Static checks for the I360 MediaSDK processor image build path."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = REPO_ROOT / "map" / "k8s" / "Dockerfile.i360-media-sdk"
BUILD_SCRIPT = REPO_ROOT / "map" / "scripts" / "build_i360_media_sdk_image_in_k8s.sh"


def test_i360_mediasdk_dockerfile_packages_sdk_adapter_and_models() -> None:
    """The processor image carries the Linux SDK, compiled stitcher, and Python adapter."""

    source = DOCKERFILE.read_text(encoding="utf-8")

    assert "nvidia/cuda:11.7.1-devel-ubuntu22.04" in source
    assert "sdk/Linux_CameraSDK-2.1.1_MediaSDK-3.1.1.zip" in source
    assert "libMediaSDK-dev-*.deb" in source
    assert 'cp -R "${media_root}/models" /opt/insta360/mediasdk/models' in source
    assert 'g++ "${media_root}/example/main.cc"' in source
    assert 'SetStabDataOutputPath(output_path + ".stab")' in source
    assert "-o /usr/local/bin/ins_mediasdk_stitcher" in source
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
    assert "EXIFTOOL_VERSION=13.59" in source
    assert "I360_MEDIASDK_MODEL_ROOT=/opt/insta360/mediasdk/models" in source


def test_i360_mediasdk_build_script_uses_cluster_image_build_contract() -> None:
    """The build helper follows the existing in-cluster Kaniko/Skopeo contract."""

    source = BUILD_SCRIPT.read_text(encoding="utf-8")

    assert "I360_SDK_ZIP_PATH:=/Volumes/ihv-s3/IHV_UPLOAD/_misc/sdk/" in source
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
    assert ('cp "${root}/${source_path}" "${tmpdir}/context/${source_path}"') in source
    assert "upload_buildctx_from_archive.sh" in source
    assert "k8s_image_render_archive_job" in source
    assert "k8s_image_registry_digest" in source
    assert "export MAP_I360_STITCH_IMAGE=${immutable_image}" in source


def test_staged_mediasdk_adapter_executes_without_command_stage_dependency(tmp_path) -> None:
    """Run the packaged adapter with a fixture SDK from an isolated source tree."""

    package = tmp_path / "ingestion/media"
    package.mkdir(parents=True)
    shutil.copyfile(
        REPO_ROOT / "ingestion/media/i360_media_sdk_adapter.py",
        package / "i360_media_sdk_adapter.py",
    )
    executable = tmp_path / "fixture-sdk"
    executable.write_text(
        f"#!{sys.executable}\nimport json,sys\nprint(json.dumps(sys.argv[1:]))\n",
        encoding="utf-8",
    )
    executable.chmod(0o755)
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
