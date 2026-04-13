"""Coverage-focused tests for splat build and shell helper scripts."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_helper_scripts_test_support import (
    BUILD_IMAGES_PATH,
    BUILD_PUSH_PATH,
    COLMAP_RUNNER_PATH,
    MONITOR_TRAINER_BUILD_PATH,
    REPO_ROOT,
)


SUBMIT_GPU_SMOKE_PATH = REPO_ROOT / "splat" / "scripts" / "test" / "submit_gpu_smoke.sh"
COMMON_SCRIPT = REPO_ROOT / "splat" / "scripts" / "common.sh"


class HelperScriptSplatBuildCoverageTests(unittest.TestCase):
    """Exercise the splat image-build and shell helper scripts."""

    def test_shell_helper_comments_cover_smoke_rendering_and_name_truncation(self) -> None:
        submit_script = SUBMIT_GPU_SMOKE_PATH.read_text(encoding="utf-8")
        common_script = COMMON_SCRIPT.read_text(encoding="utf-8")

        self.assertIn(
            "Submit a simple GPU smoke-test Job using the trainer image.",
            submit_script,
        )
        self.assertIn("Render the checked-in smoke-test Job template", submit_script)
        self.assertIn("checksum suffix when truncating", common_script)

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
                        'printf \'%s\n%s\n\' "$PIPELINE_INPUT_IMAGES_DIR" '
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
