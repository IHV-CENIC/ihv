"""Shared support for split helper-script coverage tests."""

from __future__ import annotations

import json
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from tests.test_ihv_module_loaders import load_module_from_path, repo_path


REPO_ROOT = repo_path()
CHECK_RATIO_PATH = REPO_ROOT / "scripts" / "dev" / "check_k8s_resource_ratio.py"
NEXTCLOUD_SHARE_PATH = REPO_ROOT / "scripts" / "nextcloud_share.py"
LIST_NEXTCLOUD_PATH = REPO_ROOT / "scripts" / "list_nextcloud_share.py"
BUILD_I360_TABLE_PATH = REPO_ROOT / "scripts" / "ihv_sorter" / "build_i360_embedded_table.py"
MONITOR_TRAINER_BUILD_PATH = REPO_ROOT / "tmp" / "monitor_trainer_build.sh"
BUILD_IMAGES_PATH = REPO_ROOT / "splat" / "images" / "build_images_in_k8s.sh"
BUILD_PUSH_PATH = REPO_ROOT / "splat" / "images" / "build_push.sh"
COLMAP_RUNNER_PATH = REPO_ROOT / "splat" / "images" / "colmap-runner" / "run_colmap.sh"
CLI_UTILS_PATH = REPO_ROOT / "splat" / "scripts" / "cli_utils.py"
BLOCKS_PREFIXES_PATH = REPO_ROOT / "scripts" / "storage" / "blocks_prefixes.py"
EXTRACT_VIDEO_FRAMES_PATH = (
    REPO_ROOT / "splat" / "scripts" / "python" / "extract_video_frames.py"
)
PUSH_IMAGE_FROM_POD_SCRIPT_PATH = REPO_ROOT / "splat" / "scripts" / "push_image_from_pod.sh"
PUSH_IMAGE_FROM_POD_JOB_PATH = (
    REPO_ROOT / "splat" / "k8s" / "jobs" / "push-image-from-pod.job.yaml"
)
SCENE_ENV_PATH = REPO_ROOT / "splat" / "scripts" / "scene_env.sh"
SUBMIT_SCENE_MANIFEST_PATH = (
    REPO_ROOT / "splat" / "scripts" / "python" / "submit_scene_manifest.py"
)
TRAIN_RUNNER_PATH = REPO_ROOT / "splat" / "images" / "splat-trainer" / "run_train.sh"

DATASET_SUBDIRS = ("images", "images_2", "images_4", "images_8")


@dataclass(frozen=True)
class SplatTrainLayout:
    """Temporary filesystem layout used by the splat trainer shell tests."""

    root: Path
    fake_bin: Path
    images_dir: Path
    colmap_root: Path
    dataset_dir: Path


def shell_quote(value: str | Path) -> str:
    """Shell-quote a string or path for inline bash snippets."""

    return shlex.quote(str(value))


def write_executable(path: Path, lines: Sequence[str]) -> None:
    """Write a small executable shell stub used by the helper-script tests."""

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | 0o111)


def install_fake_rsync(bin_dir: Path) -> Path:
    """Install a fake rsync binary that copies the requested source tree into place."""

    fake_rsync = bin_dir / "rsync"
    write_executable(
        fake_rsync,
        [
            "#!/usr/bin/env bash",
            "set -euo pipefail",
            'args=("$@")',
            'src="${args[$(( $# - 2 ))]}"',
            'dst="${args[$(( $# - 1 ))]}"',
            'rm -rf "$dst"',
            'mkdir -p "$dst"',
            'cp -a "${src%/}/." "${dst%/}/"',
        ],
    )
    return fake_rsync


def install_fake_colmap(bin_dir: Path, *, registered_images: int = 7) -> Path:
    """Install a fake colmap binary that reports a configurable image count."""

    fake_colmap = bin_dir / "colmap"
    write_executable(
        fake_colmap,
        [
            "#!/usr/bin/env bash",
            "set -euo pipefail",
            'if [[ "${1:-}" == "model_analyzer" ]]; then',
            f"  echo 'Registered images: {registered_images}'",
            "  exit 0",
            "fi",
            "echo 'unexpected colmap invocation' >&2",
            "exit 99",
        ],
    )
    return fake_colmap


def build_frame_names(image_count: int) -> list[str]:
    """Build deterministic frame basenames for synthetic image fixtures."""

    return [f"frame_{index:05d}.JPG" for index in range(1, image_count + 1)]


def build_transforms_json(frame_names: Sequence[str]) -> str:
    """Build a minimal Nerfstudio transforms payload for the given frame list."""

    return json.dumps(
        {"frames": [{"file_path": f"images/{name}"} for name in frame_names]},
        indent=2,
    )


