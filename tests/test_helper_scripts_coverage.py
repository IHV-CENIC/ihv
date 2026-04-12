"""Coverage-focused tests for helper scripts."""

from __future__ import annotations

import csv
import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tests.ihv_test_support import load_module_from_path, repo_path


REPO_ROOT = repo_path()
CHECK_RATIO_PATH = REPO_ROOT / "scripts" / "check_k8s_resource_ratio.py"
NEXTCLOUD_SHARE_PATH = REPO_ROOT / "scripts" / "nextcloud_share.py"
LIST_NEXTCLOUD_PATH = REPO_ROOT / "scripts" / "list_nextcloud_share.py"
BUILD_I360_TABLE_PATH = REPO_ROOT / "scripts" / "build_i360_embedded_table.py"
MONITOR_TRAINER_BUILD_PATH = REPO_ROOT / "tmp" / "monitor_trainer_build.sh"
BUILD_IMAGES_PATH = REPO_ROOT / "splat" / "images" / "build_images_in_k8s.sh"
BUILD_PUSH_PATH = REPO_ROOT / "splat" / "images" / "build_push.sh"
COLMAP_RUNNER_PATH = REPO_ROOT / "splat" / "images" / "colmap-runner" / "run_colmap.sh"
SCENE_ENV_PATH = REPO_ROOT / "splat" / "scripts" / "scene_env.sh"
TRAIN_RUNNER_PATH = REPO_ROOT / "splat" / "images" / "splat-trainer" / "run_train.sh"


CHECK_RATIO = load_module_from_path("test_check_ratio_module", CHECK_RATIO_PATH)
NEXTCLOUD_SHARE = load_module_from_path("test_nextcloud_share_module", NEXTCLOUD_SHARE_PATH)
LIST_NEXTCLOUD = load_module_from_path("test_list_nextcloud_module", LIST_NEXTCLOUD_PATH)


