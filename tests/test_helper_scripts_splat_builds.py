"""Coverage-focused tests for splat build and shell helper scripts."""

from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_helper_scripts_test_support import (
    BLOCKS_PREFIXES,
    BUILD_IMAGES_PATH,
    BUILD_PUSH_PATH,
    COLMAP_RUNNER_PATH,
    EXTRACT_VIDEO_FRAMES,
    MONITOR_TRAINER_BUILD_PATH,
    REPO_ROOT,
    SUBMIT_SCENE_MANIFEST,
)


SUBMIT_GPU_SMOKE_PATH = REPO_ROOT / "splat" / "scripts" / "test" / "submit_gpu_smoke.sh"
COMMON_SCRIPT = REPO_ROOT / "splat" / "scripts" / "common.sh"
COPY_S3_BUCKET_SCRIPT = REPO_ROOT / "splat" / "scripts" / "storage" / "copy_s3_bucket.sh"
CREATE_S3_BUCKET_SCRIPT = REPO_ROOT / "splat" / "scripts" / "storage" / "create_s3_bucket.sh"
SET_PUBLIC_READ_POLICY_SCRIPT = (
    REPO_ROOT / "splat" / "scripts" / "storage" / "set_public_read_policy.sh"
)
SUBMIT_SCENE_SCRIPT = REPO_ROOT / "splat" / "scripts" / "submit_scene.sh"


