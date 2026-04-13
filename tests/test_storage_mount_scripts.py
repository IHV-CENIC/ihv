"""Tests for the consolidated local S3 mount script."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.test_ihv_module_loaders import repo_path


REPO_ROOT = repo_path()
MOUNT_SCRIPT = REPO_ROOT / "splat" / "scripts" / "storage" / "mount_s3_local.sh"
RCLONE_HELPER_SCRIPT = REPO_ROOT / "splat" / "scripts" / "storage" / "mount_s3_rclone.sh"
UNMOUNT_SCRIPT = REPO_ROOT / "splat" / "scripts" / "storage" / "unmount_s3_local.sh"


class StorageMountScriptTests(unittest.TestCase):
    """Exercise the local S3 mount and unmount shell helpers."""

    def test_mount_scripts_headers_document_entrypoint_and_rclone_helper(self) -> None:
        mount_text = MOUNT_SCRIPT.read_text(encoding="utf-8")
        rclone_text = RCLONE_HELPER_SCRIPT.read_text(encoding="utf-8")

        self.assertIn(
            "Mount Nautilus Ceph S3 locally with one operator-facing entrypoint.",
            mount_text,
        )
        self.assertIn(
            "Prefix-scoped import/export mounts are only implemented via rclone",
            mount_text,
        )
        self.assertIn(
            "This file is a helper library, not an operator-facing CLI.",
            rclone_text,
        )
        self.assertIn("Homebrew mount limitation", rclone_text)

    def _make_fake_command(self, bin_dir: Path, name: str, log_path: Path) -> Path:
        command_path = bin_dir / name
        command_path.write_text(
            "\n".join(
                [
                    "#!/usr/bin/env bash",
                    "set -euo pipefail",
                    'printf \'CALL:%s\\n\' "$*" >> "${FAKE_LOG}"',
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        command_path.chmod(command_path.stat().st_mode | 0o111)
        return command_path

    def test_root_mode_uses_rclone_mount(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "rclone.log"
            fake_rclone = self._make_fake_command(fake_bin, "rclone", log_path)

            mount_point = root / "bucket"
            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_LOG": str(log_path),
                    "RCLONE_BIN": str(fake_rclone),
                    "RCLONE_DAEMON": "0",
                    "S3_BUCKET": "ihv-test",
                    "AWS_ACCESS_KEY_ID": "akid",
                    "AWS_SECRET_ACCESS_KEY": "secret",
                }
            )

            result = subprocess.run(
                [
                    "bash",
                    str(MOUNT_SCRIPT),
                    "--mode",
                    "root",
                    "--use-rclone",
                    "--mount-point",
                    str(mount_point),
                ],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(mount_point.exists())
            self.assertTrue((mount_point.parent / ".rclone.conf").exists())

            log_lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(log_lines)
            self.assertIn("mount nautilus:ihv-test", log_lines[0])
            self.assertIn(str(mount_point), log_lines[0])
            self.assertIn("--vfs-cache-mode full", log_lines[0])

    def test_import_export_mode_uses_rclone_for_both_prefixes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "rclone.log"
            fake_rclone = self._make_fake_command(fake_bin, "rclone", log_path)

            mount_root = root / "mounts"
            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_LOG": str(log_path),
                    "RCLONE_BIN": str(fake_rclone),
                    "RCLONE_DAEMON": "0",
                    "S3_BUCKET": "ihv-test",
                    "AWS_ACCESS_KEY_ID": "akid",
                    "AWS_SECRET_ACCESS_KEY": "secret",
                    "S3_PREFIX_IN": "BLOCKS/A/input/",
                    "S3_PREFIX_OUT": "BLOCKS/A/output/",
                }
            )

            result = subprocess.run(
                [
                    "bash",
                    str(MOUNT_SCRIPT),
                    "--mode",
                    "import-export",
                    "--use-rclone",
                    "--mount-root",
                    str(mount_root),
                ],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((mount_root / "import").exists())
            self.assertTrue((mount_root / "export").exists())
            self.assertTrue((mount_root / ".rclone.conf").exists())

            log_lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(log_lines), 2)
            self.assertIn("mount nautilus:ihv-test/BLOCKS/A/input", log_lines[0])
            self.assertIn(str(mount_root / "import"), log_lines[0])
            self.assertIn("--vfs-cache-mode full", log_lines[0])
            self.assertIn("mount nautilus:ihv-test/BLOCKS/A/output", log_lines[1])
            self.assertIn(str(mount_root / "export"), log_lines[1])
            self.assertIn("--vfs-cache-mode writes", log_lines[1])

    def test_root_mode_can_use_s3fs_when_forced_on_linux(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "s3fs.log"
            self._make_fake_command(fake_bin, "s3fs", log_path)

            mount_point = root / "bucket"
            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_LOG": str(log_path),
                    "OSTYPE": "linux-gnu",
                    "S3_BUCKET": "ihv-test",
                    "AWS_ACCESS_KEY_ID": "akid",
                    "AWS_SECRET_ACCESS_KEY": "secret",
                    "S3FS_OPTS": "allow_other,stat_cache_expire=900",
                }
            )

            result = subprocess.run(
                [
                    "bash",
                    str(MOUNT_SCRIPT),
                    "--mode",
                    "root",
                    "--use-s3fs",
                    "--mount-point",
                    str(mount_point),
                ],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(mount_point.exists())
            self.assertTrue(log_path.exists())

            log_line = log_path.read_text(encoding="utf-8").strip()
            self.assertIn("CALL:ihv-test", log_line)
            self.assertIn(str(mount_point), log_line)
            self.assertIn("passwd_file", log_line)
            self.assertIn("allow_other,stat_cache_expire=900", log_line)

    def test_unmount_script_uses_umount_on_macos(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "umount.log"
            self._make_fake_command(fake_bin, "umount", log_path)

            mount_point = root / "bucket"
            mount_point.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_LOG": str(log_path),
                    "OSTYPE": "darwin23.0",
                }
            )

            result = subprocess.run(
                ["bash", str(UNMOUNT_SCRIPT), str(mount_point)],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            log_lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(log_lines), 1)
            self.assertIn(str(mount_point), log_lines[0])

    def test_unmount_script_uses_fusermount_on_linux(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fake_bin = root / "bin"
            fake_bin.mkdir()
            log_path = root / "fusermount.log"
            self._make_fake_command(fake_bin, "fusermount3", log_path)

            mount_point = root / "bucket"
            mount_point.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{fake_bin}:/usr/bin:/bin",
                    "FAKE_LOG": str(log_path),
                    "OSTYPE": "linux-gnu",
                }
            )

            result = subprocess.run(
                ["bash", str(UNMOUNT_SCRIPT), str(mount_point)],
                cwd=REPO_ROOT,
                env=env,
                check=False,
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            log_lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(log_lines), 1)
            self.assertIn(str(mount_point), log_lines[0])


if __name__ == "__main__":
    unittest.main()