class HelperScriptCoverageTests(unittest.TestCase):
    def test_build_i360_embedded_table_generates_expected_rows(self) -> None:
        class NonClosingStringIO(io.StringIO):
            def close(self) -> None:
                self.seek(0)

        input_payloads = {
            "VID_20260107_120100_00_023.exiftool.embedded.txt": (
                "---- File ----\n"
                "File Name : demo.mp4\n"
                "Create Date : 2026:01:07 12:01:00+00:00\n"
                "---- Insta360 ----\n"
                "GPS Latitude : 35 deg 00' 00.00\" N\n"
                "Accelerometer : 0.1 0.2 0.3\n"
                "Unknown 02 : Binary data 12 bytes\n"
            ),
            "VID_20260107_120100_00_022.exiftool.embedded.txt": (
                "---- Track 1 ----\n"
                "Video Frame Rate : 29.97\n"
                "Track Layer : 1\n"
                "Compressor Name : H.264\n"
            ),
        }
        output_buffer = NonClosingStringIO()

        def fake_open(
            path_obj: Path,
            mode: str = "r",
            buffering: int = -1,
            encoding: str | None = None,
            errors: str | None = None,
            newline: str | None = None,
        ):
            del buffering, encoding, errors, newline
            path_name = Path(path_obj).name
            if "r" in mode and path_name in input_payloads:
                return io.StringIO(input_payloads[path_name])
            if "w" in mode and path_name == "I360_EMBEDDED.csv":
                output_buffer.seek(0)
                output_buffer.truncate(0)
                return output_buffer
            raise FileNotFoundError(path_obj)

        stdout = io.StringIO()
        with patch("pathlib.Path.open", new=fake_open), redirect_stdout(stdout):
            module = load_module_from_path("test_build_i360_module", BUILD_I360_TABLE_PATH)

        rows = list(csv.DictReader(io.StringIO(output_buffer.getvalue()), delimiter="|"))
        rows_by_name = {row["field_name"]: row for row in rows}

        self.assertIn("GPS Latitude", rows_by_name)
        self.assertEqual(rows_by_name["GPS Latitude"]["category"], "GPS telemetry")
        self.assertEqual(rows_by_name["Accelerometer"]["scope"], "per-frame")
        self.assertEqual(
            rows_by_name["Unknown 02"]["generic_format"],
            "Binary blob descriptor string",
        )
        self.assertEqual(
            module.infer_description("Track Layer"),
            "QuickTime track-level header field.",
        )
        self.assertEqual(module.infer_scope("Custom", 150), "per-frame")
        self.assertEqual(module.infer_category("Model", "System"), "File system")
        self.assertIn("WROTE", stdout.getvalue())

    def test_build_i360_embedded_table_helper_branches_cover_remaining_formats(self) -> None:
        module = load_module_from_path(
            "test_build_i360_branches_module",
            BUILD_I360_TABLE_PATH,
        )

        self.assertEqual(module.infer_scope("Other", 2), "header")
        self.assertEqual(module.infer_category("Field", "QuickTime"), "Container header")
        self.assertEqual(module.infer_category("Field", "UserData"), "Container header")
        self.assertEqual(module.infer_category("Field", "ExifTool"), "Extraction metadata")
        self.assertEqual(module.infer_category("Field", "Elsewhere"), "Other")
        self.assertEqual(
            module.infer_format("GPS Date/Time", "2026:01:07 12:01:00.0Z"),
            "UTC datetime with fractional seconds (YYYY:MM:DD HH:MM:SS.sZ)",
        )
        self.assertEqual(
            module.infer_format("Clip Duration", "00:00:02"),
            "Duration (H:MM:SS or seconds with unit)",
        )
        self.assertEqual(module.infer_format("Track Layer", "1"), "Integer")
        self.assertEqual(module.infer_format("Exposure Time", "1/60"), "Fraction (1/N)")
        self.assertEqual(
            module.infer_format("Matrix Structure", "1 0 0"),
            "Space-separated numeric vector",
        )
        self.assertEqual(module.infer_format("Battery", "80%"), "Percentage string")
        self.assertEqual(module.infer_format("Numeric", "12.5"), "Numeric (int/float)")
        self.assertEqual(module.infer_format("Comment", "free text"), "Free text")
        self.assertEqual(
            module.infer_description("Unknown 99"),
            "Unidentified metadata atom/tag reported by ExifTool.",
        )
        self.assertEqual(
            module.infer_description("Media Duration"),
            "QuickTime media-level header field.",
        )
        self.assertEqual(
            module.infer_description("Audio Channels"),
            "Audio stream descriptor field.",
        )
        self.assertEqual(
            module.infer_description("Image Width"),
            "Video frame dimension descriptor.",
        )
        self.assertEqual(
            module.infer_description("Major Brand"),
            "Container compatibility branding field.",
        )
        self.assertEqual(
            module.infer_description("Create Date"),
            "Container-level creation/modification timestamp.",
        )
        self.assertEqual(
            module.infer_description("Compressor ID"),
            "Codec/compressor identifier field.",
        )
        self.assertEqual(
            module.infer_description("Something Else"),
            "Metadata field extracted from container or embedded telemetry.",
        )

    def test_check_k8s_resource_ratio_helpers_and_main(self) -> None:
        self.assertEqual(CHECK_RATIO.parse_cpu_to_millicores("500m"), 500.0)
        self.assertEqual(CHECK_RATIO.parse_cpu_to_millicores("2"), 2000.0)
        self.assertEqual(CHECK_RATIO.parse_mem_to_mib("512Mi"), 512.0)
        self.assertEqual(CHECK_RATIO.parse_mem_to_mib("2Gi"), 2048.0)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest_dir = root / "k8s"
            manifest_dir.mkdir()
            (manifest_dir / "job.yaml").write_text(
                "resources:\n"
                "  requests:\n"
                "    cpu: 100m\n"
                "    memory: 128Mi\n"
                "  limits:\n"
                "    cpu: 500m\n"
                "    memory: 512Mi\n",
                encoding="utf-8",
            )

            resolved_root = root.resolve()
            violations = CHECK_RATIO.find_ratio_violations(resolved_root, 1.2, ["k8s"])

            stdout = io.StringIO()
            with (
                patch.object(
                    sys,
                    "argv",
                    ["check", "--root", str(resolved_root), "--manifest-dir", "k8s"],
                ),
                redirect_stdout(stdout),
            ):
                exit_code = CHECK_RATIO.main()

        self.assertEqual(len(violations), 1)
        self.assertIn("cpu 100m->500m", violations[0])
        self.assertEqual(exit_code, 1)
        self.assertIn("-- total violations: 1", stdout.getvalue())

    def test_monitor_trainer_build_exits_on_failed_job(self) -> None:
        kubectl_output = ""
        sleep_was_called = False
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_root = Path(temp_dir)
            bin_dir = temp_root / "bin"
            bin_dir.mkdir()
            kubectl_log = temp_root / "kubectl.log"
            sleep_log = temp_root / "sleep.log"

            fake_kubectl = bin_dir / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f'printf \'%s|%s\\n\' "$PWD" "$*" >> "{kubectl_log}"',
                        'job_name="$5"',
                        'jsonpath="$7"',
                        'case "${job_name}:${jsonpath}" in',
                        "  base-job:jsonpath={.status.active}) echo 0 ;;",
                        "  base-job:jsonpath={.status.succeeded}) echo 0 ;;",
                        "  base-job:jsonpath={.status.failed}) echo 1 ;;",
                        "  train-job:jsonpath={.status.active}) echo 1 ;;",
                        "  train-job:jsonpath={.status.succeeded}) echo 0 ;;",
                        "  train-job:jsonpath={.status.failed}) echo 0 ;;",
                        '  *) echo "unexpected kubectl call: $*" >&2; exit 99 ;;',
                        "esac",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            fake_sleep = bin_dir / "sleep"
            fake_sleep.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f'printf \'%s|%s\\n\' "$PWD" "$*" >> "{sleep_log}"',
                        "exit 88",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_sleep.chmod(fake_sleep.stat().st_mode | 0o111)

            result = subprocess.run(
                ["bash", str(MONITOR_TRAINER_BUILD_PATH)],
                cwd=REPO_ROOT,
                env={
                    "PATH": f"{bin_dir}:/usr/bin:/bin",
                    "BASE_JOB": "base-job",
                    "TRAIN_JOB": "train-job",
                    "K8S_NAMESPACE": "ihv-cenic",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            kubectl_output = kubectl_log.read_text(encoding="utf-8")
            sleep_was_called = sleep_log.exists()

        self.assertEqual(result.returncode, 1)
        self.assertIn("Monitoring base-job and train-job", result.stderr)
        self.assertIn("Base job failed: 0/0/1", result.stderr)
        self.assertIn("base=0/0/1 train=1/0/0", result.stdout)
        self.assertTrue(kubectl_output.strip())
        self.assertFalse(sleep_was_called)

    def test_build_images_in_k8s_wires_gitlab_token_secret_for_clone_auth(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            capture_dir = root / "captures"
            capture_dir.mkdir()
            bash_bin = (
                "/opt/homebrew/bin/bash" if Path("/opt/homebrew/bin/bash").exists() else "bash"
            )

            fake_kubectl = fake_bin / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'capture_dir="${FAKE_CAPTURE_DIR:?}"',
                        "if [[ \"${1:-}\" != '-n' ]]; then",
                        "  echo 'unexpected kubectl namespace args' >&2",
                        "  exit 99",
                        "fi",
                        "shift 2",
                        "if [[ \"${1:-}\" != 'apply' ]]; then",
                        "  echo 'unexpected kubectl command' >&2",
                        "  exit 99",
                        "fi",
                        "shift",
                        'while [[ "${1:-}" == --* ]]; do',
                        "  shift",
                        "done",
                        "if [[ \"${1:-}\" != '-f' ]]; then",
                        "  echo 'missing -f flag' >&2",
                        "  exit 99",
                        "fi",
                        "shift",
                        'src="${1:?missing rendered yaml path}"',
                        'cp "${src}" "${capture_dir}/$(basename "${src}")"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_CAPTURE_DIR": str(capture_dir),
                    "K8S_NAMESPACE": "ihv-cenic",
                    "REGISTRY_REPO": "gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv",
                    "GIT_CLONE_SECRET_NAME": "gitlab-git-token",
                    "BUILD_COLMAP": "1",
                    "BUILD_TRAIN": "1",
                    "WAIT_FOR_COMPLETION": "0",
                    "KUBECTL_VALIDATE": "false",
                    "TAG": "token-test",
                }
            )

            result = subprocess.run(
                [bash_bin, str(BUILD_IMAGES_PATH)],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)

            train_base_yaml = (capture_dir / "build-train-base.yaml").read_text(
                encoding="utf-8"
            )
            train_yaml = (capture_dir / "build-train.yaml").read_text(encoding="utf-8")
            colmap_yaml = (capture_dir / "build-colmap.yaml").read_text(encoding="utf-8")

            expected_clone_url = "https://gitlab.nrp-nautilus.io/ihv-cenic/ihv.git"
            expected_skopeo_image = "quay.io/skopeo/stable:v1.21.0"

            self.assertIn(f'value: "{expected_clone_url}"', train_base_yaml)
            self.assertIn(f'value: "{expected_clone_url}"', train_yaml)
            self.assertIn(f'value: "{expected_clone_url}"', colmap_yaml)
            self.assertIn("name: GIT_USERNAME", train_base_yaml)
            self.assertIn("name: GIT_PASSWORD", train_base_yaml)
            self.assertIn("name: gitlab-git-token", train_base_yaml)
            self.assertIn("key: username", train_base_yaml)
            self.assertIn("key: password", train_base_yaml)
            self.assertIn("name: GIT_USERNAME", train_yaml)
            self.assertIn("name: GIT_PASSWORD", train_yaml)
            self.assertIn("name: gitlab-git-token", train_yaml)
            self.assertIn(f"image: {expected_skopeo_image}", train_yaml)
            self.assertIn(" --tarPath=/workspace/image.tar", train_yaml)
            self.assertIn(" --no-push", train_yaml)
            self.assertIn("docker-archive:/workspace/image.tar:", train_yaml)
            self.assertIn("docker://", train_yaml)
            self.assertIn(f"image: {expected_skopeo_image}", colmap_yaml)
            self.assertIn(" --tarPath=/workspace/image.tar", colmap_yaml)
            self.assertIn(" --no-push", colmap_yaml)
            self.assertIn("docker-archive:/workspace/image.tar:", colmap_yaml)
            self.assertIn("docker://", colmap_yaml)

    def test_build_push_uses_splat_registry_env_fallbacks_for_login(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            capture_dir = root / "captures"
            capture_dir.mkdir()

            fake_docker = fake_bin / "docker"
            fake_docker.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'capture_dir="${FAKE_CAPTURE_DIR:?}"',
                        'printf \'%s\n\' "$*" >> "${capture_dir}/docker-calls.txt"',
                        "if [[ \"${1:-}\" == 'login' ]]; then",
                        "  cat >/dev/null",
                        "fi",
                    ]
                )
                + "\nexit 0\n",
                encoding="utf-8",
            )
            fake_docker.chmod(fake_docker.stat().st_mode | 0o111)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_CAPTURE_DIR": str(capture_dir),
                    "SPLAT_REGISTRY_REPO": "gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv",
                    "SPLAT_REGISTRY_HOST": "gitlab-registry.nrp-nautilus.io",
                    "SPLAT_REGISTRY_USERNAME": "ihv-cenic",
                    "SPLAT_REGISTRY_PASSWORD": "token-value",
                    "PUSH": "1",
                    "TAG": "token-test",
                }
            )

            result = subprocess.run(
                ["bash", str(BUILD_PUSH_PATH)],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)

            docker_calls = (capture_dir / "docker-calls.txt").read_text(encoding="utf-8")
            self.assertIn(
                "login gitlab-registry.nrp-nautilus.io -u ihv-cenic --password-stdin",
                docker_calls,
            )
            self.assertIn(
                "push gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/colmap-runner:token-test",
                docker_calls,
            )
            self.assertIn(
                (
                    "push gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/"
                    "splat-trainer-base:token-test"
                ),
                docker_calls,
            )
            self.assertIn(
                "push gitlab-registry.nrp-nautilus.io/ihv-cenic/ihv/splat-trainer:token-test",
                docker_calls,
            )

    def test_colmap_s3_sync_down_clears_stale_images_before_sync(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            source_dir = root / "source"
            source_dir.mkdir()
            (source_dir / "fresh.JPG").write_bytes(b"jpg")

            images_dir = root / "images"
            images_dir.mkdir()
            (images_dir / "stale.TIF").write_bytes(b"stale")

            fake_aws = fake_bin / "aws"
            fake_aws.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "if [[ \"${1:-}\" != 's3' || \"${2:-}\" != 'sync' ]]; then",
                        "  echo 'unexpected aws invocation' >&2",
                        "  exit 99",
                        "fi",
                        'src="$3"',
                        'dst="$4"',
                        'mkdir -p "$dst"',
                        'cp -a "${FAKE_S3_SRC_DIR%/}/." "${dst%/}/"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_aws.chmod(fake_aws.stat().st_mode | 0o111)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "source '" + str(COLMAP_RUNNER_PATH) + "'\n"
                    "timing_log() { :; }\n"
                    "export S3_BUCKET=demo-bucket\n"
                    "export S3_PREFIX_IN=prefix/\n"
                    "export IMAGES_DIR='" + str(images_dir) + "'\n"
                    "export FAKE_S3_SRC_DIR='" + str(source_dir) + "'\n"
                    "s3_sync_down\n",
                ],
                cwd=REPO_ROOT,
                env={
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            staged_files = sorted(p.name for p in images_dir.iterdir())

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(staged_files, ["fresh.JPG"])

    def test_run_train_rebuilds_dataset_when_marker_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            fake_rsync = fake_bin / "rsync"
            fake_rsync.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'args=("$@")',
                        'src="${args[$(( $# - 2 ))]}"',
                        'dst="${args[$(( $# - 1 ))]}"',
                        'rm -rf "$dst"',
                        'mkdir -p "$dst"',
                        'cp -a "${src%/}/." "${dst%/}/"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_rsync.chmod(fake_rsync.stat().st_mode | 0o111)

            fake_colmap = fake_bin / "colmap"
            fake_colmap.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "if [[ \"${1:-}\" == 'model_analyzer' ]]; then",
                        "  echo 'Registered images: 7'",
                        "  exit 0",
                        "fi",
                        "echo 'unexpected colmap invocation' >&2",
                        "exit 99",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_colmap.chmod(fake_colmap.stat().st_mode | 0o111)

            images_dir = root / "input" / "images"
            images_dir.mkdir(parents=True)
            (images_dir / "frame_00001.JPG").write_bytes(b"jpg")

            colmap_root = root / "input" / "colmap"
            sparse_model = colmap_root / "sparse" / "0"
            sparse_model.mkdir(parents=True)
            (colmap_root / "database.db").write_bytes(b"db")
            (sparse_model / "dummy.txt").write_text("model", encoding="utf-8")

            dataset_dir = root / "train" / "nerfstudio"
            for subdir in ["images", "images_2", "images_4", "images_8"]:
                (dataset_dir / subdir).mkdir(parents=True, exist_ok=True)
            (dataset_dir / "transforms.json").write_text("stale", encoding="utf-8")
            (dataset_dir / "images_4" / "frame_00006.JPG").write_bytes(b"stale")

            ns_called = root / "ns_process_data_called.txt"
            script = f"""
set -euo pipefail
source {shlex.quote(str(TRAIN_RUNNER_PATH))}
log() {{ :; }}
timing_log() {{ :; }}
write_versions_json() {{ :; }}
start_checkpoint_loop() {{ :; }}
maybe_upload_s3() {{ :; }}
maybe_upload_logs_s3() {{ :; }}
cleanup_inputs() {{ :; }}
ns_process_data() {{
  test ! -e {shlex.quote(str(dataset_dir / "images"))}
  test ! -e {shlex.quote(str(dataset_dir / "images_2"))}
  test ! -e {shlex.quote(str(dataset_dir / "images_4"))}
  test ! -e {shlex.quote(str(dataset_dir / "images_8"))}
  printf 'called\n' > {shlex.quote(str(ns_called))}
  return 17
}}
export PATH={shlex.quote(f"{fake_bin}:/usr/bin:/bin")}
export METHOD=nerfstudio
export SKIP_PROCESS_DATA=1
export WORK_DIR={shlex.quote(str(root))}
export IMAGES_DIR={shlex.quote(str(images_dir))}
export COLMAP_OUTPUT_DIR={shlex.quote(str(colmap_root))}
export NS_DATASET_DIR={shlex.quote(str(dataset_dir))}
export NS_OUTPUT_ROOT={shlex.quote(str(root / "out"))}
export S3_BUCKET=demo
export S3_PREFIX_OUT=out/
export UPLOAD_S3=0
run_nerfstudio
"""

            result = subprocess.run(
                ["bash", "-c", script],
                cwd=REPO_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertTrue(ns_called.exists())
            self.assertFalse((dataset_dir / "images").exists())
            self.assertFalse((dataset_dir / "images_2").exists())
            self.assertFalse((dataset_dir / "images_4").exists())
            self.assertFalse((dataset_dir / "images_8").exists())

    def test_run_train_rejects_incomplete_dataset_after_process_data(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            fake_rsync = fake_bin / "rsync"
            fake_rsync.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'args=("$@")',
                        'src="${args[$(( $# - 2 ))]}"',
                        'dst="${args[$(( $# - 1 ))]}"',
                        'rm -rf "$dst"',
                        'mkdir -p "$dst"',
                        'cp -a "${src%/}/." "${dst%/}/"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_rsync.chmod(fake_rsync.stat().st_mode | 0o111)

            fake_colmap = fake_bin / "colmap"
            fake_colmap.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "if [[ \"${1:-}\" == 'model_analyzer' ]]; then",
                        "  echo 'Registered images: 7'",
                        "  exit 0",
                        "fi",
                        "echo 'unexpected colmap invocation' >&2",
                        "exit 99",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_colmap.chmod(fake_colmap.stat().st_mode | 0o111)

            images_dir = root / "input" / "images"
            images_dir.mkdir(parents=True)
            for index in range(1, 8):
                (images_dir / f"frame_{index:05d}.JPG").write_bytes(b"jpg")

            colmap_root = root / "input" / "colmap"
            sparse_model = colmap_root / "sparse" / "0"
            sparse_model.mkdir(parents=True)
            (colmap_root / "database.db").write_bytes(b"db")
            (sparse_model / "dummy.txt").write_text("model", encoding="utf-8")

            dataset_dir = root / "train" / "nerfstudio"
            frame_names = [f"frame_{index:05d}.JPG" for index in range(1, 8)]
            transforms_json = json.dumps(
                {"frames": [{"file_path": f"images/{name}"} for name in frame_names]},
                indent=2,
            )
            frame_name_list = " ".join(frame_names)

            ns_called = root / "ns_process_data_called.txt"
            script = f"""
set -euo pipefail
source {shlex.quote(str(TRAIN_RUNNER_PATH))}
log() {{ :; }}
timing_log() {{ :; }}
write_versions_json() {{ :; }}
start_checkpoint_loop() {{ :; }}
maybe_upload_s3() {{ :; }}
maybe_upload_logs_s3() {{ :; }}
cleanup_inputs() {{ :; }}
ns_process_data() {{
  mkdir -p {shlex.quote(str(dataset_dir / "images"))} \
    {shlex.quote(str(dataset_dir / "images_2"))} \
    {shlex.quote(str(dataset_dir / "images_4"))} \
    {shlex.quote(str(dataset_dir / "images_8"))}
  cat > {shlex.quote(str(dataset_dir / "transforms.json"))} <<'JSON'
{transforms_json}
JSON
  for subdir in images images_2 images_8; do
    for frame_name in {frame_name_list}; do
      printf 'jpg' > {shlex.quote(str(dataset_dir))}/"$subdir"/"$frame_name"
    done
  done
  printf 'jpg' > {shlex.quote(str(dataset_dir))}/images_4/frame_00001.JPG
  printf 'called\n' > {shlex.quote(str(ns_called))}
  return 0
}}
export PATH={shlex.quote(f"{fake_bin}:/usr/bin:/bin")}
export METHOD=nerfstudio
export SKIP_PROCESS_DATA=0
export WORK_DIR={shlex.quote(str(root))}
export IMAGES_DIR={shlex.quote(str(images_dir))}
export COLMAP_OUTPUT_DIR={shlex.quote(str(colmap_root))}
export NS_DATASET_DIR={shlex.quote(str(dataset_dir))}
export NS_OUTPUT_ROOT={shlex.quote(str(root / "out"))}
export S3_BUCKET=demo
export S3_PREFIX_OUT=out/
export UPLOAD_S3=0
run_nerfstudio
"""

            result = subprocess.run(
                ["bash", "-c", script],
                cwd=REPO_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertIn("images_4 is missing 6 frame(s)", result.stderr)
            self.assertTrue(ns_called.exists())
            self.assertTrue((dataset_dir / "images").exists())
            self.assertTrue((dataset_dir / "images_2").exists())
            self.assertTrue((dataset_dir / "images_4").exists())
            self.assertTrue((dataset_dir / "images_8").exists())
            self.assertFalse((dataset_dir / ".ns_process_data_complete").exists())

    def test_run_train_cleans_up_only_after_successful_train(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            fake_rsync = fake_bin / "rsync"
            fake_rsync.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'args=("$@")',
                        'src="${args[$(( $# - 2 ))]}"',
                        'dst="${args[$(( $# - 1 ))]}"',
                        'rm -rf "$dst"',
                        'mkdir -p "$dst"',
                        'cp -a "${src%/}/." "${dst%/}/"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_rsync.chmod(fake_rsync.stat().st_mode | 0o111)

            fake_colmap = fake_bin / "colmap"
            fake_colmap.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'case "${1:-}" in',
                        "  model_analyzer)",
                        "    echo 'Registered images: 7'",
                        "    exit 0",
                        "    ;;",
                        "esac",
                        "echo 'unexpected colmap invocation' >&2",
                        "exit 99",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_colmap.chmod(fake_colmap.stat().st_mode | 0o111)

            images_dir = root / "input" / "images"
            images_dir.mkdir(parents=True)
            for index in range(1, 8):
                frame_path = images_dir / f"frame_{index:05d}.JPG"
                frame_path.write_bytes(b"jpg")

            colmap_root = root / "input" / "colmap"
            sparse_model = colmap_root / "sparse" / "0"
            sparse_model.mkdir(parents=True)
            (colmap_root / "database.db").write_bytes(b"db")
            (sparse_model / "dummy.txt").write_text("model", encoding="utf-8")

            dataset_dir = root / "train" / "nerfstudio"
            frame_names = [f"frame_{index:05d}.JPG" for index in range(1, 8)]
            frames = [{"file_path": f"images/{name}"} for name in frame_names]
            transforms_json = json.dumps({"frames": frames}, indent=2)
            frame_name_list = " ".join(frame_names)
            train_done = root / "train_done.txt"
            cleanup_called = root / "cleanup_called.txt"

            quoted_train_done = shlex.quote(str(train_done))
            quoted_cleanup_called = shlex.quote(str(cleanup_called))
            quoted_dataset_dir = shlex.quote(str(dataset_dir))
            quoted_images_dir = shlex.quote(str(images_dir))
            quoted_colmap_root = shlex.quote(str(colmap_root))
            quoted_work_dir = shlex.quote(str(root))
            quoted_train_runner = shlex.quote(str(TRAIN_RUNNER_PATH))
            quoted_path = shlex.quote(f"{fake_bin}:/usr/bin:/bin")

            script = f"""
set -euo pipefail
source {quoted_train_runner}
log() {{ printf '%s\n' "$*" >&2; }}
timing_log() {{ :; }}
write_versions_json() {{ :; }}
start_checkpoint_loop() {{ :; }}
stop_checkpoint_loop() {{ :; }}
maybe_upload_s3() {{ :; }}
maybe_upload_logs_s3() {{ :; }}
tee() {{
    if [[ "${1:-}" == "-a" ]]; then
        shift
    fi
    cat >/dev/null
}}
cleanup_inputs() {{
    test -f {quoted_train_done}
    printf 'cleaned\n' > {quoted_cleanup_called}
}}
ns_process_data() {{
    mkdir -p {quoted_dataset_dir}/images \
        {quoted_dataset_dir}/images_2 \
        {quoted_dataset_dir}/images_4 \
        {quoted_dataset_dir}/images_8
    cat > {quoted_dataset_dir}/transforms.json <<'JSON'
{transforms_json}
JSON
    for subdir in images images_2 images_4 images_8; do
        for frame_name in {frame_name_list}; do
            printf 'jpg' > {quoted_dataset_dir}/"$subdir"/"$frame_name"
        done
    done
    return 0
}}
ns_train() {{
    printf 'trained\n' > {quoted_train_done}
    return 0
}}
export PATH={quoted_path}
export METHOD=nerfstudio
export SKIP_PROCESS_DATA=0
export WORK_DIR={quoted_work_dir}
export IMAGES_DIR={quoted_images_dir}
export COLMAP_OUTPUT_DIR={quoted_colmap_root}
export NS_DATASET_DIR={quoted_dataset_dir}
export NS_OUTPUT_ROOT={shlex.quote(str(root / "out"))}
export S3_BUCKET=demo
export S3_PREFIX_OUT=out/
export UPLOAD_S3=0
run_nerfstudio
"""

            result = subprocess.run(
                ["bash", "-c", script],
                cwd=REPO_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(train_done.exists())
            self.assertTrue(cleanup_called.exists())

    def test_run_train_reports_failed_training_log_tail(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            fake_colmap = fake_bin / "colmap"
            fake_colmap.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "if [[ \"${1:-}\" == 'model_analyzer' ]]; then",
                        "  echo 'Registered images: 7'",
                        "  exit 0",
                        "fi",
                        "echo 'unexpected colmap invocation' >&2",
                        "exit 99",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_colmap.chmod(fake_colmap.stat().st_mode | 0o111)

            images_dir = root / "input" / "images"
            images_dir.mkdir(parents=True)
            (images_dir / "frame_00001.JPG").write_bytes(b"jpg")

            colmap_root = root / "input" / "colmap"
            sparse_model = colmap_root / "sparse" / "0"
            sparse_model.mkdir(parents=True)
            (colmap_root / "database.db").write_bytes(b"db")
            (sparse_model / "dummy.txt").write_text("model", encoding="utf-8")

            dataset_dir = root / "train" / "nerfstudio"
            transforms_json = json.dumps(
                {"frames": [{"file_path": "images/frame_00001.JPG"}]},
                indent=2,
            )

            quoted_train_runner = shlex.quote(str(TRAIN_RUNNER_PATH))
            quoted_fake_path = shlex.quote(f"{fake_bin}:/usr/bin:/bin")
            quoted_root = shlex.quote(str(root))
            quoted_images_dir = shlex.quote(str(images_dir))
            quoted_colmap_root = shlex.quote(str(colmap_root))
            quoted_dataset_dir = shlex.quote(str(dataset_dir))

            script = f"""
set -euo pipefail
source {quoted_train_runner}
log() {{ printf '%s\n' "$*" >&2; }}
timing_log() {{ :; }}
write_versions_json() {{ :; }}
start_checkpoint_loop() {{ :; }}
stop_checkpoint_loop() {{ :; }}
maybe_upload_s3() {{ :; }}
maybe_upload_logs_s3() {{ :; }}
cleanup_inputs() {{ :; }}
ns_process_data() {{
    mkdir -p {quoted_dataset_dir}/images \
        {quoted_dataset_dir}/images_2 \
        {quoted_dataset_dir}/images_4 \
        {quoted_dataset_dir}/images_8
    cat > {quoted_dataset_dir}/transforms.json <<'JSON'
{transforms_json}
JSON
    for subdir in images images_2 images_4 images_8; do
        printf 'jpg' > {quoted_dataset_dir}/"$subdir"/frame_00001.JPG
    done
    return 0
}}
ns_train() {{
    printf 'train phase started\n'
    printf 'ns-train: missing device context\n' >&2
    return 17
}}
export PATH={quoted_fake_path}
export METHOD=nerfstudio
export SKIP_PROCESS_DATA=0
export WORK_DIR={quoted_root}
export LOCAL_SCRATCH=0
export IMAGES_DIR={quoted_images_dir}
export COLMAP_OUTPUT_DIR={quoted_colmap_root}
export NS_DATASET_DIR={quoted_dataset_dir}
export NS_OUTPUT_ROOT={shlex.quote(str(root / "out"))}
export S3_BUCKET=demo
export S3_PREFIX_OUT=out/
export UPLOAD_S3=0
run_nerfstudio
"""

            result = subprocess.run(
                ["bash", "-c", script],
                cwd=REPO_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertIn("ERROR: ns-train failed with exit 17", result.stderr)
            self.assertIn("--- tail ", result.stderr)
            self.assertIn("train phase started", result.stderr)
            self.assertIn("ns-train: missing device context", result.stderr)

    def test_scene_env_defaults_ns_process_args_for_training(self) -> None:
        result = subprocess.run(
            [
                "bash",
                "-lc",
                "source '" + str(SCENE_ENV_PATH) + "' >/dev/null 2>&1\n"
                "printf '%s' \"${NS_PROCESS_ARGS}\"\n",
            ],
            cwd=REPO_ROOT,
            env=os.environ.copy(),
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "--num-downscales 2")

    def test_scene_env_preserves_explicit_ns_process_args(self) -> None:
        env = os.environ.copy()
        env["NS_PROCESS_ARGS"] = "--num-downscales 3"

        result = subprocess.run(
            [
                "bash",
                "-lc",
                "source '" + str(SCENE_ENV_PATH) + "' >/dev/null 2>&1\n"
                "printf '%s' \"${NS_PROCESS_ARGS}\"\n",
            ],
            cwd=REPO_ROOT,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "--num-downscales 3")

    def test_nextcloud_share_helpers_and_recursive_iteration(self) -> None:
        info = NEXTCLOUD_SHARE.parse_nextcloud_share_url(
            "https://example.test/index.php/s/token123"
        )
        self.assertEqual(info.token, "token123")
        self.assertEqual(info.webdav_base_url, "https://example.test/public.php/webdav")
        self.assertTrue(NEXTCLOUD_SHARE._basic_auth_header("user", "pw").startswith("Basic "))
        self.assertIsNone(NEXTCLOUD_SHARE._parse_http_date(""))
        parsed_date = NEXTCLOUD_SHARE._parse_http_date("Wed, 21 Oct 2015 07:28:00 GMT")
        self.assertEqual(parsed_date, datetime(2015, 10, 21, 7, 28, tzinfo=timezone.utc))

        client = NEXTCLOUD_SHARE.NextcloudPublicShareWebDav(
            share_url="https://example.test/s/token123"
        )
        self.assertEqual(
            client._build_url("nested/file.txt"),
            "https://example.test/public.php/webdav/nested/file.txt",
        )

        listing_map = {
            "/": [
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/",
                    is_dir=True,
                    size=None,
                    etag=None,
                    last_modified=None,
                ),
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/folder",
                    is_dir=True,
                    size=None,
                    etag="a",
                    last_modified=None,
                ),
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/root.txt",
                    is_dir=False,
                    size=1,
                    etag="b",
                    last_modified=None,
                ),
            ],
            "/folder": [
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/folder",
                    is_dir=True,
                    size=None,
                    etag=None,
                    last_modified=None,
                ),
                NEXTCLOUD_SHARE.WebDavEntry(
                    path="/folder/nested.txt",
                    is_dir=False,
                    size=2,
                    etag="c",
                    last_modified=None,
                ),
            ],
        }

        with patch.object(
            client,
            "_propfind",
            side_effect=lambda remote_dir, depth=1: listing_map[remote_dir],
        ):
            top_level = client.listdir("/")
            recursive = list(client.iter_files("/"))

        self.assertEqual([entry.path for entry in top_level], ["/folder", "/root.txt"])
        self.assertEqual(
            [entry.path for entry in recursive],
            ["/folder/nested.txt", "/root.txt"],
        )

    def test_nextcloud_share_request_and_download_paths(self) -> None:
        client = NEXTCLOUD_SHARE.NextcloudPublicShareWebDav(
            share_url="https://example.test/s/token123"
        )

        class FakeResponse:
            def __init__(self, chunks: list[bytes]) -> None:
                self._chunks = list(chunks)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb) -> None:
                return None

            def read(self, _size: int = -1) -> bytes:
                if self._chunks:
                    return self._chunks.pop(0)
                return b""

        request_error = NEXTCLOUD_SHARE.urllib.error.HTTPError(
            url="https://example.test/public.php/webdav/demo.txt",
            code=404,
            msg="Not Found",
            hdrs=None,
            fp=io.BytesIO(b"missing"),
        )

        with patch.object(
            NEXTCLOUD_SHARE.urllib.request,
            "urlopen",
            side_effect=request_error,
        ):
            with self.assertRaises(NEXTCLOUD_SHARE.NextcloudShareError):
                client._request("GET", "https://example.test/public.php/webdav/demo.txt")

        with tempfile.TemporaryDirectory() as temp_dir:
            dest_path = Path(temp_dir) / "download.bin"
            with patch.object(
                NEXTCLOUD_SHARE.urllib.request,
                "urlopen",
                return_value=FakeResponse([b"abc", b"def", b""]),
            ):
                client.download_file("/demo.txt", dest_path=dest_path)

            self.assertEqual(dest_path.read_bytes(), b"abcdef")

    def test_nextcloud_share_propfind_parses_xml_and_handles_errors(self) -> None:
        client = NEXTCLOUD_SHARE.NextcloudPublicShareWebDav(
            share_url="https://example.test/s/token123"
        )
        xml_payload = b"""<?xml version='1.0' encoding='utf-8'?>
<d:multistatus xmlns:d='DAV:'>
    <d:response>
        <d:href>/public.php/webdav/</d:href>
        <d:propstat>
            <d:prop>
                <d:resourcetype><d:collection /></d:resourcetype>
            </d:prop>
        </d:propstat>
    </d:response>
    <d:response>
        <d:href>/public.php/webdav/demo.txt</d:href>
        <d:propstat>
            <d:prop>
                <d:getcontentlength>12</d:getcontentlength>
                <d:getetag>\"etag-1\"</d:getetag>
                <d:getlastmodified>Wed, 21 Oct 2015 07:28:00 GMT</d:getlastmodified>
            </d:prop>
        </d:propstat>
    </d:response>
</d:multistatus>
"""

        with patch.object(client, "_request", return_value=xml_payload):
            entries = client._propfind("/")

        self.assertEqual([entry.path for entry in entries], ["/", "/demo.txt"])
        self.assertEqual(entries[1].size, 12)
        self.assertEqual(entries[1].etag, "etag-1")
        self.assertEqual(
            entries[1].last_modified,
            datetime(2015, 10, 21, 7, 28, tzinfo=timezone.utc),
        )

        with patch.object(client, "_request", return_value=b"<not-xml"):
            with self.assertRaises(NEXTCLOUD_SHARE.NextcloudShareError):
                client._propfind("/")

        with patch.object(
            NEXTCLOUD_SHARE.urllib.request,
            "urlopen",
            side_effect=NEXTCLOUD_SHARE.urllib.error.URLError("offline"),
        ):
            with self.assertRaises(NEXTCLOUD_SHARE.NextcloudShareError):
                client._request(
                    "GET",
                    "https://example.test/public.php/webdav/demo.txt",
                )

    def test_list_nextcloud_share_main_writes_json_and_handles_missing_share(self) -> None:
        fake_module = types.SimpleNamespace(
            NextcloudShareError=RuntimeError,
            NextcloudPublicShareWebDav=lambda **kwargs: types.SimpleNamespace(
                iter_files=lambda remote_dir: iter(
                    [
                        types.SimpleNamespace(
                            path="/demo.txt",
                            size=12,
                            etag="etag-1",
                            last_modified=datetime(2026, 3, 13, tzinfo=timezone.utc),
                            is_dir=False,
                        )
                    ]
                ),
                listdir=lambda remote_dir: [],
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            out_path = Path(temp_dir) / "listing.json"
            stdout = io.StringIO()
            stderr = io.StringIO()
            with (
                patch.dict(
                    sys.modules,
                    {"nextcloud_share": fake_module},
                    clear=False,
                ),
                patch.object(
                    sys,
                    "argv",
                    [
                        "list_nextcloud_share.py",
                        "--share-url",
                        "https://example.test/s/token123",
                        "--format",
                        "json",
                        "--out",
                        str(out_path),
                    ],
                ),
                redirect_stdout(stdout),
                redirect_stderr(stderr),
            ):
                exit_code = LIST_NEXTCLOUD.main()

            payload = json.loads(out_path.read_text(encoding="utf-8"))

            self.assertEqual(exit_code, 0)
            self.assertEqual(payload["file_count"], 1)
            self.assertEqual(payload["files"][0]["path"], "/demo.txt")
            self.assertIn("Listed 1 files", stdout.getvalue())
            self.assertEqual(stderr.getvalue(), "")

        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", ["list_nextcloud_share.py"]),
            patch.dict(
                os.environ,
                {"NEXTCLOUD_SHARE": "", "NEXTCLOUD_SHARE_PASSWORD": ""},
                clear=False,
            ),
            redirect_stderr(stderr),
        ):
            with patch.dict(
                sys.modules,
                {"nextcloud_share": NEXTCLOUD_SHARE},
                clear=False,
            ):
                exit_code = LIST_NEXTCLOUD.main()
        self.assertEqual(exit_code, 2)
        self.assertIn("missing NEXTCLOUD_SHARE", stderr.getvalue())

    def test_list_nextcloud_share_supports_stdout_text_mode(self) -> None:
        fake_module = types.SimpleNamespace(
            NextcloudShareError=RuntimeError,
            NextcloudPublicShareWebDav=lambda **kwargs: types.SimpleNamespace(
                iter_files=lambda remote_dir: iter(()),
                listdir=lambda remote_dir: [
                    types.SimpleNamespace(
                        path="/demo.txt",
                        size=7,
                        etag="etag-2",
                        last_modified=None,
                        is_dir=False,
                    ),
                    types.SimpleNamespace(
                        path="/folder",
                        size=None,
                        etag=None,
                        last_modified=None,
                        is_dir=True,
                    ),
                ],
            ),
        )

        stdout = io.StringIO()
        with (
            patch.dict(
                sys.modules,
                {"nextcloud_share": fake_module},
                clear=False,
            ),
            patch.object(
                sys,
                "argv",
                [
                    "list_nextcloud_share.py",
                    "--share-url",
                    "https://example.test/s/token123",
                    "--no-recursive",
                    "--format",
                    "text",
                    "--out",
                    "-",
                ],
            ),
            redirect_stdout(stdout),
        ):
            exit_code = LIST_NEXTCLOUD.main()

        self.assertEqual(exit_code, 0)
        self.assertIn("7\t/demo.txt", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