class HelperScriptSplatBuildCoverageTests(unittest.TestCase):
    """Exercise the splat image-build and shell helper scripts."""

    def test_extract_video_frames_main_accepts_explicit_argv(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_video = root / "input.mp4"
            input_video.write_bytes(b"video")
            output_dir = root / "frames"

            with (
                patch.object(
                    EXTRACT_VIDEO_FRAMES,
                    "get_video_info",
                    return_value=None,
                ),
                patch.object(
                    EXTRACT_VIDEO_FRAMES,
                    "extract_frames_ffmpeg",
                    return_value=True,
                ) as extract_frames,
            ):
                exit_code = EXTRACT_VIDEO_FRAMES.main(
                    [
                        "--input",
                        str(input_video),
                        "--output",
                        str(output_dir),
                        "--fps",
                        "2",
                    ]
                )

        self.assertEqual(exit_code, 0)
        extract_frames.assert_called_once_with(
            input_video,
            output_dir,
            fps=2.0,
            interval=None,
            quality=95,
            prefix="frame",
        )

    def test_blocks_prefixes_main_accepts_explicit_argv(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            kml_dir = root / "kml"
            kml_dir.mkdir()
            (kml_dir / "N.kml").write_text("<kml />", encoding="utf-8")
            (kml_dir / "P.kml").write_text("<kml />", encoding="utf-8")
            stdout = io.StringIO()

            with redirect_stdout(stdout):
                exit_code = BLOCKS_PREFIXES.main(
                    [
                        "--kml-dir",
                        str(kml_dir),
                        "--date",
                        "2026-01-08",
                    ]
                )

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            stdout.getvalue().splitlines(),
            [
                "BLOCKS/N/2026-01-08/images/",
                "BLOCKS/P/2026-01-08/images/",
            ],
        )

    def test_extract_video_frames_uses_logged_subprocess_runner(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_video = root / "input.mp4"
            input_video.write_bytes(b"video")
            output_dir = root / "frames"

            with patch.object(
                EXTRACT_VIDEO_FRAMES,
                "run_logged_subprocess",
                return_value=subprocess.CompletedProcess(["ffmpeg"], 0, stdout="", stderr=""),
            ) as run_logged:
                success = EXTRACT_VIDEO_FRAMES.extract_frames_ffmpeg(
                    input_video,
                    output_dir,
                    fps=2.0,
                    quality=95,
                    prefix="frame",
                )

        self.assertTrue(success)
        self.assertEqual(run_logged.call_args.args[0][:3], ["ffmpeg", "-i", str(input_video)])
        self.assertEqual(run_logged.call_args.kwargs["log_command"], True)

    def test_extract_video_frames_parses_ffprobe_output_via_logged_runner(self) -> None:
        with patch.object(
            EXTRACT_VIDEO_FRAMES,
            "run_logged_subprocess",
            return_value=subprocess.CompletedProcess(
                ["ffprobe"],
                0,
                stdout="30000/1001,12.5,375\n",
                stderr="",
            ),
        ) as run_logged:
            info = EXTRACT_VIDEO_FRAMES.get_video_info(Path("/tmp/input.mp4"))

        self.assertEqual(
            info,
            {
                "fps": 30000 / 1001,
                "duration": 12.5,
                "frame_count": 375,
            },
        )
        self.assertEqual(run_logged.call_args.args[0][-1], "/tmp/input.mp4")
        self.assertEqual(run_logged.call_args.kwargs["error_level"], "WARNING")

    def test_submit_scene_manifest_uses_checked_in_scene_config_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "scene-config.json"
            manifest_path.write_text(
                json.dumps({"env": {"SCENE_ID": "demo"}}),
                encoding="utf-8",
            )

            with patch.object(
                SUBMIT_SCENE_MANIFEST.subprocess,
                "call",
                return_value=17,
            ) as call_mock:
                exit_code = SUBMIT_SCENE_MANIFEST.main([str(manifest_path)])

        self.assertEqual(exit_code, 17)
        self.assertEqual(call_mock.call_args.args[0][0], "bash")
        self.assertTrue(
            call_mock.call_args.args[0][1].endswith("splat/scripts/submit_scene.sh")
        )
        env = call_mock.call_args.kwargs["env"]
        self.assertEqual(env["SCENE_CONFIG_PATH"], str(manifest_path))

    def test_submit_scene_manifest_builds_env_from_legacy_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "scene-manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "k8s_namespace": "ihv-cenic",
                        "pvc_name": "splat-pvc",
                        "colmap_image": "colmap:test",
                        "scene_id": "demo-scene",
                        "images": {
                            "s3_bucket": "ihv",
                            "s3_prefix_in": "input/demo",
                        },
                        "artifacts": {"s3_prefix_out": "output/demo"},
                        "colmap": {
                            "matching": "sequential",
                            "downscale_max_dim": "2048",
                            "downscale_keep_originals": 1,
                            "downscale_jpeg_quality": "90",
                        },
                        "train": {
                            "image": "trainer:test",
                            "gpu_count": "2",
                            "s3_checkpoint_every_seconds": 45,
                        },
                    }
                ),
                encoding="utf-8",
            )

            with (
                patch.object(
                    SUBMIT_SCENE_MANIFEST,
                    "_now_run_id",
                    return_value="20260413-120000",
                ),
                patch.object(
                    SUBMIT_SCENE_MANIFEST.subprocess,
                    "call",
                    return_value=0,
                ) as call_mock,
            ):
                exit_code = SUBMIT_SCENE_MANIFEST.main([str(manifest_path)])

        self.assertEqual(exit_code, 0)
        self.assertEqual(call_mock.call_args.args[0][0], "bash")
        self.assertTrue(
            call_mock.call_args.args[0][1].endswith("splat/scripts/submit_scene.sh")
        )
        env = call_mock.call_args.kwargs["env"]
        self.assertEqual(env["K8S_NAMESPACE"], "ihv-cenic")
        self.assertEqual(env["PVC_NAME"], "splat-pvc")
        self.assertEqual(env["COLMAP_IMAGE"], "colmap:test")
        self.assertEqual(env["TRAIN_IMAGE"], "trainer:test")
        self.assertEqual(env["SCENE_ID"], "demo-scene")
        self.assertEqual(env["RUN_ID"], "20260413-120000")
        self.assertEqual(env["S3_BUCKET"], "ihv")
        self.assertEqual(env["S3_PREFIX_IN"], "input/demo")
        self.assertEqual(env["S3_PREFIX_OUT"], "output/demo")
        self.assertEqual(env["COLMAP_DOWNSCALE_MAX_DIM"], "2048")
        self.assertEqual(env["COLMAP_DOWNSCALE_KEEP_ORIGINALS"], "1")
        self.assertEqual(env["COLMAP_DOWNSCALE_JPEG_QUALITY"], "90")
        self.assertEqual(env["TRAIN_S3_CHECKPOINT_EVERY_SECONDS"], "45")
        self.assertEqual(env["TRAIN_GPU_COUNT"], "2")

    def test_submit_scene_manifest_rejects_invalid_colmap_matching(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            manifest_path = Path(temp_dir) / "scene-manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "k8s_namespace": "ihv-cenic",
                        "pvc_name": "splat-pvc",
                        "colmap_image": "colmap:test",
                        "scene_id": "demo-scene",
                        "images": {
                            "s3_bucket": "ihv",
                            "s3_prefix_in": "input/demo",
                        },
                        "artifacts": {"s3_prefix_out": "output/demo"},
                        "colmap": {"matching": "invalid-mode"},
                        "train": {"image": "trainer:test"},
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "colmap.matching"):
                SUBMIT_SCENE_MANIFEST.main([str(manifest_path)])

    def test_submit_scene_render_only_preserves_escaped_sync_values(self) -> None:
        result = subprocess.run(
            ["bash", str(SUBMIT_SCENE_SCRIPT)],
            cwd=REPO_ROOT,
            env={
                **os.environ,
                "RENDER_ONLY": "1",
                "WAIT_FOR_JOBS": "0",
                "SECRET_SOURCE_NAMESPACE": "demo-ns",
                "K8S_NAMESPACE": "demo-ns",
                "PVC_NAME": "splat-pvc",
                "SCENE_ID": "demo-scene",
                "RUN_ID": "20260413-140000",
                "S3_BUCKET": "ihv-demo",
                "S3_PREFIX_IN": "input/demo",
                "S3_PREFIX_OUT": "output/demo",
                "S3_SECRET_NAME": "s3-credentials",
                "COLMAP_IMAGE": "colmap:test",
                "TRAIN_IMAGE": "trainer:test",
                "COLMAP_PRESET": "sequential",
                "S3_SYNC_INCLUDE": r"C:\tmp\A&B|demo",
                "S3_SYNC_EXCLUDE": r"C:\tmp\skip&B|demo",
            },
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Rendered manifests in:", result.stderr)
        self.assertIn('value: "C:\\tmp\\A&B|demo"', result.stdout)
        self.assertIn('value: "C:\\tmp\\skip&B|demo"', result.stdout)

    def test_shell_helper_comments_cover_smoke_rendering_and_name_truncation(self) -> None:
        submit_script = SUBMIT_GPU_SMOKE_PATH.read_text(encoding="utf-8")
        common_script = COMMON_SCRIPT.read_text(encoding="utf-8")

        self.assertIn(
            "Submit a simple GPU smoke-test Job using the trainer image.",
            submit_script,
        )
        self.assertIn("Render the checked-in smoke-test Job template", submit_script)
        self.assertIn("checksum suffix when truncating", common_script)

    def test_common_render_placeholder_template_escapes_storage_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            template_path = root / "template.yaml"
            template_path.write_text(
                "run=__RUN_ID__\nsync=__S3_SYNC_ARGS__\nbucket=__S3_BUCKET__\n",
                encoding="utf-8",
            )

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "\n".join(
                        [
                            "set -euo pipefail",
                            f"source {shlex.quote(str(COMMON_SCRIPT))}",
                            "render_placeholder_template "
                            f"{shlex.quote(str(template_path))} "
                            'RUN_ID "20260413-120000" '
                            'S3_SYNC_ARGS "--exclude *.tmp|*.bak --delete --note A&B" '
                            'S3_BUCKET "bucket|name&value"',
                        ]
                    ),
                ],
                cwd=REPO_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "run=20260413-120000\n"
            "sync=--exclude *.tmp|*.bak --delete --note A&B\n"
            "bucket=bucket|name&value\n",
        )

    def test_common_prepare_incluster_storage_job_sets_defaults_and_returns_run_id(
        self,
    ) -> None:
        result = subprocess.run(
            [
                "bash",
                "-c",
                "\n".join(
                    [
                        "set -euo pipefail",
                        f"source {shlex.quote(str(COMMON_SCRIPT))}",
                        (
                            "ensure_secret_in_namespace() { "
                            'printf \'sync:%s:%s:%s\\n\' "$1" "$2" "$3" >&2; '
                            "}"
                        ),
                        "export K8S_NAMESPACE=demo-ns",
                        "export SECRET_SOURCE_NAMESPACE=source-ns",
                        "export S3_BUCKET=demo-bucket",
                        "export RUN_ID=20260413-130000",
                        "prepare_incluster_storage_job S3_BUCKET",
                    ]
                ),
            ],
            cwd=REPO_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "20260413-130000\n")
        self.assertIn("sync:s3-credentials:demo-ns:source-ns", result.stderr)

    def test_common_escape_sed_replacement_handles_backslash_ampersand_and_pipe(self) -> None:
        result = subprocess.run(
            [
                "bash",
                "-c",
                "\n".join(
                    [
                        "set -euo pipefail",
                        f"source {shlex.quote(str(COMMON_SCRIPT))}",
                        r"escape_sed_replacement 'C:\\tmp\\A&B|demo'",
                    ]
                ),
            ],
            cwd=REPO_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, r"C:\\\\tmp\\\\A\&B\|demo")

    def test_storage_job_scripts_use_shared_render_placeholder_template(self) -> None:
        common_script = COMMON_SCRIPT.read_text(encoding="utf-8")
        create_script = CREATE_S3_BUCKET_SCRIPT.read_text(encoding="utf-8")
        copy_script = COPY_S3_BUCKET_SCRIPT.read_text(encoding="utf-8")
        policy_script = SET_PUBLIC_READ_POLICY_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("render_placeholder_template", common_script)
        self.assertNotIn("render() {", create_script)
        self.assertNotIn("render() {", copy_script)
        self.assertNotIn("render() {", policy_script)

    def test_common_run_rendered_k8s_job_applies_rendered_manifest_then_waits(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            template_path = root / "job.yaml"
            template_path.write_text(
                "metadata:\n  name: __RUN_ID__\nspec:\n  bucket: __S3_BUCKET__\n",
                encoding="utf-8",
            )
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "kubectl.log"
            manifest_capture = root / "rendered.yaml"

            fake_kubectl = fake_bin / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f"printf '%s\\n' \"$*\" >> {shlex.quote(str(log_path))}",
                        'if [[ "$3" == "apply" ]]; then',
                        '  cp "$5" ' + shlex.quote(str(manifest_capture)),
                        "  exit 0",
                        "fi",
                        'if [[ "$3" == "wait" ]]; then',
                        "  exit 0",
                        "fi",
                        'if [[ "$3" == "logs" ]]; then',
                        "  exit 0",
                        "fi",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "\n".join(
                        [
                            "set -euo pipefail",
                            f"source {shlex.quote(str(COMMON_SCRIPT))}",
                            "run_rendered_k8s_job "
                            f"{shlex.quote(str(template_path))} "
                            "rendered-job.yaml demo-ns demo-job required "
                            "RUN_ID 20260413-120000 S3_BUCKET demo-bucket",
                        ]
                    ),
                ],
                cwd=REPO_ROOT,
                env={"PATH": f"{fake_bin}:/usr/bin:/bin"},
                check=False,
                capture_output=True,
                text=True,
            )
            manifest_text = manifest_capture.read_text(encoding="utf-8")
            kubectl_calls = log_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            manifest_text,
            "metadata:\n  name: 20260413-120000\nspec:\n  bucket: demo-bucket\n",
        )
        self.assertEqual(len(kubectl_calls), 3)
        self.assertTrue(kubectl_calls[0].startswith("-n demo-ns apply -f "))
        self.assertEqual(
            kubectl_calls[1:],
            [
                "-n demo-ns wait --for=condition=complete --timeout=20m job/demo-job",
                "-n demo-ns logs -l job-name=demo-job --all-containers --tail=200",
            ],
        )

    def test_storage_job_scripts_use_shared_rendered_job_helper(self) -> None:
        create_script = CREATE_S3_BUCKET_SCRIPT.read_text(encoding="utf-8")
        copy_script = COPY_S3_BUCKET_SCRIPT.read_text(encoding="utf-8")
        policy_script = SET_PUBLIC_READ_POLICY_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("prepare_incluster_storage_job", create_script)
        self.assertNotIn("ensure_secret_in_namespace", create_script)
        self.assertNotIn("current_kubectl_namespace", create_script)
        self.assertIn("run_rendered_k8s_job", create_script)
        self.assertNotIn("mktemp -d", create_script)
        self.assertIn('"required"', create_script)
        self.assertIn("prepare_incluster_storage_job", copy_script)
        self.assertNotIn("ensure_secret_in_namespace", copy_script)
        self.assertNotIn("current_kubectl_namespace", copy_script)
        self.assertIn("run_rendered_k8s_job", copy_script)
        self.assertNotIn("render() {", copy_script)
        self.assertNotIn("mktemp -d", copy_script)
        self.assertIn('"required"', copy_script)
        self.assertIn("prepare_incluster_storage_job", policy_script)
        self.assertNotIn("ensure_secret_in_namespace", policy_script)
        self.assertNotIn("current_kubectl_namespace", policy_script)
        self.assertIn("run_rendered_k8s_job", policy_script)
        self.assertNotIn("mktemp -d", policy_script)
        self.assertIn('"fallback"', policy_script)

    def test_submit_scene_uses_shared_escape_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertNotIn("escape_sed_repl()", submit_script)
        self.assertIn("escape_sed_replacement", submit_script)
        self.assertIn("build_scene_render_sed_args_common", submit_script)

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
                    "REGISTRY_REPO": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv",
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

            expected_clone_url = "https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git"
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
                    "SPLAT_REGISTRY_REPO": "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv",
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
                "push gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/colmap-runner:token-test",
                docker_calls,
            )
            self.assertIn(
                (
                    "push gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/"
                    "splat-trainer-base:token-test"
                ),
                docker_calls,
            )
            self.assertIn(
                "push gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/splat-trainer:token-test",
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

    def test_colmap_prepare_image_inputs_uses_shared_staging_helper(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            images_dir = root / "input" / "images"
            images_dir.mkdir(parents=True)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "source '"
                    + str(COLMAP_RUNNER_PATH)
                    + "'\n"
                    + "export IMAGES_DIR='"
                    + str(images_dir)
                    + "'\n"
                    + "prepare_image_inputs\n"
                    + (
                        "printf '%s\n%s\n' \"$PIPELINE_INPUT_IMAGES_DIR\" "
                        '"$PIPELINE_IMAGES_DIR"\n'
                    ),
                ],
                cwd=REPO_ROOT,
                env={"PATH": "/usr/bin:/bin"},
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                result.stdout.splitlines(),
                [str(images_dir), str(images_dir)],
            )


if __name__ == "__main__":
    unittest.main()