def build_splat_train_layout(root: Path, *, image_count: int) -> SplatTrainLayout:
    """Create the temporary directory layout used by the trainer shell tests."""

    fake_bin = root / "bin"
    fake_bin.mkdir()

    images_dir = root / "input" / "images"
    images_dir.mkdir(parents=True)
    for frame_name in build_frame_names(image_count):
        (images_dir / frame_name).write_bytes(b"jpg")

    colmap_root = root / "input" / "colmap"
    sparse_model = colmap_root / "sparse" / "0"
    sparse_model.mkdir(parents=True)
    (colmap_root / "database.db").write_bytes(b"db")
    (sparse_model / "dummy.txt").write_text("model", encoding="utf-8")

    return SplatTrainLayout(
        root=root,
        fake_bin=fake_bin,
        images_dir=images_dir,
        colmap_root=colmap_root,
        dataset_dir=root / "train" / "nerfstudio",
    )


def dataset_subdir_paths(layout: SplatTrainLayout) -> list[Path]:
    """Return the expected Nerfstudio dataset subdirectories for a test layout."""

    return [layout.dataset_dir / subdir for subdir in DATASET_SUBDIRS]


def build_dataset_mkdir_command(layout: SplatTrainLayout) -> str:
    """Build the shell command that creates the expected dataset directories."""

    quoted_dirs = " ".join(shell_quote(path) for path in dataset_subdir_paths(layout))
    return f"mkdir -p {quoted_dirs}"


def build_train_runtime_stubs(
    *,
    verbose: bool = False,
    include_stop_checkpoint_loop: bool = False,
) -> list[str]:
    """Build shell stub functions that isolate the trainer runtime under test."""

    log_body = "printf '%s\\n' \"$*\" >&2" if verbose else ":"
    stub_lines = [
        f"log() {{ {log_body}; }}",
        "timing_log() { :; }",
        "write_versions_json() { :; }",
        "start_checkpoint_loop() { :; }",
    ]
    if include_stop_checkpoint_loop:
        stub_lines.append("stop_checkpoint_loop() { :; }")
    stub_lines.extend(
        [
            "maybe_upload_s3() { :; }",
            "maybe_upload_logs_s3() { :; }",
            "cleanup_inputs() { :; }",
        ]
    )
    return stub_lines


def build_train_script(
    layout: SplatTrainLayout,
    *,
    runtime_lines: Sequence[str],
    skip_process_data: bool,
    stub_lines: Sequence[str] | None = None,
    extra_exports: Mapping[str, str | int] | None = None,
) -> str:
    """Assemble a bash script that sources the trainer entrypoint with test stubs."""

    exports: dict[str, str] = {
        "PATH": f"{layout.fake_bin}:/usr/bin:/bin",
        "METHOD": "nerfstudio",
        "SKIP_PROCESS_DATA": "1" if skip_process_data else "0",
        "WORK_DIR": str(layout.root),
        "IMAGES_DIR": str(layout.images_dir),
        "COLMAP_OUTPUT_DIR": str(layout.colmap_root),
        "NS_DATASET_DIR": str(layout.dataset_dir),
        "NS_OUTPUT_ROOT": str(layout.root / "out"),
        "S3_BUCKET": "demo",
        "S3_PREFIX_OUT": "out/",
        "UPLOAD_S3": "0",
    }
    if extra_exports is not None:
        exports.update({key: str(value) for key, value in extra_exports.items()})

    lines = [
        "set -euo pipefail",
        f"source {shell_quote(TRAIN_RUNNER_PATH)}",
        *(stub_lines if stub_lines is not None else build_train_runtime_stubs()),
        *runtime_lines,
    ]
    for key, value in exports.items():
        lines.append(f"export {key}={shell_quote(value)}")
    lines.append("run_nerfstudio")
    return "\n".join(lines) + "\n"


def run_train_script(script: str) -> subprocess.CompletedProcess[str]:
    """Execute a generated trainer shell script from the repository root."""

    return subprocess.run(
        ["bash", "-c", script],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )


CHECK_RATIO = load_module_from_path("test_check_ratio_module", CHECK_RATIO_PATH)
NEXTCLOUD_SHARE = load_module_from_path("test_nextcloud_share_module", NEXTCLOUD_SHARE_PATH)
LIST_NEXTCLOUD = load_module_from_path("test_list_nextcloud_module", LIST_NEXTCLOUD_PATH)
CLI_UTILS = load_module_from_path(
    "test_cli_utils_module",
    CLI_UTILS_PATH,
)
BLOCKS_PREFIXES = load_module_from_path(
    "test_blocks_prefixes_module",
    BLOCKS_PREFIXES_PATH,
)
EXTRACT_VIDEO_FRAMES = load_module_from_path(
    "test_extract_video_frames_module",
    EXTRACT_VIDEO_FRAMES_PATH,
)
SUBMIT_SCENE_MANIFEST = load_module_from_path(
    "test_submit_scene_manifest_module",
    SUBMIT_SCENE_MANIFEST_PATH,
)
