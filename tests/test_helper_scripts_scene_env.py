"""Coverage-focused tests for scene environment shell defaults."""

from __future__ import annotations

import os
import subprocess
import unittest

from tests.test_helper_scripts_test_support import REPO_ROOT, SCENE_ENV_PATH


class HelperScriptSceneEnvCoverageTests(unittest.TestCase):
    """Exercise the shared scene-environment shell helper behavior."""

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

    def test_scene_env_defaults_jpeg_sync_include(self) -> None:
        result = subprocess.run(
            [
                "bash",
                "-lc",
                "source '" + str(SCENE_ENV_PATH) + "' >/dev/null 2>&1\n"
                "printf '%s' \"${S3_SYNC_INCLUDE}\"\n",
            ],
            cwd=REPO_ROOT,
            env=os.environ.copy(),
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "*.JPG,*.jpg,*.JPEG,*.jpeg")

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

    def test_scene_env_override_replaces_stale_exported_values(self) -> None:
        env = os.environ.copy()
        env["SCENE_CONFIG_PATH"] = str(
            REPO_ROOT / "splat" / "configs" / "scenes" / "h4-20260107.yaml"
        )
        env["SCENE_CONFIG_OVERRIDE"] = "1"
        env["S3_PREFIX_IN"] = "path/to/images/"
        env["S3_PREFIX_IN_SOURCES"] = ""

        result = subprocess.run(
            [
                "bash",
                "-lc",
                "source '" + str(SCENE_ENV_PATH) + "' >/dev/null 2>&1\n"
                'printf \'%s\\n%s\' "${S3_PREFIX_IN}" "${S3_PREFIX_IN_SOURCES}"\n',
            ],
            cwd=REPO_ROOT,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "",
                "BLOCKS/H4/2026-1-7/mini/images/,BLOCKS/H4/2026-1-7/m3m/images/,BLOCKS/H4/2026-1-7/360/images/",
            ],
        )

    def test_scene_env_preserves_explicit_sync_include(self) -> None:
        env = os.environ.copy()
        env["S3_SYNC_INCLUDE"] = "*.jpeg"

        result = subprocess.run(
            [
                "bash",
                "-lc",
                "source '" + str(SCENE_ENV_PATH) + "' >/dev/null 2>&1\n"
                "printf '%s' \"${S3_SYNC_INCLUDE}\"\n",
            ],
            cwd=REPO_ROOT,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "*.jpeg")


if __name__ == "__main__":
    unittest.main()
