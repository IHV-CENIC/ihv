"""Coverage-focused tests for splat build and shell helper scripts."""

from __future__ import annotations

import argparse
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
    CHECK_RATIO,
    CLI_UTILS,
    COLMAP_RUNNER_PATH,
    EXTRACT_VIDEO_FRAMES,
    MONITOR_TRAINER_BUILD_PATH,
    PUSH_IMAGE_FROM_POD_SCRIPT_PATH,
    PUSH_IMAGE_FROM_POD_JOB_PATH,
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
PUSH_IMAGE_FROM_POD_SCRIPT = PUSH_IMAGE_FROM_POD_SCRIPT_PATH


class HelperScriptSplatBuildCoverageTests(unittest.TestCase):
    """Exercise the splat image-build and shell helper scripts."""

    def test_cli_utils_run_logged_subprocess_logs_command_on_success(self) -> None:
        logged_messages: list[str] = []

        with patch.object(
            CLI_UTILS.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["demo"], 0, stdout="ok", stderr=""),
        ) as run_mock:
            result = CLI_UTILS.run_logged_subprocess(
                ["demo", "--flag"],
                error_message="demo failed",
                logger=logged_messages.append,
                log_command=True,
            )

        self.assertEqual(result.stdout, "ok")
        self.assertEqual(logged_messages, ["Command: demo --flag"])
        run_mock.assert_called_once_with(
            ["demo", "--flag"],
            check=True,
            capture_output=True,
            text=True,
        )

    def test_cli_utils_run_logged_subprocess_logs_failures(self) -> None:
        logged_messages: list[str] = []
        failure = subprocess.CalledProcessError(2, ["demo"], stderr="boom")

        with patch.object(
            CLI_UTILS.subprocess,
            "run",
            side_effect=failure,
        ):
            result = CLI_UTILS.run_logged_subprocess(
                ["demo"],
                error_message="demo failed",
                logger=logged_messages.append,
            )

        self.assertIsNone(result)
        self.assertEqual(logged_messages, ["ERROR: demo failed", "stderr: boom"])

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

    def test_extract_video_frames_uses_interval_filter_and_failure_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_video = root / "input.mp4"
            input_video.write_bytes(b"video")
            output_dir = root / "frames"

            with patch.object(
                EXTRACT_VIDEO_FRAMES,
                "run_logged_subprocess",
                return_value=None,
            ) as run_logged:
                success = EXTRACT_VIDEO_FRAMES.extract_frames_ffmpeg(
                    input_video,
                    output_dir,
                    interval=30,
                    quality=90,
                    prefix="frame",
                )

        self.assertFalse(success)
        self.assertIn("select='not(mod(n\\,30))'", run_logged.call_args.args[0])
        self.assertIn("-vsync", run_logged.call_args.args[0])

    def test_extract_video_frames_handles_probe_failure_and_invalid_probe_output(self) -> None:
        with patch.object(
            EXTRACT_VIDEO_FRAMES,
            "run_logged_subprocess",
            return_value=None,
        ):
            self.assertIsNone(EXTRACT_VIDEO_FRAMES.get_video_info(Path("/tmp/input.mp4")))

        with patch.object(
            EXTRACT_VIDEO_FRAMES,
            "run_logged_subprocess",
            return_value=subprocess.CompletedProcess(
                ["ffprobe"],
                0,
                stdout="bad,data",
                stderr="",
            ),
        ):
            self.assertIsNone(EXTRACT_VIDEO_FRAMES.get_video_info(Path("/tmp/input.mp4")))

    def test_extract_video_frames_run_with_args_rejects_invalid_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            input_video = root / "input.mp4"
            input_video.write_bytes(b"video")

            self.assertEqual(
                EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(input_video)],
                        output=str(root / "frames"),
                        fps=1.0,
                        interval=10,
                        quality=95,
                        prefix="frame",
                    )
                ),
                1,
            )
            self.assertEqual(
                EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(input_video)],
                        output=str(root / "frames"),
                        fps=None,
                        interval=None,
                        quality=101,
                        prefix="frame",
                    )
                ),
                1,
            )
            self.assertEqual(
                EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(root / "missing.mp4")],
                        output=str(root / "frames"),
                        fps=None,
                        interval=None,
                        quality=95,
                        prefix="frame",
                    )
                ),
                1,
            )

    def test_extract_video_frames_run_with_args_uses_multi_video_prefixes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first_video = root / "first.mp4"
            second_video = root / "second.mp4"
            first_video.write_bytes(b"video")
            second_video.write_bytes(b"video")
            output_dir = root / "frames"
            output_dir.mkdir()
            (output_dir / "frame_000001.jpg").write_bytes(b"jpg")

            with (
                patch.object(
                    EXTRACT_VIDEO_FRAMES,
                    "get_video_info",
                    return_value={"fps": 1.0, "duration": 2.0, "frame_count": 3},
                ),
                patch.object(
                    EXTRACT_VIDEO_FRAMES,
                    "extract_frames_ffmpeg",
                    side_effect=[True, False],
                ) as extract_frames,
            ):
                exit_code = EXTRACT_VIDEO_FRAMES.run_with_args(
                    argparse.Namespace(
                        input=[str(first_video), str(second_video)],
                        output=str(output_dir),
                        fps=None,
                        interval=15,
                        quality=95,
                        prefix="frame",
                    )
                )

        self.assertEqual(exit_code, 1)
        self.assertEqual(
            [call.kwargs["prefix"] for call in extract_frames.call_args_list],
            ["frame_first_", "frame_second_"],
        )

    def test_blocks_prefixes_prefers_repo_local_kml_dir_and_mkdir_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repo_root = root / "repo"
            blocks_dir = repo_root / "ihv" / "blocks"
            blocks_dir.mkdir(parents=True)
            (blocks_dir / "N.kml").write_text("<kml />", encoding="utf-8")

            self.assertEqual(BLOCKS_PREFIXES._default_kml_dir(repo_root), blocks_dir)

            runpy_root = repo_root / "splat" / "scripts" / "storage"
            runpy_root.mkdir(parents=True)
            output_root = repo_root / "output"

            with patch.object(BLOCKS_PREFIXES.Path, "resolve", return_value=runpy_root):
                exit_code = BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=None,
                        date=None,
                        root=output_root,
                        mkdir=False,
                        mkdir_blocks=True,
                    )
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue((output_root / "BLOCKS" / ".gitkeep").exists())
            self.assertTrue((output_root / "BLOCKS" / "N" / ".gitkeep").exists())

    def test_blocks_prefixes_validates_kml_inputs_and_date_requirement(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            empty_dir = root / "empty"
            empty_dir.mkdir()

            with self.assertRaisesRegex(SystemExit, "KML dir not found"):
                BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=root / "missing",
                        date="2026-01-08",
                        root=root,
                        mkdir=False,
                        mkdir_blocks=False,
                    )
                )

            with self.assertRaisesRegex(SystemExit, "No .kml files found"):
                BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=empty_dir,
                        date="2026-01-08",
                        root=root,
                        mkdir=False,
                        mkdir_blocks=False,
                    )
                )

            populated_dir = root / "kml"
            populated_dir.mkdir()
            (populated_dir / "N.kml").write_text("<kml />", encoding="utf-8")

            with self.assertRaisesRegex(SystemExit, "--date is required"):
                BLOCKS_PREFIXES.run_with_args(
                    argparse.Namespace(
                        kml_dir=populated_dir,
                        date=None,
                        root=root,
                        mkdir=True,
                        mkdir_blocks=False,
                    )
                )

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

    def test_common_run_staged_k8s_job_applies_manifest_then_waits(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest_path = root / "job.yaml"
            manifest_path.write_text(
                "metadata:\n  name: demo-job\n",
                encoding="utf-8",
            )
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "kubectl.log"
            manifest_capture = root / "applied.yaml"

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
                            "run_staged_k8s_job "
                            f"{shlex.quote(str(manifest_path))} "
                            "demo-ns demo-job required",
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
        self.assertEqual(manifest_text, "metadata:\n  name: demo-job\n")
        self.assertEqual(
            kubectl_calls,
            [
                f"-n demo-ns apply -f {manifest_path}",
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

    def test_submit_scene_uses_shared_staged_apply_helpers(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("apply_staged_k8s_manifest", submit_script)
        self.assertIn("run_staged_k8s_job", submit_script)
        self.assertNotIn('"${here}/wait_job.sh"', submit_script)
        self.assertNotIn(
            'kubectl -n "$namespace" apply -f "${tmpdir}/colmap-sfm.job.yaml"',
            submit_script,
        )
        self.assertNotIn(
            'kubectl -n "$namespace" apply -f "${tmpdir}/train-3dgs.job.yaml"',
            submit_script,
        )
        self.assertNotIn(
            'kubectl -n "$namespace" apply -f "${tmpdir}/upload-buildctx.job.yaml"',
            submit_script,
        )

    def test_submit_scene_wait_for_jobs_zero_skips_wait_calls(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "kubectl.log"

            fake_kubectl = fake_bin / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f"printf '%s\\n' \"$*\" >> {shlex.quote(str(log_path))}",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT)],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "WAIT_FOR_JOBS": "0",
                    "SECRET_SOURCE_NAMESPACE": "demo-ns",
                    "K8S_NAMESPACE": "demo-ns",
                    "PVC_NAME": "splat-pvc",
                    "SCENE_ID": "demo-scene",
                    "RUN_ID": "20260413-150000",
                    "S3_BUCKET": "ihv-demo",
                    "S3_PREFIX_IN": "input/demo",
                    "S3_PREFIX_OUT": "output/demo",
                    "S3_SECRET_NAME": "s3-credentials",
                    "COLMAP_IMAGE": "colmap:test",
                    "TRAIN_IMAGE": "trainer:test",
                    "COLMAP_PRESET": "sequential",
                },
                check=False,
                capture_output=True,
                text=True,
            )
            kubectl_calls = log_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "Jobs: colmap=colmap-sfm-demo-scene-20260413-150000",
            result.stderr,
        )
        self.assertEqual(
            kubectl_calls,
            [
                next(call for call in kubectl_calls if "pvc.yaml" in call),
                next(call for call in kubectl_calls if "colmap-sfm.job.yaml" in call),
                next(call for call in kubectl_calls if "train-3dgs.job.yaml" in call),
            ],
        )
        self.assertFalse(any(" wait " in call for call in kubectl_calls))
        self.assertFalse(any(" logs " in call for call in kubectl_calls))

    def test_submit_scene_uses_shared_colmap_validation_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("require_colmap_submission_inputs()", submit_script)
        self.assertEqual(
            submit_script.count(
                "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)"
            ),
            1,
        )

    def test_submit_scene_uses_shared_manifest_staging_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("stage_submit_scene_manifests()", submit_script)
        self.assertNotIn(
            'render_server "${root}/k8s/rbac/scene-runner.rbac.yaml" >"${tmpdir}/rbac.yaml"',
            submit_script,
        )
        self.assertNotIn(
            'render_local "${root}/configs/pvc.yaml" >"${tmpdir}/pvc.yaml"',
            submit_script,
        )

    def test_submit_scene_uses_mode_aware_manifest_staging_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("stage_submit_scene_manifests_for_mode()", submit_script)
        self.assertIn('stage_submit_scene_manifests_for_mode "server"', submit_script)
        self.assertIn('stage_submit_scene_manifests_for_mode "local"', submit_script)
        self.assertEqual(
            submit_script.count('stage_submit_scene_manifests "$mode" "${manifest_pairs[@]}"'),
            1,
        )

    def test_submit_scene_uses_shared_render_pipeline_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("render_scene_manifest_with_perl()", submit_script)
        self.assertEqual(submit_script.count("perl -0777 -pe"), 1)
        self.assertEqual(
            submit_script.count('COLMAP_GPU_RESOURCES="$colmap_gpu_resources"'),
            1,
        )

    def test_submit_scene_uses_shared_render_arg_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("append_scene_render_sed_args_for_mode()", submit_script)
        self.assertIn('append_scene_render_sed_args_for_mode "$mode"', submit_script)
        self.assertEqual(submit_script.count('SCENE_RENDER_SED_ARGS+=("${mode_args[@]}")'), 1)

    def test_submit_scene_uses_shared_render_perl_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("build_scene_render_perl_script()", submit_script)
        self.assertIn(
            'perl_script="$(build_scene_render_perl_script "$mode")"',
            submit_script,
        )
        self.assertEqual(
            submit_script.count("s/# __COLMAP_GPU_RESOURCES__/$ENV{COLMAP_GPU_RESOURCES}/g"),
            1,
        )

    def test_submit_scene_uses_shared_render_mode_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("render_scene_manifest_for_mode()", submit_script)
        self.assertIn('render_scene_manifest_for_mode "$mode" "$src"', submit_script)
        self.assertNotIn("render_local() {", submit_script)
        self.assertNotIn("render_server() {", submit_script)
        self.assertEqual(
            submit_script.count('append_scene_render_sed_args_for_mode "$mode"'),
            1,
        )

    def test_submit_scene_uses_shared_buildctx_validation_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("require_buildctx_upload_inputs()", submit_script)
        self.assertEqual(
            submit_script.count(
                "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload."
            ),
            1,
        )

    def test_submit_scene_uses_shared_buildctx_submit_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("submit_staged_buildctx_upload_job()", submit_script)
        self.assertEqual(submit_script.count("require_buildctx_upload_inputs"), 2)
        self.assertIn(
            'run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode"',
            submit_script,
        )

    def test_submit_scene_uses_shared_optional_buildctx_submit_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("submit_optional_buildctx_upload_job()", submit_script)
        self.assertIn(
            'submit_optional_buildctx_upload_job "server" "$namespace"',
            submit_script,
        )
        self.assertIn(
            'submit_optional_buildctx_upload_job \\\n\t\t"local" \\\n\t\t"$namespace"',
            submit_script,
        )
        self.assertEqual(
            submit_script.count('if [[ "$SUBMIT_BUILDCTX_UPLOAD_JOB" != "1" ]]; then'),
            1,
        )

    def test_submit_scene_uses_shared_optional_job_submit_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("submit_optional_staged_scene_job()", submit_script)
        self.assertEqual(submit_script.count("submit_optional_staged_scene_job \\\n"), 2)
        self.assertIn(
            '"$RUN_COLMAP" \\\n\t\t"${tmpdir}/colmap-sfm.job.yaml"',
            submit_script,
        )
        self.assertIn(
            '"$RUN_TRAIN" \\\n\t\t"${tmpdir}/train-3dgs.job.yaml"',
            submit_script,
        )
        self.assertIn('if [[ "$enabled" != "1" ]]; then', submit_script)
        self.assertIn(
            'run_staged_k8s_job "$manifest_path" "$namespace" "$job_name" "$wait_mode"',
            submit_script,
        )

    def test_submit_scene_uses_mode_dispatch_helpers(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertNotIn("submit_scene_server_mode()", submit_script)
        self.assertNotIn("submit_scene_local_mode()", submit_script)
        self.assertIn('case "$MODE" in', submit_script)
        self.assertIn(
            '\tserver)\n\t\tsubmit_server_scene_runner "${K8S_NAMESPACE}"',
            submit_script,
        )
        self.assertIn(
            '\tlocal)\n\t\tsubmit_local_scene_runner "$namespace"',
            submit_script,
        )

    def test_submit_scene_uses_shared_server_apply_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("apply_server_scene_manifests()", submit_script)
        self.assertIn('apply_server_scene_manifests "$namespace"', submit_script)
        self.assertEqual(
            submit_script.count(
                'apply_staged_k8s_manifest "${tmpdir}/rbac.yaml" "$namespace"'
            ),
            1,
        )
        self.assertEqual(
            submit_script.count(
                'apply_staged_k8s_manifest "${tmpdir}/runner.yaml" "$namespace"'
            ),
            1,
        )

    def test_submit_scene_uses_shared_server_submission_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("submit_server_scene_runner()", submit_script)
        self.assertIn(
            'submit_server_scene_runner "${K8S_NAMESPACE}"',
            submit_script,
        )
        self.assertEqual(
            submit_script.count('stage_submit_scene_manifests_for_mode "server"'),
            1,
        )
        self.assertEqual(
            submit_script.count("scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}"),
            1,
        )
        self.assertEqual(
            submit_script.count(
                'print_scene_runner_tracking_instructions "$namespace" "$job_name"'
            ),
            1,
        )

    def test_submit_scene_uses_shared_local_submission_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("submit_local_scene_runner()", submit_script)
        self.assertIn('submit_local_scene_runner "$namespace"', submit_script)
        self.assertEqual(
            submit_script.count('stage_submit_scene_manifests_for_mode "local"'),
            1,
        )
        self.assertEqual(
            submit_script.count(
                'print_render_only_scene_output "${tmpdir}/colmap-sfm.job.yaml"'
            ),
            1,
        )
        self.assertEqual(
            submit_script.count('submit_local_scene_pipeline_jobs "$namespace"'),
            1,
        )

    def test_submit_scene_uses_shared_server_tracking_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("print_scene_runner_tracking_instructions()", submit_script)
        self.assertIn(
            'print_scene_runner_tracking_instructions "$namespace" "$job_name"',
            submit_script,
        )
        self.assertEqual(
            submit_script.count("scene-runner-${SCENE_ID_K8S}-${RUN_ID_K8S}"),
            1,
        )

    def test_submit_scene_uses_shared_render_only_output_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("print_render_only_scene_output()", submit_script)
        self.assertIn(
            'print_render_only_scene_output "${tmpdir}/colmap-sfm.job.yaml"',
            submit_script,
        )
        self.assertEqual(submit_script.count("Rendered manifests in: ${tmpdir}"), 1)

    def test_submit_scene_uses_shared_local_job_state_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("prepare_local_scene_job_state()", submit_script)
        self.assertIn("prepare_local_scene_job_state", submit_script)
        self.assertEqual(submit_script.count('SCENE_LOCAL_JOB_WAIT_MODE="skip"'), 1)
        self.assertIn('"$SCENE_LOCAL_COLMAP_JOB"', submit_script)
        self.assertIn('"$SCENE_LOCAL_TRAIN_JOB"', submit_script)
        self.assertIn('"$SCENE_LOCAL_BUILDCTX_JOB"', submit_script)

    def test_submit_scene_uses_shared_local_pipeline_submit_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("submit_local_scene_pipeline_jobs()", submit_script)
        self.assertIn('submit_local_scene_pipeline_jobs "$namespace"', submit_script)
        self.assertEqual(
            submit_script.count('apply_staged_k8s_manifest "${tmpdir}/pvc.yaml" "$namespace"'),
            1,
        )
        self.assertEqual(submit_script.count("submit_optional_staged_scene_job \\\n"), 2)

    def test_submit_scene_uses_shared_node_selector_helper(self) -> None:
        submit_script = SUBMIT_SCENE_SCRIPT.read_text(encoding="utf-8")

        self.assertIn("build_node_selector_block()", submit_script)
        self.assertEqual(submit_script.count("nodeSelector:"), 1)
        self.assertIn(
            'colmap_node_affinity="$(build_node_selector_block "${COLMAP_NODE_SELECTOR:-}")"',
            submit_script,
        )
        self.assertIn(
            'train_node_affinity="$(build_node_selector_block "${TRAIN_NODE_SELECTOR:-}")"',
            submit_script,
        )

    def test_submit_scene_render_only_preserves_manifest_staging_layout(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            staged_dir = root / "rendered-manifests"

            fake_mktemp = fake_bin / "mktemp"
            fake_mktemp.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'mkdir -p "${STAGED_DIR:?}"',
                        'printf "%s\\n" "${STAGED_DIR}"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_mktemp.chmod(fake_mktemp.stat().st_mode | 0o111)

            fake_rm = fake_bin / "rm"
            fake_rm.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_rm.chmod(fake_rm.stat().st_mode | 0o111)

            result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT)],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "STAGED_DIR": str(staged_dir),
                    "RENDER_ONLY": "1",
                    "WAIT_FOR_JOBS": "0",
                    "SECRET_SOURCE_NAMESPACE": "demo-ns",
                    "K8S_NAMESPACE": "demo-ns",
                    "PVC_NAME": "splat-pvc",
                    "SCENE_ID": "demo-scene",
                    "RUN_ID": "20260413-170000",
                    "S3_BUCKET": "ihv-demo",
                    "S3_PREFIX_IN": "input/demo",
                    "S3_PREFIX_OUT": "output/demo",
                    "S3_SECRET_NAME": "s3-credentials",
                    "COLMAP_IMAGE": "colmap:test",
                    "TRAIN_IMAGE": "trainer:test",
                    "COLMAP_PRESET": "sequential",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"Rendered manifests in: {staged_dir}", result.stderr)
            self.assertEqual(
                sorted(path.name for path in staged_dir.iterdir()),
                [
                    "colmap-sfm.job.yaml",
                    "pvc.yaml",
                    "train-3dgs.job.yaml",
                    "upload-buildctx.job.yaml",
                    "upload.job.yaml",
                ],
            )
            colmap_manifest = (staged_dir / "colmap-sfm.job.yaml").read_text(encoding="utf-8")
            train_manifest = (staged_dir / "train-3dgs.job.yaml").read_text(encoding="utf-8")
            self.assertIn(
                'requests:\n              cpu: "8"\n              memory: "32Gi"\n              ephemeral-storage: "200Gi"',
                colmap_manifest,
            )
            self.assertIn(
                'limits:\n              cpu: "9.6"\n              memory: "39320Mi"\n              ephemeral-storage: "200Gi"',
                colmap_manifest,
            )
            self.assertIn('value: "/work/input/images"', colmap_manifest)
            self.assertIn(
                'requests:\n              cpu: "8"\n              memory: "48Gi"\n              ephemeral-storage: "200Gi"',
                train_manifest,
            )
            self.assertIn(
                'limits:\n              cpu: "9.6"\n              memory: "58982Mi"\n              ephemeral-storage: "200Gi"',
                train_manifest,
            )
            self.assertIn('value: "/work/input/images"', train_manifest)
            self.assertTrue(result.stdout)

    def test_submit_scene_buildctx_upload_requires_context_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "kubectl.log"
            storage_config_path = root / "storage.yaml"
            storage_config_path.write_text(
                "env:\n  STORAGE_LOAD_K8S_SECRET: 0\n",
                encoding="utf-8",
            )

            fake_kubectl = fake_bin / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f"printf '%s\\n' \"$*\" >> {shlex.quote(str(log_path))}",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            base_env = {
                **os.environ,
                "PATH": f"{fake_bin}:/usr/bin:/bin",
                "STORAGE_CONFIG_PATH": str(storage_config_path),
                "SUBMIT_BUILDCTX_UPLOAD_JOB": "1",
                "S3_CONTEXT_BUCKET": "",
                "S3_CONTEXT_KEY": "",
                "WAIT_FOR_JOBS": "0",
                "SECRET_SOURCE_NAMESPACE": "demo-ns",
                "K8S_NAMESPACE": "demo-ns",
                "PVC_NAME": "splat-pvc",
                "SCENE_ID": "demo-scene",
                "RUN_ID": "20260413-180000",
                "S3_BUCKET": "ihv-demo",
                "S3_PREFIX_IN": "input/demo",
                "S3_PREFIX_OUT": "output/demo",
                "S3_SECRET_NAME": "s3-credentials",
                "COLMAP_IMAGE": "colmap:test",
                "TRAIN_IMAGE": "trainer:test",
                "COLMAP_PRESET": "sequential",
            }

            local_result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT)],
                cwd=REPO_ROOT,
                env={
                    **base_env,
                    "RUN_COLMAP": "0",
                    "RUN_TRAIN": "0",
                },
                check=False,
                capture_output=True,
                text=True,
            )
            local_calls = log_path.read_text(encoding="utf-8").splitlines()
            log_path.write_text("", encoding="utf-8")

            server_result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT), "--server"],
                cwd=REPO_ROOT,
                env=base_env,
                check=False,
                capture_output=True,
                text=True,
            )
            server_calls = log_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(local_result.returncode, 2)
        self.assertIn(
            "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload.",
            local_result.stderr,
        )
        self.assertTrue(any("pvc.yaml" in call for call in local_calls))
        self.assertFalse(any("upload-buildctx.job.yaml" in call for call in local_calls))

        self.assertEqual(server_result.returncode, 2)
        self.assertIn(
            "Missing S3_CONTEXT_BUCKET or S3_CONTEXT_KEY for buildctx upload.",
            server_result.stderr,
        )
        self.assertTrue(any("rbac.yaml" in call for call in server_calls))
        self.assertTrue(any("runner.yaml" in call for call in server_calls))
        self.assertFalse(any("upload-buildctx.job.yaml" in call for call in server_calls))

    def test_submit_scene_server_manifests_preserve_server_render_args(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            staged_dir = root / "rendered-manifests"
            log_path = root / "kubectl.log"

            fake_mktemp = fake_bin / "mktemp"
            fake_mktemp.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'mkdir -p "${STAGED_DIR:?}"',
                        'printf "%s\\n" "${STAGED_DIR}"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_mktemp.chmod(fake_mktemp.stat().st_mode | 0o111)

            fake_rm = fake_bin / "rm"
            fake_rm.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_rm.chmod(fake_rm.stat().st_mode | 0o111)

            fake_kubectl = fake_bin / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        f"printf '%s\\n' \"$*\" >> {shlex.quote(str(log_path))}",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_kubectl.chmod(fake_kubectl.stat().st_mode | 0o111)

            result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT), "--server"],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "STAGED_DIR": str(staged_dir),
                    "WAIT_FOR_JOBS": "0",
                    "SECRET_SOURCE_NAMESPACE": "demo-ns",
                    "K8S_NAMESPACE": "demo-ns",
                    "PVC_NAME": "splat-pvc",
                    "SCENE_ID": "demo-scene",
                    "RUN_ID": "20260413-191500",
                    "S3_BUCKET": "ihv-demo",
                    "S3_PREFIX_IN": "input/demo",
                    "S3_PREFIX_OUT": "output/demo",
                    "S3_SECRET_NAME": "s3-credentials",
                    "COLMAP_IMAGE": "colmap:test",
                    "TRAIN_IMAGE": "trainer:test",
                    "COLMAP_PRESET": "sequential",
                    "KUBECTL_IMAGE": "kubectl:test",
                    "GPU_PREFLIGHT_ENABLED": "0",
                },
                check=False,
                capture_output=True,
                text=True,
            )
            rbac_manifest = (staged_dir / "rbac.yaml").read_text(encoding="utf-8")
            runner_manifest = (staged_dir / "runner.yaml").read_text(encoding="utf-8")
            kubectl_calls = log_path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("namespace: demo-ns", rbac_manifest)
        self.assertIn('value: "demo-ns"', runner_manifest)
        self.assertIn("S3_PREFIX_IN_SOURCES", runner_manifest)
        self.assertIn('value: "/work/input/images"', runner_manifest)
        self.assertIn("image: kubectl:test", runner_manifest)
        self.assertEqual(
            CHECK_RATIO.find_ratio_violations(staged_dir.resolve(), 1.2, ["."]),
            [],
        )
        self.assertTrue(any("rbac.yaml" in call for call in kubectl_calls))
        self.assertTrue(any("runner.yaml" in call for call in kubectl_calls))

    def test_submit_scene_render_only_preserves_node_selector_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            staged_dir = root / "rendered-manifests"

            fake_mktemp = fake_bin / "mktemp"
            fake_mktemp.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'mkdir -p "${STAGED_DIR:?}"',
                        'printf "%s\\n" "${STAGED_DIR}"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_mktemp.chmod(fake_mktemp.stat().st_mode | 0o111)

            fake_rm = fake_bin / "rm"
            fake_rm.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_rm.chmod(fake_rm.stat().st_mode | 0o111)

            result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT)],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "STAGED_DIR": str(staged_dir),
                    "RENDER_ONLY": "1",
                    "WAIT_FOR_JOBS": "0",
                    "SECRET_SOURCE_NAMESPACE": "demo-ns",
                    "K8S_NAMESPACE": "demo-ns",
                    "PVC_NAME": "splat-pvc",
                    "SCENE_ID": "demo-scene",
                    "RUN_ID": "20260413-181000",
                    "S3_BUCKET": "ihv-demo",
                    "S3_PREFIX_IN": "input/demo",
                    "S3_PREFIX_OUT": "output/demo",
                    "S3_SECRET_NAME": "s3-credentials",
                    "COLMAP_IMAGE": "colmap:test",
                    "TRAIN_IMAGE": "trainer:test",
                    "COLMAP_PRESET": "sequential",
                    "COLMAP_NODE_SELECTOR": "accelerator: a100",
                    "TRAIN_NODE_SELECTOR": "workload: trainer",
                },
                check=False,
                capture_output=True,
                text=True,
            )
            colmap_manifest = (staged_dir / "colmap-sfm.job.yaml").read_text(encoding="utf-8")
            train_manifest = (staged_dir / "train-3dgs.job.yaml").read_text(encoding="utf-8")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("nodeSelector:\n        accelerator: a100\n", colmap_manifest)
        self.assertIn("nodeSelector:\n        workload: trainer\n", train_manifest)
        self.assertIn('value: "/work/input/images"', train_manifest)

    def test_submit_scene_requires_colmap_inputs_only_when_colmap_runs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            scene_config_path = root / "scene.yaml"
            scene_config_path.write_text(
                "\n".join(
                    [
                        "env:",
                        "  S3_PREFIX_IN: ${EMPTY_SCENE_PREFIX}",
                        "  S3_PREFIX_IN_SOURCES: ${EMPTY_SCENE_PREFIX}",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            missing_prefix_result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT)],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "SCENE_CONFIG_PATH": str(scene_config_path),
                    "EMPTY_SCENE_PREFIX": "",
                    "SECRET_SOURCE_NAMESPACE": "demo-ns",
                    "K8S_NAMESPACE": "demo-ns",
                    "PVC_NAME": "splat-pvc",
                    "SCENE_ID": "demo-scene",
                    "RUN_ID": "20260413-160000",
                    "S3_BUCKET": "ihv-demo",
                    "S3_PREFIX_OUT": "output/demo",
                    "S3_SECRET_NAME": "s3-credentials",
                    "COLMAP_IMAGE": "colmap:test",
                    "COLMAP_PRESET": "sequential",
                    "TRAIN_IMAGE": "trainer:test",
                },
                check=False,
                capture_output=True,
                text=True,
            )

            skipped_colmap_result = subprocess.run(
                ["bash", str(SUBMIT_SCENE_SCRIPT)],
                cwd=REPO_ROOT,
                env={
                    **os.environ,
                    "SCENE_CONFIG_PATH": str(scene_config_path),
                    "EMPTY_SCENE_PREFIX": "",
                    "RUN_COLMAP": "0",
                    "RUN_TRAIN": "1",
                    "RENDER_ONLY": "1",
                    "SECRET_SOURCE_NAMESPACE": "demo-ns",
                    "K8S_NAMESPACE": "demo-ns",
                    "PVC_NAME": "splat-pvc",
                    "SCENE_ID": "demo-scene",
                    "RUN_ID": "20260413-160100",
                    "S3_BUCKET": "ihv-demo",
                    "S3_PREFIX_OUT": "output/demo",
                    "S3_SECRET_NAME": "s3-credentials",
                    "COLMAP_IMAGE": "colmap:test",
                    "COLMAP_PRESET": "sequential",
                    "TRAIN_IMAGE": "trainer:test",
                },
                check=False,
                capture_output=True,
                text=True,
            )

        self.assertEqual(missing_prefix_result.returncode, 2)
        self.assertIn(
            "Must set S3_PREFIX_IN (single source) or S3_PREFIX_IN_SOURCES (multi-source)",
            missing_prefix_result.stderr,
        )
        self.assertEqual(skipped_colmap_result.returncode, 0, skipped_colmap_result.stderr)
        self.assertIn("Rendered manifests in:", skipped_colmap_result.stderr)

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

    def _run_build_images_in_k8s(
        self,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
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
                        'if [[ -n "${FAKE_COMMAND_LOG:-}" ]]; then',
                        '  printf "%s\n" "$*" >> "${FAKE_COMMAND_LOG}"',
                        "fi",
                        'if [[ "${1:-}" != "-n" ]]; then',
                        "  echo 'unexpected kubectl namespace args' >&2",
                        "  exit 99",
                        "fi",
                        "shift 2",
                        'if [[ "${1:-}" == "delete" ]]; then',
                        "  exit 0",
                        "fi",
                        'if [[ "${1:-}" == "wait" ]]; then',
                        "  exit 0",
                        "fi",
                        'if [[ "${1:-}" != "apply" ]]; then',
                        "  echo 'unexpected kubectl command' >&2",
                        "  exit 99",
                        "fi",
                        "shift",
                        'while [[ "${1:-}" == --* ]]; do',
                        "  shift",
                        "done",
                        'if [[ "${1:-}" != "-f" ]]; then',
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
                    "BUILD_COLMAP": "1",
                    "BUILD_TRAIN": "1",
                    "WAIT_FOR_COMPLETION": "0",
                    "KUBECTL_VALIDATE": "false",
                    "TAG": "test-build-images",
                }
            )
            if extra_env is not None:
                env.update(extra_env)

            result = subprocess.run(
                [bash_bin, str(BUILD_IMAGES_PATH)],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )
            captured_yamls = {
                path.name: path.read_text(encoding="utf-8")
                for path in capture_dir.glob("*.yaml")
            }

        return result, captured_yamls

    def _run_push_image_from_pod(
        self,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], dict[str, str]]:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            capture_dir = root / "captures"
            capture_dir.mkdir()

            fake_kubectl = fake_bin / "kubectl"
            fake_kubectl.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'capture_dir="${FAKE_CAPTURE_DIR:?}"',
                        'if [[ "${1:-}" != "-n" ]]; then',
                        "  echo 'unexpected kubectl namespace args' >&2",
                        "  exit 99",
                        "fi",
                        "shift 2",
                        'if [[ "${1:-}" == "delete" ]]; then',
                        "  exit 0",
                        "fi",
                        'if [[ "${1:-}" == "wait" ]]; then',
                        "  exit 0",
                        "fi",
                        'if [[ "${1:-}" != "apply" ]]; then',
                        "  echo 'unexpected kubectl command' >&2",
                        "  exit 99",
                        "fi",
                        "shift",
                        'if [[ "${1:-}" != "-f" ]]; then',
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
                    "K8S_NAMESPACE": "relay-ns",
                    "SECRET_SOURCE_NAMESPACE": "relay-ns",
                    "SOURCE_POD": "build-train-20260414-071451-r2-rj9jh",
                    "DESTINATION_IMAGE": (
                        "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/"
                        "splat-trainer:20260414-rebuild3"
                    ),
                    "WAIT_FOR_COMPLETION": "0",
                    "IMAGE_PUSH_JOB_NAME": "push-image-demo",
                }
            )
            if extra_env is not None:
                env.update(extra_env)

            result = subprocess.run(
                ["bash", str(PUSH_IMAGE_FROM_POD_SCRIPT)],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )
            captured_yamls = {
                path.name: path.read_text(encoding="utf-8")
                for path in capture_dir.glob("*.yaml")
            }

        return result, captured_yamls

    def test_build_images_in_k8s_wires_gitlab_token_secret_for_clone_auth(self) -> None:
        result, captured_yamls = self._run_build_images_in_k8s(
            {
                "GIT_CLONE_SECRET_NAME": "gitlab-git-token",
                "TAG": "token-test",
            }
        )

        self.assertEqual(result.returncode, 0, result.stderr)

        train_base_yaml = captured_yamls["build-train-base.yaml"]
        train_yaml = captured_yamls["build-train.yaml"]
        colmap_yaml = captured_yamls["build-colmap.yaml"]

        expected_clone_url = "https://gitlab.nrp-nautilus.io/ihv-cenic1/ihv.git"
        expected_skopeo_image = "quay.io/skopeo/stable:v1.21.0"

        self.assertIn(f'value: "{expected_clone_url}"', train_base_yaml)
        self.assertIn(f'value: "{expected_clone_url}"', train_yaml)
        self.assertIn(f'value: "{expected_clone_url}"', colmap_yaml)
        self.assertIn("Using git clone build context", result.stderr)
        self.assertIn("name: GIT_USERNAME", train_base_yaml)
        self.assertIn("name: GIT_PASSWORD", train_base_yaml)
        self.assertIn("name: gitlab-git-token", train_base_yaml)
        self.assertIn("key: username", train_base_yaml)
        self.assertIn("key: password", train_base_yaml)
        self.assertIn("name: GIT_USERNAME", train_yaml)
        self.assertIn("name: GIT_PASSWORD", train_yaml)
        self.assertIn("name: gitlab-git-token", train_yaml)
        self.assertIn(f"image: {expected_skopeo_image}", train_yaml)
        self.assertIn("name: prepare-image-tar", train_yaml)
        self.assertIn('ln -sfn "/image-tar/', train_yaml)
        self.assertIn(" /src/image.tar", train_yaml)
        self.assertIn("- name: image-tar\n          emptyDir: {}", train_yaml)
        self.assertIn(" --tarPath=/workspace/image.tar", train_yaml)
        self.assertIn(" --no-push", train_yaml)
        self.assertIn("docker-archive:/workspace/image.tar:", train_yaml)
        self.assertIn("docker://", train_yaml)
        self.assertIn(" --debug", train_yaml)
        self.assertIn(" --retry-times=20", train_yaml)
        self.assertIn(f"image: {expected_skopeo_image}", colmap_yaml)
        self.assertIn("name: prepare-image-tar", colmap_yaml)
        self.assertIn('ln -sfn "/image-tar/', colmap_yaml)
        self.assertIn(" /src/image.tar", colmap_yaml)
        self.assertIn("- name: image-tar\n          emptyDir: {}", colmap_yaml)
        self.assertIn(" --tarPath=/workspace/image.tar", colmap_yaml)
        self.assertIn(" --no-push", colmap_yaml)
        self.assertIn("docker-archive:/workspace/image.tar:", colmap_yaml)
        self.assertIn("docker://", colmap_yaml)
        self.assertIn(" --debug", colmap_yaml)
        self.assertIn(" --retry-times=20", colmap_yaml)

    def test_build_images_in_k8s_uses_pvc_backed_image_tar_staging_when_configured(
        self,
    ) -> None:
        result, captured_yamls = self._run_build_images_in_k8s(
            {
                "GIT_CLONE_SECRET_NAME": "gitlab-git-token",
                "IMAGE_TAR_PVC_NAME": "splat-work",
                "TAG": "tar-pvc-test",
            }
        )

        self.assertEqual(result.returncode, 0, result.stderr)

        train_yaml = captured_yamls["build-train.yaml"]
        colmap_yaml = captured_yamls["build-colmap.yaml"]

        self.assertIn("Using PVC-backed image tar staging: splat-work", result.stderr)
        self.assertIn(
            "- name: image-tar\n"
            "          persistentVolumeClaim:\n"
            "            claimName: splat-work",
            train_yaml,
        )
        self.assertIn(
            "- name: image-tar\n"
            "          persistentVolumeClaim:\n"
            "            claimName: splat-work",
            colmap_yaml,
        )
        self.assertIn(" --tarPath=/workspace/image.tar", train_yaml)
        self.assertIn("docker-archive:/workspace/image.tar:", train_yaml)

    def test_build_images_in_k8s_auto_prefers_git_over_s3_when_clone_auth_exists(self) -> None:
        result, captured_yamls = self._run_build_images_in_k8s(
            {
                "GIT_CLONE_SSH_SECRET_NAME": "gitlab-ssh-key",
                "S3_CONTEXT_BUCKET": "ihv-cenic",
                "S3_CONTEXT_KEY": "buildctx/splat-buildctx-min.tgz",
                "COLMAP_S3_CONTEXT_KEY": "buildctx/colmap-buildctx-min.tgz",
                "TAG": "git-auto-test",
            }
        )

        self.assertEqual(result.returncode, 0, result.stderr)

        train_base_yaml = captured_yamls["build-train-base.yaml"]
        colmap_yaml = captured_yamls["build-colmap.yaml"]

        self.assertIn(
            "name: GIT_CLONE_URL\n"
            '              value: "git@gitlab.nrp-nautilus.io:ihv-cenic1/ihv.git"',
            train_base_yaml,
        )
        self.assertIn("name: GIT_SSH_COMMAND", train_base_yaml)
        self.assertIn("secretName: gitlab-ssh-key", train_base_yaml)
        self.assertIn('name: S3_CONTEXT_BUCKET\n              value: ""', train_base_yaml)
        self.assertIn('name: S3_CONTEXT_KEY\n              value: ""', train_base_yaml)
        self.assertIn('name: S3_CONTEXT_BUCKET\n              value: ""', colmap_yaml)
        self.assertIn('name: S3_CONTEXT_KEY\n              value: ""', colmap_yaml)
        self.assertIn("Using git clone build context", result.stderr)

    def test_build_images_in_k8s_auto_falls_back_to_s3_without_clone_auth(self) -> None:
        result, captured_yamls = self._run_build_images_in_k8s(
            {
                "S3_CONTEXT_BUCKET": "ihv-cenic",
                "S3_CONTEXT_KEY": "buildctx/splat-buildctx-min.tgz",
                "COLMAP_S3_CONTEXT_KEY": "buildctx/colmap-buildctx-min.tgz",
                "TAG": "s3-auto-test",
            }
        )

        self.assertEqual(result.returncode, 0, result.stderr)

        train_base_yaml = captured_yamls["build-train-base.yaml"]
        colmap_yaml = captured_yamls["build-colmap.yaml"]

        self.assertIn('name: GIT_CLONE_URL\n              value: ""', train_base_yaml)
        self.assertIn(
            'name: S3_CONTEXT_BUCKET\n              value: "ihv-cenic"',
            train_base_yaml,
        )
        self.assertIn(
            'name: S3_CONTEXT_KEY\n              value: "buildctx/splat-buildctx-min.tgz"',
            train_base_yaml,
        )
        self.assertIn('name: GIT_CLONE_URL\n              value: ""', colmap_yaml)
        self.assertIn(
            'name: S3_CONTEXT_KEY\n              value: "buildctx/colmap-buildctx-min.tgz"',
            colmap_yaml,
        )
        self.assertIn("Using S3 build context fallback", result.stderr)

    def test_build_images_in_k8s_errors_when_no_clone_auth_or_s3_context_exists(self) -> None:
        result, captured_yamls = self._run_build_images_in_k8s({"TAG": "missing-source-test"})

        self.assertEqual(result.returncode, 2)
        self.assertEqual(captured_yamls, {})
        self.assertIn(
            "No build context source available. Set GIT_CLONE_SSH_SECRET_NAME or "
            "GIT_CLONE_SECRET_NAME for repo-clone builds, or set BUILD_CONTEXT_SOURCE=s3 "
            "with S3_CONTEXT_BUCKET and S3_CONTEXT_KEY.",
            result.stderr,
        )

    def test_push_image_from_pod_renders_cross_namespace_exec_rbac(self) -> None:
        result, captured_yamls = self._run_push_image_from_pod(
            {
                "SOURCE_NAMESPACE": "source-ns",
                "KUBECTL_IMAGE": "kubectl:test",
                "SKOPEO_IMAGE": "skopeo:test",
            }
        )

        self.assertEqual(result.returncode, 0, result.stderr)

        rbac_yaml = captured_yamls["rbac.yaml"]
        job_yaml = captured_yamls["push-image.job.yaml"]

        self.assertIn("name: splat-image-tar-pusher", rbac_yaml)
        self.assertIn("namespace: relay-ns", rbac_yaml)
        self.assertIn("namespace: source-ns", rbac_yaml)
        self.assertIn('resources: ["pods/exec"]', rbac_yaml)
        self.assertIn('verbs: ["create"]', rbac_yaml)
        self.assertIn("kind: Job", job_yaml)
        self.assertIn("name: push-image-demo", job_yaml)
        self.assertIn("serviceAccountName: splat-image-tar-pusher", job_yaml)
        self.assertIn("image: kubectl:test", job_yaml)
        self.assertIn("image: skopeo:test", job_yaml)
        self.assertIn(
            'value: "source-ns"',
            job_yaml,
        )
        self.assertIn(
            'value: "build-train-20260414-071451-r2-rj9jh"',
            job_yaml,
        )
        self.assertIn(
            "docker-archive:/workspace/image.tar:"
            "gitlab-registry.nrp-nautilus.io/ihv-cenic1/ihv/"
            "splat-trainer:20260414-rebuild3",
            job_yaml,
        )
        self.assertIn(" --debug", job_yaml)
        self.assertIn(" --retry-times=20", job_yaml)
        self.assertIn("Submitted in-cluster image push relay job.", result.stderr)
        self.assertIn("export PUSH_IMAGE_JOB=push-image-demo", result.stdout)

    def test_push_image_from_pod_defaults_namespace_with_empty_container(self) -> None:
        result, captured_yamls = self._run_push_image_from_pod({"SOURCE_CONTAINER": ""})

        self.assertEqual(result.returncode, 0, result.stderr)

        job_yaml = captured_yamls["push-image.job.yaml"]

        self.assertIn('value: "relay-ns"', job_yaml)
        self.assertIn('value: ""', job_yaml)
        self.assertIn('if [ -n "${SOURCE_CONTAINER}" ]; then', job_yaml)
        self.assertIn(
            'cat "${SOURCE_IMAGE_TAR_PATH}" > /workspace/image.tar',
            job_yaml,
        )

    def test_push_image_from_pod_retries_failed_push_job_attempts(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            wait_helper = root / "wait_job.sh"
            wait_state = root / "wait_attempts.txt"

            wait_helper.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'state_file="${FAKE_WAIT_COUNTER_FILE:?}"',
                        "count=0",
                        'if [[ -f "${state_file}" ]]; then',
                        '  count="$(cat "${state_file}")"',
                        "fi",
                        'count="$((count + 1))"',
                        'printf "%s\n" "${count}" > "${state_file}"',
                        'if [[ "${count}" -lt 2 ]]; then',
                        "  echo 'simulated push job failure' >&2",
                        "  exit 1",
                        "fi",
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            wait_helper.chmod(wait_helper.stat().st_mode | 0o111)

            result, captured_yamls = self._run_push_image_from_pod(
                {
                    "FAKE_WAIT_COUNTER_FILE": str(wait_state),
                    "PUSH_JOB_RETRIES": "2",
                    "PUSH_JOB_RETRY_DELAY_SECONDS": "0",
                    "WAIT_JOB_HELPER": str(wait_helper),
                    "WAIT_FOR_COMPLETION": "1",
                }
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Push job attempt 1/2 failed; retrying in 0s...", result.stderr)
            self.assertEqual(wait_state.read_text(encoding="utf-8").strip(), "2")
            self.assertIn("kind: Job", captured_yamls["push-image.job.yaml"])

    def test_push_image_from_pod_job_template_exists(self) -> None:
        template = PUSH_IMAGE_FROM_POD_JOB_PATH.read_text(encoding="utf-8")

        self.assertIn("kind: Job", template)
        self.assertIn("backoffLimit: 1", template)
        self.assertIn("serviceAccountName: splat-image-tar-pusher", template)

    def test_build_colmap_job_template_stages_required_helpers(self) -> None:
        template = (
            REPO_ROOT / "splat" / "k8s" / "jobs" / "build-colmap-image.job.yaml"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "mkdir -p /src/colmap-buildctx/configs /src/colmap-buildctx/images/colmap-runner "
            "/src/colmap-buildctx/images/splat-trainer /src/colmap-buildctx/scripts/python",
            template,
        )
        self.assertIn(
            "cp /src/splat/images/splat-trainer/pipeline_common.sh "
            "/src/colmap-buildctx/images/splat-trainer/pipeline_common.sh",
            template,
        )
        self.assertIn(
            "cp /src/splat/images/colmap-runner/colmap_helpers.sh "
            "/src/colmap-buildctx/images/colmap-runner/colmap_helpers.sh",
            template,
        )

    def test_colmap_dockerfile_preserves_runtime_helper_layout(self) -> None:
        dockerfile = (
            REPO_ROOT / "splat" / "images" / "colmap-runner" / "Dockerfile"
        ).read_text(encoding="utf-8")
        entrypoint = COLMAP_RUNNER_PATH.read_text(encoding="utf-8")

        self.assertIn(
            "COPY images/splat-trainer/pipeline_common.sh /opt/splat/bin/pipeline_common.sh",
            dockerfile,
        )
        self.assertIn(
            'source "${script_dir}/pipeline_common.sh"',
            entrypoint,
        )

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

            aws_args_file = root / "aws-args.txt"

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
                        'printf "%s\n" "$@" > "$AWS_ARGS_FILE"',
                        'if [[ "${1:-}" == "s3" && "${2:-}" == "sync" ]]; then',
                        '  dst="$4"',
                        '  mkdir -p "$dst"',
                        '  cp -a "${FAKE_S3_SRC_DIR%/}/." "${dst%/}/"',
                        "fi",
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
                    "source '"
                    + str(
                        REPO_ROOT / "splat" / "images" / "splat-trainer" / "pipeline_common.sh"
                    )
                    + "'\n"
                    "timing_log() { :; }\n"
                    "source '"
                    + str(
                        REPO_ROOT / "splat" / "images" / "colmap-runner" / "colmap_helpers.sh"
                    )
                    + "'\n"
                    "export S3_BUCKET=demo-bucket\n"
                    "export S3_PREFIX_IN=prefix/\n"
                    "export IMAGES_DIR='" + str(images_dir) + "'\n"
                    "export FAKE_S3_SRC_DIR='" + str(source_dir) + "'\n"
                    "export AWS_ARGS_FILE='" + str(aws_args_file) + "'\n"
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
            aws_args = aws_args_file.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(staged_files, ["fresh.JPG"])
        self.assertIn("s3", aws_args)
        self.assertIn("sync", aws_args)
        self.assertLess(aws_args.index("s3"), aws_args.index("sync"))
        self.assertIn("s3://demo-bucket/prefix/", aws_args)
        self.assertIn(str(images_dir), aws_args)
        self.assertIn("--exclude", aws_args)
        self.assertIn("*", aws_args)
        self.assertIn("--include", aws_args)
        self.assertIn("*.JPG", aws_args)
        self.assertIn("*.jpg", aws_args)
        self.assertIn("*.JPEG", aws_args)
        self.assertIn("*.jpeg", aws_args)

    def test_upload_local_images_syncs_only_jpegs(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            local_dir = root / "local-images"
            local_dir.mkdir()
            (local_dir / "keep.JPG").write_bytes(b"jpg")
            (local_dir / "skip.TIF").write_bytes(b"tif")

            aws_args_file = root / "aws-args.txt"

            fake_aws = fake_bin / "aws"
            fake_aws.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'printf "%s\n" "$@" > "$AWS_ARGS_FILE"',
                        "exit 0",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_aws.chmod(fake_aws.stat().st_mode | 0o111)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "S3_BUCKET": "demo-bucket",
                    "S3_PREFIX_IN": "demo/input/",
                    "LOCAL_IMAGES_DIR": str(local_dir),
                    "AWS_ARGS_FILE": str(aws_args_file),
                }
            )

            result = subprocess.run(
                ["bash", str(REPO_ROOT / "splat" / "scripts" / "upload_local_images.sh")],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            aws_args = aws_args_file.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("s3", aws_args)
        self.assertIn("sync", aws_args)
        self.assertLess(aws_args.index("s3"), aws_args.index("sync"))
        self.assertIn("--no-progress", aws_args)
        self.assertIn("--exclude", aws_args)
        self.assertIn("--include", aws_args)
        self.assertEqual(aws_args.count("*.JPG"), 1)
        self.assertEqual(aws_args.count("*.jpg"), 1)
        self.assertEqual(aws_args.count("*.JPEG"), 1)
        self.assertEqual(aws_args.count("*.jpeg"), 1)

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

    def test_colmap_undistort_selects_best_sparse_model(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()

            images_dir = root / "images"
            images_dir.mkdir()
            (images_dir / "frame_00001.JPG").write_bytes(b"jpg")

            colmap_root = root / "colmap"
            sparse_root = colmap_root / "sparse"
            sparse_zero = sparse_root / "0"
            sparse_one = sparse_root / "1"
            sparse_zero.mkdir(parents=True)
            sparse_one.mkdir(parents=True)
            (colmap_root / "database.db").write_bytes(b"db")

            calls_file = root / "colmap-calls.txt"
            fake_colmap = fake_bin / "colmap"
            fake_colmap.write_text(
                "\n".join(
                    [
                        "#!/usr/bin/env bash",
                        "set -euo pipefail",
                        'printf "%s\\n" "$*" >> "$FAKE_COLMAP_CALLS"',
                        'case "${1:-}" in',
                        '  --version)',
                        '    echo "colmap 3.10"',
                        '    exit 0',
                        '    ;;',
                        '  model_analyzer)',
                        '    case "${3:-}" in',
                        f'      "{sparse_zero}") echo "Registered images: 9" ;;',
                        f'      "{sparse_one}") echo "Registered images: 193" ;;',
                        '      *) echo "Registered images: 0" ;;',
                        '    esac',
                        '    exit 0',
                        '    ;;',
                        '  feature_extractor|sequential_matcher|exhaustive_matcher|mapper)',
                        '    exit 0',
                        '    ;;',
                        '  image_undistorter)',
                        '    output_path=""',
                        '    while [[ $# -gt 0 ]]; do',
                        '      case "$1" in',
                        '        --output_path)',
                        '          output_path="$2"',
                        '          shift 2',
                        '          ;;',
                        '        *) shift ;;',
                        '      esac',
                        '    done',
                        '    mkdir -p "$output_path"',
                        '    exit 0',
                        '    ;;',
                        'esac',
                        "echo 'unexpected colmap invocation' >&2",
                        "exit 99",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            fake_colmap.chmod(fake_colmap.stat().st_mode | 0o111)

            result = subprocess.run(
                [
                    "bash",
                    "-c",
                    "source '"
                    + str(COLMAP_RUNNER_PATH)
                    + "'\n"
                    "prepare_image_inputs() { :; }\n"
                    "validate_images() { :; }\n"
                    "copy_colmap_outputs() { :; }\n"
                    "maybe_upload_s3() { :; }\n"
                    "start_checkpoint_loop() { :; }\n"
                    "stop_checkpoint_loop() { :; }\n"
                    "export PATH='"
                    + str(fake_bin)
                    + ":/usr/bin:/bin'\n"
                    "export FAKE_COLMAP_CALLS='"
                    + str(calls_file)
                    + "'\n"
                    "export COLMAP_CONFIG_PATH='"
                    + str(REPO_ROOT / "splat" / "configs" / "colmap.yaml")
                    + "'\n"
                    "export COLMAP_PRESET=sequential\n"
                    "export COLMAP_IMAGE=colmap:test\n"
                    "export COLMAP_OUTPUT_DIR='"
                    + str(colmap_root)
                    + "'\n"
                    "export PIPELINE_IMAGES_DIR='"
                    + str(images_dir)
                    + "'\n"
                    "export SKIP_S3_DOWNLOAD=1\n"
                    "export RUN_UNDISTORT=1\n"
                    "main\n",
                ],
                cwd=REPO_ROOT,
                check=False,
                capture_output=True,
                text=True,
            )

            calls = calls_file.read_text(encoding="utf-8").splitlines()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(any("model_analyzer --path" in call for call in calls))
        self.assertTrue(
            any(
                "image_undistorter" in call and str(sparse_one) in call
                for call in calls
            ),
            calls,
        )


if __name__ == "__main__":
    unittest.main()
